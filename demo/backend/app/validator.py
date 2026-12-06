"""규칙 검증기. 규칙은 표(레지스트리)로 선언하고, LLM 프롬프트의 규칙 목록도 같은 표에서 만든다."""

import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date
from typing import Any

from pydantic import ValidationError

from .catalog import Catalog, get_catalog
from .schema import Brief, DesignSpec, Violation

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# 컴포넌트 -> 단일 문자열 props. 리스트 props 는 iter_texts 에서 따로 푼다.
_TEXT_FIELDS: dict[str, tuple[str, ...]] = {
    "EventHero": ("eyebrow", "title", "subtitle"),
    "SectionHeader": ("title", "description"),
    "BenefitCard": ("badge", "headline", "description"),
    "PrimaryCTA": ("label",),
}

_DATE_PATTERNS = (
    re.compile(r"\d{1,2}\s*월\s*\d{1,2}\s*일"),
    re.compile(r"\d{4}\s*[.\-]\s*\d{1,2}\s*[.\-]\s*\d{1,2}"),
    re.compile(r"(?<![\d/])\d{1,2}\s*/\s*\d{1,2}(?![\d/])"),
)
_FACT_PATTERNS = _DATE_PATTERNS + (
    re.compile(r"\d+(?:\.\d+)?\s*%"),
    re.compile(r"(?<![\d,])\d{1,3}(?:,\d{3})+\s*원|(?<![\d,])\d+\s*원"),
    re.compile(r"(?<![\w,])\d[\d,]*\s*(?:포인트|P(?![A-Za-z]))"),
)


def _v(code: str, message: str, section_id: str | None = None, path: str | None = None) -> Violation:
    return Violation(code=code, section_id=section_id, path=path, message=message)


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


def iter_texts(section: Any) -> Iterator[tuple[str, str, str]]:
    """(props 경로, 텍스트, design-system limits 키) 를 내놓는다."""
    props = section.props
    for field in _TEXT_FIELDS.get(section.component, ()):
        value = getattr(props, field)
        if value is not None:
            yield f"props.{field}", value, field
    if section.component == "HowToSteps":
        for i, step in enumerate(props.steps):
            yield f"props.steps[{i}].title", step.title, "steps.title"
            if step.description is not None:
                yield f"props.steps[{i}].description", step.description, "steps.description"
    elif section.component == "NoticeList":
        for i, item in enumerate(props.items):
            yield f"props.items[{i}]", item, "items"


def _valid_iso(value: str | None) -> date | None:
    if value is None or not _ISO_DATE.match(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _date_forms(d: date) -> list[str]:
    return [
        f"{d.year}.{d.month:02d}.{d.day:02d}",
        f"{d.year}-{d.month:02d}-{d.day:02d}",
        f"{d.year}.{d.month}.{d.day}",
        f"{d.year}-{d.month}-{d.day}",
        f"{d.month}월{d.day}일",
        f"{d.month:02d}월{d.day:02d}일",
        f"{d.year}년{d.month}월{d.day}일",
        f"{d.month}/{d.day}",
        f"{d.month:02d}/{d.day:02d}",
    ]


def confirmed_facts_text(brief: Brief) -> str:
    parts = [brief.title_hint, brief.benefit or "", *brief.conditions]
    for iso in (brief.period_start, brief.period_end):
        d = _valid_iso(iso)
        if d:
            parts.extend(_date_forms(d))
    return _squash("\n".join(parts))


# ---- Brief 규칙 ----

BriefCheck = Callable[[Brief, Catalog], list[Violation]]
SpecCheck = Callable[[DesignSpec, Brief, Catalog], list[Violation]]


@dataclass(frozen=True)
class Rule:
    code: str
    description: str
    check: Any


def _b001(brief: Brief, cat: Catalog) -> list[Violation]:
    s, e = brief.period_start, brief.period_end
    if s is None and e is None:
        return []
    if s is None or e is None:
        return [_v("B001", "기간은 시작일과 종료일을 함께 입력하거나 둘 다 비워야 해요.", path="period")]
    ds, de = _valid_iso(s), _valid_iso(e)
    if ds is None or de is None:
        return [_v("B001", "기간은 YYYY-MM-DD 형식의 올바른 날짜여야 해요.", path="period")]
    if ds > de:
        return [_v("B001", "시작일이 종료일보다 늦을 수 없어요.", path="period")]
    return []


def _b002(brief: Brief, cat: Catalog) -> list[Violation]:
    if brief.event_type in ("reading_challenge", "subscription_promo") and brief.period_start is None:
        return [_v("B002", "이 이벤트 유형은 기간이 필요해요.", path="period")]
    return []


def _b003(brief: Brief, cat: Catalog) -> list[Violation]:
    out: list[Violation] = []
    for i, book_id in enumerate(brief.book_ids):
        if not cat.has_book(book_id):
            out.append(_v("B003", f"도서 '{book_id}'는 카탈로그에 없어요.", path=f"book_ids[{i}]"))
    if len(set(brief.book_ids)) != len(brief.book_ids):
        out.append(_v("B003", "같은 도서를 중복해서 고를 수 없어요.", path="book_ids"))
    rng = cat.count_range("BookGrid", "book_ids")
    if rng and len(brief.book_ids) > rng[1]:
        out.append(_v("B003", f"도서는 최대 {rng[1]}권까지 고를 수 있어요.", path="book_ids"))
    return out


def _b004(brief: Brief, cat: Catalog) -> list[Violation]:
    if brief.event_type == "book_curation" and not brief.book_ids:
        return [_v("B004", "도서 큐레이션은 도서를 1권 이상 골라야 해요.", path="book_ids")]
    return []


def _b005(brief: Brief, cat: Catalog) -> list[Violation]:
    if brief.event_type == "subscription_promo" and not (brief.benefit or "").strip():
        return [_v("B005", "구독 프로모션은 혜택 문구가 필요해요.", path="benefit")]
    return []


def _b006(brief: Brief, cat: Catalog) -> list[Violation]:
    out: list[Violation] = []
    limit = cat.limit("EventHero", "title")
    if limit is not None and len(brief.title_hint) > limit:
        out.append(_v("B006", f"제목은 {limit}자 이하여야 해요(현재 {len(brief.title_hint)}자).", path="title_hint"))
    limit = cat.limit("BenefitCard", "description")
    if brief.benefit is not None and limit is not None and len(brief.benefit) > limit:
        out.append(_v("B006", f"혜택 문구는 {limit}자 이하여야 해요(현재 {len(brief.benefit)}자).", path="benefit"))
    limit = cat.limit("NoticeList", "items")
    for i, cond in enumerate(brief.conditions):
        if limit is not None and len(cond) > limit:
            out.append(_v("B006", f"조건 문구는 {limit}자 이하여야 해요(현재 {len(cond)}자).", path=f"conditions[{i}]"))
    rng = cat.count_range("NoticeList", "items")
    if rng and len(brief.conditions) > rng[1]:
        out.append(_v("B006", f"조건은 최대 {rng[1]}개까지 넣을 수 있어요.", path="conditions"))
    return out


BRIEF_RULES: tuple[Rule, ...] = (
    Rule("B001", "기간은 시작일·종료일이 함께 있거나 함께 없고, 올바른 날짜이며 시작일 <= 종료일", _b001),
    Rule("B002", "독서 챌린지와 구독 프로모션은 기간이 필요", _b002),
    Rule("B003", "도서 ID는 카탈로그에 있고 중복이 없으며 BookGrid 최대 권수 이하", _b003),
    Rule("B004", "도서 큐레이션은 도서 1권 이상", _b004),
    Rule("B005", "구독 프로모션은 혜택 필요", _b005),
    Rule("B006", "제목·혜택·조건 문구 길이와 조건 개수는 디자인 시스템 한도 이하", _b006),
)


# ---- Spec 규칙 ----


def _book_grid_ids(spec: DesignSpec) -> list[str]:
    return [bid for s in spec.sections if s.component == "BookGrid" for bid in s.props.book_ids]


def _v001(spec: DesignSpec, brief: Brief, cat: Catalog) -> list[Violation]:
    out = []
    for s in spec.sections:
        if s.component != "BookGrid":
            continue
        for i, bid in enumerate(s.props.book_ids):
            if not cat.has_book(bid):
                out.append(_v("V001", f"도서 ID '{bid}'는 카탈로그에 없어요.", s.id, f"props.book_ids[{i}]"))
    return out


def _v002(spec: DesignSpec, brief: Brief, cat: Catalog) -> list[Violation]:
    if set(_book_grid_ids(spec)) == set(brief.book_ids):
        return []
    if not brief.book_ids:
        return [_v("V002", "확정된 도서가 없으므로 BookGrid 를 쓰면 안 돼요.", path="sections")]
    return [_v("V002", f"BookGrid 의 도서는 확정된 {sorted(brief.book_ids)} 와 정확히 같아야 해요.", path="sections")]


def _v003(spec: DesignSpec, brief: Brief, cat: Catalog) -> list[Violation]:
    expected = None if brief.period_start is None else (brief.period_start, brief.period_end)
    actual = None if spec.period is None else (spec.period.start, spec.period.end)
    if expected == actual:
        return []
    return [_v("V003", f"period 는 확정된 기간 {expected} 와 같아야 해요(현재 {actual}).", path="period")]


def _v004(spec: DesignSpec, brief: Brief, cat: Catalog) -> list[Violation]:
    n = sum(1 for s in spec.sections if s.component == "PrimaryCTA")
    if n == 1:
        return []
    return [_v("V004", f"PrimaryCTA 는 정확히 1개여야 해요(현재 {n}개).", path="sections")]


def _v005(spec: DesignSpec, brief: Brief, cat: Catalog) -> list[Violation]:
    return [
        _v("V005", f"CTA action 은 확정된 '{brief.cta_action}' 여야 해요.", s.id, "props.action")
        for s in spec.sections
        if s.component == "PrimaryCTA" and s.props.action != brief.cta_action
    ]


def _v006(spec: DesignSpec, brief: Brief, cat: Catalog) -> list[Violation]:
    n = sum(1 for s in spec.sections if s.component == "EventHero")
    first_ok = bool(spec.sections) and spec.sections[0].component == "EventHero"
    if n == 1 and first_ok:
        return []
    return [_v("V006", "EventHero 는 정확히 1개이고 첫 섹션이어야 해요.", path="sections")]


def _v007(spec: DesignSpec, brief: Brief, cat: Catalog) -> list[Violation]:
    out = []
    for s in spec.sections:
        for path, text, key in iter_texts(s):
            limit = cat.limit(s.component, key)
            if limit is not None and len(text) > limit:
                out.append(_v("V007", f"{s.component}.{key} 는 {limit}자 이하여야 해요(현재 {len(text)}자).", s.id, path))
    return out


def _v008(spec: DesignSpec, brief: Brief, cat: Catalog) -> list[Violation]:
    facts = confirmed_facts_text(brief)
    out = []
    for s in spec.sections:
        for path, text, _ in iter_texts(s):
            for pattern in _FACT_PATTERNS:
                for m in pattern.finditer(text):
                    if _squash(m.group()) not in facts:
                        out.append(_v("V008", f"확정되지 않은 사실 '{m.group()}' 이 문구에 있어요. 제거하세요.", s.id, path))
    return out


def _v009(spec: DesignSpec, brief: Brief, cat: Catalog) -> list[Violation]:
    lo, hi = cat.page_range
    n = len(spec.sections)
    if lo <= n <= hi:
        return []
    return [_v("V009", f"섹션 수는 {lo}~{hi}개여야 해요(현재 {n}개).", path="sections")]


def _v010(spec: DesignSpec, brief: Brief, cat: Catalog) -> list[Violation]:
    out, seen = [], set()
    for i, s in enumerate(spec.sections):
        if not s.id.strip():
            out.append(_v("V010", "섹션 id 는 비어 있으면 안 돼요.", s.id, f"sections[{i}].id"))
        elif s.id in seen:
            out.append(_v("V010", f"섹션 id '{s.id}' 가 중복돼요.", s.id, f"sections[{i}].id"))
        seen.add(s.id)
    return out


def _v011(spec: DesignSpec, brief: Brief, cat: Catalog) -> list[Violation]:
    out = []
    if spec.event_type != brief.event_type:
        out.append(_v("V011", f"event_type 은 확정된 '{brief.event_type}' 여야 해요.", path="event_type"))
    if spec.theme != brief.theme:
        out.append(_v("V011", f"theme 은 확정된 '{brief.theme}' 여야 해요.", path="theme"))
    return out


def _v012(spec: DesignSpec, brief: Brief, cat: Catalog) -> list[Violation]:
    out = []
    for s in spec.sections:
        for field, (lo, hi) in cat.counts(s.component).items():
            n = len(getattr(s.props, field))
            if not lo <= n <= hi:
                out.append(_v("V012", f"{s.component}.{field} 개수는 {lo}~{hi}개여야 해요(현재 {n}개).", s.id, f"props.{field}"))
    return out


def _v013(spec: DesignSpec, brief: Brief, cat: Catalog) -> list[Violation]:
    present = {s.component for s in spec.sections}
    required: dict[str, str] = {}
    if brief.event_type == "reading_challenge":
        required["HowToSteps"] = "독서 챌린지"
    if brief.event_type == "subscription_promo":
        required["BenefitCard"] = "구독 프로모션"
    if brief.event_type == "book_curation":
        required["BookGrid"] = "도서 큐레이션"
    if brief.benefit:
        required["BenefitCard"] = "확정된 혜택이 있는 이벤트"
    return [
        _v("V013", f"{reason}에는 {component} 섹션이 필요해요.", path="sections")
        for component, reason in required.items()
        if component not in present
    ]


def _v014(spec: DesignSpec, brief: Brief, cat: Catalog) -> list[Violation]:
    items = [_squash(i) for s in spec.sections if s.component == "NoticeList" for i in s.props.items]
    return [
        _v("V014", f"확정된 조건 '{cond}' 가 NoticeList 에 그대로 들어가야 해요.", path="sections")
        for cond in brief.conditions
        if not any(_squash(cond) in item for item in items)
    ]


def _v015(spec: DesignSpec, brief: Brief, cat: Catalog) -> list[Violation]:
    if brief.benefit is not None:
        return []
    return [
        _v("V015", "확정된 혜택이 없으므로 BenefitCard 를 쓰면 안 돼요.", s.id, "props")
        for s in spec.sections
        if s.component == "BenefitCard"
    ]


SPEC_RULES: tuple[Rule, ...] = (
    Rule("V001", "BookGrid 의 도서 ID 는 카탈로그에 있는 ID 만 쓴다", _v001),
    Rule("V002", "BookGrid 도서 ID 의 집합은 확정된 도서 목록과 같다(확정 도서가 없으면 BookGrid 를 쓰지 않는다)", _v002),
    Rule("V003", "period 는 확정된 기간과 같다(확정 기간이 없으면 null)", _v003),
    Rule("V004", "PrimaryCTA 는 정확히 1개", _v004),
    Rule("V005", "PrimaryCTA 의 action 은 확정된 cta_action", _v005),
    Rule("V006", "EventHero 는 정확히 1개이고 첫 섹션", _v006),
    Rule("V007", "모든 텍스트는 디자인 시스템 글자 수 한도 이하", _v007),
    Rule("V008", "문구에 날짜·퍼센트·금액·포인트를 쓰려면 확정된 사실(제목, 혜택, 조건, 기간)에 있는 값만 쓴다. 지어내지 않는다", _v008),
    Rule("V009", "섹션 수는 디자인 시스템 page 최소~최대 범위", _v009),
    Rule("V010", "섹션 id 는 비어 있지 않고 서로 다르다", _v010),
    Rule("V011", "event_type 과 theme 은 확정된 값과 같다", _v011),
    Rule("V012", "리스트 길이(steps, book_ids, items)는 디자인 시스템 counts 범위", _v012),
    Rule("V013", "필수 섹션: 독서 챌린지는 HowToSteps, 구독 프로모션은 BenefitCard, 도서 큐레이션은 BookGrid, 확정 혜택이 있으면 BenefitCard", _v013),
    Rule("V014", "확정된 조건은 모두 NoticeList 항목에 문구 그대로 포함", _v014),
    Rule("V015", "확정된 혜택이 없으면 BenefitCard 를 쓰지 않는다", _v015),
)


def rule_descriptions(rules: tuple[Rule, ...] = SPEC_RULES) -> str:
    return "\n".join(f"- {r.code}: {r.description}" for r in rules)


def validate_brief(brief: Brief, catalog: Catalog | None = None) -> list[Violation]:
    cat = catalog or get_catalog()
    return [v for rule in BRIEF_RULES for v in rule.check(brief, cat)]


def validate_spec(spec: DesignSpec, brief: Brief, catalog: Catalog | None = None) -> list[Violation]:
    cat = catalog or get_catalog()
    return [v for rule in SPEC_RULES for v in rule.check(spec, brief, cat)]


def _loc_path(loc: tuple[Any, ...]) -> str:
    out = ""
    for part in loc:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out


def parse_spec_text(text: str) -> tuple[DesignSpec | None, list[Violation]]:
    """LLM 이 돌려준 문자열을 파싱한다. 코드펜스로 감싼 JSON 도 받아준다."""
    body = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text.strip())
    try:
        raw = json.loads(body)
    except ValueError as exc:
        return None, [_v("S001", f"JSON 으로 읽을 수 없어요: {exc}")]
    return parse_spec(raw)


def parse_spec(raw: Any) -> tuple[DesignSpec | None, list[Violation]]:
    """경계 파서. 스키마 위반은 오류마다 S001 하나로 돌려준다."""
    try:
        return DesignSpec.model_validate(raw), []
    except ValidationError as exc:
        return None, [_v("S001", e["msg"], path=_loc_path(e["loc"]) or None) for e in exc.errors()]
