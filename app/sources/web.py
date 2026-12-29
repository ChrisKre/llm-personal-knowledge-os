"""Read an article from a web page."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import requests
import trafilatura

from app.errors import ReadError
from app.sources import Source

MAX_BYTES = 30_000_000
MIN_WORDS = 120
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; LearningApp/1.0)",
           "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.5"}
SHARE_INSTEAD = "Share it as a PDF or as screenshots instead."


def _check_public(url: str) -> None:
    """Refuse addresses inside the server's own network."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ReadError("This link can't be opened.")
    try:
        found = socket.getaddrinfo(parts.hostname, None)
    except socket.gaierror:
        return  # the request itself will fail, or a proxy will resolve the name
    if any(not ipaddress.ip_address(entry[4][0].split("%")[0]).is_global for entry in found):
        raise ReadError("This link points to a private address, so the app won't open it.")


def download(url: str) -> tuple[bytes, str, str]:
    """Returns (content, content type, final address)."""
    session = requests.Session()
    try:
        for _ in range(6):
            _check_public(url)
            with session.get(url, headers=HEADERS, timeout=(10, 30), stream=True,
                             allow_redirects=False) as reply:
                if reply.is_redirect:
                    url = urljoin(url, reply.headers["Location"])
                    continue
                if reply.status_code in (401, 402, 403, 429, 451):
                    raise ReadError(f"This site doesn't let the app read the page. {SHARE_INSTEAD}")
                if reply.status_code in (404, 410):
                    raise ReadError("This page no longer exists.")
                reply.raise_for_status()
                data = bytearray()
                for chunk in reply.iter_content(65_536):
                    data += chunk
                    if len(data) > MAX_BYTES:
                        raise ReadError("This file is too large to read (over 30 MB).")
                kind = reply.headers.get("Content-Type", "").split(";")[0].strip().lower()
                return bytes(data), kind, url
    except requests.RequestException:
        raise ReadError("This page could not be reached. Check the link, or try again "
                        "later.") from None
    raise ReadError("This link redirects too many times.")


def article(html: bytes, url: str) -> Source:
    found = trafilatura.bare_extraction(html, url=url, with_metadata=True,
                                        include_comments=False, include_tables=True)
    text = (found.text if found else "") or ""
    if len(text.split()) < MIN_WORDS:
        raise ReadError("There was hardly any text on this page. It may need a login, or load "
                        f"its text only in a browser. {SHARE_INSTEAD}")
    # The author is guessed from the page code and sometimes wrong, so the label says so.
    byline = f"[Possible author: {found.author}]\n\n" if found.author else ""
    return Source(title=found.title or urlsplit(url).hostname or url, text=byline + text)
