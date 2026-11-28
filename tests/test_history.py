"""Historie klientu: useky, prechody, skakani, AP offline, restart (app/history.py)."""
import time

from app import history as H

MAC = "aa:bb:cc:00:00:01"


def c(ap, conn, sig=-60, ifn="w0", band="5 GHz"):
    return {"mac": MAC.upper(), "ap": ap, "ifname": ifn, "ssid": "Home", "band": band, "signal": sig, "connected": conn}


def test_roam_return_offline_disconnect_reconnect():
    h, now = H.History(None, 30), time.time()
    h.observe(now, [c("A", 100)], {"A", "B"})
    h.observe(now + 30, [c("A", 130, -70)], {"A", "B"})
    h.observe(now + 60, [c("B", 10)], {"A", "B"})           # prechod na B
    h.observe(now + 90, [c("A", 5)], {"A", "B"})            # zpet na A (skakani)
    h.observe(now + 120, [c("A", 35)], {"A"})               # B offline – nic se nezavira
    h.observe(now + 150, [], {"A", "B"})                    # odpojeno
    h.observe(now + 300, [c("A", 20)], {"A", "B"})          # znovu pripojeno
    s = h.segments(now - 1000, now + 310)[MAC]
    assert [x["ap"] for x in s] == ["A", "B", "A", "A"]
    assert round(s[0]["start"] - now) == -100                # zacatek z doby pripojeni
    assert s[0]["sig_min"] == -70
    sm = H.summary(s, now - 1000, now + 310)
    assert sm["roams"] == 2 and sm["pingpong"] == 1 and sm["sessions"] == 4
    kinds = [e["kind"] for e in reversed(H.events(s))]
    assert kinds == ["connect", "roam", "roam", "disconnect", "connect"]


def test_reconnect_between_reads_is_new_segment():
    h, now = H.History(None, 30), time.time()
    h.observe(now, [c("A", 100)], {"A"})
    h.observe(now + 30, [c("A", 5)], {"A"})                 # connected se vynulovalo -> nove pripojeni
    assert len(h.segments(now - 200, now + 40)[MAC]) == 2


def test_band_change_same_ap():
    h, now = H.History(None, 30), time.time()
    h.observe(now, [c("A", 100, ifn="w0", band="5 GHz")], {"A"})
    h.observe(now + 30, [c("A", 10, ifn="w1", band="2.4 GHz")], {"A"})
    s = h.segments(now - 200, now + 40)[MAC]
    assert H.summary(s, now - 200, now + 40)["bands"] == 1
    assert H.events(s)[0]["kind"] == "band"


def test_stale_open_segment_ends_at_last_read():
    h, now = H.History(None, 30), time.time()
    h.observe(now, [c("A", 100)], {"A"})
    s = h.segments(now - 200, now + 3600)[MAC]               # hodina bez cteni (AP offline)
    assert not s[0]["open"] and s[0]["end"] == now


def test_persistence_and_disabled(tmp_path):
    p, now = tmp_path / "h.sqlite", time.time()
    h = H.History(p, 30)
    h.observe(now, [c("A", 50)], {"A"})
    h.db.close()
    h = H.History(p, 30)
    h.observe(now + 30, [c("A", 80)], {"A"})
    assert len(h.segments(now - 100, now + 40)[MAC]) == 1    # navazalo po restartu
    off = H.History(p, 0)
    assert not off.enabled and off.segments(0, now) == {}


def test_demo_fill_last_segment_matches_current_ap():
    h, now = H.History(None, 30), time.time()
    H.demo_fill(h, now, ["A", "B"], [{"mac": MAC, "ap": "B", "ssid": "Home", "band": "5 GHz"}])
    s = h.segments(now - 86400, now)[MAC]
    assert s[-1]["ap"] == "B" and s[-1]["open"]
