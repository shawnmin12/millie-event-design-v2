import os

os.environ["LLM_MODE"] = "replay"

import json  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

from app import pipeline  # noqa: E402
from app.schema import Brief  # noqa: E402

BRIEF_DIR = Path(__file__).resolve().parents[1] / "data" / "briefs"


def load_entry(n: int) -> dict:
    return json.loads((BRIEF_DIR / f"{n:02d}.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("LLM_FIXTURE_DIR", str(tmp_path / "fixtures"))
    monkeypatch.setattr(pipeline, "LOG_PATH", tmp_path / "logs" / "runs.jsonl")


@pytest.fixture
def brief01() -> Brief:
    return Brief.model_validate(load_entry(1)["confirmed"])
