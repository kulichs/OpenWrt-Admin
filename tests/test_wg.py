"""WireGuard na routeru (app/wg.py): cteni bez tajemstvi, novy peer (klic z routeru / vlozeny), zapnout/vypnout/smazat,
konfigurace klienta, senzory, UI v demu.

Skripty bezi v `sh` s falesnym `wg` a `uci`. Hlavni kontrola: soukromy klic a PSK se nedostanou nikam jinam nez do
jednoho radku vystupu, ktery aplikace hned vyjme.
"""
import base64
import ipaddress
import os
import subprocess

from app import wg
from conftest import hdr, main, text

T = lambda k, **kw: k + (" " + " ".join(f"{a}={b}" for a, b in sorted(kw.items())) if kw else "")  # noqa: E731
MSGS = {k: "WG_" + k.upper() for k in ("ok", "reverted", "keys", "no_wg", "live_failed")}
K = lambda n: base64.b64encode(n.encode().ljust(32, b"0")).decode()  # noqa: E731
PRIV, PSK = K("tajny-klic"), K("tajne-psk")


def model():
    return wg.build(wg.demo_text(wg.demo_model()))


def test_read_cmd_hides_secrets(tmp_path):
    """awk z READ_CMD prepise soukromy klic rozhrani i PSK uz na routeru; uci jen pres whitelist voleb."""
    dump = f"wg0\t{PRIV}\t{K('pub')}\t51820\toff\nwg0\t{K('peer')}\t{PSK}\t1.2.3.4:5\t10.7.0.2/32\t100\t1\t2\t25\n"
    awk = wg.READ_CMD.split("wg show all dump 2>/dev/null | ")[1].split("\n")[0]
    r = subprocess.run(["sh", "-c", awk], input=dump, capture_output=True, text=True)
    assert PRIV not in r.stdout and PSK not in r.stdout and K("pub") in r.stdout and K("peer") in r.stdout
    grep = wg.READ_CMD.split("uci -X -q show network | ")[1].split("\n")[0]
    uci = ("network.wg0=interface\nnetwork.wg0.proto='wireguard'\nnetwork.wg0.private_key='" + PRIV + "'\n"
           "network.cfg01=wireguard_wg0\nnetwork.cfg01.preshared_key='" + PSK + "'\nnetwork.cfg01.private_key='" + PRIV
           + "'\nnetwork.cfg01.public_key='" + K("peer") + "'\n")
    r = subprocess.run(["sh", "-c", grep], input=uci, capture_output=True, text=True)
    assert PRIV not in r.stdout and PSK not in r.stdout and "public_key" in r.stdout and "wireguard_wg0" in r.stdout


def test_build_anonymous_sections():
    """Peery zalozene v LuCI jsou anonymni sekce (uci -X: cfgXXXXXX), allowed_ips casto bez masky."""
    txt = wg.demo_text(wg.demo_model())
    txt = txt.replace("network.wgphone=", "network.cfg0a1b2c=").replace("network.wgphone.", "network.cfg0a1b2c.")
    txt = txt.replace("'10.7.0.2/32'", "'10.7.0.2'")
    m = wg.build(txt)
    phone = next(p for p in m["peers"] if p["name"] == "phone")
    assert phone["id"] == "cfg0a1b2c" and phone["allowed"] == ["10.7.0.2"] and phone["online"]
    assert str(wg.next_ip(m, "wg0")) == "10.7.0.5"
    assert "uci set network.cfg0a1b2c.disabled=1" in wg.toggle_script(phone, False, MSGS)[0]


def test_build_demo():
    m = model()
    assert m["installed"] and list(m["ifaces"]) == ["wg0"] and m["ifaces"]["wg0"]["up"]
    assert str(m["ifaces"]["wg0"]["net"]) == "10.7.0.0/24" and m["ifaces"]["wg0"]["endpoint"] == "vpn.example.org"
    st = {p["name"]: (p["online"], p["disabled"]) for p in m["peers"]}
    assert st == {"phone": (True, False), "laptop": (False, False), "tablet": (False, True)}
    assert str(wg.next_ip(m, "wg0")) == "10.7.0.5" and "wg0" not in m["lan_nets"]


def test_valid_key():
    assert wg.valid_key(K("x")) and not wg.valid_key("$(reboot)") and not wg.valid_key(K("x")[:-2] + "Z=")
    assert not wg.valid_key("A" * 44)


def test_check_add():
    m = model()
    form = {"iface": "wg0", "name": "pc", "mode": "qr", "tunnel": "split"}
    assert wg.check_add(m, form, T)[0] == []
    assert wg.check_add(m, {**form, "name": "phone"}, T)[0] == ["wg.err_dup name=phone"]
    assert wg.check_add(m, {**form, "name": "a;b"}, T)[0] == ["wg.err_name"]
    assert wg.check_add(m, {**form, "iface": "lan"}, T)[0] == ["wg.err_iface"]
    assert wg.check_add(m, {**form, "mode": "key", "pubkey": "nope"}, T)[0] == ["wg.err_key"]
    assert wg.check_add(m, {**form, "mode": "key", "pubkey": wg.DEMO_KEYS["phone"]}, T)[0] == ["wg.err_key_dup"]
    assert wg.check_add(m, {**form, "endpoint": "x y"}, T)[0] == ["wg.err_endpoint"]
    m["ifaces"]["wg0"]["endpoint"] = ""
    assert wg.check_add(m, form, T)[0] == ["wg.err_endpoint"]


def _box(tmp_path):
    b = tmp_path / "bin"
    b.mkdir()
    log = tmp_path / "log"
    (b / "wg").write_text(f'#!/bin/sh\necho "wg $*" >> {log}\ncase "$1" in genkey) echo {PRIV};; genpsk) echo {PSK};;\n'
                          f'pubkey) cat >/dev/null; echo {K("pub-z-priv")};; set) [ -f "$6" ] && cp "$6" {tmp_path}/psk-seen;;\nesac\n')
    (b / "uci").write_text(f'#!/bin/sh\n[ "$1" = -q ] && shift\necho "uci $*" >> {log}\n[ "$1" = add ] && echo cfgnew\n'
                           f'[ "$1" = get ] && echo {PSK}\nexit 0\n')
    for f in ("wg", "uci"):
        (b / f).chmod(0o755)
    env = {**os.environ, "PATH": f"{b}:{os.environ['PATH']}"}
    return lambda s: (subprocess.run(["sh", "-c", s], capture_output=True, text=True, env=env, timeout=30), log)


def test_add_qr_script(tmp_path):
    m = model()
    _, d = wg.check_add(m, {"iface": "wg0", "name": "pc", "mode": "qr", "tunnel": "split", "endpoint": "vpn.example.org"}, T)
    shown, script = wg.add_script(m, d, MSGS)
    assert PRIV not in "\n".join(shown) and "owa_endpoint" not in "\n".join(shown)   # endpoint beze zmeny
    run = _box(tmp_path)
    r, log = run(script)
    assert r.returncode == 0 and "WG_OK" in r.stdout, r.stdout + r.stderr
    logt = log.read_text()
    assert PRIV not in logt                                   # soukromy klic nejde do uci ani do wg set
    assert "uci set network.cfgnew.preshared_key=" + PSK in logt and "uci commit network" in logt
    assert "wg set wg0 peer " + K("pub-z-priv") in logt and (tmp_path / "psk-seen").read_text() == PSK
    clean, keys = wg.take_secret(r.stdout)
    assert keys == {"priv": PRIV, "psk": PSK, "pub": K("pub-z-priv")} and PRIV not in clean and PSK not in clean
    conf = wg.client_conf(m, d, keys, "<x>")
    assert f"PrivateKey = {PRIV}" in conf and "Endpoint = vpn.example.org:51820" in conf and "Address = 10.7.0.5/32" in conf
    assert "AllowedIPs = 10.7.0.0/24, 192.168.1.0/24" in conf and "DNS" not in conf
    svg = wg.qr_svg(conf)
    assert svg.startswith("<svg viewBox=") and "width=" not in svg.split(">")[0]   # jinak CSS QR orizne


def test_add_key_script(tmp_path):
    m = model()
    pub = K("klient")
    _, d = wg.check_add(m, {"iface": "wg0", "name": "pc", "mode": "key", "pubkey": pub, "tunnel": "full", "dns": "1",
                            "endpoint": "home.example.net"}, T)
    shown, script = wg.add_script(m, d, MSGS)
    assert "wg genkey" not in script and "uci set network.wg0.owa_endpoint=home.example.net" in shown
    r, log = _box(tmp_path)(script)
    clean, keys = wg.take_secret(r.stdout)
    assert keys["priv"] is None and keys["pub"] == pub and "genkey" not in log.read_text()
    conf = wg.client_conf(m, d, keys, "<x>")
    assert "PrivateKey = <x>" in conf and "AllowedIPs = 0.0.0.0/0, ::/0" in conf and "DNS = 10.7.0.1" in conf


def test_toggle_delete_scripts(tmp_path):
    m = model()
    tablet = next(p for p in m["peers"] if p["name"] == "tablet")
    shown, script = wg.toggle_script(tablet, True, MSGS)
    r, log = _box(tmp_path)(script)
    t = log.read_text()
    assert "uci set network.wgtablet.disabled=0" in t and f"wg set wg0 peer {tablet['pubkey']} preshared-key" in t
    assert (tmp_path / "psk-seen").read_text().strip() == PSK and "WG_OK" in r.stdout
    phone = next(p for p in m["peers"] if p["name"] == "phone")
    (tmp_path / "b").mkdir()
    r, log = _box(tmp_path / "b")(wg.toggle_script(phone, False, MSGS)[1])
    assert f"wg set wg0 peer {phone['pubkey']} remove" in log.read_text() and "uci set network.wgphone.disabled=1" in log.read_text()
    shown, script = wg.delete_script(phone, MSGS)
    assert shown[0] == "uci delete network.wgphone"


def test_port_open():
    fw = {"rules": [{"enabled": True, "target": "ACCEPT", "src": "wan", "dest": "", "proto": ["udp"], "dest_port": "51820"}],
          "wan_zone": "wan"}
    assert wg.port_open(fw, "51820") is True and wg.port_open(fw, "51821") is False and wg.port_open(None, "1") is None
    fwd = {"rules": [], "wan_zone": "wan", "redirects": [{"enabled": True, "target": "DNAT", "src": "wan", "proto": ["udp"],
           "src_dport": "51820", "dest_ip": "192.168.1.1", "dest_port": "51820", "name": "WireGuard"}]}
    assert wg.port_open(fwd, "51820") == {"to": "192.168.1.1:51820", "name": "WireGuard"}
    assert wg.port_open(fwd, "51821") is False
    fwd["redirects"][0]["proto"] = ["tcp"]
    assert wg.port_open(fwd, "51820") is False


def test_ha_entities():
    from app import stats
    e = {k: (v, a) for k, v, a in wg.ha_entities(model(), stats.slug)}
    assert e["sensor.openwrt_admin_wg_wg0_connected"][0] == 1
    assert e["binary_sensor.openwrt_admin_wg_wg0_phone"][0] == "on" and e["binary_sensor.openwrt_admin_wg_wg0_tablet"][0] == "off"


def _tok(r):
    return r.text.split('name="token" value="')[1].split('"')[0]


def test_ui_flow(client):
    page = client.get("/ap/Router/wg/body", headers=hdr(htmx=False)).text
    assert "phone" in page and 'value="wg_add"' in page
    r = client.post("/wg/preview", headers=hdr(), data={"op": "wg_add", "iface": "wg0", "name": "novy", "mode": "qr",
                                                         "tunnel": "split", "dns": "1"})
    assert "wg genkey" in r.text
    r = client.post("/services/apply", headers=hdr(), data={"token": _tok(r)})
    assert "<svg" in r.text and "PrivateKey = " in r.text and "novy.conf" in r.text
    peer = next(p for p in main.store.wg["peers"] if p["name"] == "novy")
    assert str(peer["allowed"]) and peer["pubkey"]
    r = client.post("/wg/preview", headers=hdr(), data={"op": "wg_del", "id": peer["id"]})
    client.post("/services/apply", headers=hdr(), data={"token": _tok(r)})
    assert all(p["name"] != "novy" for p in main.store.wg["peers"])
    r = client.post("/wg/preview", headers=hdr("reader"), data={"op": "wg_del", "id": "wgphone"})
    assert "token" not in r.text and "wg_add" not in client.get("/ap/Router/wg/body", headers=hdr("reader", htmx=False)).text
    assert "Neplatný veřejný klíč" in text(client.post("/wg/preview", headers=hdr(), data={
        "op": "wg_add", "iface": "wg0", "name": "x", "mode": "key", "pubkey": "$(reboot)", "tunnel": "split"}).text)
    assert ipaddress.ip_address("10.7.0.1")


# ---------------------------------------------------------------- rozhrani: nastaveni a zalozeni

FW = {"zones": [{"id": "cfglan", "name": "lan", "networks": ["lan"]}, {"id": "cfgwan", "name": "wan", "networks": ["wan"]}],
      "wan_zone": "wan", "rules": [], "redirects": []}


def test_check_iface_create():
    m = model()
    f = {"iface": "wg1", "address": "10.8.0.1/24", "port": "51821", "zone": "lan", "open": "1"}
    errs, warns, d = wg.check_iface(m, FW, f, T, True)
    assert errs == [] and d["open"] and d["zone"] == "lan" and d["lan_zone"] == "cfglan"
    bad = lambda **kw: wg.check_iface(m, FW, {**f, **kw}, T, True)[0]  # noqa: E731
    assert bad(iface="lan") == ["wg.err_iname"] and bad(iface="wg0") == ["wg.err_iexists iface=wg0"]
    assert bad(iface="a;b") == ["wg.err_iname"]
    assert bad(address="10.8.0.0/24") == ["wg.err_addr"] and bad(address="8.8.8.1/24") == ["wg.err_addr"]
    assert bad(address="$(reboot)") == ["wg.err_addr"]
    assert bad(address="192.168.1.9/24")[0].startswith("wg.err_overlap") and bad(address="10.7.0.9/24")[0].startswith("wg.err_overlap")
    assert bad(port="51820") == ["wg.err_port_used port=51820"] and bad(port="70000") == ["wg.err_port"]
    assert bad(zone="") == ["msg.bad_request"] and bad(endpoint="a b") == ["wg.err_endpoint"]
    assert wg.check_iface(m, {**FW, "zones": FW["zones"][1:]}, f, T, True)[0] == ["wg.err_no_lan"]
    m["installed"] = False
    assert wg.check_iface(m, FW, f, T, True)[0] == ["wg.err_no_wg"]


def test_iface_cmds_create_shell(tmp_path):
    """Zalozeni: klic vygeneruje router do promenne, do uci jde jako "$K" – ve vystupu ani v nahledu neni."""
    m = model()
    _, _, d = wg.check_iface(m, FW, {"iface": "wg1", "address": "10.8.0.1/24", "port": "51821", "zone": "own",
                                     "open": "1", "endpoint": "vpn.example.org"}, T, True)
    net, fwc = wg.iface_cmds(d)
    assert PRIV not in " ".join(net + fwc) and 'uci set network.wg1.private_key="$K"' in net
    assert "uci set firewall.owa_wgz_wg1.name=vpn" in fwc and "uci set firewall.owa_wgf_wg1_wan.dest=wan" in fwc
    assert "uci set firewall.owa_wg_wg1.dest_port=51821" in fwc
    assert wg.iface_reload(d, True) == ["/etc/init.d/network reload", "/etc/init.d/firewall reload"]
    r, log = _box(tmp_path)(" && ".join(net + fwc) + " && echo DONE")
    assert "DONE" in r.stdout and PRIV not in r.stdout + r.stderr
    assert f"uci set network.wg1.private_key={PRIV}" in log.read_text()      # klic dosel do uci (falesne uci ho zapsalo)


def test_iface_genkey_fail(tmp_path):
    m = model()
    _, _, d = wg.check_iface(m, FW, {"iface": "wg1", "address": "10.8.0.1/24", "port": "51821", "zone": "lan"}, T, True)
    net, _ = wg.iface_cmds(d)
    run = _box(tmp_path)
    (tmp_path / "bin" / "wg").write_text("#!/bin/sh\nexit 1\n")
    r, log = run(" && ".join(net) + " && echo DONE")
    assert "DONE" not in r.stdout and not log.exists()        # bez klice se nic nezapise


def test_check_iface_edit():
    m = model()
    own = {**FW, "zones": [*FW["zones"], {"id": "z", "name": "vpn", "networks": ["wg0"]}],
           "rules": [{"id": "owa_wg_wg0", "name": "Allow-WireGuard-wg0", "enabled": True, "target": "ACCEPT", "src": "wan",
                      "dest": "", "proto": ["udp"], "dest_port": "51820"}]}
    f = {"iface": "wg0", "address": "10.7.0.1/24", "port": "51820", "endpoint": "vpn.example.org"}
    assert wg.check_iface(m, own, f, T, False)[0] == ["msg.no_change"]
    errs, warns, d = wg.check_iface(m, own, {**f, "port": "51900"}, T, False)
    net, fwc = wg.iface_cmds(d)
    assert net == ["uci set network.wg0.listen_port=51900"] and fwc == ["uci set firewall.owa_wg_wg0.dest_port=51900"]
    assert wg.iface_reload(d, True) == ["ifup wg0", "/etc/init.d/firewall reload"] and "wg.w_reconnect iface=wg0" in warns
    errs, warns, d = wg.check_iface(m, own, {**f, "address": "10.9.0.1/24"}, T, False)
    assert wg.iface_cmds(d)[0] == ["uci -q delete network.wg0.addresses", "uci add_list network.wg0.addresses=10.9.0.1/24"]
    assert any(w.startswith("wg.w_peers_out") and "phone" in w for w in warns)
    errs, warns, d = wg.check_iface(m, own, {**f, "endpoint": ""}, T, False)
    assert wg.iface_cmds(d) == (["uci -q delete network.wg0.owa_endpoint"], []) and wg.iface_reload(d, False) == []
    # bez zony: prirazeni do lan
    errs, warns, d = wg.check_iface(m, FW, {**f, "zone": "lan"}, T, False)
    assert wg.iface_cmds(d)[1] == ["uci add_list firewall.cfglan.network=wg0"]


def test_ui_iface(client):
    saved = dict(main.store.wg_demo)
    try:
        main.store.wg_demo.clear()
        main.store.wg = None
        page = client.get("/ap/Router/wg/body", headers=hdr(htmx=False)).text
        assert 'value="wg_iface_add"' in page and 'value="wg0"' in page and "10.7.0.1/24" in page
        r = client.post("/wg/preview", headers=hdr(), data={"op": "wg_iface_add", "iface": "wg0", "address": "10.7.0.1/24",
                                                            "port": "51830", "zone": "lan", "open": "1"})
        assert "wg genkey" in r.text and "owa_wg_wg0" in r.text
        r = client.post("/services/apply", headers=hdr(), data={"token": _tok(r)})
        assert r.status_code == 200 and "wg0" in main.store.wg["ifaces"]
        assert "wg_iface" not in client.get("/ap/Router/wg/body", headers=hdr("reader", htmx=False)).text
        r = client.post("/wg/preview", headers=hdr("reader"), data={"op": "wg_iface_add", "iface": "wg1",
                                                                     "address": "10.8.0.1/24", "port": "1", "zone": "lan"})
        assert "token" not in r.text
    finally:
        main.store.wg_demo.clear()
        main.store.wg_demo.update(saved)
        main.store.wg = None
