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
