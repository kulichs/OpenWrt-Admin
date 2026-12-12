"""Drobnosti: Markdown v notifikacich (FND-06), pojistka a soubeh zmen (FND-04)."""
import asyncio
import time

from app import actions, ha


def test_md_escape():
    assert ha.md_escape("phone-anna") == "phone-anna"
    for evil in ["[klikni](http://zle.cz)", "![x](http://a/b.png)", "<b>x</b>", "**tucne**"]:
        e = ha.md_escape(evil)
        assert "](" not in e.replace("\\]\\(", "") and "<" not in e.replace("\\<", "")
        assert ha.md_plain(f"**{e}**") == evil


def test_second_change_refused_while_armed(client, monkeypatch):
    from conftest import main

    async def fake_run(cfg, key, cmd, timeout=60, t=None, audit=True, summary=""):
        if "ARMED" in cmd:
            tok = cmd.split("/tmp/owadmin-rb/")[1].split("/")[0].split(" ")[0]
            return actions.Result(True, f"ARMED {tok}")
        return actions.Result(True, "waiting")

    async def ok_backup(dev):
        return True, "x"
    monkeypatch.setattr(main.actions, "run", fake_run)
    monkeypatch.setattr(main.store, "backup_one", ok_backup)
    monkeypatch.setattr(main.store, "backups", lambda dev: [{"ts": time.time()}])
    monkeypatch.setitem(main.store.opts, "demo", False)
    t = lambda k, **kw: k  # noqa: E731

    async def scen():
        first = asyncio.create_task(main.safe_apply("AP-Living", ["firewall"], ["uci set a=b"], ["true"], "A", t, timeout=20))
        await asyncio.sleep(0.5)
        second = await main.safe_apply("AP-Living", ["firewall"], ["uci set c=d"], ["true"], "B", t, timeout=20)
        r1 = await first
        return second, r1
    second, r1 = asyncio.run(scen())
    assert not second.ok and "safe.busy" in second.output
    assert not r1.ok and main.armed_left("AP-Living") > 0     # nepotvrzena: drzet do navratu na zarizeni
    main.store.armed.clear()


def test_upgrade_selected_cmd_and_selection():
    from app import actions, maint
    avail = [{"name": "dnsmasq-full"}, {"name": "kmod-wireguard"}, {"name": "hostapd-utils"}]
    assert maint.select_pkgs(["hostapd-utils", "dnsmasq-full", "evil;reboot", "nope"], avail) == ["dnsmasq-full", "hostapd-utils"]
    assert actions.upgrade_cmd("apk", only=["dnsmasq-full", "hostapd-utils"]).endswith("apk upgrade dnsmasq-full hostapd-utils 2>&1")
    assert actions.upgrade_cmd("opkg", only=["a+b"]).endswith("opkg upgrade a+b 2>&1")
    assert actions.upgrade_cmd("apk") == "apk update >/dev/null 2>&1; apk upgrade 2>&1"      # vse beze zmeny
    assert maint.is_risky("kmod-wireguard") and maint.is_risky("base-files") and not maint.is_risky("kmodx")


def test_upgrade_selected_ui(client):
    from conftest import hdr, text
    page = client.get("/ap/AP-Living", headers=hdr(htmx=False)).text
    assert 'name="pkg" value="hostapd-utils"' in page and "pkg-upgrade" in page
    r = client.post("/ap/AP-Living/pkg-upgrade", headers=hdr(), data={"selected": "1", "pkg": ["hostapd-utils", "x;reboot"]})
    assert "Upgrading hostapd-utils" in r.text and "libubox" not in r.text and "reboot" not in r.text
    r = client.post("/ap/AP-Living/pkg-upgrade", headers=hdr(), data={"selected": "1"})
    assert "Nevybral" in text(r.text)
    r = client.post("/ap/AP-Living/pkg-upgrade", headers=hdr("reader"), data={"selected": "1", "pkg": "hostapd-utils"})
    assert "oprávnění" in text(r.text)


def test_upgrade_error_hints():
    from app import maint
    T = lambda k, **kw: k + " " + " ".join(f"{a}={b}" for a, b in sorted(kw.items()))  # noqa: E731
    out = ("ERROR: unable to select packages:\n  hostapd-common-2025.08.26~ca266cc2-r9:\n"
           "    breaks: wpad-basic-mbedtls-2025.08.26~ca266cc2-r7[hostapd-common=2025.08.26~ca266cc2-r7]\n"
           "    satisfies: kmod-mac80211-6.12.112.6.18.55-r2[hostapd-common]\n")
    assert maint.explain_upgrade_error(out, T) == ["upd.hint_conflict newer=hostapd-common older=wpad-basic-mbedtls"]
    assert maint.explain_upgrade_error("ERROR: write: No space left on device", T) == ["upd.hint_space "]
    assert maint.explain_upgrade_error("OK", T) == []


def test_upgrade_blocked_on_low_overlay(client, monkeypatch):
    from conftest import hdr, main, text
    ap = main.store.ap("AP-Living")
    monkeypatch.setattr(ap, "overlay_size", 4 * 2**20)
    monkeypatch.setattr(ap, "overlay_avail", 228 * 1024)
    page = client.get("/ap/AP-Living", headers=hdr(htmx=False)).text
    assert 'name="force"' in page
    r = client.post("/ap/AP-Living/pkg-upgrade", headers=hdr())                       # vse
    assert "overlay" in text(r.text) and "Upgrading" not in r.text
    r = client.post("/ap/AP-Living/pkg-upgrade", headers=hdr(), data={"selected": "1", "pkg": "hostapd-utils"})
    assert "Upgrading" not in r.text
    r = client.post("/ap/AP-Living/pkg-upgrade", headers=hdr(), data={"selected": "1", "pkg": "hostapd-utils", "force": "1"})
    assert "Upgrading hostapd-utils" in r.text


def test_client_sensors():
    from types import SimpleNamespace as NS
    from app import stats
    ap1 = NS(name="AP-Living", online=True, ssids=[
        {"ssid": "HomeWiFi", "network": "lan", "band": "2.4 GHz", "clients": 2},
        {"ssid": "HomeWiFi", "network": "lan", "band": "5 GHz", "clients": 3},
        {"ssid": "IoT", "network": "iot", "band": "2.4 GHz", "clients": 1}])
    ap2 = NS(name="AP-Office", online=True, ssids=[{"ssid": "HomeWiFi", "network": "lan", "band": "5 GHz", "clients": 4}])
    ap3 = NS(name="AP-Garage", online=False, ssids=[])
    e = {k: (v, a) for k, v, a in stats.client_entities([ap1, ap2, ap3])}
    assert e["sensor.openwrt_admin_ap_living_clients"][0] == 6
    assert e["sensor.openwrt_admin_ap_living_homewifi_clients"][0] == 5
    assert e["sensor.openwrt_admin_ap_living_homewifi_clients"][1]["bands"] == {"2.4 GHz": 2, "5 GHz": 3}
    assert e["sensor.openwrt_admin_ssid_homewifi_clients"][0] == 9
    assert e["sensor.openwrt_admin_ssid_homewifi_clients"][1]["aps"] == {"AP-Living": 5, "AP-Office": 4}
    assert e["sensor.openwrt_admin_ap_garage_clients"][0] == "unavailable"
    # zvlast po pasmech
    assert e["sensor.openwrt_admin_ap_living_homewifi_2_4ghz_clients"][0] == 2
    assert e["sensor.openwrt_admin_ap_living_homewifi_5ghz_clients"][0] == 3
    assert e["sensor.openwrt_admin_ap_living_homewifi_5ghz_clients"][1]["band"] == "5 GHz"
    assert e["sensor.openwrt_admin_ap_office_homewifi_5ghz_clients"][0] == 4
    assert "sensor.openwrt_admin_ap_office_homewifi_2_4ghz_clients" not in e
    assert [stats.band_slug(b) for b in ("2,4 GHz", "2.4 GHz", "5 GHz", "6 GHz", "?", "")] == ["2_4ghz", "2_4ghz", "5ghz", "6ghz", "", ""]
