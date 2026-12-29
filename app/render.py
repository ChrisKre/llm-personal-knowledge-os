"""Show a wiki page as HTML. HTML and images inside a page are not rendered."""

from __future__ import annotations

import re

from markdown_it import MarkdownIt
from markupsafe import Markup

_md = MarkdownIt("commonmark", {"html": False}).disable("image")
_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]*))?\]\]")


def page_html(body: str, source_items: dict[str, str]) -> Markup:
    """source_items maps a source page's name to its item, for links between pages."""

    def link(match: re.Match) -> str:
        name = match.group(1)
        label = re.sub(r"([\\`*_\[\]<>])", r"\\\1", match.group(2) or name)
        if name in source_items:
            return f"[{label}](/items/{source_items[name]})"
        if re.fullmatch(r"tp_[\w-]+", name):
            return f"[{label}](/topics/{name})"
        return label

    body = re.sub(r"\A\s*# .*\n?", "", _COMMENT_RE.sub("", body))  # the page shows its own title
    return Markup(_md.render(_WIKILINK_RE.sub(link, body)))
