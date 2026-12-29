"""Every test gets its own empty vault in a temporary folder and never the network."""

import socket

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.digest import Digest, Idea, keep_real_quotes
from app.main import create_app

PASSWORD = "a-test-password"
STORY = ("Merchants carried silk west along the caravan roads. Paper reached Samarkand in the "
         "eighth century. Towns grew rich by taxing travellers. ") * 10


class FakeReader:
    """Stands in for Claude."""

    def __init__(self):
        self.topic, self.seen = "Trade history", []

    def digest(self, title, text, note, topics):
        self.seen.append({"title": title, "text": text, "note": note, "topics": topics})
        return keep_real_quotes(Digest(
            title=f"About {title}", author="A. Writer", summary="A short summary.",
            topic=self.topic, incomplete=False,
            ideas=[Idea(idea="Paper travelled along trade roads.",
                        quote="Paper reached Samarkand in the eighth century.", where="page 1"),
                   Idea(idea="An idea with an invented quote.", quote="Never written.", where="9:99")],
        ), text)

    def transcribe(self, files):
        return "[page 1]\n" + STORY


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    real = socket.socket.connect

    def connect(self, address):
        # Windows connects to itself to start an event loop; that never leaves the computer.
        if (self.family in (socket.AF_INET, socket.AF_INET6)
                and address[0] not in ("127.0.0.1", "::1")):
            raise AssertionError(f"test tried to reach {address}")
        return real(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)


@pytest.fixture
def settings(tmp_path):
    return Settings(vault=tmp_path, password=PASSWORD, secure_cookies=False)


@pytest.fixture
def reader():
    return FakeReader()


@pytest.fixture
def app(settings, reader):
    # Without "with TestClient(...)" the background thread stays off; tests call process().
    return create_app(settings, reader)


@pytest.fixture
def visitor(app):
    return TestClient(app, follow_redirects=False)


@pytest.fixture
def client(visitor):
    assert visitor.post("/login", data={"password": PASSWORD}).status_code == 303
    return visitor


@pytest.fixture
def process(app):
    return app.state.worker.process
