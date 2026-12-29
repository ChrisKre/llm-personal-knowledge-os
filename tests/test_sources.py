import io
import json

import pytest
import requests
from PIL import Image

from app.digest import Digest, Idea, Reader, _small_jpeg, keep_real_quotes
from app.errors import ReadError
from app.sources import links, pdf, web, youtube
from tests.conftest import STORY

ARTICLE = f"<html><head><title>Silk</title></head><body><nav>Menu</nav><article><h1>Silk</h1><p>{STORY}</p></article></body></html>"


def reply(status=200, body=b"", **headers):
    r = requests.Response()
    r.status_code, r.raw = status, io.BytesIO(body)
    r.headers.update({k.replace("_", "-"): v for k, v in headers.items()})
    return r


@pytest.fixture
def web_replies(monkeypatch):
    queue, asked = [], []

    def get(_self, url, **_kwargs):
        asked.append(url)
        return queue.pop(0)

    monkeypatch.setattr(requests.Session, "get", get)
    monkeypatch.setattr(web.socket, "getaddrinfo", lambda host, _port: [
        (2, 1, 6, "", ("10.0.0.5" if "inside" in host else "93.184.216.34", 0))])
    return queue, asked


def test_links():
    assert links.find_link("See (https://a.example/x_(y)).") == ("https://a.example/x_(y)", "See (")
    assert links.find_link("no link") == ("", "no link")
    for url in ("https://youtu.be/abcdefghijk?si=1", "https://m.youtube.com/watch?v=abcdefghijk&t=5",
                "https://www.youtube.com/shorts/abcdefghijk", "https://youtube.com/live/abcdefghijk"):
        assert links.video_id(url) == "abcdefghijk"
    assert links.video_id("https://youtube.com/@channel") == ""
    assert links.source_key("https://a.example/x?id=1") != links.source_key("https://a.example/x?id=2")


def test_article_text_without_the_menu():
    source = web.article(ARTICLE.encode(), "https://a.example/silk")
    assert "Paper reached Samarkand" in source.text and "Menu" not in source.text


def test_page_without_text_asks_for_a_pdf():
    with pytest.raises(ReadError, match="PDF or as screenshots"):
        web.article(b"<html><body><p>Please log in.</p></body></html>", "https://a.example")


def test_download_follows_redirects_but_not_into_the_own_network(web_replies):
    queue, asked = web_replies
    queue += [reply(302, Location="/new"), reply(200, b"hello", Content_Type="text/html; charset=utf-8")]
    assert web.download("https://a.example/old") == (b"hello", "text/html", "https://a.example/new")
    queue += [reply(302, Location="http://inside.example/")]
    with pytest.raises(ReadError, match="private address"):
        web.download("https://a.example/")
    assert "http://inside.example/" not in asked
    queue += [reply(403)]
    with pytest.raises(ReadError, match="doesn't let the app read"):
        web.download("https://a.example/")


def make_pdf(text):
    stream = f"BT /F1 9 Tf 20 700 Td ({text}) Tj ET".encode()
    objects = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
               b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 2000 800]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
               b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream),
               b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, offsets = b"%PDF-1.4\n", []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj%s endobj\n" % (number, obj)
    start = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % start


def test_pdf_text_scan_and_damage(tmp_path):
    path = tmp_path / "a.pdf"
    path.write_bytes(make_pdf(STORY[:300]))
    assert pdf.text_of(path).startswith("[page 1]\nMerchants carried silk")
    path.write_bytes(make_pdf(""))
    assert pdf.text_of(path) == ""  # a scan: Claude reads it instead
    path.write_bytes(b"%PDF-1.4 broken")
    with pytest.raises(ReadError):
        pdf.text_of(path)


def gemini(monkeypatch, status, body):
    r = requests.Response()
    r.status_code, r._content = status, json.dumps(body).encode()
    monkeypatch.setattr(youtube.requests, "post", lambda *a, **k: r)
    monkeypatch.setattr(youtube, "_title", lambda url: "A talk")


def test_youtube_through_gemini(monkeypatch):
    gemini(monkeypatch, 200, {"candidates": [{"finishReason": "STOP", "content": {"parts": [
        {"text": "thinking", "thought": True}, {"text": "[00:00] Hello."}]}}]})
    assert youtube.transcript("abcdefghijk", "key", "m").text == "[00:00] Hello."


def test_youtube_says_why_it_failed(monkeypatch):
    monkeypatch.setattr(youtube, "_from_captions", lambda video: "")
    gemini(monkeypatch, 402, {})
    with pytest.raises(ReadError, match="out of credit"):
        youtube.transcript("abcdefghijk", "key", "m")
    with pytest.raises(ReadError, match="no Gemini key"):
        youtube.transcript("abcdefghijk", "", "m")


def test_only_real_quotes_survive():
    text = "[00:30] He said:\n“Paper  reached\nSamarkand” [01:00] in the eighth century."
    digest = Digest(title="t", author="", summary="", topic="t", incomplete=False, ideas=[
        Idea(idea="a", quote='"Paper reached Samarkand" in the eighth century', where="0:30"),
        Idea(idea="b", quote="Paper reached Rome", where="1:00"),
        Idea(idea="c", quote="aper reached", where="1:00")])
    assert [bool(i.quote) for i in keep_real_quotes(digest, text).ideas] == [True, False, False]


def test_photos_are_made_small_enough():
    big = io.BytesIO()
    Image.new("RGB", (6000, 3000)).save(big, "PNG")
    assert Image.open(io.BytesIO(_small_jpeg(big.getvalue()))).size == (2000, 1000)
    with pytest.raises(ReadError):
        _small_jpeg(b"not a photo")


def test_long_text_is_refused_not_cut():
    with pytest.raises(ReadError, match="too long"):
        Reader("", "m", "English").digest("t", "x" * 600_001, "", [])


class ClaudeStub:
    """Answers the SDK's HTTP request with a fixed event stream."""

    def __init__(self, text, stop="end_turn", status=200):
        import anthropic
        import httpx2
        self.requests = []

        def answer(request):
            self.requests.append(json.loads(request.content))
            if status != 200:
                return httpx2.Response(status, json={"type": "error", "error": {"type": "x", "message": "m"}})
            events = [
                {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant",
                 "model": "claude-sonnet-5-6", "content": [], "stop_reason": None, "stop_sequence": None,
                 "usage": {"input_tokens": 1, "output_tokens": 1}}},
                {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
                {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
                {"type": "content_block_stop", "index": 0},
                {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
                 "usage": {"output_tokens": 1}},
                {"type": "message_stop"}]
            body = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)
            return httpx2.Response(200, text=body, headers={"content-type": "text/event-stream"})

        self.reader = Reader("key", "claude-sonnet-5-6", "English")
        self.reader.client = anthropic.Anthropic(api_key="key", max_retries=0, http_client=(
            anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(answer))))


GOOD = json.dumps({"title": "Silk", "author": "", "summary": "S.", "topic": "Trade", "incomplete": False,
                   "ideas": [{"idea": "I.", "quote": "carried silk west", "where": ""}]})


def test_the_whole_text_goes_to_claude_and_comes_back_structured():
    stub = ClaudeStub(GOOD)
    digest = stub.reader.digest("Silk", STORY, "for my trip", ["Trade"])
    assert digest.ideas[0].quote == "carried silk west"
    sent = stub.requests[0]
    assert STORY in sent["messages"][0]["content"] and "- Trade" in sent["messages"][0]["content"]
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert sent["output_config"]["effort"] == "medium"


@pytest.mark.parametrize("stub, message", [
    (lambda: ClaudeStub(GOOD[:40], stop="max_tokens"), "incomplete"),
    (lambda: ClaudeStub("", stop="refusal"), "declined"),
    (lambda: ClaudeStub("", status=401), "API key"),
    (lambda: ClaudeStub("", status=400), "out of"),
    (lambda: ClaudeStub("", status=529), "unavailable"),
])
def test_problems_with_claude_are_explained(stub, message):
    with pytest.raises(ReadError, match=message):
        stub().reader.digest("Silk", STORY, "", [])
