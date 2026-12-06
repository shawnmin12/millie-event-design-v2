import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from conftest import load_entry


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(tmp_path))


@pytest.fixture
def brief_json():
    return load_entry(1)["confirmed"]


def test_generate_without_key_returns_validated_fallback(client, brief_json):
    r = client.post("/api/specs/generate", json={"brief": brief_json})
    assert r.status_code == 200
    body = r.json()
    assert (body["source"], body["validated"], body["violations"]) == ("fallback", True, [])
    assert body["spec"]["sections"][0]["props"]["title"] == "새해 하루 10분 독서 챌린지"
    assert len(body["spec_hash"]) == 16


def test_generate_rejects_invalid_brief(client, brief_json):
    r = client.post("/api/specs/generate", json={"brief": {**brief_json, "book_ids": ["book_999"]}})
    assert r.status_code == 422
    assert [v["code"] for v in r.json()["violations"]] == ["B003"]


def test_preview_handoff_and_approve(client, brief_json, tmp_path):
    spec_id = client.post("/api/specs/generate", json={"brief": brief_json}).json()["spec_id"]
    preview = client.get(f"/api/specs/{spec_id}/preview")
    assert preview.headers["content-type"].startswith("text/html")
    assert "새해 하루 10분 독서 챌린지" in preview.text
    handoff = client.get(f"/api/specs/{spec_id}/handoff")
    assert handoff.headers["content-type"].startswith("text/markdown")
    assert "| 1 | `hero` | EventHero | `EventHero` |" in handoff.text
    assert "이벤트 참여 API 호출 후 참여 완료 상태로 전환" in handoff.text

    approved = client.post(f"/api/specs/{spec_id}/approve")
    assert approved.json()["files"] == [f"out/{spec_id}/{n}" for n in ("spec.json", "handoff.md", "preview.html")]
    for n in ("spec.json", "handoff.md", "preview.html"):
        assert (tmp_path / "out" / spec_id / n).stat().st_size > 0


def test_put_marks_manual_and_blocks_approve_when_invalid(client, brief_json):
    record = client.post("/api/specs/generate", json={"brief": brief_json}).json()
    spec = record["spec"]
    spec["sections"][0]["props"]["title"] = "가" * 30
    r = client.put(f"/api/specs/{record['spec_id']}", json={"spec": spec})
    body = r.json()
    assert (body["source"], body["validated"], [v["code"] for v in body["violations"]]) == ("manual", False, ["V007"])
    assert client.get(f"/api/specs/{record['spec_id']}").json()["validated"] is False
    assert client.post(f"/api/specs/{record['spec_id']}/approve").status_code == 409


def test_validate_bad_book_id_returns_v001(client, brief_json):
    spec = client.post("/api/specs/generate", json={"brief": brief_json}).json()["spec"]
    spec["sections"][2]["props"]["book_ids"] = ["book_001", "book_002", "book_999"]
    r = client.post("/api/specs/validate", json={"brief": brief_json, "spec": spec})
    assert "V001" in [v["code"] for v in r.json()["violations"]]


def test_validate_garbage_returns_s001(client, brief_json):
    r = client.post("/api/specs/validate", json={"brief": brief_json, "spec": {"nonsense": True}})
    codes = {v["code"] for v in r.json()["violations"]}
    assert codes == {"S001"}


def test_parse_without_key_is_not_an_http_error(client):
    r = client.post("/api/briefs/parse", json={"text": "새해 챌린지"})
    assert r.status_code == 200
    assert r.json()["llm_ok"] is False and r.json()["parsed"] is None and r.json()["suggested_book_ids"] == []


def test_books_design_system_and_cors(client):
    assert len(client.get("/api/books").json()) == 20
    assert client.get("/api/design-system").json()["version"] == "1.0"
    r = client.options("/api/books", headers={"Origin": "null", "Access-Control-Request-Method": "GET"})
    assert r.headers["access-control-allow-origin"] == "*"


def test_unknown_spec_is_404(client):
    assert client.get("/api/specs/nope").status_code == 404
