import io
import math
import socket
import struct
import threading
import time
import wave

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from mock_sarvam.server import create_mock
from panna.app import create_app
from panna.config import Settings


def serve(app):
    """Run an app on a free port in a thread; return its address and a way to stop it."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    return f"http://127.0.0.1:{port}", lambda: (setattr(server, "should_exit", True), thread.join(5))


class Mock:
    def __init__(self, url):
        self.url = url

    def next(self, **answers):
        httpx.post(f"{self.url}/_mock/next", json=answers).raise_for_status()

    def calls(self, product=None):
        calls = httpx.get(f"{self.url}/_mock/calls").json()
        return [c for c in calls if product in (None, c["product"])]


@pytest.fixture
def mock():
    url, stop = serve(create_mock())
    yield Mock(url)
    stop()


@pytest.fixture
def settings(mock, tmp_path):
    return Settings(api_key="test", base_url=mock.url, data_dir=tmp_path)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings), base_url="https://testserver") as c:
        yield c


def wav(seconds=2.0, rate=16000):
    out = io.BytesIO()
    with wave.open(out, "wb") as clip:
        clip.setparams((1, 2, rate, 0, "NONE", ""))
        frames = (int(6000 * math.sin(k / rate * 1382)) for k in range(int(rate * seconds)))
        clip.writeframes(b"".join(struct.pack("<h", f) for f in frames))
    return out.getvalue()
