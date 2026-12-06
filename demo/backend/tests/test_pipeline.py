import json

import pytest

from app import pipeline
from app.llm import LLMError, LLMResult, OpenAIProvider, ReplayProvider, RecordingProvider, fixture_path, get_provider
from app.retrieval import build_fallback, suggest_books
from app.schema import DesignSpec, SectionPatch
from conftest import load_entry
from app.schema import Brief


class Scripted:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def complete(self, task, system, user, schema):
        self.calls.append((task, user))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return LLMResult(text=answer, input_tokens=10, output_tokens=5, latency_ms=7, model="fake")


def clean(brief) -> str:
    return build_fallback(brief).model_dump_json()


def with_unknown_book(brief) -> str:
    data = build_fallback(brief).model_dump(mode="json")
    next(s for s in data["sections"] if s["id"] == "books")["props"]["book_ids"] = ["book_001", "book_002", "book_999"]
    return json.dumps(data, ensure_ascii=False)


def test_clean_first_answer_is_llm(brief01):
    record = pipeline.generate_spec(brief01, Scripted(clean(brief01)))
    assert (record.source, record.attempts, record.validated) == ("llm", 1, True)


def test_repair_after_v001(brief01):
    provider = Scripted(with_unknown_book(brief01), clean(brief01))
    record = pipeline.generate_spec(brief01, provider)
    assert (record.source, record.attempts, record.validated) == ("llm_repaired", 2, True)
    task, user = provider.calls[1]
    assert task == "repair_spec" and "[V001]" in user and "book_999" in user


def test_llm_error_falls_back(brief01):
    record = pipeline.generate_spec(brief01, Scripted(LLMError("boom")))
    assert (record.source, record.validated) == ("fallback", True)
    assert record.spec == build_fallback(brief01)


def test_three_bad_answers_fall_back(brief01):
    bad = with_unknown_book(brief01)
    provider = Scripted(bad, "not json", bad)
    record = pipeline.generate_spec(brief01, provider)
    assert (record.source, record.attempts, record.validated) == ("fallback", 3, True)
    assert provider.answers == []


def test_run_log_has_one_line_per_call_and_run(brief01):
    pipeline.generate_spec(brief01, Scripted(with_unknown_book(brief01), clean(brief01)))
    lines = [json.loads(line) for line in pipeline.LOG_PATH.read_text(encoding="utf-8").splitlines()]
    assert [(l["event"], l["task"]) for l in lines] == [
        ("llm_call", "plan_spec"),
        ("llm_call", "repair_spec"),
        ("run", "generate_spec"),
    ]
    assert lines[0]["violation_codes"] == ["V001", "V002"]
    assert lines[2]["source"] == "llm_repaired" and lines[2]["input_tokens"] == 20


def section_patch(spec: DesignSpec, sid: str, **props) -> str:
    data = next(s for s in spec.model_dump(mode="json")["sections"] if s["id"] == sid)
    data["id"] = "ignored"
    data["props"].update(props)
    return json.dumps({"section": data}, ensure_ascii=False)


def test_regenerate_keeps_id_and_applies(brief01):
    record = pipeline.generate_spec(brief01, Scripted(clean(brief01)))
    patch = section_patch(record.spec, "hero", subtitle="새로운 부제목이에요")
    updated, applied, violations = pipeline.regenerate_section(record, "hero", "부제목을 바꿔줘", Scripted(patch))
    assert applied and violations == []
    assert updated.spec.sections[0].id == "hero"
    assert updated.spec.sections[0].props.subtitle == "새로운 부제목이에요"
    assert updated.spec_hash != record.spec_hash


def test_regenerate_rejects_violations_and_keeps_old(brief01):
    record = pipeline.generate_spec(brief01, Scripted(clean(brief01)))
    patch = section_patch(record.spec, "hero", subtitle="5월 3일까지 참여해요")
    updated, applied, violations = pipeline.regenerate_section(record, "hero", "x", Scripted(patch))
    assert not applied and [v.code for v in violations] == ["V008"]
    assert updated == record


def test_parse_brief_returns_parsed(brief01):
    parsed = {
        "event_type": "reading_challenge", "title_hint": None, "audience": None, "tone": None, "theme": "warm",
        "period_start": None, "period_end": None, "requested_book_count": 3, "book_keywords": ["습관"],
        "benefit": None, "conditions": [], "cta_action": "join_event", "questions": ["연도를 알려주세요"],
    }
    result = pipeline.parse_brief("새해 챌린지", Scripted(json.dumps(parsed)))
    assert result.requested_book_count == 3 and result.questions == ["연도를 알려주세요"]
    with pytest.raises(LLMError):
        pipeline.parse_brief("x", Scripted("{}"))


def test_suggest_books_ranks_by_tag_overlap_then_id():
    assert [b.id for b in suggest_books(["습관", "새해"], 3)] == ["book_002", "book_019", "book_001"]
    assert suggest_books([], 3) == []


def test_openai_provider_without_key_raises():
    with pytest.raises(LLMError, match="OPENAI_API_KEY"):
        OpenAIProvider().complete("t", "s", "u", None)


def test_replay_and_recording_roundtrip(tmp_path):
    inner = Scripted('{"a":1}')
    RecordingProvider(inner, tmp_path).complete("task", "sys", "usr", {"type": "object"})
    path = fixture_path(tmp_path, "task", "sys", "usr", {"type": "object"})
    assert path.name.startswith("task-") and path.exists()
    replayed = ReplayProvider(tmp_path).complete("task", "sys", "usr", {"type": "object"})
    assert replayed.text == '{"a":1}' and replayed.model == "fake"
    with pytest.raises(LLMError):
        ReplayProvider(tmp_path).complete("task", "sys", "other", {"type": "object"})


def test_get_provider_modes(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "live")
    assert isinstance(get_provider(), RecordingProvider)
    monkeypatch.setenv("LLM_MODE", "replay")
    assert isinstance(get_provider(), ReplayProvider)
