"""얇은 HTTP 껍데기. 로직은 pipeline, validator, 렌더러에 있다."""

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, HTMLResponse
from pydantic import BaseModel

from . import pipeline
from .catalog import BACKEND_DIR, get_catalog
from .handoff import render_handoff
from .llm import LLMError, get_provider
from .render_html import render_html
from .retrieval import suggest_books
from .schema import Brief, SpecRecord, Violation
from .store import SpecStore
from .validator import parse_spec, validate_brief, validate_spec

WEB_INDEX = BACKEND_DIR.parent / "web" / "index.html"


class ParseBody(BaseModel):
    text: str


class BriefBody(BaseModel):
    brief: Brief


class SpecBody(BaseModel):
    spec: Any


class ValidateBody(BaseModel):
    brief: Brief
    spec: Any


class RegenerateBody(BaseModel):
    instruction: str


def _dump(violations: list[Violation]) -> list[dict[str, Any]]:
    return [v.model_dump(mode="json") for v in violations]


def create_app(data_dir: Path = BACKEND_DIR) -> FastAPI:
    app = FastAPI(title="Design Spec Demo")
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
    store = SpecStore(data_dir / "var" / "specs")
    cat = get_catalog()

    def load(spec_id: str) -> SpecRecord:
        record = store.get(spec_id)
        if record is None:
            raise HTTPException(404, f"spec '{spec_id}' 를 찾을 수 없어요.")
        return record

    @app.get("/", include_in_schema=False)
    def index() -> Any:
        if WEB_INDEX.exists():
            return FileResponse(WEB_INDEX)
        return PlainTextResponse("web/index.html 이 아직 없어요. /docs 에서 API 를 확인하세요.")

    @app.get("/api/books")
    def books() -> list[dict[str, Any]]:
        return [b.model_dump() for b in cat.books]

    @app.get("/api/design-system")
    def design_system() -> dict[str, Any]:
        return cat.raw

    @app.post("/api/briefs/parse")
    def parse(body: ParseBody) -> dict[str, Any]:
        try:
            parsed = pipeline.parse_brief(body.text, get_provider())
        except LLMError as exc:
            return {"parsed": None, "llm_ok": False, "error": str(exc), "suggested_book_ids": []}
        count = parsed.requested_book_count or 3
        suggested = [b.id for b in suggest_books(parsed.book_keywords, count)]
        return {"parsed": parsed.model_dump(mode="json"), "llm_ok": True, "error": None, "suggested_book_ids": suggested}

    @app.post("/api/briefs/validate")
    def briefs_validate(body: BriefBody) -> dict[str, Any]:
        return {"violations": _dump(validate_brief(body.brief))}

    @app.post("/api/specs/generate")
    def generate(body: BriefBody) -> Any:
        violations = validate_brief(body.brief)
        if violations:
            return JSONResponse(status_code=422, content={"violations": _dump(violations)})
        record = pipeline.generate_spec(body.brief, get_provider())
        store.save(record)
        return record.model_dump(mode="json")

    @app.post("/api/specs/validate")
    def specs_validate(body: ValidateBody) -> dict[str, Any]:
        spec, violations = parse_spec(body.spec)
        if spec is not None:
            violations = validate_spec(spec, body.brief)
        return {"violations": _dump(violations)}

    @app.get("/api/specs/{spec_id}")
    def get_spec(spec_id: str) -> dict[str, Any]:
        return load(spec_id).model_dump(mode="json")

    @app.put("/api/specs/{spec_id}")
    def put_spec(spec_id: str, body: SpecBody) -> Any:
        old = load(spec_id)
        spec, violations = parse_spec(body.spec)
        if spec is None:
            return JSONResponse(status_code=422, content={"violations": _dump(violations)})
        record = pipeline.make_record(
            old.brief, spec, "manual", old.attempts, validate_spec(spec, old.brief), spec_id=spec_id
        )
        store.save(record)
        return record.model_dump(mode="json")

    @app.post("/api/specs/{spec_id}/sections/{section_id}/regenerate")
    def regenerate(spec_id: str, section_id: str, body: RegenerateBody) -> dict[str, Any]:
        record = load(spec_id)
        updated, applied, violations = pipeline.regenerate_section(record, section_id, body.instruction, get_provider())
        if applied:
            store.save(updated)
        return {"record": updated.model_dump(mode="json"), "applied": applied, "violations": _dump(violations)}

    @app.get("/api/specs/{spec_id}/preview")
    def preview(spec_id: str) -> HTMLResponse:
        return HTMLResponse(render_html(load(spec_id).spec, cat))

    @app.get("/api/specs/{spec_id}/handoff")
    def handoff(spec_id: str) -> PlainTextResponse:
        return PlainTextResponse(render_handoff(load(spec_id), cat), media_type="text/markdown; charset=utf-8")

    @app.post("/api/specs/{spec_id}/approve")
    def approve(spec_id: str) -> dict[str, Any]:
        record = load(spec_id)
        if not record.validated:
            raise HTTPException(409, "규칙 검증을 통과하지 못한 Spec 은 승인할 수 없어요.")
        files = {
            "spec.json": record.spec.model_dump_json(indent=2),
            "handoff.md": render_handoff(record, cat),
            "preview.html": render_html(record.spec, cat),
        }
        out_dir = data_dir / "out" / spec_id
        out_dir.mkdir(parents=True, exist_ok=True)
        for name, content in files.items():
            (out_dir / name).write_text(content, encoding="utf-8")
        return {"files": [f"out/{spec_id}/{name}" for name in files]}

    return app


app = create_app()
