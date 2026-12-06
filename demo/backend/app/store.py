"""메모리 dict 를 var/specs/<spec_id>.json 에 같이 써서 서버를 다시 띄워도 남게 한다."""

import re
from pathlib import Path

from .schema import SpecRecord

_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")


class SpecStore:
    def __init__(self, directory: Path) -> None:
        self._dir = directory
        self._items: dict[str, SpecRecord] = {}

    def save(self, record: SpecRecord) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        self._items[record.spec_id] = record
        (self._dir / f"{record.spec_id}.json").write_text(record.model_dump_json(indent=2, exclude={"validated"}), encoding="utf-8")

    def get(self, spec_id: str) -> SpecRecord | None:
        if spec_id in self._items:
            return self._items[spec_id]
        if not _SAFE_ID.match(spec_id):
            return None
        path = self._dir / f"{spec_id}.json"
        if not path.exists():
            return None
        record = SpecRecord.model_validate_json(path.read_text(encoding="utf-8"))
        self._items[spec_id] = record
        return record
