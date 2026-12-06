"""Design Spec 계약.

LLM 출력, 규칙 검증기, HTML 렌더러, Figma 플러그인이 모두 이 모델 하나를 공유한다.
길이·개수 제한은 여기 두지 않는다. OpenAI strict 스키마가 지원하지 않는 키워드이고,
한도 값의 원본은 shared/design-system.json 이며 validator 가 검사한다.
"""

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, computed_field

SCHEMA_VERSION = "1.0"

EventType = Literal["reading_challenge", "subscription_promo", "book_curation"]
CtaAction = Literal["join_event", "subscribe", "open_book_list"]
Theme = Literal["warm", "calm", "bold"]
SpecSource = Literal["llm", "llm_repaired", "fallback", "manual"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Brief(Model):
    """담당자가 확정한 기획 사실. Spec 의 기간·혜택·조건·도서는 이 값과 일치해야 한다."""

    event_type: EventType
    title_hint: str
    audience: str | None
    tone: str | None
    theme: Theme
    period_start: str | None
    period_end: str | None
    book_ids: list[str]
    benefit: str | None
    conditions: list[str]
    cta_action: CtaAction


class ParsedBrief(Model):
    """Brief Parser(LLM) 출력. 기획 원문에 없는 값은 지어내지 않고 null 로 둔다."""

    event_type: EventType | None
    title_hint: str | None
    audience: str | None
    tone: str | None
    theme: Theme | None
    period_start: str | None
    period_end: str | None
    requested_book_count: int | None
    book_keywords: list[str]
    benefit: str | None
    conditions: list[str]
    cta_action: CtaAction | None
    questions: list[str]


class Period(Model):
    start: str
    end: str


class EventHeroProps(Model):
    eyebrow: str | None
    title: str
    subtitle: str | None
    show_period: bool


class SectionHeaderProps(Model):
    title: str
    description: str | None


class Step(Model):
    title: str
    description: str | None


class HowToStepsProps(Model):
    steps: list[Step]


class BookGridProps(Model):
    book_ids: list[str]
    columns: Literal[2, 3]
    show_author: bool


class BenefitCardProps(Model):
    badge: str | None
    headline: str
    description: str | None


class NoticeListProps(Model):
    items: list[str]


class PrimaryCTAProps(Model):
    label: str
    action: CtaAction


class EventHero(Model):
    id: str
    component: Literal["EventHero"]
    props: EventHeroProps


class SectionHeader(Model):
    id: str
    component: Literal["SectionHeader"]
    props: SectionHeaderProps


class HowToSteps(Model):
    id: str
    component: Literal["HowToSteps"]
    props: HowToStepsProps


class BookGrid(Model):
    id: str
    component: Literal["BookGrid"]
    props: BookGridProps


class BenefitCard(Model):
    id: str
    component: Literal["BenefitCard"]
    props: BenefitCardProps


class NoticeList(Model):
    id: str
    component: Literal["NoticeList"]
    props: NoticeListProps


class PrimaryCTA(Model):
    id: str
    component: Literal["PrimaryCTA"]
    props: PrimaryCTAProps


Section = Annotated[
    Union[EventHero, SectionHeader, HowToSteps, BookGrid, BenefitCard, NoticeList, PrimaryCTA],
    Field(discriminator="component"),
]


class DesignSpec(Model):
    schema_version: Literal["1.0"]
    design_system_version: Literal["1.0"]
    event_type: EventType
    theme: Theme
    period: Period | None
    sections: list[Section]


class SectionPatch(Model):
    """섹션 단위 재생성의 LLM 출력. strict 스키마의 루트는 object 여야 해서 감싼다."""

    section: Section


class Violation(Model):
    code: str
    section_id: str | None
    path: str | None
    message: str


class SpecRecord(Model):
    """저장·전달 단위. Figma 플러그인은 validated 가 참인 레코드만 받는다."""

    spec_id: str
    brief: Brief
    spec: DesignSpec
    violations: list[Violation]
    source: SpecSource
    attempts: int
    spec_hash: str

    @computed_field
    @property
    def validated(self) -> bool:
        return not self.violations


def to_strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic JSON Schema 를 OpenAI Structured Outputs strict 부분집합으로 바꾼다.

    strict 모드는 모든 object 에 additionalProperties:false 와 전체 required 를 요구하고,
    oneOf·discriminator·default 를 문서에서 지원한다고 밝히지 않는다.
    """

    def walk(node: Any) -> Any:
        if isinstance(node, list):
            return [walk(item) for item in node]
        if not isinstance(node, dict):
            return node
        out: dict[str, Any] = {}
        for key, value in node.items():
            if key in ("title", "default", "discriminator", "readOnly"):
                continue
            if key == "oneOf":
                out["anyOf"] = walk(value)
            elif key == "const":
                out["enum"] = [value]
            elif key in ("properties", "$defs"):
                out[key] = {name: walk(sub) for name, sub in value.items()}
            else:
                out[key] = walk(value)
        if out.get("type") == "object":
            out["additionalProperties"] = False
            out["required"] = list(out.get("properties", {}))
        return out

    return walk(model.model_json_schema())
