"""Read and write Markdown files that start with a YAML block."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

_BLOCK_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", re.DOTALL)


def parse(text: str) -> tuple[dict[str, Any], str]:
    match = _BLOCK_RE.match(text)
    if not match:
        return {}, text
    data = yaml.safe_load(match.group(1)) or {}
    if not isinstance(data, dict):
        raise yaml.YAMLError("the YAML block must be a mapping")
    return data, text[match.end():].lstrip("\n")


def render(data: dict[str, Any], body: str) -> str:
    block = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    return f"---\n{block}---\n\n{body.strip()}\n"


def read(path: Path) -> tuple[dict[str, Any], str]:
    return parse(path.read_text("utf-8"))
