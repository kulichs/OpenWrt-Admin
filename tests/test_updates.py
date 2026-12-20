"""Prehled aktualizaci: zastaraly vysledek po sysupgrade / restartu zarizeni se zahodi (syntetika, bez zarizeni)."""
import asyncio
import time

from app import maint
from app.collector import APState

NOW = 1_800_000_000.0
H = 3600


def rec(ts, release=None, n=6):
    u = {"ts": ts, "error": "", "pkgs": [{"name": f"p{i}", "old": "1", "new": "2"} for i in range(n)]}
    if release is not None:
        u["release"] = release
    return u


def test_stale_after_sysupgrade():
    old = "OpenWrt 25.12.5 r33000-aaaaaaaaaa"
    new = "OpenWrt 25.12.6 r33311-bbbbbbbbbb"
    u = rec(NOW - 3 * H, old)
    # nova verze firmwaru (i kdyby uptime chybel)
    assert maint.updates_stale(u, new, 0, 0)
    # stejna verze, ale restart od kontroly (uptime 13 min)
    assert maint.updates_stale(u, old, 13 * 60, NOW)
    # stejna verze, bez restartu
    assert not maint.updates_stale(u, old, 5 * H, NOW)
    # jen jina revize (snapshot / rebuild) = jiny firmware
    assert maint.updates_stale(rec(NOW - H, "OpenWrt SNAPSHOT r1-x"), "OpenWrt SNAPSHOT r2-y", 5 * H, NOW)


def test_stale_old_format_and_unknown():
    # stary updates.json bez "release": jen podle restartu
    u = rec(NOW - 3 * H)
    assert maint.updates_stale(u, "OpenWrt 24.10.4", 600, NOW)
    assert not maint.updates_stale(u, "OpenWrt 24.10.4", 10 * H, NOW)
    # offline / nikdy nenacteno: nic nezahazovat
    assert not maint.updates_stale(u, "", 0, 0)
    assert not maint.updates_stale(rec(NOW - H, "OpenWrt 25.12.6"), "", 0, NOW)
    # bez zaznamu / nikdy nekontrolovano
    assert not maint.updates_stale(None, "OpenWrt 25.12.6", 60, NOW)
    assert not maint.updates_stale({}, "OpenWrt 25.12.6", 60, NOW)
    # rucni kontrola hned po startu (boot tesne pred kontrolou, uptime zaokrouhleny) neni zastarala
    assert not maint.updates_stale(rec(NOW - 30), "OpenWrt 25.12.6", 40, NOW)


def test_newer_release_not_installed():
    vers = {"stable_version": "25.12.6", "oldstable_version": "24.10.6"}
    assert maint.newer_release("OpenWrt 25.12.6 r33311-bbbbbbbbbb", vers) == ""
    assert maint.newer_release("OpenWrt 25.12.5 r33000-aaaaaaaaaa", vers) == "25.12.6"
    # zarizeni novejsi nez stara data o verzich (cache) -> nic
    assert maint.newer_release("OpenWrt 25.12.6", {"stable_version": "25.12.5"}) == ""


def test_store_drops_stale_and_rechecks(client, monkeypatch):
    from conftest import main
    st = main.store
    dev = APState(name="AP-Test", host="192.168.1.9", online=True, release="OpenWrt 25.12.6 r2-new",
                  uptime=13 * 60, updated=time.time())
    calls = []

    async def fake_check(cfg, key, pkg, timeout=180.0):
        calls.append(pkg)
        return {"ts": time.time(), "pkgs": [], "error": ""}
    saved_aps, saved_upd = st.aps, dict(st.updates)
    monkeypatch.setattr(main.maint, "check_updates", fake_check)
    monkeypatch.setattr(st, "cfg", lambda name: None)
    monkeypatch.setattr(st, "save_updates", lambda: None)
    monkeypatch.setitem(st.opts, "demo", False)
    try:
        st.aps = [*saved_aps, dev]
        st.updates["AP-Test"] = rec(time.time() - 3 * H, "OpenWrt 25.12.5 r1-old")
        info = st.update_info(dev)
        assert info["count"] == 0 and not info["checked"]      # zastarale se neukaze

        async def scen():
            dropped = st.drop_stale_updates()
            await asyncio.sleep(0.05)
            return dropped
        assert asyncio.run(scen()) == ["AP-Test"]
        assert calls == ["apk"]                                  # nova kontrola hned
        assert st.updates["AP-Test"]["release"] == "OpenWrt 25.12.6 r2-new"
        assert not maint.updates_stale(st.updates["AP-Test"], dev.release, dev.uptime, dev.updated)
    finally:
        st.aps, st.updates = saved_aps, saved_upd


def test_demo_still_shows_updates(client):
    from conftest import hdr
    from conftest import main
    ap = main.store.ap("AP-Living")
    assert main.store.update_info(ap)["count"] == 2 and main.store.updates_total() >= 3
    page = client.get("/ap/AP-Living", headers=hdr(htmx=False)).text
    assert 'name="pkg" value="hostapd-utils"' in page
