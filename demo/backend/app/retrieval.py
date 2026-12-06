"""벡터 DB 없이 태그 겹침과 이벤트 유형 메타데이터로 맥락을 고른다. 전부 결정적이다."""

import json
from pathlib import Path

from .catalog import BACKEND_DIR, Book, Catalog, get_catalog
from .schema import Brief, CtaAction, DesignSpec, EventType, Period

TEMPLATE_DIR = BACKEND_DIR / "data" / "templates"

# 템플릿 CTA 문구는 템플릿의 action 에 묶여 있어서, brief 가 다른 action 을 확정하면 문구도 같이 바뀌어야 한다.
CTA_LABELS: dict[CtaAction, str] = {
    "join_event": "참여하기",
    "subscribe": "구독 시작하기",
    "open_book_list": "도서 보러가기",
}

_BOOK_SECTION_IDS = {"books-header", "books"}


def suggest_books(keywords: list[str], count: int, catalog: Catalog | None = None) -> list[Book]:
    cat = catalog or get_catalog()
    wanted = {k.strip() for k in keywords if k.strip()}
    scored = [(len(wanted & set(b.tags)), b) for b in cat.books]
    ranked = sorted((s for s in scored if s[0] > 0), key=lambda s: (-s[0], s[1].id))
    return [b for _, b in ranked[: max(count, 0)]]


def seed_template(event_type: EventType) -> DesignSpec:
    path: Path = TEMPLATE_DIR / f"{event_type}.json"
    return DesignSpec.model_validate(json.loads(path.read_text(encoding="utf-8")))


def build_fallback(brief: Brief) -> DesignSpec:
    """시드 템플릿에 확정 사실만 채운다. 검증을 통과한 brief 면 규칙 위반이 없다."""
    template = seed_template(brief.event_type)
    period = Period(start=brief.period_start, end=brief.period_end) if brief.period_start and brief.period_end else None
    columns = 3 if len(brief.book_ids) % 3 == 0 else 2

    sections = []
    for section in template.sections:
        if section.id in _BOOK_SECTION_IDS and not brief.book_ids:
            continue
        if section.id == "benefit" and not brief.benefit:
            continue
        props = section.props.model_copy()
        match section.component:
            case "EventHero":
                props = props.model_copy(update={"title": brief.title_hint, "show_period": period is not None})
            case "BookGrid":
                props = props.model_copy(update={"book_ids": list(brief.book_ids), "columns": columns})
            case "BenefitCard":
                props = props.model_copy(update={"description": brief.benefit})
            case "NoticeList":
                if brief.conditions:
                    props = props.model_copy(update={"items": list(brief.conditions)})
            case "PrimaryCTA":
                props = props.model_copy(update={"action": brief.cta_action, "label": CTA_LABELS[brief.cta_action]})
        sections.append(section.model_copy(update={"props": props}))

    return template.model_copy(update={"theme": brief.theme, "period": period, "sections": sections})
