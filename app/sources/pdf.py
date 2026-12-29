"""Read the text layer of a PDF."""

from __future__ import annotations

from pathlib import Path

import pdfplumber

from app.errors import ReadError


def text_of(path: Path) -> str:
    """The text with page marks, or an empty string if the PDF is a scan."""
    pages, words = [], 0
    try:
        with pdfplumber.open(path) as pdf:
            for number, page in enumerate(pdf.pages, start=1):
                text = page.extract_text() or ""
                words += len(text.split())
                pages.append(f"[page {number}]\n{text}")
                page.close()
    except Exception:  # pdfplumber passes on many different parser errors
        raise ReadError("This PDF can't be opened. It may be damaged or need a password.") from None
    if words < 20 * len(pages):
        return ""
    return "\n\n".join(pages)
