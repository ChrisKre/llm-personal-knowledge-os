"""The knowledge base: plain Markdown pages that also open in Obsidian.

wiki/sources/s_<date>_<title>.md   one page per article, video, PDF or photo set
wiki/topics/tp_<topic>.md          one page per topic, collecting the key ideas

The app only rewrites the part of a topic page between the two markers. Whatever
the user writes outside them is kept. A source page is written once.
"""

from __future__ import annotations

import os
import re
import unicodedata
from datetime import date
from pathlib import Path

import yaml

from app import frontmatter
from app.digest import Digest
from app.items import Item

START = "<!-- key ideas: written by the app -->"
END = "<!-- end of key ideas -->"

# Folders the user owns. The app may read them but never writes there.
HUMAN_OWNED = ("wiki/personal/health/",)


class NotWritable(Exception):
    pass


def slugify(text: str, limit: int = 60) -> str:
    text = text.replace("ß", "ss")
    plain = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in plain if not unicodedata.combining(c)).casefold()
    slug = re.sub(r"[\W_]+", "-", plain).strip("-")
    return slug[:limit].strip("-") or "untitled"


def _line(text: str) -> str:
    """One line, so a value can't break out of its heading or list item."""
    return " ".join(text.split())


class Wiki:
    def __init__(self, vault: Path):
        self.vault = vault.resolve()
        self.sources = self.vault / "wiki" / "sources"
        self.topics = self.vault / "wiki" / "topics"

    def _write(self, path: Path, text: str) -> None:
        """The only place that writes wiki pages."""
        target = path.resolve()
        if not target.is_relative_to(self.vault / "wiki"):
            raise NotWritable(str(path))
        relative = target.relative_to(self.vault).as_posix().casefold()
        if relative.startswith(HUMAN_OWNED):
            raise NotWritable(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        draft = target.with_suffix(".tmp")
        draft.write_text(text, "utf-8")
        os.replace(draft, target)

    # --- reading ---------------------------------------------------------

    def _page(self, folder: Path, name: str) -> tuple[dict, str]:
        if not re.fullmatch(r"[\w-]+", name):
            raise KeyError(name)
        path = folder / f"{name}.md"
        if not path.exists():
            raise KeyError(name)
        return frontmatter.read(path)

    def source(self, name: str) -> tuple[dict, str]:
        return self._page(self.sources, name)

    def topic(self, name: str) -> tuple[dict, str]:
        return self._page(self.topics, name)

    def _all(self, folder: Path, prefix: str) -> list[dict]:
        pages = []
        for path in sorted(folder.glob(f"{prefix}*.md")):
            try:
                data, body = frontmatter.read(path)
            except yaml.YAMLError:
                continue  # a page broken by hand must not take the app down
            pages.append({**data, "name": path.stem, "title": str(data.get("title") or path.stem),
                          "body": body})
        return pages

    def all_topics(self) -> list[dict]:
        """Topics with their number of sources, in alphabetical order."""
        counts: dict[str, int] = {}
        for page in self._all(self.sources, "s_"):
            name = _link_target(page.get("topic"))
            counts[name] = counts.get(name, 0) + 1
        topics = self._all(self.topics, "tp_")
        for topic in topics:
            topic["count"] = counts.get(topic["name"], 0)
        return sorted(topics, key=lambda t: t["title"].casefold())

    # --- writing ---------------------------------------------------------

    def add_source(self, item: Item, digest: Digest) -> tuple[str, str]:
        """Write the source page and update its topic page. Returns both page names."""
        topic = self._topic_for(digest.topic)
        page = self._free_name(f"s_{item.created[:10]}_{slugify(digest.title)}")
        data = {
            "type": "Source", "title": _line(digest.title), "created": item.created[:10],
            "kind": item.kind, "item": item.id, "topic": f"[[{topic}]]",
        }
        if digest.author:
            data["author"] = _line(digest.author)
        if item.url:
            data["url"] = item.url
        if digest.incomplete:
            data["incomplete"] = True
        lines = [f"# {_line(digest.title)}", "", "## Summary", "", digest.summary.strip(), "",
                 "## Key ideas", ""]
        for idea in digest.ideas:
            lines.append(f"- **{_line(idea.idea)}**")
            if idea.quote:
                where = f" ({_line(idea.where)})" if idea.where else ""
                lines += ["", f"  > “{_line(idea.quote)}”{where}", ""]
        if item.note:
            lines += ["", "## My note", "", item.note.strip()]
        self._write(self.sources / f"{page}.md", frontmatter.render(data, "\n".join(lines)))
        self.refresh_topic(topic)
        return page, topic

    def remove_source(self, page: str, topic: str) -> None:
        path = self.sources / f"{page}.md"
        if page and path.resolve().parent == self.sources:
            path.unlink(missing_ok=True)
        if topic:
            self.refresh_topic(topic)

    def _free_name(self, name: str) -> str:
        free, number = name, 2
        while (self.sources / f"{free}.md").exists():
            free, number = f"{name}-{number}", number + 1
        return free

    def _topic_for(self, title: str) -> str:
        """Name of the topic page for a title; creates the page if it is new."""
        title = _line(title)
        for topic in self._all(self.topics, "tp_"):
            if slugify(topic["title"]) == slugify(title):
                return topic["name"]
        name = f"tp_{slugify(title)}"
        if not (self.topics / f"{name}.md").exists():
            today = date.today().isoformat()
            self._write(self.topics / f"{name}.md", frontmatter.render(
                {"type": "Topic", "title": title, "created": today},
                f"# {title}\n\n{START}\n{END}",
            ))
        return name

    def refresh_topic(self, name: str) -> None:
        """Rebuild the key-ideas part of a topic page from its source pages."""
        try:
            data, body = self.topic(name)
        except KeyError:
            return
        blocks = []
        for page in reversed(self._all(self.sources, "s_")):
            if _link_target(page.get("topic")) != name:
                continue
            ideas = re.findall(r"^- \*\*(.+)\*\*$", page["body"], re.MULTILINE)
            blocks.append("\n".join([f"### [[{page['name']}|{_label(page['title'])}]]", "",
                                     *(f"- {idea}" for idea in ideas), ""]))
        if not blocks and self._is_untouched(body):
            (self.topics / f"{name}.md").unlink()
            return
        section = "\n".join([START, "", *blocks, END])
        if START in body and END in body:
            before, rest = body.split(START, 1)
            after = rest.split(END, 1)[1]
            body = before + section + after
        else:
            body = f"{body.rstrip()}\n\n{section}"
        self._write(self.topics / f"{name}.md", frontmatter.render(data, body))

    @staticmethod
    def _is_untouched(body: str) -> bool:
        """True if the user wrote nothing of their own on a topic page."""
        if START not in body or END not in body:
            return False
        before, rest = body.split(START, 1)
        own = before + rest.split(END, 1)[1]
        return not re.sub(r"^# .*$", "", own, count=1, flags=re.MULTILINE).strip()


def _link_target(value: object) -> str:
    match = re.fullmatch(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]", str(value or "").strip())
    return match.group(1) if match else ""


def _label(text: str) -> str:
    return re.sub(r"[\[\]|]", " ", text)
