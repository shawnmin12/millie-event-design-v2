"""parse -> retrieve -> plan -> validate -> repair(최대 2회) -> fallback."""

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError

from .catalog import BACKEND_DIR, Catalog, get_catalog
from .llm import LLMError, LLMProvider, LLMResult
from .retrieval import build_fallback
from .schema import (
    Brief,
    DesignSpec,
    ParsedBrief,
    SectionPatch,
    SpecRecord,
    SpecSource,
    Violation,
    to_strict_schema,
)
from .validator import parse_spec_text, rule_descriptions, validate_spec

LOG_PATH = BACKEND_DIR / "logs" / "runs.jsonl"
MAX_REPAIRS = 2


def spec_hash(spec: DesignSpec) -> str:
    canonical = json.dumps(spec.model_dump(mode="json"), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def make_record(
    brief: Brief,
    spec: DesignSpec,
    source: SpecSource,
    attempts: int,
    violations: list[Violation],
    spec_id: str | None = None,
) -> SpecRecord:
    return SpecRecord(
        spec_id=spec_id or uuid.uuid4().hex[:12],
        brief=brief,
        spec=spec,
        violations=violations,
        source=source,
        attempts=attempts,
        spec_hash=spec_hash(spec),
    )


def _log(entry: dict[str, Any]) -> None:
    entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), **entry}
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _log_call(run_id: str, task: str, attempt: int, result: LLMResult | None, error: str | None, codes: list[str]) -> None:
    _log(
        {
            "event": "llm_call",
            "run_id": run_id,
            "task": task,
            "attempt": attempt,
            "latency_ms": result.latency_ms if result else 0,
            "input_tokens": result.input_tokens if result else 0,
            "output_tokens": result.output_tokens if result else 0,
            "model": result.model if result else None,
            "violation_codes": codes,
            "source": None,
            "error": error,
        }
    )


# ---- 프롬프트 ----


def _limits_table(cat: Catalog) -> str:
    lines = []
    for name, comp in cat.raw["components"].items():
        limits = ", ".join(f"{k} {v}자" for k, v in comp["limits"].items()) or "텍스트 없음"
        counts = ", ".join(f"{k} {lo}~{hi}개" for k, (lo, hi) in cat.counts(name).items())
        lines.append(f"- {name}: {comp['purpose']} 한도: {limits}" + (f" / 개수: {counts}" if counts else ""))
    return "\n".join(lines)


def planner_system(cat: Catalog) -> str:
    lo, hi = cat.page_range
    return (
        "당신은 이벤트 페이지의 Design Spec(JSON)만 만드는 레이아웃 플래너입니다. "
        "확정된 사실(brief)은 바꾸거나 지어내지 않고, 디자인 시스템에 있는 컴포넌트만 씁니다.\n\n"
        f"## 컴포넌트와 한도 (섹션 수 {lo}~{hi}개)\n{_limits_table(cat)}\n\n"
        f"## 검증 규칙 (검증기가 그대로 검사합니다)\n{rule_descriptions()}\n\n"
        "## 작성 지침\n"
        "- 모든 문구는 한국어, 한도 이하로 짧게 씁니다.\n"
        "- 섹션 id 는 영문 소문자와 하이픈으로, 섹션마다 다르게 붙입니다.\n"
        "- period 는 brief 의 기간을 {start, end} 로 그대로 옮기고, 없으면 null 입니다.\n"
        "- 참고 초안의 구조를 따르되 문구는 이벤트에 맞게 다듬습니다."
    )


def _brief_context(brief: Brief, cat: Catalog) -> dict[str, Any]:
    books = [b for bid in brief.book_ids if (b := cat.book(bid))]
    return {
        "brief": brief.model_dump(mode="json"),
        "books": [{"id": b.id, "title": b.title, "genre": b.genre, "tags": b.tags} for b in books],
        "reference_draft": build_fallback(brief).model_dump(mode="json"),
    }


def _dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def planner_user(brief: Brief, cat: Catalog) -> str:
    return "다음 확정 사실로 Design Spec 을 만드세요.\n\n" + _dump(_brief_context(brief, cat))


def _violation_lines(violations: list[Violation]) -> str:
    return "\n".join(
        f"- [{v.code}] 섹션={v.section_id or '-'} 경로={v.path or '-'}: {v.message}" for v in violations
    )


def repair_user(brief: Brief, cat: Catalog, previous: str, violations: list[Violation]) -> str:
    return (
        "이전 Design Spec 이 검증에 실패했어요. 아래 위반을 모두 고친 전체 Design Spec 을 다시 만드세요.\n\n"
        f"## 위반 목록\n{_violation_lines(violations)}\n\n"
        f"## 이전 출력\n{previous}\n\n"
        f"## 확정 사실\n{_dump(_brief_context(brief, cat))}"
    )


PARSE_SYSTEM_TEMPLATE = (
    "당신은 이벤트 기획 요청 원문을 구조화하는 파서입니다. 원문에 근거가 있는 값만 채우고, "
    "없는 값은 null(목록은 빈 배열)로 두세요. 절대 지어내지 않습니다.\n"
    "- event_type: reading_challenge(독서 챌린지), subscription_promo(구독 프로모션), book_curation(도서 큐레이션)\n"
    "- theme: 따뜻하고 밝은 분위기는 warm, 차분한 분위기는 calm, 강렬하고 대담한 분위기는 bold\n"
    "- 기간은 YYYY-MM-DD. 연도가 원문에 없으면 period_start/period_end 는 null 로 두고 questions 에 확인 질문을 넣으세요.\n"
    "- 도서 제목이나 ID 는 만들지 말고, book_keywords 에는 아래 태그 중 원문과 관련된 것만 넣으세요.\n"
    "- 혜택·조건 문구는 원문 표현을 그대로 옮기세요.\n"
    "- 확정에 필요한데 원문에 없는 항목은 questions 에 한국어 질문으로 적으세요.\n"
    "사용 가능한 도서 태그: {tags}"
)


def parse_system(cat: Catalog) -> str:
    tags = sorted({t for b in cat.books for t in b.tags})
    return PARSE_SYSTEM_TEMPLATE.format(tags=", ".join(tags))


# ---- 단계 ----


def parse_brief(text: str, provider: LLMProvider) -> ParsedBrief:
    """실패는 LLMError 로 올린다. 호출자가 llm_ok:false 로 바꾼다."""
    run_id = uuid.uuid4().hex[:12]
    schema = to_strict_schema(ParsedBrief)
    try:
        result = provider.complete("parse_brief", parse_system(get_catalog()), text, schema)
    except LLMError as exc:
        _log_call(run_id, "parse_brief", 1, None, str(exc), [])
        raise
    try:
        parsed = ParsedBrief.model_validate_json(result.text)
    except ValidationError as exc:
        _log_call(run_id, "parse_brief", 1, result, "schema", ["S001"])
        raise LLMError("기획 해석 결과가 스키마와 맞지 않아요.") from exc
    _log_call(run_id, "parse_brief", 1, result, None, [])
    return parsed


@dataclass
class Attempt:
    task: str
    schema_valid: bool
    violations: list[Violation]
    result: LLMResult | None
    error: str | None = None


@dataclass
class Generation:
    record: SpecRecord
    attempts: list[Attempt] = field(default_factory=list)


def generate_with_trace(brief: Brief, provider: LLMProvider) -> Generation:
    cat = get_catalog()
    run_id = uuid.uuid4().hex[:12]
    system = planner_system(cat)
    schema = to_strict_schema(DesignSpec)
    task, user = "plan_spec", planner_user(brief, cat)
    attempts: list[Attempt] = []
    final: tuple[DesignSpec, SpecSource] | None = None

    for n in range(1, MAX_REPAIRS + 2):
        try:
            result = provider.complete(task, system, user, schema)
        except LLMError as exc:
            attempts.append(Attempt(task, False, [], None, str(exc)))
            _log_call(run_id, task, n, None, str(exc), [])
            break
        spec, violations = parse_spec_text(result.text)
        schema_valid = spec is not None
        if spec is not None:
            violations = validate_spec(spec, brief, cat)
        attempts.append(Attempt(task, schema_valid, violations, result))
        _log_call(run_id, task, n, result, None, [v.code for v in violations])
        if spec is not None and not violations:
            final = (spec, "llm" if n == 1 else "llm_repaired")
            break
        task, user = "repair_spec", repair_user(brief, cat, result.text, violations)

    if final:
        spec, source = final
        record = make_record(brief, spec, source, len(attempts), [])
    else:
        fallback = build_fallback(brief)
        record = make_record(brief, fallback, "fallback", len(attempts), validate_spec(fallback, brief, cat))

    results = [a.result for a in attempts if a.result]
    _log(
        {
            "event": "run",
            "run_id": run_id,
            "task": "generate_spec",
            "attempt": len(attempts),
            "latency_ms": sum(r.latency_ms for r in results),
            "input_tokens": sum(r.input_tokens for r in results),
            "output_tokens": sum(r.output_tokens for r in results),
            "model": results[-1].model if results else None,
            "violation_codes": [v.code for v in record.violations],
            "source": record.source,
        }
    )
    return Generation(record, attempts)


def generate_spec(brief: Brief, provider: LLMProvider) -> SpecRecord:
    return generate_with_trace(brief, provider).record


def regenerate_section(
    record: SpecRecord, section_id: str, instruction: str, provider: LLMProvider
) -> tuple[SpecRecord, bool, list[Violation]]:
    """검증을 통과한 경우에만 새 레코드를 돌려준다. 아니면 기존 레코드와 위반 목록."""
    cat = get_catalog()
    run_id = uuid.uuid4().hex[:12]
    index = next((i for i, s in enumerate(record.spec.sections) if s.id == section_id), None)
    if index is None:
        return record, False, [Violation(code="L002", section_id=section_id, path=None, message=f"섹션 '{section_id}' 를 찾을 수 없어요.")]

    system = planner_system(cat)
    user = (
        f"Design Spec 의 섹션 '{section_id}' 하나만 다시 만드세요. 같은 섹션 id 를 쓰고 규칙을 지키세요.\n\n"
        f"## 요청\n{instruction}\n\n"
        f"## 현재 섹션\n{_dump(record.spec.sections[index].model_dump(mode='json'))}\n\n"
        f"## 현재 Design Spec 전체\n{_dump(record.spec.model_dump(mode='json'))}\n\n"
        f"## 확정 사실\n{_dump(_brief_context(record.brief, cat))}"
    )
    try:
        result = provider.complete("regenerate_section", system, user, to_strict_schema(SectionPatch))
    except LLMError as exc:
        _log_call(run_id, "regenerate_section", 1, None, str(exc), ["L001"])
        return record, False, [Violation(code="L001", section_id=section_id, path=None, message=f"LLM 호출에 실패했어요: {exc}")]
    try:
        patch = SectionPatch.model_validate_json(result.text)
    except ValidationError:
        _log_call(run_id, "regenerate_section", 1, result, "schema", ["S001"])
        return record, False, [Violation(code="S001", section_id=section_id, path=None, message="재생성 결과가 스키마와 맞지 않아요.")]

    section = patch.section.model_copy(update={"id": section_id})
    sections = list(record.spec.sections)
    sections[index] = section
    spec = record.spec.model_copy(update={"sections": sections})
    violations = validate_spec(spec, record.brief, cat)
    _log_call(run_id, "regenerate_section", 1, result, None, [v.code for v in violations])
    if violations:
        return record, False, violations
    updated = make_record(record.brief, spec, "llm", record.attempts + 1, [], spec_id=record.spec_id)
    return updated, True, []
