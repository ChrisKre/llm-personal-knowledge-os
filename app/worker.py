"""Reads saved items one after another in the background."""

from __future__ import annotations

import logging
import queue
import threading

from app.config import Settings
from app.digest import Reader
from app.errors import ReadError
from app.items import FAILED, READING, READY, WAITING, Item, ItemStore
from app.sources import Source, links, pdf, web, youtube
from app.wiki import Wiki

logger = logging.getLogger(__name__)


class Worker:
    def __init__(self, settings: Settings, items: ItemStore, wiki: Wiki, reader: Reader):
        self.settings, self.items, self.wiki, self.reader = settings, items, wiki, reader
        self.lock = threading.Lock()  # held while an item is read or removed
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        # Pick up whatever was waiting when the server last stopped, oldest first.
        for item in reversed(self.items.all()):
            if item.status in (WAITING, READING):
                self.add(item)
        self._thread = threading.Thread(target=self._run, name="reader", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._queue.put(None)

    def add(self, item: Item) -> None:
        self._queue.put(item.id)

    def _run(self) -> None:
        while (item_id := self._queue.get()) is not None:
            try:
                self.process(item_id)
            except Exception:
                logger.exception("could not process %s", item_id)

    def process(self, item_id: str) -> None:
        with self.lock:
            try:
                item = self.items.get(item_id)
            except KeyError:
                return  # removed while it was waiting
            if item.status == READY:
                return
            item.status, item.error = READING, ""
            self.items.save(item)
            try:
                self._read(item)
                item.status = READY
            except ReadError as exc:
                item.status, item.error = FAILED, str(exc)
            except Exception:
                logger.exception("reading %s failed", item_id)
                item.status = FAILED
                item.error = "Something went wrong while reading this. Try again."
            self.items.save(item)

    def _read(self, item: Item) -> None:
        text_file = self.items.folder(item.id) / "text.md"
        if text_file.exists():  # a retry does not fetch or transcribe again
            source = Source(item.title, text_file.read_text("utf-8"))
        else:
            source = self._full_text(item)
            text_file.write_text(source.text, "utf-8")
            item.title = source.title
            self.items.save(item)
        topics = [t["title"] for t in self.wiki.all_topics()]
        digest = self.reader.digest(source.title, source.text, item.note, topics)
        item.page, item.topic = self.wiki.add_source(item, digest)
        item.title = digest.title

    def _full_text(self, item: Item) -> Source:
        folder = self.items.folder(item.id)
        files = [folder / name for name in item.files]
        if item.kind == "text":
            return Source(item.title, files[0].read_text("utf-8"))
        if item.kind == "link":
            if video := links.video_id(item.url):
                return youtube.transcript(video, self.settings.gemini_api_key,
                                          self.settings.video_model)
            data, content_type, url = web.download(item.url)
            if content_type != "application/pdf" and not data.startswith(b"%PDF-"):
                return web.article(data, url)
            files = [folder / "original-1.pdf"]
            files[0].write_bytes(data)
        text = pdf.text_of(files[0]) if files[0].suffix == ".pdf" else ""
        text = text or self.reader.transcribe(files)
        if not text.strip():
            raise ReadError("No text was found in this. Try a sharper photo or another file.")
        return Source(item.title, text)
