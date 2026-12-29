"""The web app: save things, read their summaries, browse topics.

Run it with:  uvicorn app.main:create_app --factory
"""

from __future__ import annotations

import mimetypes
import re
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from app import auth as sessions
from app.config import Settings, load_settings
from app.digest import Reader
from app.items import FAILED, READY, WAITING, ItemStore
from app.render import page_html
from app.sources import links
from app.wiki import Wiki
from app.worker import Worker

HERE = Path(__file__).parent
MAX_UPLOAD = 30_000_000
PUBLIC = ("/login", "/static/", "/sw.js", "/manifest.webmanifest", "/offline", "/health")
IMAGES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}


def create_app(settings: Settings | None = None, reader: Reader | None = None) -> FastAPI:
    # Windows can have other types registered, and with "nosniff" browsers then refuse the files.
    mimetypes.add_type("text/javascript", ".js")
    mimetypes.add_type("text/css", ".css")

    settings = settings or load_settings()
    auth = sessions.Auth(settings.vault, settings.password)
    items = ItemStore(settings.vault)
    wiki = Wiki(settings.vault)
    reader = reader or Reader(settings.anthropic_api_key, settings.reader_model,
                              settings.summary_language)
    worker = Worker(settings, items, wiki, reader)
    templates = Jinja2Templates(HERE / "templates")

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        worker.start()
        yield
        worker.stop()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.worker = worker
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        public = any(path == p or (p.endswith("/") and path.startswith(p)) for p in PUBLIC)
        origin = request.headers.get("origin")
        if (request.method == "POST" and path != "/share" and origin
                and urlsplit(origin).netloc != request.headers.get("host")):
            return JSONResponse({"error": "Wrong origin."}, 403)
        if not public and not auth.valid(request.cookies.get(sessions.COOKIE)):
            if path.startswith("/api/"):
                return JSONResponse({"error": "Please sign in."}, 401)
            return RedirectResponse("/login", 303)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        # "no-referrer" would make browsers send "Origin: null" with our own forms.
        response.headers["Referrer-Policy"] = "same-origin"
        if not path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def show(request: Request, template: str, status: int = 200, **values):
        return templates.TemplateResponse(request, template, values, status_code=status)

    def find(item_id: str):
        try:
            return items.get(item_id)
        except KeyError:
            raise HTTPException(404) from None

    @app.exception_handler(404)
    async def not_found(request: Request, _exc):
        if request.url.path.startswith("/api/"):
            return JSONResponse({"error": "Not found."}, 404)
        return show(request, "missing.html", 404)

    # --- signing in and installing ---------------------------------------

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/login")
    def login_page(request: Request):
        return show(request, "login.html", error="")

    @app.post("/login")
    def login(request: Request, password: str = Form("")):
        address = request.client.host if request.client else ""
        if auth.blocked(address):
            return show(request, "login.html", 429,
                        error="Too many tries. Wait 15 minutes, then try again.")
        if not auth.check_password(address, password):
            return show(request, "login.html", 401, error="That password isn't right.")
        response = RedirectResponse("/", 303)
        response.set_cookie(sessions.COOKIE, auth.new_cookie(), max_age=sessions.LIFETIME,
                            httponly=True, samesite="lax", secure=settings.secure_cookies)
        return response

    @app.get("/sw.js")
    def service_worker():
        return FileResponse(HERE / "static" / "sw.js", media_type="text/javascript")

    @app.get("/manifest.webmanifest")
    def manifest():
        return FileResponse(HERE / "static" / "manifest.webmanifest",
                            media_type="application/manifest+json")

    @app.get("/offline")
    def offline(request: Request):
        return show(request, "offline.html")

    # --- saving ----------------------------------------------------------

    async def save(title: str, text: str, url: str, share_id: str, files: list[UploadFile]):
        """Returns (item, created) or raises HTTPException with a message for the user."""
        title, text, url = title.strip(), text.strip(), url.strip()
        uploads, size = [], 0
        for file in files:
            data = await file.read(MAX_UPLOAD + 1)
            size += len(data)
            if size > MAX_UPLOAD:
                raise HTTPException(413, "That is too large. The limit is 30 MB at a time.")
            if not data:
                continue
            is_pdf = data.startswith(b"%PDF-")
            suffix = ".pdf" if is_pdf else IMAGES.get(file.content_type or "")
            if not suffix:
                raise HTTPException(415, "Only PDFs and photos (JPEG, PNG, WebP) can be saved.")
            uploads.append((suffix, data, file.filename or ""))
        fields = {"share_id": share_id if re.fullmatch(r"[\w-]{8,64}", share_id) else ""}
        if uploads:
            pdfs = [u for u in uploads if u[0] == ".pdf"]
            if pdfs and len(uploads) > 1:
                raise HTTPException(415, "Please share one PDF at a time.")
            name = Path(uploads[0][2]).stem
            fields |= {"kind": "pdf" if pdfs else "photos",
                       "title": title or (name if pdfs else "") or "Photos",
                       "note": text, "files": [(s, d) for s, d, _ in uploads]}
        else:
            link, rest = links.find_link(url or text)
            if link:
                # Android puts the page title into the text or title field.
                note = text if url else rest
                title = title or note[:120] or link
                fields |= {"kind": "link", "url": link, "source_key": links.source_key(link),
                           "title": title,
                           "note": "" if note == title else note}
            elif text:
                fields |= {"kind": "text", "title": title or " ".join(text.split())[:80],
                           "files": [(".md", text.encode())]}
            else:
                raise HTTPException(422, "There was nothing to save.")
        item, created = await run_in_threadpool(lambda: items.create(**fields))
        if created:
            worker.add(item)
        elif item.status == FAILED:
            item.status = WAITING
            items.save(item)
            worker.add(item)
        return item, created

    @app.post("/api/items")
    async def add_item(title: str = Form(""), text: str = Form(""), url: str = Form(""),
                       share_id: str = Form(""), files: list[UploadFile] = File([])):
        try:
            item, created = await save(title, text, url, share_id, files)
        except HTTPException as exc:
            return JSONResponse({"error": exc.detail}, exc.status_code)
        return JSONResponse({"id": item.id, "created": created}, 201 if created else 200)

    @app.post("/share")
    async def share(title: str = Form(""), text: str = Form(""), url: str = Form(""),
                    files: list[UploadFile] = File([])):
        """Only used if the phone's service worker is not running; see static/sw.js."""
        try:
            await save(title, text, url, "", files)
        except HTTPException:
            return RedirectResponse("/?problem=1", 303)
        return RedirectResponse("/", 303)

    @app.post("/items/{item_id}/retry")
    def retry(item_id: str):
        item = find(item_id)
        if item.status == FAILED:
            item.status, item.error = WAITING, ""
            items.save(item)
            worker.add(item)
        return RedirectResponse(f"/items/{item_id}", 303)

    @app.post("/items/{item_id}/remove")
    def remove(item_id: str):
        with worker.lock:
            item = find(item_id)
            wiki.remove_source(item.page, item.topic)
            items.remove(item)
        return RedirectResponse("/", 303)

    # --- reading ---------------------------------------------------------

    def topic_titles() -> dict[str, str]:
        return {t["name"]: t["title"] for t in wiki.all_topics()}

    @app.get("/")
    def home(request: Request, problem: str = ""):
        return show(request, "home.html", items=items.all(), topics=topic_titles(),
                    problem=bool(problem))

    @app.get("/items/{item_id}")
    def item_page(request: Request, item_id: str):
        item = find(item_id)
        page, html = {}, ""
        if item.status == READY:
            try:
                page, body = wiki.source(item.page)
                html = page_html(body, {})
            except KeyError:
                html = "This page was deleted from the notes folder."
        return show(request, "item.html", item=item, page=page, html=html,
                    topic=topic_titles().get(item.topic, ""))

    @app.get("/topics")
    def topics_page(request: Request):
        return show(request, "topics.html", topics=wiki.all_topics())

    @app.get("/topics/{name}")
    def topic_page(request: Request, name: str):
        try:
            data, body = wiki.topic(name)
        except KeyError:
            raise HTTPException(404) from None
        sources = {i.page: i.id for i in items.all() if i.page}
        return show(request, "topic.html", title=data.get("title", name),
                    html=page_html(body, sources))

    return app
