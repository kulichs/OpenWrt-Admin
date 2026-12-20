"""Jmena zarizeni z aplikace (Historie -> Pojmenovat): ulozeni, poradi jmen, neznama zarizeni, role, predvyplneni DHCP."""
import json
import re
import time
from types import SimpleNamespace as NS

from conftest import hdr

from app import devnames as D
from app import main

MAC = "02:00:00:00:50:02"          # neznama navsteva z dema (port switche)


def test_store_persistence_and_cleaning(tmp_path):
    p = tmp_path / "names.json"
    s = D.DeviceNames(p)
    e = s.set("02-00-00-AA-BB-01", "  Kamera\n<garaz>  ", "x" * 500, "admin", now=100)
    assert e == {"name": "Kamera <garaz>", "note": "x" * D.NOTE_MAX, "by": "admin", "ts": 100}
    s.set("02:00:00:aa:bb:02", "", "", "admin")                       # jen oznaceni jako zname
    s2 = D.DeviceNames(p)
    assert set(s2.data) == {"02:00:00:aa:bb:01", "02:00:00:aa:bb:02"}
    assert s2.names() == {"02:00:00:aa:bb:01": "Kamera <garaz>"}
    assert s2.forget("02:00:00:aa:bb:02") and not s2.forget("02:00:00:aa:bb:02")
    assert json.loads(p.read_text()).keys() == {"02:00:00:aa:bb:01"}
    p.write_text("nesmysl")
    assert D.DeviceNames(p).data == {}                                # poskozeny soubor = prazdny, aplikace bezi
    p.write_text(json.dumps({"NOT-A-MAC": {"name": "x"}, "02:00:00:aa:bb:03": "x"}))
    assert D.DeviceNames(p).data == {}
    try:
        s.set("zz", "a", "", "admin")
        raise AssertionError("neplatna MAC prosla")
    except ValueError:
        pass


def test_is_unknown_reservation_with_active_lease():
    """Rezervace + aktivni zapujcka: build_info da src=dhcp, ale zarizeni je zname (chyba 0.39.0)."""
    router = NS(static_hosts={"02:aa:00:00:00:01": {"name": "nas", "ip": "192.168.1.10"}})
    st = NS(router=router, devnames=D.DeviceNames(None),
            info={"02:aa:00:00:00:01": {"src": "dhcp"}, "02:aa:00:00:00:02": {"src": "dhcp"},
                  "02:aa:00:00:00:03": {"src": "ha"}, "02:aa:00:00:00:04": {"src": ""}})
    st.devnames.data["02:aa:00:00:00:04"] = {"name": "", "note": "", "by": "a", "ts": 0}
    u = lambda m: main.Store.is_unknown(st, m)  # noqa: E731
    assert not u("02:aa:00:00:00:01") and u("02:aa:00:00:00:02")
    assert not u("02:aa:00:00:00:03") and not u("02:aa:00:00:00:04")
    assert u("02:aa:00:00:00:05")
    st.router = None
    assert u("02:aa:00:00:00:02")


def test_save_rename_order_and_forget(client):
    nas = next(m for m, n in main.store.ha_names.items() if n == "NAS")
    try:
        r = client.post("/devname/save", data={"mac": nas.upper(), "name": "Server", "note": "sklep"}, headers=hdr())
        assert "result ok" in r.text
        assert main.store.info[nas]["hostname"] == "Server" and main.store.info[nas]["src"] == "app"   # pred HA
        main.store.opts["names"] = [{"mac": nas, "name": "Rucne"}]
        assert main.store.build_info()[nas]["hostname"] == "Rucne"                                    # names vyhrava
        main.store.opts["names"] = []
        r = client.get(f"/history?mac={nas}", headers=hdr(htmx=False))
        assert "Server" in r.text and "sklep" in r.text and "devname/forget" in r.text
        assert "Server" in client.get("/setup", headers=hdr(htmx=False)).text
        r = client.post("/devname/forget", data={"mac": nas}, headers=hdr())
        assert "result ok" in r.text and main.store.info[nas]["hostname"] == "NAS"
    finally:
        main.store.opts.pop("names", None)
        main.store.devnames.forget(nas)
        main.store.info = main.store.build_info()


def test_mark_known_removes_from_unknown(client):
    try:
        assert MAC in client.get("/history?show=unknown", headers=hdr(htmx=False)).text
        assert "devname/save" in client.get("/history?show=unknown", headers=hdr(htmx=False)).text
        r = client.post("/devname/save", data={"mac": MAC, "name": "", "note": ""}, headers=hdr())
        assert "result ok" in r.text
        assert MAC not in client.get("/history?show=unknown", headers=hdr(htmx=False)).text
    finally:
        main.store.devnames.forget(MAC)
        main.store.info = main.store.build_info()


def test_roles_and_csrf(client):
    r = client.post("/devname/save", data={"mac": MAC, "name": "x"}, headers=hdr("reader"))
    assert "result fail" in r.text and MAC not in main.store.devnames.data
    r = client.post("/devname/forget", data={"mac": "02:00:00:00:10:04"}, headers=hdr("reader"))
    assert "result fail" in r.text and "02:00:00:00:10:04" in main.store.devnames.data
    r = client.post("/devname/save", data={"mac": MAC, "name": "x"}, headers=hdr(htmx=False))
    assert r.status_code == 400 and MAC not in main.store.devnames.data
    r = client.post("/devname/save", data={"mac": "02:00:00:00:50", "name": "x"}, headers=hdr())
    assert "result fail" in r.text
    assert "devname/save" not in client.get("/history?show=unknown", headers=hdr("reader", htmx=False)).text


def test_dhcp_prefill(client):
    assert main.dhcp_prefill("02-00-00-00-50-02", "Kamera garáž / 2", "guest") == \
        {"mac": MAC, "hn": "Kamera-garaz-2", "net": "guest"}
    assert main.dhcp_prefill("x", "';rm -rf /", "lan; reboot") == {"hn": "rm-rf"}
    r = client.get(f"/ap/Router/dhcp/body?mac={MAC}&hn=Kamera&net=guest", headers=hdr(htmx=False))
    assert f'value="{MAC}"' in r.text and 'value="Kamera"' in r.text
    assert re.search(r'<option value="guest" data-ip="[^"]*" selected>', r.text)


def test_demo_example_name(client):
    assert main.store.info["02:00:00:00:10:04"]["hostname"] == "TV Office"
    assert time.time() - main.store.devnames.data["02:00:00:00:10:04"]["ts"] > 86400
