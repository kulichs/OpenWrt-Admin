"""Spolecne pro testy: aplikace v demo rezimu (bez zarizeni, bez Home Assistantu), jeden TestClient na celou sadu.

Testy nic nespousti na routeru ani AP. Data aplikace jdou do docasne slozky (OWADMIN_DATA).
"""
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "openwrt_admin"
sys.path.insert(0, str(ADDON))

DATA = Path(tempfile.mkdtemp(prefix="owadmin-test-"))
os.environ["OWADMIN_DATA"] = str(DATA)
os.environ["OWADMIN_ALLOW_ALL"] = "1"          # TestClient neprichazi z Ingress IP
os.environ.pop("SUPERVISOR_TOKEN", None)       # mimo Home Assistant
OPTIONS = {
    "demo": True, "language": "cs",
    "full_access": ["admin"], "read_access": ["reader"],
    "aps": [{"name": "Router", "host": "192.168.1.1", "type": "router"},
            {"name": "AP-Living", "host": "192.168.1.2"}, {"name": "AP-Office", "host": "192.168.1.3"}],
}
(DATA / "options.json").write_text(json.dumps(OPTIONS))

from fastapi.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402


def hdr(user: str = "admin", htmx: bool = True, **extra) -> dict:
    h = {"X-Remote-User-Name": user}
    if htmx:
        h["HX-Request"] = "true"
    h.update(extra)
    return h


def text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


@pytest.fixture(scope="session")
def client():
    with TestClient(main.app, client=("127.0.0.1", 5000)) as c:
        for _ in range(100):
            if main.store.last_poll:
                break
            time.sleep(0.1)
        assert main.store.last_poll, "demo data se nenacetla"
        yield c


@pytest.fixture
def opts():
    """Docasne zmenit volby aplikace (role apod.) a po testu vratit."""
    saved = json.loads(json.dumps(main.store.opts))
    yield main.store.opts
    main.store.opts.clear()
    main.store.opts.update(saved)
