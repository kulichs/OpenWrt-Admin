"""Vsechny stranky v demu cesky i anglicky: 200, bez chyby sablony."""
import pytest

from conftest import hdr

PAGES = ["/", "/clients", "/history", "/history?period=30d&roam=1", "/history?show=unknown", "/history?show=wired&period=7d", "/ssids", "/radios", "/radios?plan=1", "/map",
         "/stats", "/setup", "/services", "/vlans", "/vlans/body", "/ap/AP-Living", "/ap/Router",
         "/ap/Router/firewall", "/ap/Router/firewall/body", "/ap/Router/dhcp", "/ap/Router/dhcp/body",
         "/ap/Router/dns", "/ap/Router/dns/body", "/ap/Router/proxy", "/ap/Router/proxy/body", "/ap/Router/wg", "/ap/Router/wg/body", "/ap/Router/more", "/ap/Router/services", "/ap/Router/services/body",
         "/ap/AP-Living/services/body", "/api/state", "/api/stats"]


@pytest.mark.parametrize("lang", ["cs", "en"])
@pytest.mark.parametrize("page", PAGES)
def test_page(client, page, lang):
    r = client.get(page, headers=hdr(htmx=False), cookies={"owadmin_lang": lang})
    assert r.status_code == 200, r.text[:300]
    assert "Traceback" not in r.text
    assert "{{" not in r.text and "{%" not in r.text


def test_history_detail(client):
    r = client.get("/history", headers=hdr(htmx=False))
    mac = r.text.split("mac=", 1)[1].split('"', 1)[0]
    r = client.get(f"/history?mac={mac}", headers=hdr(htmx=False))
    assert r.status_code == 200 and "ev-" in r.text
