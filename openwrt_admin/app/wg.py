"""WireGuard na routeru: prehled peeru (handshake, prenos), novy peer (klic z routeru + QR, nebo vlozeny verejny klic
klienta), zapnout/vypnout, smazat; senzory do HA.

Tajemstvi:
- Ctení NIKDY neprenasi soukrome klice ani PSK: `uci show network` jen pres whitelist voleb (bez private_key /
  preshared_key) a ve `wg show all dump` se pole s klicem a PSK prepisuji na "-" uz na routeru.
- Novy peer s QR: klic a PSK vygeneruje router (`wg genkey` / `wg genpsk`) a vrati je jednou ve vystupu; aplikace je
  vyjme z vystupu, ukaze konfiguraci + QR a nikam je neuklada (ani do logu, syslog dostane jen shrnuti).
- Vlozeny verejny klic: soukromy klic klienta router ani aplikace nikdy nevidi.

Zmeny bez restartu rozhrani: uci (trvale) + `wg set` (hned v behu), takze ostatni pripojeni peeri nevypadnou.
"""
from __future__ import annotations

import base64
import binascii
import ipaddress
import re
import shlex
import time

from . import dhcp as dhcpmod
from . import proxy as pxmod

KEY_RE = re.compile(r"^[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=$")     # 32 B v base64
IFACE_RE = re.compile(r"^[A-Za-z0-9_]{1,15}$")
SID_RE = re.compile(r"^[A-Za-z0-9_]{1,40}$")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,31}$")
HOST_RE = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")
ONLINE_S = 180          # handshake mladsi nez 3 min = pripojeny (WireGuard dela handshake nejpozdeji po 2 min provozu)
MARK = "@@OWAWG@@"

_OPTS = "proto|addresses|listen_port|public_key|description|allowed_ips|disabled|route_allowed_ips|" \
        "persistent_keepalive|endpoint_host|endpoint_port|owa_endpoint"
READ_CMD = (
    "echo @@wg; command -v wg >/dev/null 2>&1 && echo yes\n"
    "echo @@proto; [ -f /lib/netifd/proto/wireguard.sh ] && echo yes\n"
    # soukromy klic rozhrani (pole 2) a PSK peeru (pole 3) se prepisi uz na routeru
    "echo @@dump; wg show all dump 2>/dev/null | awk -F'\\t' 'BEGIN{OFS=\"\\t\"} NF==5{$2=\"-\"} NF==9{$3=\"-\"} {print}'\n"
    f"echo @@uci; uci -X -q show network | grep -E '^network\\.[A-Za-z0-9_]+(=(interface|wireguard_[A-Za-z0-9_]+)|\\.({_OPTS})=)'\n"
    "echo @@now; date +%s\n"
    "echo @@net; uci -q show network | grep -E '^network\\.[A-Za-z0-9_]+(=interface|\\.(proto|ipaddr|netmask|device)=)'\n"
    "echo @@end\n"
)


def q(v) -> str:
    return shlex.quote(str(v))


def _sections(text: str) -> dict[str, list[str]]:
    sec: dict[str, list[str]] = {}
    cur = None
    for line in (text or "").splitlines():
        if re.fullmatch(r"@@[a-z0-9]+", line.strip()):
            cur = line.strip()[2:]
            sec.setdefault(cur, [])
        elif cur:
            sec[cur].append(line)
    return sec


def _list(v) -> list[str]:
    if isinstance(v, list):
        return [str(x) for x in v]
    return str(v).split() if v else []


def valid_key(k: str) -> bool:
    if not KEY_RE.match(k or ""):
        return False
    try:
        return len(base64.b64decode(k, validate=True)) == 32
    except (binascii.Error, ValueError):
        return False


def build(text: str) -> dict:
    sec = _sections(text)
    uci = dhcpmod.parse_uci("\n".join(sec.get("uci", [])), "network")
    now = int("".join(sec.get("now", [])).strip() or time.time())
    live_if: dict[str, dict] = {}
    live_peer: dict[tuple[str, str], dict] = {}
    for line in sec.get("dump", []):
        f = line.split("\t")
        if len(f) == 5:
            live_if[f[0]] = {"pubkey": f[2], "port": f[3]}
        elif len(f) == 9:
            hs = int(f[5]) if f[5].isdigit() else 0
            live_peer[(f[0], f[1])] = {"endpoint": "" if f[3] == "(none)" else f[3], "handshake": hs,
                                       "ago": (now - hs) if hs else None, "rx": int(f[6] or 0), "tx": int(f[7] or 0)}
    ifaces: dict[str, dict] = {}
    for sid, o in uci.items():
        if o.get("_type") == "interface" and dhcpmod._first(o.get("proto")) == "wireguard" and IFACE_RE.match(sid):
            addrs = _list(o.get("addresses"))
            net = ip = None
            for a in addrs:
                try:
                    i = ipaddress.ip_interface(a)
                except ValueError:
                    continue
                if i.version == 4:
                    net, ip = i.network, i.ip
                    break
            ifaces[sid] = {"name": sid, "addresses": addrs, "net": net, "ip": ip,
                           "addr4": next((x for x in addrs if _v4if(x)), ""),
                           "port": dhcpmod._first(o.get("listen_port")) or live_if.get(sid, {}).get("port", ""),
                           "pubkey": live_if.get(sid, {}).get("pubkey", ""), "up": sid in live_if,
                           "endpoint": dhcpmod._first(o.get("owa_endpoint"))}
    peers = []
    for sid, o in sorted(uci.items(), key=lambda kv: kv[1]["_order"]):
        t = o.get("_type", "")
        if not t.startswith("wireguard_") or t[10:] not in ifaces or not SID_RE.match(sid):
            continue
        iface = t[10:]
        pub = dhcpmod._first(o.get("public_key"))
        live = live_peer.get((iface, pub))
        p = {"id": sid, "iface": iface, "name": dhcpmod._first(o.get("description")) or sid, "pubkey": pub,
             "allowed": _list(o.get("allowed_ips")), "disabled": str(o.get("disabled", "0")) == "1",
             "keepalive": dhcpmod._first(o.get("persistent_keepalive")), "live": live,
             "online": bool(live and live["ago"] is not None and live["ago"] < ONLINE_S)}
        peers.append(p)
    nets = dhcpmod.networks(dhcpmod.parse_uci("\n".join(sec.get("net", [])), "network"))
    return {"ts": time.time(), "installed": "yes" in " ".join(sec.get("wg", [])),
            "proto_ok": "yes" in " ".join(sec.get("proto", [])), "ifaces": ifaces, "peers": peers,
            "nets": {k: str(v["net"]) for k, v in nets.items()}, "uci_ifaces": sorted(nets_all(uci)),
            "lan_nets": {k: v for k, v in pxmod.internal_nets(nets).items() if k not in ifaces},
            "error": "" if "end" in sec else "incomplete"}


# ---------------------------------------------------------------- novy peer

def used_ips(model: dict, iface: str) -> set[ipaddress.IPv4Address]:
    used = set()
    for p in model["peers"]:
        if p["iface"] != iface:
            continue
        for a in p["allowed"]:
            try:
                n = ipaddress.ip_network(a, strict=False)
            except ValueError:
                continue
            if n.version == 4 and n.num_addresses <= 256:
                used.update(n.hosts() if n.num_addresses > 1 else [n.network_address])
    return used


def next_ip(model: dict, iface: str):
    i = model["ifaces"].get(iface) or {}
    net, me = i.get("net"), i.get("ip")
    if not net:
        return None
    used = used_ips(model, iface) | {me}
    return next((h for h in net.hosts() if h not in used), None)


def check_add(model: dict, form: dict, t) -> tuple[list[str], dict | None]:
    errs = []
    if not model.get("installed"):
        return [t("wg.err_no_wg")], None
    iface = form.get("iface", "")
    i = model["ifaces"].get(iface)
    if not i:
        return [t("wg.err_iface")], None
    name = (form.get("name") or "").strip()
    if not NAME_RE.match(name):
        errs.append(t("wg.err_name"))
    elif any(p["iface"] == iface and p["name"].lower() == name.lower() for p in model["peers"]):
        errs.append(t("wg.err_dup", name=name))
    endpoint = (form.get("endpoint") or i.get("endpoint") or "").strip().lower()
    if not endpoint or not (HOST_RE.match(endpoint) or _is_ip(endpoint)):
        errs.append(t("wg.err_endpoint"))
    mode = form.get("mode", "qr")
    pub = (form.get("pubkey") or "").strip()
    if mode == "key":
        if not valid_key(pub):
            errs.append(t("wg.err_key"))
        elif any(p["pubkey"] == pub for p in model["peers"]):
            errs.append(t("wg.err_key_dup"))
    elif mode != "qr":
        errs.append(t("msg.bad_request"))
    tunnel = form.get("tunnel", "split")
    if tunnel not in ("split", "full"):
        errs.append(t("msg.bad_request"))
    ip = next_ip(model, iface)
    if not ip:
        errs.append(t("wg.err_full", net=str(i.get("net") or "?")))
    if not i.get("pubkey"):
        errs.append(t("wg.err_down", iface=iface))
    if errs:
        return errs, None
    return [], {"iface": iface, "name": name, "endpoint": endpoint, "mode": mode, "pubkey": pub, "tunnel": tunnel,
                "dns": form.get("dns") == "1", "ip": str(ip)}


def _is_ip(s: str) -> bool:
    try:
        ipaddress.ip_address(s)
        return True
    except ValueError:
        return False


def add_script(model: dict, d: dict, msgs: dict[str, str]) -> tuple[list[str], str]:
    """(prikazy k nahledu, skript pro router). Klic (QR) a PSK vznikaji na routeru, ven jdou jen v radku MARK."""
    iface = d["iface"]
    assert IFACE_RE.match(iface) and NAME_RE.match(d["name"])
    ip = f"{d['ip']}/32"
    if d["mode"] == "qr":
        keyline = 'PRIV=$(wg genkey) && PUB=$(printf %s "$PRIV" | wg pubkey) || ' + _fail(msgs["keys"])
        shown_key = 'PRIV=$(wg genkey); PUB=$(printf %s "$PRIV" | wg pubkey)'
        out = "$PRIV"
    else:
        assert valid_key(d["pubkey"])
        keyline = shown_key = f"PUB={q(d['pubkey'])}"
        out = "-"
    uci = [f"S=$(uci add network wireguard_{iface})",
           f"uci set network.$S.description={q(d['name'])}",
           'uci set network.$S.public_key="$PUB"',
           'uci set network.$S.preshared_key="$PSK"',
           f"uci add_list network.$S.allowed_ips={q(ip)}",
           "uci set network.$S.route_allowed_ips=1",
           "uci set network.$S.persistent_keepalive=25"]
    if d["endpoint"] != (model["ifaces"][iface].get("endpoint") or ""):
        uci.append(f"uci set network.{iface}.owa_endpoint={q(d['endpoint'])}")
    uci.append("uci commit network")
    live = f'wg set {iface} peer "$PUB" preshared-key "$F" allowed-ips {ip} persistent-keepalive 25'
    shown = [shown_key, "PSK=$(wg genpsk)", *uci, live.replace('"$F"', "<PSK>")]
    script = "\n".join([
        "umask 077",
        f"command -v wg >/dev/null 2>&1 || {_fail(msgs['no_wg'])}",
        keyline,
        f"PSK=$(wg genpsk) || {_fail(msgs['keys'])}",
        "{ " + " && ".join(uci) + "; } || { uci revert network; " + _fail(msgs["reverted"]) + "; }",
        'F=/tmp/owa-wg-psk.$$; printf %s "$PSK" > "$F"',
        f'{live}; R=$?; rm -f "$F"',
        f"[ $R -eq 0 ] || echo {q(msgs['live_failed'])}",
        f'echo "{MARK}{out}{MARK}$PSK{MARK}$PUB{MARK}"',
        f"echo {q(msgs['ok'])}",
    ])
    return shown, script


def _fail(msg: str) -> str:
    return f"{{ echo {q(msg)}; exit 1; }}"


def take_secret(output: str) -> tuple[str, dict | None]:
    """Vyjme z vystupu radek s klici (jen jednou zobrazit, nikam neukladat). -> (vystup bez tajemstvi, klice)."""
    m = re.search(re.escape(MARK) + r"([A-Za-z0-9+/=-]+)" + re.escape(MARK) + r"([A-Za-z0-9+/=]+)" + re.escape(MARK)
                  + r"([A-Za-z0-9+/=]+)" + re.escape(MARK), output or "")
    clean = re.sub(re.escape(MARK) + r"[^\n]*", "", output or "").strip()
    if not m:
        return clean, None
    return clean, {"priv": None if m.group(1) == "-" else m.group(1), "psk": m.group(2), "pub": m.group(3)}


def client_conf(model: dict, d: dict, keys: dict, placeholder: str) -> str:
    i = model["ifaces"][d["iface"]]
    if d["tunnel"] == "full":
        allowed = "0.0.0.0/0, ::/0"
    else:
        nets = [str(i["net"])] + [str(v["net"]) for v in model.get("lan_nets", {}).values()]
        allowed = ", ".join(dict.fromkeys(nets))
    lines = ["[Interface]", f"PrivateKey = {keys.get('priv') or placeholder}", f"Address = {d['ip']}/32"]
    if d["dns"] and i.get("ip"):
        lines.append(f"DNS = {i['ip']}")
    lines += ["", "[Peer]", f"PublicKey = {i['pubkey']}", f"PresharedKey = {keys['psk']}",
              f"Endpoint = {_host(d['endpoint'])}:{i['port'] or 51820}", f"AllowedIPs = {allowed}",
              "PersistentKeepalive = 25"]
    return "\n".join(lines) + "\n"


def _host(h: str) -> str:
    return f"[{h}]" if ":" in h else h


def qr_svg(text: str) -> str:
    import segno
    # viewBox bez width/height: CSS ho zmensi/zvetsi cely (s width/height by CSS obrazek orizlo); okraj 4 moduly dle normy
    return segno.make(text, error="m").svg_inline(border=4, omitsize=True, dark="#000", light="#fff")


# ---------------------------------------------------------------- zapnout / vypnout / smazat

def toggle_script(peer: dict, on: bool, msgs: dict[str, str]) -> tuple[list[str], str]:
    assert SID_RE.match(peer["id"]) and IFACE_RE.match(peer["iface"]) and valid_key(peer["pubkey"])
    s, i, pub = peer["id"], peer["iface"], q(peer["pubkey"])
    uci_cmd = f"uci set network.{s}.disabled=0" if on else f"uci set network.{s}.disabled=1"
    if on:
        allowed = ",".join(a for a in peer["allowed"] if _valid_net(a))
        live = [f"F=/tmp/owa-wg-psk.$$; uci -q get network.{s}.preshared_key > \"$F\"",
                f"wg set {i} peer {pub} preshared-key \"$F\"" + (f" allowed-ips {q(allowed)}" if allowed else "")
                + (f" persistent-keepalive {int(peer['keepalive'])}" if str(peer.get('keepalive') or '').isdigit() else "")
                + "; R=$?; rm -f \"$F\""]
    else:
        live = [f"wg set {i} peer {pub} remove; R=$?"]
    shown = [uci_cmd, "uci commit network", live[-1].split(";")[0]]
    script = "\n".join(["umask 077", f"{{ {uci_cmd} && uci commit network; }} || {{ uci revert network; {_fail(msgs['reverted'])}; }}",
                        *live, f"[ $R -eq 0 ] || echo {q(msgs['live_failed'])}", f"echo {q(msgs['ok'])}"])
    return shown, script


def delete_script(peer: dict, msgs: dict[str, str]) -> tuple[list[str], str]:
    assert SID_RE.match(peer["id"]) and IFACE_RE.match(peer["iface"]) and valid_key(peer["pubkey"])
    s, i, pub = peer["id"], peer["iface"], q(peer["pubkey"])
    shown = [f"uci delete network.{s}", "uci commit network", f"wg set {i} peer {pub} remove"]
    script = "\n".join([f"{{ uci delete network.{s} && uci commit network; }} || {{ uci revert network; {_fail(msgs['reverted'])}; }}",
                        f"wg set {i} peer {pub} remove 2>/dev/null; true", f"echo {q(msgs['ok'])}"])
    return shown, script


def _valid_net(a: str) -> bool:
    try:
        ipaddress.ip_network(a, strict=False)
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------- firewall

def port_open(fw: dict | None, port: str) -> bool | dict | None:
    """Je UDP port WireGuardu povoleny z WAN? None = nevime (firewall nenacteny), True = pravidlo, dict = presmerovani
    (DNAT) z WAN na port WireGuardu – {"to": "ip:port", "name"}; jestli ip je router, z firewallu nepoznáme."""
    if not fw or not (fw.get("rules") or fw.get("redirects")) or not str(port).isdigit():
        return None
    from .firewall import port_in
    wan = {fw.get("wan_zone"), *(fw.get("wan_zones") or [])}
    for rd in fw.get("redirects") or []:
        if rd["enabled"] and rd["target"] == "DNAT" and rd["src"] in wan and ("udp" in rd["proto"] or "all" in rd["proto"]) \
                and rd["dest_port"] and port_in(int(port), rd["dest_port"]):
            return {"to": f"{rd['dest_ip'] or 'router'}:{port}", "name": rd["name"]}
    for r in fw["rules"]:
        if r["enabled"] and r["target"] == "ACCEPT" and r["src"] in wan and not r["dest"] \
                and (not r["proto"] or "udp" in r["proto"] or "all" in r["proto"]) \
                and (not r["dest_port"] or port_in(int(port), r["dest_port"])):
            return True
    return False


# ---------------------------------------------------------------- rozhrani (nastaveni / zalozeni)

ZNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,10}$")      # jmeno rozhrani i zony (zona max 11 znaku)
RESERVED = {"loopback", "lan", "wan", "wan6", "globals"}
INSTALL = "apk update && apk add luci-proto-wireguard"       # stahne i wireguard-tools a kmod-wireguard


def nets_all(uci: dict) -> set[str]:
    return {sid for sid, o in uci.items() if o.get("_type") == "interface"}


def zone_of(fw: dict | None, iface: str) -> dict | None:
    """Zona firewallu, ve ktere je rozhrani (prvni – stejne jako fw4)."""
    return next((z for z in (fw or {}).get("zones", []) if iface in z["networks"]), None)


def lan_zone(fw: dict | None) -> dict | None:
    return zone_of(fw, "lan")


def suggest_net(model: dict) -> str:
    """Prvni volna /24 pro novou VPN: 10.7.0.0/24, 10.8.0.0/24, ... (nesmi se prekryvat s sitemi routeru)."""
    used = []
    for v in (model.get("nets") or {}).values():
        try:
            used.append(ipaddress.ip_network(v))
        except ValueError:
            pass
    used += [i["net"] for i in model.get("ifaces", {}).values() if i.get("net")]
    for b in range(7, 250):
        n = ipaddress.ip_network(f"10.{b}.0.0/24")
        if not any(n.overlaps(u) for u in used):
            return f"10.{b}.0.1/24"
    return "10.7.0.1/24"


def _own_rule(fw: dict | None, iface: str) -> dict | None:
    return next((r for r in (fw or {}).get("rules", []) if r["id"] == f"owa_wg_{iface}"), None)


def check_iface(model: dict, fw: dict | None, form: dict, t, create: bool) -> tuple[list[str], list[str], dict | None]:
    """Formular rozhrani -> (chyby, varovani, data). create = zalozit nove, jinak upravit existujici."""
    errs, warns = [], []
    if not model.get("installed") or not model.get("proto_ok"):
        return [t("wg.err_no_wg")], [], None
    name = (form.get("iface") or "").strip()
    cur = model["ifaces"].get(name)
    if create:
        if not ZNAME_RE.match(name) or name.lower() in RESERVED:
            errs.append(t("wg.err_iname"))
        elif name in model.get("uci_ifaces", []) or name in model["ifaces"]:
            errs.append(t("wg.err_iexists", iface=name))
    elif not cur:
        return [t("wg.err_iface")], [], None
    # adresa routeru ve VPN
    addr = (form.get("address") or "").strip()
    net = ip = None
    try:
        a = ipaddress.ip_interface(addr)
        if a.version != 4 or not 16 <= a.network.prefixlen <= 30 or not a.network.is_private \
                or a.ip in (a.network.network_address, a.network.broadcast_address):
            raise ValueError
        net, ip = a.network, a.ip
    except ValueError:
        errs.append(t("wg.err_addr"))
    if net:
        for n, v in (model.get("nets") or {}).items():
            if n != name and net.overlaps(ipaddress.ip_network(v)):
                errs.append(t("wg.err_overlap", net=str(net), other=n, onet=v))
                break
        for n, i in model["ifaces"].items():
            if n != name and i.get("net") and net.overlaps(i["net"]):
                errs.append(t("wg.err_overlap", net=str(net), other=n, onet=str(i["net"])))
                break
    port = (form.get("port") or "").strip()
    if not port.isdigit() or not 1 <= int(port) <= 65535:
        errs.append(t("wg.err_port"))
    elif any(n != name and i.get("port") == port for n, i in model["ifaces"].items()):
        errs.append(t("wg.err_port_used", port=port))
    endpoint = (form.get("endpoint") or "").strip().lower()
    if endpoint and not (HOST_RE.match(endpoint) or _is_ip(endpoint)):
        errs.append(t("wg.err_endpoint"))
    zone = form.get("zone") or ""
    zcur = zone_of(fw, name) if not create else None
    if zone not in ("", "keep", "lan", "own"):
        errs.append(t("msg.bad_request"))
    if zone == "lan" and not lan_zone(fw):
        errs.append(t("wg.err_no_lan"))
    if zone == "own" and not (fw or {}).get("wan_zone"):
        errs.append(t("wg.err_no_wan"))
    if zone in ("lan", "own") and zcur:
        zone = "keep"                       # uz v zone je – zonu tady nemenime
    if create and zone not in ("lan", "own"):
        errs.append(t("msg.bad_request"))
    open_port = form.get("open") == "1"
    if open_port and not (fw or {}).get("wan_zone"):
        errs.append(t("wg.err_no_wan"))
    if errs:
        return errs, [], None
    old = {"address": "", "port": "", "endpoint": ""}
    if cur:
        old = {"address": next((x for x in cur["addresses"] if _v4if(x)), ""), "port": cur.get("port") or "",
               "endpoint": cur.get("endpoint") or ""}
    d = {"iface": name, "create": create, "address": str(ipaddress.ip_interface(addr)), "port": port,
         "endpoint": endpoint, "zone": zone, "open": False, "old": old,
         "keep_addrs": [x for x in (cur or {}).get("addresses", []) if not _v4if(x)],
         "lan_zone": (lan_zone(fw) or {}).get("id", ""), "lan_name": (lan_zone(fw) or {}).get("name", ""),
         "wan_zone": (fw or {}).get("wan_zone", ""), "own_name": _own_zone_name(fw, name), "rule": None}
    opened = port_open(fw, port) if fw else None
    if open_port and not opened:
        d["open"] = True
    own = _own_rule(fw, name)
    if cur and port != old["port"]:
        if own:
            d["rule"] = own["id"]               # nase pravidlo z WAN – port se upravi s rozhranim
        else:
            was = _opener(fw, old["port"])
            if was:
                warns.append(t("wg.w_port_other", old=old["port"], new=port, name=was))
                opened = True               # varovani o zavrenem portu by tu jen opakovalo totez
    if cur and net and d["address"] != old["address"]:
        out = [p["name"] for p in model["peers"] if p["iface"] == name and p["allowed"]
               and not all(_inside(a, net) for a in p["allowed"])]
        if out:
            warns.append(t("wg.w_peers_out", net=str(net), peers=", ".join(out)))
    if cur and (d["address"] != old["address"] or port != old["port"]):
        warns.append(t("wg.w_reconnect", iface=name))
    if not d["open"] and not opened and fw:
        warns.append(t("wg.warn_port", port=port))
    if not create and not zcur and zone not in ("lan", "own"):
        warns.append(t("wg.w_no_zone", iface=name))
    changed = create or d["address"] != old["address"] or port != old["port"] or endpoint != old["endpoint"] \
        or d["open"] or zone in ("lan", "own")
    if not changed:
        return [t("msg.no_change")], [], None
    return [], warns, d


def _opener(fw: dict | None, port: str) -> str:
    """Jmeno pravidla / presmerovani, ktere port otevira z WAN ("" = nic)."""
    o = port_open(fw, port) if fw else None
    if isinstance(o, dict):
        return o["name"]
    if o:
        from .firewall import port_in
        wan = {fw.get("wan_zone"), *(fw.get("wan_zones") or [])}
        return next((r["name"] for r in fw["rules"] if r["enabled"] and r["target"] == "ACCEPT" and r["src"] in wan
                     and not r["dest"] and (not r["proto"] or "udp" in r["proto"] or "all" in r["proto"])
                     and (not r["dest_port"] or port_in(int(port), r["dest_port"]))), "?")
    return ""


def _v4if(a: str) -> bool:
    try:
        return ipaddress.ip_interface(a).version == 4
    except ValueError:
        return False


def _inside(a: str, net) -> bool:
    try:
        return ipaddress.ip_network(a, strict=False).subnet_of(net)
    except (ValueError, TypeError):
        return False


def _own_zone_name(fw: dict | None, iface: str) -> str:
    names = {z["name"] for z in (fw or {}).get("zones", [])}
    return "vpn" if "vpn" not in names else iface


def iface_cmds(d: dict) -> tuple[list[str], list[str]]:
    """(prikazy network, prikazy firewall). Soukromy klic rozhrani vygeneruje router do promenne – nikam se nevypisuje."""
    n = d["iface"]
    i = f"network.{n}"
    net: list[str] = []
    if d["create"]:
        net += ["K=$(wg genkey)", '[ -n "$K" ]', f"uci set {i}=interface", f"uci set {i}.proto='wireguard'",
                f'uci set {i}.private_key="$K"']
    if d["create"] or d["port"] != d["old"]["port"]:
        net.append(f"uci set {i}.listen_port={q(d['port'])}")
    if d["create"] or d["address"] != d["old"]["address"]:
        if not d["create"]:
            net.append(f"uci -q delete {i}.addresses")
        net += [f"uci add_list {i}.addresses={q(a)}" for a in [d["address"], *d["keep_addrs"]]]
    if d["endpoint"] != d["old"]["endpoint"]:
        net.append(f"uci set {i}.owa_endpoint={q(d['endpoint'])}" if d["endpoint"] else f"uci -q delete {i}.owa_endpoint")
    fwc: list[str] = []
    if d["zone"] == "lan":
        fwc.append(f"uci add_list firewall.{d['lan_zone']}.network={q(n)}")
    elif d["zone"] == "own":
        z, zn = f"firewall.owa_wgz_{n}", d["own_name"]
        fwc += [f"uci set {z}=zone", f"uci set {z}.name={q(zn)}", f"uci add_list {z}.network={q(n)}",
                f"uci set {z}.input='ACCEPT'", f"uci set {z}.output='ACCEPT'", f"uci set {z}.forward='REJECT'"]
        for dest in dict.fromkeys(x for x in (d["lan_name"], d["wan_zone"]) if x):
            f = f"firewall.owa_wgf_{n}_{re.sub(r'[^A-Za-z0-9_]', '_', dest)}"
            fwc += [f"uci set {f}=forwarding", f"uci set {f}.src={q(zn)}", f"uci set {f}.dest={q(dest)}"]
    if d["open"]:
        r = f"firewall.owa_wg_{n}"
        fwc += [f"uci set {r}=rule", f"uci set {r}.name={q('Allow-WireGuard-' + n)}", f"uci set {r}.src={q(d['wan_zone'])}",
                f"uci set {r}.proto='udp'", f"uci set {r}.dest_port={q(d['port'])}", f"uci set {r}.target='ACCEPT'"]
    elif d.get("rule"):
        fwc.append(f"uci set firewall.{d['rule']}.dest_port={q(d['port'])}")
    return net, fwc


def iface_reload(d: dict, fw_changed: bool) -> list[str]:
    n = d["iface"]
    r = ["/etc/init.d/network reload"] if d["create"] else \
        ([f"ifup {n}"] if d["address"] != d["old"]["address"] or d["port"] != d["old"]["port"] else [])
    return r + (["/etc/init.d/firewall reload"] if fw_changed else [])


# ---------------------------------------------------------------- senzory

def ha_entities(model: dict | None, slug) -> list[tuple[str, object, dict]]:
    if not model or not model.get("ifaces"):
        return []
    out = []
    for name, i in model["ifaces"].items():
        ps = [p for p in model["peers"] if p["iface"] == name]
        out.append((f"sensor.openwrt_admin_wg_{slug(name)}_connected", sum(p["online"] for p in ps), {
            "friendly_name": f"WireGuard {name} connected", "icon": "mdi:vpn", "state_class": "measurement",
            "unit_of_measurement": "peers", "peers": [p["name"] for p in ps if p["online"]]}))
        for p in ps:
            lv = p["live"] or {}
            out.append((f"binary_sensor.openwrt_admin_wg_{slug(name)}_{slug(p['name'])}", "on" if p["online"] else "off", {
                "friendly_name": f"WireGuard {p['name']}", "device_class": "connectivity", "icon": "mdi:vpn",
                "interface": name, "disabled": p["disabled"], "endpoint": lv.get("endpoint", ""),
                "latest_handshake": lv.get("handshake") or None, "rx_bytes": lv.get("rx", 0), "tx_bytes": lv.get("tx", 0)}))
    return out


# ---------------------------------------------------------------- demo

DEMO_KEYS = {n: base64.b64encode(f"demo-{n}-key".ljust(32, "0").encode()).decode()   # vymyslene, jen demo
             for n in ("srv", "phone", "laptop", "tablet")}


def demo_model() -> dict[str, dict]:
    return {
        "wg0": {"_type": "interface", "proto": "wireguard", "addresses": ["10.7.0.1/24"], "listen_port": "51820",
                "owa_endpoint": "vpn.example.org"},
        "wgphone": {"_type": "wireguard_wg0", "description": "phone", "public_key": DEMO_KEYS["phone"],
                    "allowed_ips": ["10.7.0.2/32"], "route_allowed_ips": "1", "persistent_keepalive": "25"},
        "wglaptop": {"_type": "wireguard_wg0", "description": "laptop", "public_key": DEMO_KEYS["laptop"],
                     "allowed_ips": ["10.7.0.3/32"], "route_allowed_ips": "1", "persistent_keepalive": "25"},
        "wgtablet": {"_type": "wireguard_wg0", "description": "tablet", "public_key": DEMO_KEYS["tablet"],
                     "allowed_ips": ["10.7.0.4/32"], "disabled": "1"},
    }


def demo_text(model: dict[str, dict]) -> str:
    now = int(time.time())
    dump = []
    for sid, o in model.items():
        if o["_type"] == "interface" and o.get("proto") == "wireguard":
            pub = DEMO_KEYS["srv"] if sid == "wg0" else base64.b64encode(f"demo-{sid}".encode().ljust(32, b"0")).decode()
            dump.append(f"{sid}\t-\t{pub}\t{o.get('listen_port', '51820')}\toff")
    live = {"wgphone": ("198.51.100.23:41020", now - 40, 18_400_000, 210_500_000),
            "wglaptop": ("203.0.113.9:51001", now - 3 * 3600, 2_100_000, 9_800_000)}
    for sid, o in model.items():
        if o["_type"].startswith("wireguard_") and o.get("disabled") != "1" and o["_type"][10:] in model:
            ep, hs, rx, tx = live.get(sid, ("(none)", 0, 0, 0))
            dump.append(f"{o['_type'][10:]}\t{o['public_key']}\t-\t{ep}\t{','.join(o['allowed_ips'])}\t{hs}\t{rx}\t{tx}\t25")
    return ("@@wg\nyes\n@@proto\nyes\n@@dump\n" + "\n".join(dump) + f"\n@@uci\n{dhcpmod.to_uci_pkg(model, 'network')}\n@@now\n{now}\n"
            f"@@net\n{dhcpmod.DEMO_NET}\n@@end\n")


def demo_apply(model: dict[str, dict], info: dict, keys: dict | None):
    op = info.get("op")
    if op == "wg_add":
        d = info["data"]
        sid = "wgdemo" + str(len(model))
        model[sid] = {"_type": f"wireguard_{d['iface']}", "description": d["name"],
                      "public_key": (keys or {}).get("pub") or d["pubkey"], "allowed_ips": [f"{d['ip']}/32"],
                      "route_allowed_ips": "1", "persistent_keepalive": "25"}
        model[d["iface"]]["owa_endpoint"] = d["endpoint"]
    elif op == "wg_toggle" and info["id"] in model:
        model[info["id"]]["disabled"] = "0" if info["enable"] else "1"
    elif op == "wg_del":
        model.pop(info["id"], None)
    elif op in ("wg_iface_add", "wg_iface_set"):
        d = info["data"]
        o = model.setdefault(d["iface"], {"_type": "interface", "proto": "wireguard"})
        o["listen_port"] = d["port"]
        o["addresses"] = [d["address"], *d["keep_addrs"]]
        if d["endpoint"]:
            o["owa_endpoint"] = d["endpoint"]
        else:
            o.pop("owa_endpoint", None)


def demo_keys() -> dict:
    """Demo: nahodne (ale platne) klice misto routeru."""
    import os
    k = lambda: base64.b64encode(os.urandom(32)).decode()  # noqa: E731
    return {"priv": k(), "psk": k(), "pub": k()}
