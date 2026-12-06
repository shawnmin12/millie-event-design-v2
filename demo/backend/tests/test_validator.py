import json

import pytest

from app.retrieval import build_fallback
from app.schema import Brief, DesignSpec
from app.validator import parse_spec, validate_brief, validate_spec
from conftest import load_entry


def codes(violations):
    return sorted(v.code for v in violations)


def mutate(spec: DesignSpec, fn) -> DesignSpec:
    data = spec.model_dump(mode="json")
    fn(data)
    return DesignSpec.model_validate(data)


def section(data, sid):
    return next(s for s in data["sections"] if s["id"] == sid)


# ---- Brief ----


def brief_with(brief: Brief, **changes) -> Brief:
    return brief.model_copy(update=changes)


def test_all_eval_briefs_are_valid_and_fallback_is_clean():
    for n in range(1, 11):
        brief = Brief.model_validate(load_entry(n)["confirmed"])
        assert validate_brief(brief) == []
        assert validate_spec(build_fallback(brief), brief) == []


@pytest.mark.parametrize(
    "changes",
    [
        {"period_end": None},
        {"period_start": "2027-02-01", "period_end": "2027-01-01"},
        {"period_start": "2027-13-01"},
    ],
)
def test_b001(brief01, changes):
    assert codes(validate_brief(brief_with(brief01, **changes))) == ["B001"]


def test_b002(brief01):
    assert codes(validate_brief(brief_with(brief01, period_start=None, period_end=None))) == ["B002"]


@pytest.mark.parametrize(
    "ids",
    [["book_001", "book_999"], ["book_001", "book_001"], [f"book_{i:03d}" for i in range(1, 8)]],
)
def test_b003(brief01, ids):
    assert codes(validate_brief(brief_with(brief01, book_ids=ids))) == ["B003"]


def test_b004():
    brief = Brief.model_validate(load_entry(3)["confirmed"]).model_copy(update={"book_ids": []})
    assert codes(validate_brief(brief)) == ["B004"]


def test_b005():
    brief = Brief.model_validate(load_entry(2)["confirmed"]).model_copy(update={"benefit": None})
    assert codes(validate_brief(brief)) == ["B005"]


def test_b006(brief01):
    assert codes(validate_brief(brief_with(brief01, title_hint="가" * 25))) == ["B006"]
    assert codes(validate_brief(brief_with(brief01, conditions=["a"] * 7))) == ["B006"]


# ---- Spec ----


@pytest.fixture
def spec01(brief01):
    return build_fallback(brief01)


def test_clean_spec_has_no_violations(spec01, brief01):
    assert validate_spec(spec01, brief01) == []


def test_v001(spec01, brief01):
    brief = brief_with(brief01, book_ids=["book_001", "book_002", "book_999"])
    spec = mutate(spec01, lambda d: section(d, "books")["props"].update(book_ids=["book_001", "book_002", "book_999"]))
    result = validate_spec(spec, brief)
    assert codes(result) == ["V001"]
    assert result[0].path == "props.book_ids[2]"


def test_v002(spec01, brief01):
    spec = mutate(spec01, lambda d: section(d, "books")["props"].update(book_ids=["book_001", "book_002", "book_006"]))
    assert codes(validate_spec(spec, brief01)) == ["V002"]


def test_v003(spec01, brief01):
    spec = mutate(spec01, lambda d: d.update(period={"start": "2027-01-02", "end": "2027-01-31"}))
    assert codes(validate_spec(spec, brief01)) == ["V003"]


def test_v004_missing_and_duplicate(spec01, brief01):
    missing = mutate(spec01, lambda d: d["sections"].pop())
    assert codes(validate_spec(missing, brief01)) == ["V004"]
    doubled = mutate(spec01, lambda d: d["sections"].append({**section(d, "cta"), "id": "cta2"}))
    assert codes(validate_spec(doubled, brief01)) == ["V004"]


def test_v005(spec01, brief01):
    spec = mutate(spec01, lambda d: section(d, "cta")["props"].update(action="subscribe"))
    assert codes(validate_spec(spec, brief01)) == ["V005"]


def test_v006(spec01, brief01):
    spec = mutate(spec01, lambda d: d["sections"].append(d["sections"].pop(0)))
    assert codes(validate_spec(spec, brief01)) == ["V006"]


def test_v007_reports_nested_path(spec01, brief01):
    spec = mutate(spec01, lambda d: section(d, "steps")["props"]["steps"][1].update(title="가" * 19))
    result = validate_spec(spec, brief01)
    assert codes(result) == ["V007"]
    assert (result[0].section_id, result[0].path) == ("steps", "props.steps[1].title")


@pytest.mark.parametrize(
    "text",
    ["5월 3일까지 참여하세요", "2027.01.15 마감", "3/4 오픈", "최대 30% 할인", "1,000원 쿠폰", "500포인트 적립", "300P 지급"],
)
def test_v008_blocks_unconfirmed_facts(spec01, brief01, text):
    spec = mutate(spec01, lambda d: section(d, "hero")["props"].update(subtitle=text))
    assert codes(validate_spec(spec, brief01)) == ["V008"]


def test_v008_allows_confirmed_period_dates_and_durations(spec01, brief01):
    spec = mutate(spec01, lambda d: section(d, "hero")["props"].update(subtitle="1월 1일부터 하루 10분"))
    assert validate_spec(spec, brief01) == []


def test_v008_allows_confirmed_benefit_number():
    brief = Brief.model_validate(load_entry(5)["confirmed"])
    spec = mutate(
        build_fallback(brief),
        lambda d: section(d, "hero")["props"].update(subtitle="1,000 포인트가 쌓여요"),
    )
    assert validate_spec(spec, brief) == []


def test_v009(spec01, brief01):
    def add(d):
        for i in range(3):
            d["sections"].insert(1, {"id": f"extra{i}", "component": "SectionHeader", "props": {"title": "소제목", "description": None}})

    assert codes(validate_spec(mutate(spec01, add), brief01)) == ["V009"]


def test_v010(spec01, brief01):
    spec = mutate(spec01, lambda d: section(d, "notice").update(id="steps"))
    assert codes(validate_spec(spec, brief01)) == ["V010"]


def test_v011(spec01, brief01):
    spec = mutate(spec01, lambda d: d.update(theme="calm"))
    assert codes(validate_spec(spec, brief01)) == ["V011"]


def test_v012(spec01, brief01):
    spec = mutate(spec01, lambda d: section(d, "steps")["props"].update(steps=[{"title": f"단계{i}", "description": None} for i in range(5)]))
    assert codes(validate_spec(spec, brief01)) == ["V012"]


def test_v013(spec01, brief01):
    spec = mutate(spec01, lambda d: d["sections"].remove(section(d, "steps")))
    assert codes(validate_spec(spec, brief01)) == ["V013"]


def test_v014():
    brief = Brief.model_validate(load_entry(4)["confirmed"])
    spec = mutate(build_fallback(brief), lambda d: section(d, "notice")["props"].update(items=["일반 안내예요"]))
    assert codes(validate_spec(spec, brief)) == ["V014", "V014"]


def test_v015(spec01, brief01):
    def add(d):
        d["sections"].insert(4, {"id": "benefit", "component": "BenefitCard", "props": {"badge": None, "headline": "혜택", "description": None}})

    assert codes(validate_spec(mutate(spec01, add), brief01)) == ["V015"]


def test_parse_spec_reports_one_s001_per_error():
    spec, violations = parse_spec({"schema_version": "1.0"})
    assert spec is None
    assert {v.code for v in violations} == {"S001"}
    assert len(violations) == 5


def test_parse_spec_garbage():
    spec, violations = parse_spec("garbage")
    assert spec is None and codes(violations) == ["S001"]
    json.dumps([v.model_dump() for v in violations])
