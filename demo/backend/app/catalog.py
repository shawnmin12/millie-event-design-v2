"""design-system.json 과 books.json 을 한 번만 읽고 타입이 있는 조회 함수로 노출한다."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
DESIGN_SYSTEM_PATH = BACKEND_DIR.parent / "shared" / "design-system.json"
BOOKS_PATH = BACKEND_DIR / "data" / "books.json"


class Book(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    title: str
    author: str
    genre: str
    tags: list[str]
    cover: str


class Catalog:
    def __init__(self, design_system: dict[str, Any], books: list[Book]) -> None:
        self.raw = design_system
        self.books = books
        self._books_by_id = {b.id: b for b in books}

    @property
    def version(self) -> str:
        return self.raw["version"]

    def book(self, book_id: str) -> Book | None:
        return self._books_by_id.get(book_id)

    def has_book(self, book_id: str) -> bool:
        return book_id in self._books_by_id

    def limit(self, component: str, field: str) -> int | None:
        return self.raw["components"][component]["limits"].get(field)

    def count_range(self, component: str, field: str) -> tuple[int, int] | None:
        rng = self.raw["components"][component].get("counts", {}).get(field)
        return (rng[0], rng[1]) if rng else None

    def counts(self, component: str) -> dict[str, tuple[int, int]]:
        return {k: (v[0], v[1]) for k, v in self.raw["components"][component].get("counts", {}).items()}

    def code_component(self, component: str) -> str:
        return self.raw["components"][component]["code"]

    @property
    def page_range(self) -> tuple[int, int]:
        page = self.raw["page"]
        return page["min_sections"], page["max_sections"]

    def action_meaning(self, action: str) -> str:
        return self.raw["actions"][action]

    def color(self, token: str) -> str:
        return self.raw["tokens"]["color"][token]

    def theme_roles(self, theme: str) -> dict[str, str]:
        """역할 -> 색 토큰 이름."""
        return dict(self.raw["themes"][theme])

    def theme_colors(self, theme: str) -> dict[str, str]:
        """역할 -> 실제 색 값."""
        return {role: self.color(token) for role, token in self.raw["themes"][theme].items()}


@lru_cache(maxsize=1)
def get_catalog() -> Catalog:
    design_system = json.loads(DESIGN_SYSTEM_PATH.read_text(encoding="utf-8"))
    raw_books = json.loads(BOOKS_PATH.read_text(encoding="utf-8"))
    return Catalog(design_system, [Book.model_validate(b) for b in raw_books])
