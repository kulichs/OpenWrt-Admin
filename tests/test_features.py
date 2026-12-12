"""Zalozky podle toho, co je na routeru (Proxy, WireGuard) a "+ Dalsi" s postupem instalace."""
import asyncio

from app import collector
from conftest import hdr, main, text


def test_parse_features():
    assert collector.parse_features("wg\nadblock\n@@feat\n") == ["wg", "adblock"]
    assert collector.parse_features("@@feat") == []
    assert collector.parse_features("wg\n") is None            # nedobehlo -> nezname, ne "nic"
    assert collector.parse_features("") is None
    assert collector.parse_features("wg evil @@feat") == ["wg"]


def _set(feats):
    main.store.demo_features = list(feats)
    asyncio.run(main.store.poll())


def _tabs(client, role="admin"):
    return client.get("/ap/Router", headers=hdr(role, htmx=False)).text


def test_tabs_follow_features(client, opts):
    try:
        _set(["adblock", "banip"])
        page = _tabs(client)
        assert "/ap/Router/proxy" not in page and "/ap/Router/wg\"" not in page and "/ap/Router/more" in page
        assert "/ap/Router/more" not in _tabs(client, "reader")       # jen plny pristup
        more = client.get("/ap/Router/more", headers=hdr(htmx=False)).text
        assert "luci-proto-wireguard" in more and "luci-nginx" in more and "luci-app-banip" not in more
        # prima adresa skryte zalozky funguje (postup instalace / stav), zalozka se pak ukaze jako aktivni
        assert client.get("/ap/Router/wg", headers=hdr(htmx=False)).status_code == 200
        _set(["wg", "adblock", "banip"])
        page = _tabs(client)
        assert "/ap/Router/wg" in page and "/ap/Router/proxy" not in page
        opts["all_tabs"] = True
        assert "/ap/Router/proxy" in _tabs(client)
        opts["all_tabs"] = False
        # offline router si necha posledni znamy stav
        main.store.router.features = None
        main.store._remember_features()
        assert main.store.features["Router"] == ["wg", "adblock", "banip"]
        _set(list(collector.FEATURES))
        page = _tabs(client)
        assert "/ap/Router/proxy" in page and "/ap/Router/wg" in page and "/ap/Router/more" not in page
        assert "more.none" not in text(client.get("/ap/Router/more", headers=hdr(htmx=False)).text)
    finally:
        _set(list(collector.FEATURES))


def test_unknown_shows_all(client):
    saved = dict(main.store.features)
    try:
        main.store.features.clear()
        page = main.templates.env.get_template("_devtabs.html")  # noqa: F841 – jen ze existuje
        main.store.features.pop("Router", None)
        assert main.store.feat("Router") is None and main.store.has("Router", "wg") and main.store.missing("Router") == []
    finally:
        main.store.features.update(saved)


def test_recheck(client):
    try:
        _set(["adblock"])
        assert "/ap/Router/wg\"" not in _tabs(client)
        main.store.demo_features = list(collector.FEATURES)      # "nainstalovano"
        r = client.post("/ap/Router/more/recheck", headers=hdr())
        assert r.headers.get("HX-Refresh") == "true" and main.store.features["Router"] == list(collector.FEATURES)
        r = client.post("/ap/Router/more/recheck", headers=hdr("reader"))
        assert "HX-Refresh" not in r.headers
        assert client.post("/ap/AP-Living/more/recheck", headers=hdr()).headers.get("HX-Refresh") is None
    finally:
        _set(list(collector.FEATURES))
