"""Recognise links and tell whether two of them point to the same thing."""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlsplit

_URL_RE = re.compile(r"https?://[^\s<>\"]+")
_VIDEO_ID_RE = re.compile(r"[\w-]{11}")
_YOUTUBE = {"youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com"}
_TRACKING = {"fbclid", "gclid", "igshid", "mc_cid", "mc_eid", "si", "ref_src"}


def find_link(text: str) -> tuple[str, str]:
    """Split shared text into its first link and the words around it."""
    match = _URL_RE.search(text)
    if not match:
        return "", text.strip()
    url = match.group().rstrip(".,;:!?'”’»")
    while url.endswith(")") and url.count("(") < url.count(")"):
        url = url[:-1]
    rest = text[:match.start()] + text[match.end():]
    return url, " ".join(rest.split())


def video_id(url: str) -> str:
    """The YouTube video ID, or an empty string."""
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    path = parts.path.strip("/").split("/")
    if host == "youtu.be":
        found = path[0]
    elif host in _YOUTUBE and path[0] in ("shorts", "embed", "live") and len(path) > 1:
        found = path[1]
    elif host in _YOUTUBE:
        found = dict(parse_qsl(parts.query)).get("v", "")
    else:
        return ""
    return found if _VIDEO_ID_RE.fullmatch(found) else ""


def source_key(url: str) -> str:
    """The same for every link to the same page, whatever tracking was added."""
    if video := video_id(url):
        return f"youtube:{video}"
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    if parts.port and parts.port not in (80, 443):
        host += f":{parts.port}"
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query)
                       if k.lower() not in _TRACKING and not k.lower().startswith("utm_")])
    return f"{host}{parts.path.rstrip('/')}" + (f"?{query}" if query else "")
