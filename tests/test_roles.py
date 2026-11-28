"""Role, CSRF, Ingress: kdo smi co (audit FND-01, FND-02)."""
import os

import pytest

from conftest import hdr, main, text

POSTS = ["/radios/preview", "/pending/apply", "/ssids/new/preview", "/ssids/preview", "/ssids/apply", "/radios/scan",
         "/firewall/preview", "/dhcp/preview", "/services/preview", "/services/apply", "/vlans/preview",
         "/ap/AP-Living/reboot", "/ap/AP-Living/pkg-update", "/ap/AP-Living/pkg-upgrade", "/ap/AP-Living/backup",
         "/clients/kick", "/clients/unban", "/hostkey/accept"]
FORM = {"token": "x", "ap": "AP-Living", "ifname": "phy0-ap0", "mac": "02:00:00:00:00:01", "ssid": "HomeWiFi",
        "ban": "0", "op": "svc", "name": "x", "hostport": "192.168.1.2:22"}


def denied(r) -> bool:
    return r.status_code == 403 or "opráv" in r.text.lower() or "permission" in r.text.lower()


@pytest.mark.parametrize("path", POSTS)
def test_read_only_cannot_act(client, path):
    assert denied(client.post(path, data=FORM, headers=hdr("reader")))


@pytest.mark.parametrize("path", POSTS)
def test_unknown_user_cannot_act(client, path):
    assert denied(client.post(path, data=FORM, headers=hdr("nobody")))


def test_display_name_does_not_grant_full(client):
    """FND-01: zobrazovane jmeno si uzivatel meni sam – nesmi dat roli."""
    r = client.post("/ap/AP-Living/reboot", headers=hdr("reader", **{"X-Remote-User-Display-Name": "admin"}))
    assert denied(r)
    r = client.get("/backup/AP-Living/x.tar.gz", headers=hdr("reader", htmx=False, **{"X-Remote-User-Display-Name": "admin"}))
    assert r.status_code == 403


def test_username_and_id_case_insensitive(client, opts):
    opts["full_access"] = ["ADMIN", "uid-123"]
    assert not denied(client.post("/ap/AP-Living/reboot", headers=hdr("admin")))
    assert not denied(client.post("/ap/AP-Living/reboot", headers=hdr("x", **{"X-Remote-User-Id": "UID-123"})))


def test_empty_lists_only_admins_full(client, opts, monkeypatch):
    """FND-02: bez seznamu plny pristup jen administrator HA."""
    from app import ha
    opts["full_access"], opts["read_access"] = [], []
    monkeypatch.setattr(main.store, "ha_users", ha.parse_users([
        {"id": "u1", "username": "boss", "name": "Boss", "group_ids": ["system-admin"]},
        {"id": "u2", "username": "kid", "name": "Kid", "group_ids": ["system-users"]},
        {"id": "s", "name": "Supervisor", "system_generated": True, "group_ids": ["system-admin"]}]))
    assert not denied(client.post("/ap/AP-Living/reboot", headers=hdr("boss", **{"X-Remote-User-Id": "u1"})))
    assert denied(client.post("/ap/AP-Living/reboot", headers=hdr("kid", **{"X-Remote-User-Id": "u2"})))
    r = client.get("/", headers=hdr("kid", htmx=False, **{"X-Remote-User-Id": "u2"}))
    assert r.status_code == 200                      # cist muze
    assert denied(client.post("/ap/AP-Living/reboot", headers=hdr("ghost", **{"X-Remote-User-Id": "u9"})))


def test_empty_lists_user_list_unavailable_in_ha(client, opts, monkeypatch):
    opts["full_access"], opts["read_access"] = [], []
    monkeypatch.setattr(main.store, "ha_users", None)
    monkeypatch.setenv("SUPERVISOR_TOKEN", "x")
    assert denied(client.post("/ap/AP-Living/reboot", headers=hdr("boss", **{"X-Remote-User-Id": "u1"})))


def test_setup_warns_about_display_names(client, opts, monkeypatch):
    from app import ha
    monkeypatch.setattr(main.store, "ha_users", ha.parse_users([{"id": "u1", "username": "radim", "name": "Radim S"}]))
    opts["full_access"] = ["Radim S", "admin"]
    r = client.get("/setup", headers=hdr(htmx=False))
    assert "Radim S" in text(r.text) and "radim" in text(r.text)


def test_actions_need_htmx_header(client):
    """CSRF: cizi stranka hlavicku HX-Request bez CORS nastavit nemuze."""
    r = client.post("/ap/AP-Living/reboot", headers=hdr("admin", htmx=False))
    assert r.status_code in (400, 403)


@pytest.mark.parametrize("f", ["../options.json", "..%2Foptions.json", "%2e%2e/options.json", "..%2F..%2Fetc%2Fpasswd"])
def test_backup_download_no_traversal(client, f):
    r = client.get(f"/backup/AP-Living/{f}", headers=hdr(htmx=False))
    assert r.status_code in (400, 403, 404)
    assert "full_access" not in r.text


def test_ingress_only(monkeypatch):
    """Bez OWADMIN_ALLOW_ALL jen z Ingress proxy HA (172.30.32.2)."""
    from fastapi.testclient import TestClient
    monkeypatch.setattr(main, "ALLOW_ALL", False)
    c = TestClient(main.app, client=("192.168.1.50", 5000))
    assert c.get("/", headers=hdr(htmx=False)).status_code == 403
    c = TestClient(main.app, client=("172.30.32.2", 5000))
    assert c.get("/", headers=hdr(htmx=False)).status_code == 200
