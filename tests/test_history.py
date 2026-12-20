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


# ---------------------------------------------------------------- kabel, sit, nezname zarizeni (0.39.0)

def w(ap, port, **kw):
    return {"mac": MAC, "ap": ap, "ifname": port, "kind": "wired", "connected": None, **kw}


def test_wired_hold_move_and_net():
    h, now = H.History(None, 30), time.time()
    h.observe(now, [w("SW", "3", ip="")], {"SW"})                       # IP zatim neznama
    h.observe(now + 30, [w("SW", "3", ip="192.168.10.5", net="iot", vlan=10)], {"SW"})
    h.observe(now + 300, [], {"SW"})                                   # switch MAC zapomnel – jeste neni odpojeno
    h.observe(now + 330, [w("SW", "3")], {"SW"})                       # zase videt -> stejny usek
    s = h.segments(now - 10, now + 340)[MAC]
    assert len(s) == 1 and s[0]["kind"] == "wired" and s[0]["port"] == "3"
    assert (s[0]["net"], s[0]["vlan"], s[0]["ip"]) == ("iot", 10, "192.168.10.5")   # doplneno pozdeji
    h.observe(now + 360, [w("SW", "5")], {"SW"})                       # prepojeno na jiny port
    h.observe(now + 390, [w("SW", "5")], {"SW"})
    h.observe(now + 390 + H.WIRED_HOLD + 1, [], {"SW"})                # dlouho nevideno -> odpojeno
    s = h.segments(now - 10, now + 2000)[MAC]
    assert [x["port"] for x in s] == ["3", "5"] and not s[-1]["open"]
    kinds = [e["kind"] for e in reversed(H.events(s))]
    assert kinds == ["connect", "move", "disconnect"]
    assert H.summary(s, now - 10, now + 2000)["roams"] == 0             # kabel neni roaming
    assert h.first_seen([MAC]) == {MAC: now}


def test_wifi_segment_keeps_networks():
    h, now = H.History(None, 30), time.time()
    h.observe(now, [{**c("A", 10), "ssid_net": "guest", "net": "guest", "vlan": 30, "ip": "192.168.30.9"}], {"A"})
    x = h.segments(now - 100, now + 10)[MAC][0]
    assert (x["kind"], x["ssid_net"], x["net"], x["vlan"]) == ("wifi", "guest", "guest", 30)


def test_old_database_is_migrated(tmp_path):
    import sqlite3
    p, now = tmp_path / "old.sqlite", time.time()
    db = sqlite3.connect(p)                                            # schema pred 0.39.0 (bez kind/net/…)
    db.executescript("CREATE TABLE seg (id INTEGER PRIMARY KEY, mac TEXT NOT NULL, ap TEXT NOT NULL, ifname TEXT,"
                     " ssid TEXT, band TEXT, start REAL NOT NULL, last REAL NOT NULL, end REAL, sig_first INTEGER,"
                     " sig_last INTEGER, sig_min INTEGER, sig_max INTEGER);")
    db.execute("INSERT INTO seg (mac, ap, ifname, ssid, band, start, last) VALUES (?,?,?,?,?,?,?)",
               (MAC, "A", "w0", "Home", "5 GHz", now - 50, now))
    db.commit()
    db.close()
    h = H.History(p, 30)
    x = h.segments(now - 100, now + 1)[MAC][0]
    assert x["kind"] == "wifi" and x["net"] == "" and x["vlan"] is None
    h.observe(now + 30, [w("SW", "1", net="lan")], {"SW", "A"})
    assert h.segments(now - 100, now + 31)[MAC][-1]["kind"] == "wired"


def test_hist_obs_wifi_wired_router_arp():
    """Store.hist_obs bez zarizeni: Wi-Fi, port switche, jen ARP routeru, sit podle IP routeru."""
    from types import SimpleNamespace as NS

    from app import main
    from app.collector import APState
    router = APState(name="GW", host="192.168.1.1", kind="router", online=True)
    router.interfaces = [{"name": "lan", "ipv4": "192.168.1.1/24", "device": "br-lan", "vlan": None, "wan": False},
                         {"name": "cams", "ipv4": "192.168.50.1/24", "device": "br-lan.50", "vlan": 50, "wan": False}]
    ap = APState(name="AP1", host="192.168.1.2", online=True, mac="02:aa:00:00:00:02")
    ap.clients = [{"mac": "02:aa:00:00:00:10", "ap": "AP1", "ifname": "w0", "ssid": "Cams", "network": "cams",
                   "band": "2,4 GHz", "signal": -60, "connected": 100}]
    sw = APState(name="SW1", host="192.168.1.5", kind="switch", online=True, mac="02:aa:00:00:00:05")
    router.arp = {"192.168.1.2": ap.mac, "192.168.50.10": "02:aa:00:00:00:10", "192.168.1.20": "02:aa:00:00:00:20",
                  "192.168.1.30": "02:aa:00:00:00:30", "192.168.1.40": "02:aa:00:00:00:40"}
    wired = {"by_ap": {"SW1": [{"mac": "02:aa:00:00:00:20", "port": "4"},
                               {"mac": "02:aa:00:00:00:99", "port": "6", "stale": 1.0}]},   # stara, router ji nezna
             "ap_macs": {ap.mac, sw.mac}}
    info = {"02:aa:00:00:00:10": {"ip": "192.168.50.10"}, "02:aa:00:00:00:20": {"ip": "192.168.1.20"},
            "02:aa:00:00:00:30": {"ip": "192.168.1.30"}, "02:aa:00:00:00:40": {"ip": "192.168.1.40"}}
    st = NS(router=router, aps=[ap], switches=[sw], wired_state=wired, info=info, WIFI_MEMORY=86400, WIFI_CABLE_GAP=600,
            hist_wifi_seen={"02:aa:00:00:00:40": time.time() - 60})   # byl na Wi-Fi AP, ktere je ted offline
    obs, online = main.Store.hist_obs(st)
    by = {o["mac"]: o for o in obs}
    assert online == {"AP1", "SW1", "GW"}
    assert by["02:aa:00:00:00:10"]["kind"] == "wifi" and by["02:aa:00:00:00:10"]["net"] == "cams"
    assert by["02:aa:00:00:00:10"]["vlan"] == 50 and by["02:aa:00:00:00:10"]["ssid_net"] == "cams"
    assert (by["02:aa:00:00:00:20"]["ap"], by["02:aa:00:00:00:20"]["ifname"]) == ("SW1", "4")
    assert by["02:aa:00:00:00:30"]["ap"] == "GW" and by["02:aa:00:00:00:30"]["ifname"] == ""   # jen v ARP routeru
    assert by["02:aa:00:00:00:30"]["net"] == "lan" and by["02:aa:00:00:00:30"]["vlan"] is None
    assert "02:aa:00:00:00:40" not in by and "02:aa:00:00:00:99" not in by and ap.mac not in by


def test_unknown_filter_page(client):
    from conftest import hdr
    r = client.get("/history?show=unknown", headers=hdr(htmx=False))
    assert r.status_code == 200
    assert "02:00:00:00:50:01" in r.text and "guest · VLAN 30" in r.text     # navsteva na Wi-Fi pro hosty
    assert "Switch-Core · port 7" in r.text                                  # navsteva na portu switche
    assert ">NAS<" not in r.text and ">Home Assistant<" not in r.text        # jmeno z HA = zname
    r = client.get("/history?show=wired", headers=hdr(htmx=False))
    assert ">NAS<" in r.text and 'class="wired' in r.text
    r = client.get("/history?mac=02:00:00:00:50:02", headers=hdr(htmx=False))
    assert "ev-connect" in r.text and "192.168.1.177" in r.text


# ---------------------------------------------------------------- opravy 0.40.0: Wi-Fi na switchi, port k AP

def test_weak_cable_keeps_deeper_place():
    """MAC videna jen na portu k jinemu AP (nebo jen v ARP) prodlouzi usek na hlubsim portu, neprepoji ho."""
    h, now = H.History(None, 30), time.time()
    h.observe(now, [w("AP1", "3")], {"AP1", "SW"})
    h.observe(now + 30, [w("SW", "2", weak=True)], {"AP1", "SW"})       # AP1 MAC zapomnel, switch nad nim ne
    h.observe(now + 60, [w("GW", "", weak=True)], {"AP1", "SW", "GW"})  # uz jen ARP routeru
    h.observe(now + 90, [w("AP1", "3")], {"AP1", "SW", "GW"})
    s = h.segments(now - 10, now + 100)[MAC]
    assert len(s) == 1 and s[0]["ap"] == "AP1" and s[0]["port"] == "3" and s[0]["end"] == now + 100
    h2 = H.History(None, 30)                                            # bez otevreneho useku se zapise normalne
    h2.observe(now, [w("SW", "2", weak=True)], {"SW"})
    assert h2.segments(now - 10, now + 10)[MAC][0]["ap"] == "SW"


def test_hist_obs_wifi_gap_and_trunk_port():
    from types import SimpleNamespace as NS

    from app import main
    from app.collector import APState
    router = APState(name="GW", host="192.168.1.1", kind="router", online=True, mac="02:bb:00:00:00:01")
    router.interfaces = [{"name": "lan", "ipv4": "192.168.1.1/24", "device": "br-lan", "vlan": None, "wan": False}]
    ap = APState(name="AP1", host="192.168.1.2", online=True, mac="02:bb:00:00:00:02")
    sw = APState(name="SW1", host="192.168.1.5", kind="switch", online=True, mac="02:bb:00:00:00:05")
    sw.arp = {"192.168.1.1": router.mac}
    phone, cam, pc = "02:bb:00:00:00:10", "02:bb:00:00:00:20", "02:bb:00:00:00:30"
    sw.arl = {"sw:24": [router.mac], "sw:2": [ap.mac, phone, cam], "sw:7": [pc]}   # port 2 vede k AP1
    wired = {"by_ap": {"SW1": [{"mac": phone, "port": "2"}, {"mac": cam, "port": "2"}, {"mac": pc, "port": "7"}]},
             "ap_macs": {ap.mac, sw.mac}}
    st = NS(router=router, aps=[ap], switches=[sw], wired_state=wired, info={}, WIFI_MEMORY=86400,
            WIFI_CABLE_GAP=600, hist_wifi_seen={phone: time.time() - 60})          # telefon pred minutou na Wi-Fi
    by = {o["mac"]: o for o in main.Store.hist_obs(st)[0]}
    assert phone not in by                                                       # neni to kabel na switchi
    assert by[cam].get("weak") and not by[pc].get("weak")                        # port k AP1 = jen prodlouzit


def test_unknown_page_one_net_label(client):
    from conftest import hdr
    r = client.get("/history?show=unknown", headers=hdr(htmx=False))
    import re
    row = re.sub(r"<svg.*?</svg>", "", r.text.split("02:00:00:00:50:01", 1)[1].split("</tr>", 1)[0], flags=re.S)
    assert row.count("guest · VLAN 30") == 1                                     # Wi-Fi na dvou AP, sit jednou
