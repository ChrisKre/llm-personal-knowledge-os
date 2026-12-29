"""Saved items: what was shared, and how far the app is with reading it.

Each item is a folder in the vault: items/<id>/item.json plus the shared files
and, once read, the full text (text.md). Nothing here needs a database.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

WAITING, READING, READY, FAILED = "waiting", "reading", "ready", "failed"
_ID_RE = re.compile(r"\d{8}-\d{6}-[0-9a-f]{8}")


@dataclass
class Item:
    id: str
    created: str
    kind: str  # link | pdf | photos | text
    title: str
    status: str = WAITING
    url: str = ""
    source_key: str = ""  # same link shared twice -> same key
    share_id: str = ""  # set by the phone, so a repeated upload is not saved twice
    files: list[str] = field(default_factory=list)
    note: str = ""
    error: str = ""
    page: str = ""  # file name (without .md) in wiki/sources/
    topic: str = ""  # file name (without .md) in wiki/topics/


class ItemStore:
    def __init__(self, vault: Path):
        self.root = vault / "items"
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def folder(self, item_id: str) -> Path:
        if not _ID_RE.fullmatch(item_id):
            raise KeyError(item_id)
        return self.root / item_id

    def create(self, *, kind: str, title: str, files: list[tuple[str, bytes]] = (),
               **fields) -> tuple[Item, bool]:
        """Save an item. Returns (item, created); an item already saved is returned as is."""
        with self._lock:
            for old in self.all():
                same_share = fields.get("share_id") and old.share_id == fields["share_id"]
                same_link = fields.get("source_key") and old.source_key == fields["source_key"]
                if same_share or same_link:
                    return old, False
            now = datetime.now(timezone.utc)
            item = Item(
                id=f"{now:%Y%m%d-%H%M%S}-{secrets.token_hex(4)}",
                created=now.isoformat(timespec="seconds"),
                kind=kind, title=title, **fields,
            )
            folder = self.folder(item.id)
            folder.mkdir()
            for number, (suffix, data) in enumerate(files, start=1):
                name = f"original-{number}{suffix}"
                (folder / name).write_bytes(data)
                item.files.append(name)
            self.save(item)
            return item, True

    def save(self, item: Item) -> None:
        with self._lock:
            path = self.folder(item.id) / "item.json"
            draft = path.with_suffix(".tmp")
            draft.write_text(json.dumps(asdict(item), ensure_ascii=False, indent=2), "utf-8")
            os.replace(draft, path)

    def get(self, item_id: str) -> Item:
        path = self.folder(item_id) / "item.json"
        if not path.exists():
            raise KeyError(item_id)
        return Item(**json.loads(path.read_text("utf-8")))

    def all(self) -> list[Item]:
        """All items, newest first."""
        found = []
        for folder in self.root.iterdir():
            try:
                found.append(self.get(folder.name))
            except (KeyError, ValueError, TypeError):
                continue  # not an item folder
        return sorted(found, key=lambda i: i.id, reverse=True)

    def remove(self, item: Item) -> None:
        with self._lock:
            shutil.rmtree(self.folder(item.id))
