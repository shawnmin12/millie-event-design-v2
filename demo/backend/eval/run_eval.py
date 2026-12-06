"""네 방식(template / freeform / freeform_rules / constrained)을 평가용 기획서에 돌려 비교한다.

freeform 은 출력 형식만 알려 주고, freeform_rules 는 constrained 와 같은 프롬프트(규칙, 한도, 참고 초안)를 주되
스키마 강제와 수정 루프만 뺀다. 두 방식의 차이가 프롬프트의 효과이고, freeform_rules 와 constrained 의 차이가
스키마 강제와 수정 루프의 효과다.

    python eval\\run_eval.py --methods template
    python eval\\run_eval.py                      (키 또는 LLM_MODE=replay 필요)
    python eval\\run_eval.py --briefs data\\briefs_induced --out results_induced
"""

import argparse
import json
import math
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app import pipeline  # noqa: E402
from app.catalog import get_catalog  # noqa: E402
from app.llm import DEFAULT_MODEL, LLMError, LLMProvider, LLMResult, get_provider  # noqa: E402
from app.retrieval import build_fallback  # noqa: E402
from app.schema import Brief, DesignSpec  # noqa: E402
from app.validator import parse_spec_text, validate_brief, validate_spec  # noqa: E402

BRIEF_DIR = BACKEND_DIR / "data" / "briefs"
EVAL_DIR = BACKEND_DIR / "eval"
ALL_METHODS = ("template", "freeform", "freeform_rules", "constrained")

FREEFORM_SYSTEM = (
    "당신은 이벤트 페이지 기획자입니다. 아래 확정 사실로 페이지 구성을 JSON 하나로만 출력하세요.\n"
    "JSON 의 최상위 키는 schema_version(\"1.0\"), design_system_version(\"1.0\"), event_type, theme(warm|calm|bold), "
    "period({start,end} 또는 null), sections(배열)입니다.\n"
    "각 섹션은 id(문자열), component, props 를 가집니다. component 와 props 는 다음 중 하나입니다.\n"
    "EventHero{eyebrow,title,subtitle,show_period}, SectionHeader{title,description}, HowToSteps{steps:[{title,description}]}, "
    "BookGrid{book_ids,columns(2|3),show_author}, BenefitCard{badge,headline,description}, NoticeList{items}, "
    "PrimaryCTA{label,action(join_event|subscribe|open_book_list)}.\n"
    "첫 섹션은 EventHero 이고 PrimaryCTA 는 하나입니다. 문구는 한국어로 짧게 씁니다."
)


@dataclass
class Row:
    brief_id: str
    schema_valid_first: bool
    violations_first: int
    final_pass: bool
    fallback: bool
    coverage: float
    latency_ms: int
    input_tokens: int
    output_tokens: int
    codes_first: list[str] = field(default_factory=list)
    text_changed: float = 0.0
    repaired: bool = False


def load_briefs(directory: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(directory.glob("*.json"))]


NON_COPY_KEYS = {"book_ids", "action"}


def spec_texts(spec: DesignSpec) -> list[str]:
    found: list[str] = []

    def walk(value, key=None):
        if isinstance(value, dict):
            for k, v in value.items():
                walk(v, k)
        elif isinstance(value, list):
            for v in value:
                walk(v, key)
        elif isinstance(value, str) and key not in NON_COPY_KEYS:
            found.append(value)

    for section in spec.model_dump(mode="json")["sections"]:
        walk(section["props"])
    return found


def text_changed(spec: DesignSpec | None, brief: Brief) -> float:
    """템플릿(build_fallback)에 없는 문구의 비율. LLM 이 참고 초안을 그대로 베꼈는지 본다."""
    if spec is None:
        return 0.0
    texts = spec_texts(spec)
    template = set(spec_texts(build_fallback(brief)))
    return sum(t not in template for t in texts) / len(texts) if texts else 0.0


def coverage(spec: DesignSpec | None, expect: dict) -> float:
    if spec is None:
        return 0.0
    components = {s.component for s in spec.sections}
    book_count = sum(len(s.props.book_ids) for s in spec.sections if s.component == "BookGrid")
    ctas = [s.props.action for s in spec.sections if s.component == "PrimaryCTA"]
    checks = [
        spec.event_type == expect["event_type"],
        spec.theme == expect["theme"],
        book_count == expect["book_count"],
        set(expect["required_components"]) <= components,
        ctas == [expect["cta_action"]],
    ]
    return sum(checks) / len(checks)


def run_template(entry: dict, brief: Brief, provider: LLMProvider | None) -> Row:
    started = time.perf_counter()
    spec = build_fallback(brief)
    latency = round((time.perf_counter() - started) * 1000)
    violations = validate_spec(spec, brief)
    return Row(entry["id"], True, len(violations), not violations, False, coverage(spec, entry["expect"]), latency, 0, 0,
               [v.code for v in violations])


FREEFORM_SHAPE = FREEFORM_SYSTEM.split("\n", 1)[1]


def single_shot(entry: dict, brief: Brief, provider: LLMProvider, task: str, system: str, user: str) -> Row:
    try:
        result: LLMResult = provider.complete(task, system, user, None)
    except LLMError:
        return Row(entry["id"], False, 1, False, False, 0.0, 0, 0, 0, ["LLM"])
    spec, violations = parse_spec_text(result.text)
    if spec is not None:
        violations = validate_spec(spec, brief)
    return Row(entry["id"], spec is not None, len(violations), not violations, False,
               coverage(spec, entry["expect"]),
               result.latency_ms, result.input_tokens, result.output_tokens, [v.code for v in violations],
               text_changed=text_changed(spec, brief))


def run_freeform(entry: dict, brief: Brief, provider: LLMProvider | None) -> Row:
    assert provider is not None
    user = "확정 사실:\n" + json.dumps(brief.model_dump(mode="json"), ensure_ascii=False, indent=2)
    return single_shot(entry, brief, provider, "freeform_spec", FREEFORM_SYSTEM, user)


def run_freeform_rules(entry: dict, brief: Brief, provider: LLMProvider | None) -> Row:
    assert provider is not None
    cat = get_catalog()
    system = pipeline.planner_system(cat) + "\n\n## 출력 형식\nJSON 하나만 출력하세요.\n" + FREEFORM_SHAPE
    return single_shot(entry, brief, provider, "freeform_rules_spec", system, pipeline.planner_user(brief, cat))


def run_constrained(entry: dict, brief: Brief, provider: LLMProvider | None) -> Row:
    assert provider is not None
    gen = pipeline.generate_with_trace(brief, provider)
    first = gen.attempts[0] if gen.attempts else None
    results = [a.result for a in gen.attempts if a.result]
    first_violations = first.violations if first else []
    return Row(
        entry["id"],
        bool(first and first.schema_valid),
        len(first_violations) if first and first.result else 1,
        gen.record.validated,
        gen.record.source == "fallback",
        coverage(gen.record.spec, entry["expect"]),
        sum(r.latency_ms for r in results),
        sum(r.input_tokens for r in results),
        sum(r.output_tokens for r in results),
        [v.code for v in first_violations] if first and first.result else ["LLM"],
        text_changed=text_changed(gen.record.spec, brief) if gen.record.source != "fallback" else 0.0,
        repaired=gen.record.source == "llm_repaired",
    )


RUNNERS = {
    "template": run_template,
    "freeform": run_freeform,
    "freeform_rules": run_freeform_rules,
    "constrained": run_constrained,
}


def percentile(values: list[int], p: float) -> int:
    ordered = sorted(values)
    return ordered[max(math.ceil(p * len(ordered)) - 1, 0)]


def summarize(rows: list[Row]) -> dict:
    n = len(rows)
    lat = [r.latency_ms for r in rows]
    return {
        "n": n,
        "schema_valid_rate_first_attempt": sum(r.schema_valid_first for r in rows) / n,
        "mean_violations_first_attempt": sum(r.violations_first for r in rows) / n,
        "final_pass_rate": sum(r.final_pass for r in rows) / n,
        "repair_rate": sum(r.repaired for r in rows) / n,
        "fallback_rate": sum(r.fallback for r in rows) / n,
        "requirement_coverage": sum(r.coverage for r in rows) / n,
        "text_change_rate": sum(r.text_changed for r in rows) / n,
        "latency_ms_p50": percentile(lat, 0.5),
        "latency_ms_p95": percentile(lat, 0.95),
        "input_tokens_total": sum(r.input_tokens for r in rows),
        "output_tokens_total": sum(r.output_tokens for r in rows),
    }


def render_markdown(summaries: dict[str, dict], n: int, mode: str) -> str:
    cols = [
        ("schema_valid_rate_first_attempt", "스키마 유효율(1차)", "{:.0%}"),
        ("mean_violations_first_attempt", "규칙 위반 평균(1차)", "{:.2f}"),
        ("final_pass_rate", "최종 통과율", "{:.0%}"),
        ("repair_rate", "수정 후 통과 비율", "{:.0%}"),
        ("fallback_rate", "Fallback 비율", "{:.0%}"),
        ("requirement_coverage", "요구사항 반영률", "{:.0%}"),
        ("text_change_rate", "템플릿과 다른 문구 비율", "{:.0%}"),
        ("latency_ms_p50", "지연 p50(ms)", "{}"),
        ("latency_ms_p95", "지연 p95(ms)", "{}"),
        ("input_tokens_total", "입력 토큰 합", "{}"),
        ("output_tokens_total", "출력 토큰 합", "{}"),
    ]
    lines = [
        "# 평가 결과",
        "",
        f"기획서 n={n}건, LLM 모드={mode}. 토큰 단가는 넣지 않았고 토큰 수만 기록했어요.",
        "",
        "| 방식 | " + " | ".join(label for _, label, _ in cols) + " |",
        "|---|" + "---|" * len(cols),
    ]
    for method, s in summaries.items():
        lines.append(f"| {method} | " + " | ".join(fmt.format(s[key]) for key, _, fmt in cols) + " |")
    lines += [
        "",
        "정의",
        "- 규칙 위반 평균(1차): 첫 응답의 스키마 오류(S001)와 규칙 위반을 합한 개수의 평균. LLM 호출이 실패하면 1로 센다.",
        "- 최종 통과율: 사용자에게 전달된 Spec 이 규칙을 모두 통과한 비율. constrained 는 Fallback 포함.",
        "- 요구사항 반영률: expect 5항목(유형, 테마, 도서 수, 필수 컴포넌트, CTA)을 충족한 비율의 평균.",
        "- 템플릿과 다른 문구 비율: 최종 Spec 의 문구 중 고정 템플릿에 없는 문구의 비율. Fallback 은 0으로 센다.",
        "- freeform 은 출력 형식만, freeform_rules 는 constrained 와 같은 프롬프트를 받는다. 둘 다 스키마 강제와 수정 루프가 없다.",
        "- template 은 LLM 을 쓰지 않아 지연은 로컬 계산 시간, 토큰은 0이에요.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--methods", default=",".join(ALL_METHODS))
    parser.add_argument("--briefs", default=str(BRIEF_DIR))
    parser.add_argument("--out", default="results")
    args = parser.parse_args()
    methods = [m.strip() for m in args.methods.split(",") if m.strip()]
    unknown = [m for m in methods if m not in RUNNERS]
    if unknown:
        sys.exit(f"알 수 없는 방식: {unknown}. 선택지: {ALL_METHODS}")

    needs_llm = any(m != "template" for m in methods)
    mode = os.environ.get("LLM_MODE", "live").lower() if needs_llm else "사용 안 함"
    if needs_llm and mode == "live" and not os.environ.get("OPENAI_API_KEY"):
        sys.exit("freeform/constrained 는 OPENAI_API_KEY 또는 LLM_MODE=replay 가 필요해요. --methods template 은 키 없이 돌아가요.")

    pipeline.LOG_PATH = BACKEND_DIR / "logs" / "eval-runs.jsonl"
    provider = get_provider() if needs_llm else None
    cat = get_catalog()
    entries = load_briefs(Path(args.briefs))
    briefs = [Brief.model_validate(e["confirmed"]) for e in entries]
    for e, b in zip(entries, briefs):
        problems = validate_brief(b, cat)
        if problems:
            sys.exit(f"기획서 {e['id']} 의 confirmed 가 규칙을 통과하지 못해요: {[v.code for v in problems]}")

    rows: dict[str, list[Row]] = {m: [RUNNERS[m](e, b, provider) for e, b in zip(entries, briefs)] for m in methods}
    summaries = {m: summarize(r) for m, r in rows.items()}

    payload = {
        "n": len(entries),
        "llm_mode": mode,
        "model": os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL if needs_llm else None,
        "summary": summaries,
        "rows": {m: [r.__dict__ for r in rs] for m, rs in rows.items()},
    }
    (EVAL_DIR / f"{args.out}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    markdown = render_markdown(summaries, len(entries), mode)
    (EVAL_DIR / f"{args.out}.md").write_text(markdown, encoding="utf-8")
    print(markdown)


if __name__ == "__main__":
    main()
