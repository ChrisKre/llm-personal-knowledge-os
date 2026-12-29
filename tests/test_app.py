import mimetypes

import pytest
from fastapi.testclient import TestClient

from app.items import Item
from app.main import create_app
from tests.conftest import PASSWORD, STORY

PDF = b"%PDF-1.4 not a real pdf"


def saved(client, **data):
    return client.post("/api/items", data=data)


def test_everything_needs_the_password(visitor):
    assert visitor.get("/").headers["location"] == "/login"
    assert visitor.get("/topics").headers["location"] == "/login"
    assert saved(visitor, text="hello").status_code == 401
    assert visitor.post("/share", data={"text": "x"}).headers["location"] == "/login"
    for path in ("/login", "/sw.js", "/manifest.webmanifest", "/offline", "/static/app.js"):
        assert visitor.get(path).status_code == 200


def test_forged_cookie_and_wrong_password(visitor):
    visitor.cookies.set("session", "99999999999.0000")
    assert visitor.get("/").status_code == 303
    visitor.cookies.clear()
    for _ in range(8):
        assert visitor.post("/login", data={"password": "wrong"}).status_code == 401
    assert visitor.post("/login", data={"password": PASSWORD}).status_code == 429


def test_changing_the_password_signs_out(client, settings, reader):
    from dataclasses import replace
    other = TestClient(create_app(replace(settings, password="another-password"), reader),
                       follow_redirects=False)
    other.cookies.set("session", client.cookies["session"])
    assert other.get("/").status_code == 303


def test_short_password_is_refused(settings, reader):
    from dataclasses import replace
    with pytest.raises(SystemExit):
        create_app(replace(settings, password="short"), reader)


def test_other_sites_cannot_post(client):
    reply = client.post("/api/items", data={"text": "x"}, headers={"origin": "https://evil.example"})
    assert reply.status_code == 403


def test_android_share_puts_the_link_into_the_text(client, app):
    item_id = saved(client, title="Silk", text="Look at this: https://news.example/silk?utm_source=x.").json()["id"]
    item = client.app.state.worker.items.get(item_id)
    assert (item.kind, item.url, item.title) == ("link", "https://news.example/silk?utm_source=x", "Silk")
    assert item.note == "Look at this:"


def test_same_link_and_same_upload_are_saved_once(client):
    first = saved(client, text="https://www.news.example/silk/").json()
    again = saved(client, text="http://news.example/silk?utm_medium=mail").json()
    assert first["created"] and again == {"id": first["id"], "created": False}
    one = saved(client, text="A note", share_id="0123456789ab").json()
    assert saved(client, text="A note", share_id="0123456789ab").json()["id"] == one["id"]


def test_what_cannot_be_saved(client):
    assert saved(client, text="  ").status_code == 422
    word = ("files", ("a.docx", b"PK..", "application/msword"))
    assert client.post("/api/items", files=[word]).status_code == 415
    pdf = ("files", ("a.pdf", PDF, "application/pdf"))
    assert client.post("/api/items", files=[pdf, pdf]).status_code == 415
    big = ("files", ("a.pdf", PDF + b"0" * 30_000_000, "application/pdf"))
    assert client.post("/api/items", files=[big]).status_code == 413


def test_note_becomes_summary_linked_to_topic(client, process, settings, reader):
    item_id = saved(client, title="Silk Road", text=STORY).json()["id"]
    assert "waiting to be read" in client.get("/").text
    process(item_id)
    page = client.get(f"/items/{item_id}").text
    assert "A short summary." in page and "Trade history" in page
    assert "Paper reached Samarkand in the eighth century." in page
    assert "Never written." not in page and "An idea with an invented quote." in page
    topic = client.get("/topics/tp_trade-history").text
    assert f'href="/items/{item_id}"' in topic and "Paper travelled along trade roads." in topic
    assert "1 source<" in client.get("/topics").text
    assert len(reader.seen[0]["text"]) == len(STORY.strip())  # nothing is cut off
    assert list((settings.vault / "wiki" / "sources").glob("s_*_about-silk-road.md"))


def test_second_source_joins_the_existing_topic(client, process, reader):
    for title in ("One", "Two"):
        reader.topic = "trade History" if title == "Two" else "Trade history"
        process(saved(client, title=title, text=STORY + title).json()["id"])
    assert reader.seen[1]["topics"] == ["Trade history"]
    assert "2 sources" in client.get("/topics").text


def test_failure_can_be_retried(client, process, reader, monkeypatch):
    from app.errors import ReadError
    item_id = saved(client, title="T", text=STORY).json()["id"]
    working = reader.digest

    def fail(*_args):
        raise ReadError("Claude is unavailable right now.")

    reader.digest = fail
    process(item_id)
    assert "Claude is unavailable right now." in client.get(f"/items/{item_id}").text
    reader.digest = working
    client.post(f"/items/{item_id}/retry")
    process(item_id)
    assert "A short summary." in client.get(f"/items/{item_id}").text


def test_remove_cleans_up_page_and_empty_topic(client, process, settings):
    item_id = saved(client, title="T", text=STORY).json()["id"]
    process(item_id)
    client.post(f"/items/{item_id}/remove")
    assert client.get(f"/items/{item_id}").status_code == 404
    assert not list((settings.vault / "wiki").rglob("*.md"))
    assert not list((settings.vault / "items").iterdir())


def test_waiting_items_are_read_after_a_restart(settings, reader, client):
    import time
    item_id = saved(client, title="T", text=STORY).json()["id"]
    app = create_app(settings, reader)
    with TestClient(app):
        for _ in range(100):
            if app.state.worker.items.get(item_id).status == "ready":
                break
            time.sleep(0.05)
    assert app.state.worker.items.get(item_id).status == "ready"


def test_shared_text_cannot_inject_html(client, process, reader):
    reader.topic = "<script>alert(1)</script>"
    item_id = saved(client, title="<img src=x onerror=alert(1)>", text=STORY).json()["id"]
    process(item_id)
    for path in ("/", f"/items/{item_id}", "/topics"):
        page = client.get(path).text
        assert "<img src=x" not in page and "<script>alert" not in page


def test_paths_outside_the_vault_are_not_found(client):
    for path in ("/items/..%2F..%2Fsecret", "/topics/..%2Fsources", "/items/nope", "/topics/tp_none"):
        assert client.get(path).status_code == 404


def test_items_keep_their_shape():
    assert Item(id="x", created="x", kind="text", title="x").status == "waiting"


def test_a_title_in_the_shared_text_is_not_also_a_note(client):
    item_id = saved(client, text="Silk Road https://news.example/a").json()["id"]
    item = client.app.state.worker.items.get(item_id)
    assert (item.title, item.note) == ("Silk Road", "")


def test_own_forms_work_with_the_origin_browsers_send(client):
    assert client.get("/").headers["referrer-policy"] == "same-origin"
    item_id = saved(client, text="A note").json()["id"]
    own = {"origin": "http://testserver"}
    assert client.post(f"/items/{item_id}/remove", headers=own).status_code == 303


def test_scripts_and_styles_load_whatever_windows_has_registered(settings, reader):
    before = {ending: mimetypes.types_map.get(ending) for ending in (".js", ".css")}
    try:
        for ending in before:
            mimetypes.add_type("text/plain", ending)
        with TestClient(create_app(settings, reader)) as client:
            assert client.get("/static/app.js").headers["content-type"].startswith("text/javascript")
            assert client.get("/static/style.css").headers["content-type"].startswith("text/css")
    finally:
        for ending, kind in before.items():
            mimetypes.add_type(kind, ending)
