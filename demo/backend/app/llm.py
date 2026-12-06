"""LLM 경계. 실패는 전부 LLMError 로 모아서 파이프라인이 Fallback 으로 넘어가게 한다."""

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Protocol

from dotenv import load_dotenv
from pydantic import BaseModel

from .catalog import BACKEND_DIR

load_dotenv(BACKEND_DIR / ".env")

FIXTURE_DIR = BACKEND_DIR / "data" / "fixtures"
DEFAULT_MODEL = "gpt-6.2-astra"


class LLMError(Exception):
    pass


class LLMResult(BaseModel):
    text: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    model: str


class LLMProvider(Protocol):
    def complete(self, task: str, system: str, user: str, schema: dict[str, Any] | None) -> LLMResult: ...


def fixture_path(directory: Path, task: str, system: str, user: str, schema: dict[str, Any] | None) -> Path:
    payload = json.dumps({"task": task, "system": system, "user": user, "schema": schema}, sort_keys=True, ensure_ascii=False)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
    return directory / f"{task}-{digest}.json"


class OpenAIProvider:
    def __init__(self, model: str | None = None, api_key: str | None = None) -> None:
        self._model = model or os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL
        self._api_key = api_key

    def complete(self, task: str, system: str, user: str, schema: dict[str, Any] | None) -> LLMResult:
        api_key = self._api_key or os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise LLMError("OPENAI_API_KEY 가 설정되지 않았어요.")
        try:
            from openai import OpenAI

            kwargs: dict[str, Any] = {}
            if schema is not None:
                name = re.sub(r"[^a-zA-Z0-9_-]", "_", task)[:64]
                kwargs["text"] = {"format": {"type": "json_schema", "name": name, "schema": schema, "strict": True}}
            started = time.perf_counter()
            resp = OpenAI(api_key=api_key, timeout=60).responses.create(
                model=self._model,
                input=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                **kwargs,
            )
            latency_ms = round((time.perf_counter() - started) * 1000)
        except LLMError:
            raise
        except Exception as exc:
            raise LLMError(f"OpenAI 호출 실패: {exc}") from exc

        if getattr(resp, "status", None) == "incomplete":
            raise LLMError("OpenAI 응답이 완료되지 않았어요(incomplete).")
        for item in resp.output or []:
            if getattr(item, "type", None) == "message":
                for part in item.content or []:
                    if getattr(part, "type", None) == "refusal":
                        raise LLMError(f"모델이 응답을 거부했어요: {getattr(part, 'refusal', '')}")
        text = resp.output_text
        if not text:
            raise LLMError("OpenAI 응답이 비어 있어요.")
        usage = resp.usage
        return LLMResult(
            text=text,
            input_tokens=getattr(usage, "input_tokens", 0) or 0,
            output_tokens=getattr(usage, "output_tokens", 0) or 0,
            latency_ms=latency_ms,
            model=self._model,
        )


class ReplayProvider:
    def __init__(self, directory: Path = FIXTURE_DIR) -> None:
        self._dir = directory

    def complete(self, task: str, system: str, user: str, schema: dict[str, Any] | None) -> LLMResult:
        path = fixture_path(self._dir, task, system, user, schema)
        if not path.exists():
            raise LLMError(f"녹화된 응답이 없어요: {path.name}")
        try:
            return LLMResult.model_validate_json(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise LLMError(f"녹화된 응답을 읽을 수 없어요: {path.name}") from exc


class RecordingProvider:
    def __init__(self, inner: LLMProvider, directory: Path = FIXTURE_DIR) -> None:
        self._inner = inner
        self._dir = directory

    def complete(self, task: str, system: str, user: str, schema: dict[str, Any] | None) -> LLMResult:
        result = self._inner.complete(task, system, user, schema)
        path = fixture_path(self._dir, task, system, user, schema)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
        return result


def get_provider() -> LLMProvider:
    mode = os.environ.get("LLM_MODE", "live").lower()
    directory = Path(os.environ.get("LLM_FIXTURE_DIR") or FIXTURE_DIR)
    if mode == "replay":
        return ReplayProvider(directory)
    if mode == "live":
        return RecordingProvider(OpenAIProvider(), directory)
    raise ValueError(f"알 수 없는 LLM_MODE: {mode}")
