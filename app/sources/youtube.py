"""Get a transcript of a YouTube video.

YouTube blocks most cloud servers, so Gemini watches the video first. The caption
download is the second try; it works from home connections.
"""

from __future__ import annotations

import logging

import requests

from app.errors import ReadError
from app.sources import Source

logger = logging.getLogger(__name__)

GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
PROMPT = """\
Transcribe the speech in this video word for word, in its original language.
Start a new line about every 30 seconds and begin it with the start time as [MM:SS].
Output only the transcript. If nobody speaks, output only NO SPEECH."""


def transcript(video: str, api_key: str, model: str) -> Source:
    url = f"https://www.youtube.com/watch?v={video}"
    reason = "no Gemini key is set (GEMINI_API_KEY)"
    if api_key:
        text, reason = _from_gemini(url, api_key, model)
        if text:
            return Source(_title(url), text)
    text = _from_captions(video)
    if text:
        return Source(_title(url), text)
    raise ReadError(f"This video could not be read: {reason}, and YouTube did not "
                    "hand out its captions.")


def _title(url: str) -> str:
    try:
        reply = requests.get("https://www.youtube.com/oembed", timeout=15,
                             params={"url": url, "format": "json"})
        reply.raise_for_status()
        data = reply.json()
        return f"{data['title']} ({data['author_name']})"
    except (requests.RequestException, KeyError, ValueError):
        return "YouTube video"


def _from_gemini(url: str, api_key: str, model: str) -> tuple[str, str]:
    """Returns (transcript, "") or ("", reason)."""
    try:
        reply = requests.post(
            GEMINI.format(model=model), headers={"x-goog-api-key": api_key}, timeout=(10, 900),
            json={"contents": [{"parts": [{"file_data": {"file_uri": url}}, {"text": PROMPT}]}],
                  "generationConfig": {"maxOutputTokens": 65_536}},
        )
    except requests.RequestException:
        return "", "Gemini could not be reached"
    if reply.status_code == 402:
        return "", "the Gemini account is out of credit"
    if reply.status_code == 429:
        return "", "Gemini's usage limit is reached for now"
    if reply.status_code in (401, 403):
        return "", "Gemini did not accept the key, or the video is private"
    if not reply.ok:
        logger.error("Gemini error %s: %s", reply.status_code, reply.text[:300])
        return "", "Gemini could not open it"
    answer = (reply.json().get("candidates") or [{}])[0]
    parts = (answer.get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
    if answer.get("finishReason") == "MAX_TOKENS":
        return "", "it is too long for Gemini to write out"
    if answer.get("finishReason") != "STOP" or not text:
        return "", "Gemini gave no transcript"
    if text.strip(" .").upper() == "NO SPEECH":
        return "", "nobody speaks in it"
    return text, ""


def _from_captions(video: str) -> str:
    from youtube_transcript_api import YouTubeTranscriptApi, YouTubeTranscriptApiException

    try:
        found = next(iter(YouTubeTranscriptApi().list(video)), None)
        lines = found.fetch() if found else []
    except (YouTubeTranscriptApiException, requests.RequestException):
        return ""
    return "\n".join(f"[{int(s.start) // 60:02d}:{int(s.start) % 60:02d}] {s.text}" for s in lines)
