"""Get the full text of whatever was shared."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Source:
    title: str
    text: str
