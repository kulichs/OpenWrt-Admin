"""Reverse proxy na routeru (nginx) jen pro vnitrni site: jmeno -> IP:port sluzby v LAN (napr. docker).

Data: vlastni uci balik /etc/config/owadmin_proxy, sekce `site` s pojmenovanym id `owa_px_<hex>`
(name, ip, port, ws, enabled, list net). Z nich aplikace vygeneruje /etc/nginx/conf.d/owadmin-proxy.conf.

Proc takhle:
- `listen 80` (vsechny adresy jako LuCI), ne `listen <IP LAN>:80`. Server s konkretni adresou by pro spojeni na tu
  adresu prebil vychozi server LuCI (nginx vybira nejdriv podle adresy, az pak podle jmena) a http://<router>/
  by misto LuCI ukazal prvni proxovanou sluzbu.
- „Jen vnitrni site“ = `allow <podsit vybranych siti>; allow 127.0.0.1; deny all;` v kazdem serveru, k tomu kontrola
  firewallu, ze port 80/443 routeru neni otevreny z internetu (to je chyba, ne varovani).
- Na routeru se nic neinstaluje: nginx (`luci-nginx` / `luci-ssl-nginx`) si spravce nainstaluje sam, aplikace jen
  pozna, jestli bezi a jestli jeho hlavni konfigurace nacita conf.d.
- Zapis: novy soubor -> `nginx -t` -> reload -> nginx bezi? -> teprve pak `uci commit`. Pri chybe se vrati puvodni
  soubor a `uci revert`. Reload nginx SSH neprerusi, proto bez pojistky s odpoctem (jako DHCP).
"""
from __future__ import annotations

import ipaddress
import re
import secrets
import shlex
import time

from . import dhcp as dhcpmod
from . import dns as dnsmod

PKG = "owadmin_proxy"
CONF = "/etc/nginx/conf.d/owadmin-proxy.conf"
BACKUP = "/tmp/owadmin-proxy.bak"
EOF_MARK = "OWA_PROXY_END"
SID_RE = re.compile(r"^owa_px_[0-9a-f]{8}$")
NET_RE = dhcpmod.NET_RE
MAX_SITES = 100

READ_CMD = r"""echo @@nginx; command -v nginx >/dev/null 2>&1 && { nginx -v 2>&1 | head -1; }
echo @@pids; for p in nginx uhttpd; do pidof $p >/dev/null 2>&1 && echo $p; done
echo @@main; for f in /etc/nginx/uci.conf /var/lib/nginx/uci.conf /etc/nginx/uci.conf.template /etc/nginx/nginx.conf; do [ -f $f ] && echo "$f $(grep -c 'conf\.d/\*\.conf' $f)"; done
echo @@nc; @NC@; echo "$NC"
echo @@confsum; [ -f /etc/nginx/conf.d/owadmin-proxy.conf ] && grep -v '^server_names_hash_bucket_size' /etc/nginx/conf.d/owadmin-proxy.conf | md5sum | cut -c1-32
echo @@uci; uci -q show owadmin_proxy
echo @@net; uci -q show network | grep -E '^network\.[A-Za-z0-9_]+(=interface|\.(proto|ipaddr|netmask|device)=)'
echo @@end
"""

# hlavni konfigurace nginx = presne ta, se kterou nginx bezi (-c z prikazove radky mastera). Na OpenWrt s UCI je to
# /etc/nginx/uci.conf (odkaz na /var/lib/nginx/uci.conf) – na ceste zalezi: relativni include (mime.types, conf.d)
# nginx hleda ve slozce souboru z -c, takze `-c /var/lib/nginx/uci.conf` by mime.types nenasel.
NC_CMD = ("NC=$(for p in $(pidof nginx); do tr '\\0' ' ' < /proc/$p/cmdline 2>/dev/null; echo; done "
          "| sed -n 's/.* -c \\([^ ]*\\).*/\\1/p' | head -1); [ -n \"$NC\" ] || { NC=/etc/nginx/nginx.conf; "
          '[ "$(uci -q get nginx.global.uci_enable)" != false ] && [ -e /etc/nginx/uci.conf ] && NC=/etc/nginx/uci.conf; }')


READ_CMD = READ_CMD.replace("@NC@", NC_CMD)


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


def parse_sites(uci: dict[str, dict]) -> list[dict]:
    """uci show owadmin_proxy -> seznam sluzeb (jen sekce `site` s platnymi hodnotami, jine se ignoruji)."""
    out = []
    for sid, o in sorted(uci.items(), key=lambda kv: kv[1]["_order"]):
        if o.get("_type") != "site" or not SID_RE.match(sid):
            continue
        name = norm_name(dhcpmod._first(o.get("name")))
        ip = norm_ip(dhcpmod._first(o.get("ip")))
        port = norm_port(dhcpmod._first(o.get("port")))
        nets = [n for n in _list(o.get("net")) if NET_RE.match(n)]
        out.append({"id": sid, "name": name or dhcpmod._first(o.get("name")), "ip": ip or "", "port": port or 0,
                    "ws": str(o.get("ws", "0")) == "1", "enabled": str(o.get("enabled", "1")) != "0",
                    "nets": nets, "valid": bool(name and ip and port)})
    return out


def internal_nets(nets: dict[str, dict]) -> dict[str, dict]:
    """Site, ze kterych muze proxy pustit klienty: rozhrani s privatni IPv4, ne WAN."""
    return {k: v for k, v in nets.items() if not k.startswith("wan") and v["net"].is_private
            and not v["net"].is_loopback}


def build(text: str) -> dict:
    """Vystup READ_CMD -> model zalozky."""
    sec = _sections(text)
    ver = " ".join(sec.get("nginx", [])).strip()
    pids = {x.strip() for x in sec.get("pids", []) if x.strip()}
    mains = []
    for line in sec.get("main", []):
        p = line.split()
        if len(p) == 2 and p[1].isdigit():
            mains.append({"path": p[0], "includes": int(p[1]) > 0})
    uci = dhcpmod.parse_uci("\n".join(sec.get("uci", [])), PKG)
    nets = dhcpmod.networks(dhcpmod.parse_uci("\n".join(sec.get("net", [])), "network"))
    sites = parse_sites(uci)
    # conf.d: rozhoduje skutecne nactena konfigurace (uci.conf), sablona jen kdyz nginx jeste nebezel
    nc = "".join(sec.get("nc", [])).strip()
    active = next((m for m in mains if m["path"] == nc), None) or \
        next((m for m in mains if m["path"] == "/etc/nginx/uci.conf"), None) or \
        next((m for m in mains if m["path"] == "/var/lib/nginx/uci.conf"), None) or \
        next((m for m in mains if m["path"] == "/etc/nginx/uci.conf.template"), None) or \
        next((m for m in mains if m["path"] == "/etc/nginx/nginx.conf"), None)
    m = re.search(r"nginx/([\d.]+)", ver)
    md5 = "".join(sec.get("confsum", [])).strip()
    return {"ts": time.time(), "installed": bool(ver), "conf_md5": md5 if re.fullmatch(r"[0-9a-f]{32}", md5) else "", "version": m.group(1) if m else "",
            "running": "nginx" in pids, "uhttpd": "uhttpd" in pids,
            "confd": active["includes"] if active else None, "main": nc or (active["path"] if active else ""),
            "sites": sites, "_nets": nets, "nets": internal_nets(nets),
            "error": "" if "end" in sec else "incomplete"}


# ---------------------------------------------------------------- validace

def norm_name(s: str) -> str | None:
    n = dnsmod.norm_name((s or "").strip().lower())
    return n if n and not n.replace(".", "").isdigit() else None


def norm_ip(s: str) -> str | None:
    try:
        a = ipaddress.ip_address((s or "").strip())
    except ValueError:
        return None
    return str(a) if a.version == 4 and not a.is_unspecified and not a.is_multicast else None


def norm_port(s) -> int | None:
    s = str(s or "").strip()
    return int(s) if s.isdigit() and 1 <= int(s) <= 65535 else None


def router_ips(model: dict) -> set[str]:
    return {str(v["ip"]) for v in model.get("_nets", {}).values()}


def check_site(model: dict, name: str, ip: str, port, nets: list[str], sid: str | None, t,
               exposure: list[str]) -> tuple[list[str], list[str], dict | None]:
    """Chyby (zastavi), varovani (jen ukazat) a normalizovana data sluzby."""
    errs, warns = [], []
    n, a, p = norm_name(name), norm_ip(ip), norm_port(port)
    if not n:
        errs.append(t("px.err_name"))
    if not a:
        errs.append(t("px.err_ip"))
    if not p:
        errs.append(t("px.err_port"))
    avail = model.get("nets", {})
    sel = list(dict.fromkeys(x for x in nets if x))
    if not sel:
        errs.append(t("px.err_nets"))
    elif any(x not in avail for x in sel):
        errs.append(t("px.err_net_unknown"))
    errs += precheck(model, t)
    errs += exposure
    if errs:
        return errs, warns, None
    others = [s for s in model.get("sites", []) if s["id"] != sid]
    if any(s["name"] == n for s in others):
        errs.append(t("px.err_dup", name=n))
    if len(others) >= MAX_SITES:
        errs.append(t("px.err_too_many", n=MAX_SITES))
    if a in router_ips(model) and p in (80, 443):
        errs.append(t("px.err_loop"))
    if errs:
        return errs, warns, None
    ipa = ipaddress.ip_address(a)
    if a not in router_ips(model) and not ipa.is_loopback and \
            not any(ipa in v["net"] for v in model.get("_nets", {}).values()):
        warns.append(t("px.warn_ip_net", ip=a))
    if "." not in n:
        warns.append(t("px.warn_bare", name=n))
    return errs, warns, {"name": n, "ip": a, "port": p, "nets": sel}


def conf_stale(model: dict) -> bool:
    """Soubor na routeru se lisi od toho, co by aplikace vygenerovala ted (starsi verze aplikace, rucni uprava,
    chybi) – proxy pak muze bezet s jinou konfiguraci, nez ukazuje tabulka."""
    import hashlib
    if not model.get("installed") or "sites" not in model:
        return False
    want = render_conf(model["sites"], model.get("nets", {}))
    if not model.get("conf_md5"):
        return any(s["enabled"] and s["valid"] for s in model["sites"])
    return hashlib.md5(want.encode()).hexdigest() != model["conf_md5"]


def precheck(model: dict, t) -> list[str]:
    """Co musi platit na routeru, nez se da cokoliv ulozit."""
    if not model.get("installed"):
        return [t("px.err_no_nginx")]
    if not model.get("running"):
        return [t("px.err_not_running")]
    if model.get("confd") is False:
        return [t("px.err_no_confd", path=model.get("main") or "nginx.conf")]
    return []


def exposure(fw: dict | None, t) -> list[str]:
    """Port 80/443 routeru dostupny z internetu -> proxy by nebyla jen pro vnitrni site (chyba, ne varovani)."""
    if not fw or not fw.get("zones"):
        return []
    out = []
    for s in fw.get("services", []):
        if s["proto"] == "tcp" and s["port"] in (80, 443) and s["state"] in ("open", "allowed"):
            out.append(t("px.err_exposed", port=s["port"], how=t("px.how_" + s["state"]), rule=s.get("rule") or "–"))
    if not out and any(w.get("key") == "fw.w_wan_input" for w in fw.get("warns", [])):
        out.append(t("px.err_wan_input", zone=fw.get("wan_zone") or "wan"))
    return out


# ---------------------------------------------------------------- konfigurace nginx

def allow_list(site: dict, nets: dict[str, dict]) -> list[str]:
    """Podsite vybranych siti (jen ty, ktere na routeru jsou) + 127.0.0.1 (test z routeru)."""
    subs = [str(nets[n]["net"]) for n in site["nets"] if n in nets]
    return list(dict.fromkeys(subs)) + ["127.0.0.1"]


def server_block(site: dict, nets: dict[str, dict]) -> list[str]:
    lines = [f"# {site['id']}", "server {", "    listen 80;", f"    server_name {site['name']};"]
    lines += [f"    allow {a};" for a in allow_list(site, nets)]
    lines += ["    deny all;", "    add_header X-Owadmin-Proxy 1 always;   # test z routeru pozna, ze odpovedela proxy, ne LuCI",
              "    location / {", f"        proxy_pass http://{site['ip']}:{site['port']};",
              "        proxy_http_version 1.1;",
              "        proxy_set_header Host $host;",
              "        proxy_set_header X-Real-IP $remote_addr;",
              "        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;",
              "        proxy_set_header X-Forwarded-Proto $scheme;"]
    if site["ws"]:
        lines += ["        proxy_set_header Upgrade $http_upgrade;",
                  "        proxy_set_header Connection $owa_connection_upgrade;",
                  "        proxy_read_timeout 1h;"]
    lines += ["    }", "}"]
    return lines


def render_conf(sites: list[dict], nets: dict[str, dict]) -> str:
    """Cely soubor conf.d (deterministicky). Jen platne a zapnute sluzby, hodnoty uz validovane."""
    out = ["# Generated by OpenWrt-Admin (Home Assistant) – do not edit, it is overwritten on every change.",
           f"# Source: /etc/config/{PKG}", "",
           "map $http_upgrade $owa_connection_upgrade {", "    default upgrade;", "    ''      close;", "}"]
    for s in sites:
        if s["enabled"] and s["valid"]:
            out += ["", *server_block(s, nets)]
    text = "\n".join(out) + "\n"
    assert EOF_MARK not in text
    return text


# ---------------------------------------------------------------- uci prikazy

def new_id(existing: set[str]) -> str:
    while True:
        sid = "owa_px_" + secrets.token_hex(4)
        if sid not in existing:
            return sid


def site_cmds(sid: str, d: dict, ws: bool, enabled: bool = True) -> list[str]:
    assert SID_RE.match(sid) and all(NET_RE.match(n) for n in d["nets"])
    p = f"{PKG}.{sid}"
    cmds = [f"uci set {p}=site", f"uci set {p}.name={q(d['name'])}", f"uci set {p}.ip={q(d['ip'])}",
            f"uci set {p}.port={q(d['port'])}", f"uci set {p}.ws={'1' if ws else '0'}",
            f"uci set {p}.enabled={'1' if enabled else '0'}", f"{{ uci -q delete {p}.net || true; }}"]
    cmds += [f"uci add_list {p}.net={q(n)}" for n in d["nets"]]
    return cmds


def toggle_cmds(sid: str, on: bool) -> list[str]:
    assert SID_RE.match(sid)
    return [f"uci set {PKG}.{sid}.enabled={'1' if on else '0'}"]


def del_cmds(sid: str) -> list[str]:
    assert SID_RE.match(sid)
    return [f"uci delete {PKG}.{sid}"]


def dns_ip(model: dict, nets: list[str]) -> str:
    """Adresa routeru pro DNS jmeno: v prvni vybrane siti (klienti z ostatnich vybranych siti ji routuji pres router)."""
    for n in nets:
        v = model.get("nets", {}).get(n)
        if v:
            return str(v["ip"])
    return ""


def dns_state(dm: dict, name: str, rips: set[str]) -> dict:
    """Kam jmeno v DNS routeru vede: router (proxy se pouzije) / other (primo jinam, napr. na NPM na serveru) /
    lease (jmeno zna dnsmasq z DHCP nebo rezervace – IP routeru tam byt nemuze) / missing / unknown (DNS nenacteno)."""
    if not dm.get("dnsmasq"):
        return {"state": "unknown", "ips": []}
    ips = [d["ip"] for d in dm.get("domains", []) if d["name"].lower() == name]
    if ips:
        return {"state": "router" if all(ip in rips for ip in ips) else "other",
                "ips": [ip for ip in ips if ip not in rips] or ips}
    if name in dnsmod.local_names(dm):
        return {"state": "lease", "ips": []}
    return {"state": "missing", "ips": []}


def dns_plan(dm: dict, name: str, ip: str, rips: set[str]) -> tuple[list[str], list[dict], list[tuple[str, dict]]]:
    """Zajistit, aby jmeno vedlo na router (ip): nove jmeno, nebo prepsat zaznam, ktery vede jinam (dalsi zaznamy
    se stejnym jmenem smazat, jinak by dnsmasq vracel obe adresy). -> (uci prikazy, demo operace, [(klic textu, args)])."""
    recs = [d for d in dm.get("domains", []) if d["name"].lower() == name]
    if not recs:
        return (dnsmod.domain_add_cmds(name, ip), [{"op": "dom_add", "name": name, "ip": ip}],
                [("px.do_dns", {"name": name, "ip": ip})])
    if all(d["ip"] in rips for d in recs):
        return [], [], []
    first, rest = recs[0], recs[1:]
    cmds = dnsmod.domain_edit_cmds(first, name if first["name"] == name else first["name"], ip)
    demo = [{"op": "dom_edit", "id": first["id"], "name": first["name"], "ip": ip}]
    changes = [("px.do_dns_move", {"name": first["name"], "old": first["ip"], "ip": ip})]
    for d in rest:
        cmds += dnsmod.del_cmds(d["id"])
        demo.append({"op": "dom_del", "id": d["id"]})
        changes.append(("px.do_dns_del", {"name": d["name"], "ip": d["ip"]}))
    return cmds, demo, changes


def apply_sites(sites: list[dict], op: str, sid: str, d: dict | None = None, ws: bool = False,
                enabled: bool = True) -> list[dict]:
    """Novy seznam sluzeb po zmene (pro vygenerovani souboru jeste pred zapisem)."""
    out = [dict(s) for s in sites]
    if op == "px_del":
        return [s for s in out if s["id"] != sid]
    if op == "px_regen":
        return out
    if op == "px_toggle":
        for s in out:
            if s["id"] == sid:
                s["enabled"] = enabled
        return out
    new = {"id": sid, "name": d["name"], "ip": d["ip"], "port": d["port"], "ws": ws, "enabled": enabled,
           "nets": d["nets"], "valid": True}
    for i, s in enumerate(out):
        if s["id"] == sid:
            out[i] = new
            return out
    return [*out, new]


def bucket_size(conf: str) -> int:
    """Velikost bucketu tabulky jmen: 64 staci do ~45 znaku, delsi jmena 128 (mocnina dvou)."""
    names = re.findall(r"server_name (\S+);", conf)
    return 128 if any(len(n) > 45 for n in names) else 64


def apply_script(cmds: list[str], conf: str, dns_cmds: list[str], msgs: dict[str, str], root: str = "") -> str:
    """Skript pro router: uci (necommitnute) -> novy soubor -> nginx -t -> reload -> bezi? -> commit.
    Pri chybe vrati puvodni soubor, uci revert a skonci kodem 1. Bez bashismu (BusyBox ash).
    root = predpona cest /etc a /var jen pro testy v sandboxu (na routeru prazdna)."""
    assert EOF_MARK not in conf and re.fullmatch(r"[A-Za-z0-9_./-]*", root)
    pk = [PKG, *(["dhcp"] if dns_cmds else [])]
    revert = "; ".join(f"uci revert {p}" for p in pk)
    commit = " && ".join(f"uci commit {p}" for p in pk)
    body = " && ".join([*cmds, *dns_cmds]) or "true"
    nc = NC_CMD.replace("/etc/", root + "/etc/").replace("/var/", root + "/var/")
    init = root + "/etc/init.d"
    return "\n".join([
        f"C={root}{CONF}; B={root}{BACKUP}; {nc}",
        f'restore() {{ if [ -f "$B" ]; then mv "$B" "$C"; else rm -f "$C"; fi; {revert}; }}',
        f"[ -f {root}/etc/config/{PKG} ] || touch {root}/etc/config/{PKG}",
        f"{{ {body}; }} || {{ {revert}; echo {q(msgs['reverted'])}; exit 1; }}",
        f'mkdir -p "${{C%/*}}" && if [ -f "$C" ]; then cp "$C" "$B"; else rm -f "$B"; fi',
        # server_names_hash_bucket_size: vychozi 32 na nekterych routerech nestaci (dlouha jmena); nastavit jen kdyz
        # ho nenastavuje hlavni konfigurace ani jiny soubor v conf.d (jinak "directive is duplicate")
        'H=; for f in "$NC" "${C%/*}"/*.conf; do [ "$f" = "$C" ] && continue; '
        'grep -qs "^[^#]*server_names_hash_bucket_size" "$f" && H=1; done',
        f"{{ [ -n \"$H\" ] || echo 'server_names_hash_bucket_size {bucket_size(conf)};'; cat <<'{EOF_MARK}'",
        conf.rstrip("\n"),
        EOF_MARK,
        '} > "$C.tmp"',
        'mv "$C.tmp" "$C" || { restore; echo ' + q(msgs["reverted"]) + "; exit 1; }",
        'if ! nginx -t -c "$NC" 2>&1; then restore; echo ' + q(msgs["test_failed"]) + "; exit 1; fi",
        f"{init}/nginx reload >/dev/null 2>&1 || {init}/nginx restart >/dev/null 2>&1",
        "sleep 1",
        f"if ! pidof nginx >/dev/null; then restore; {init}/nginx restart >/dev/null 2>&1; echo "
        + q(msgs["not_running"]) + "; exit 1; fi",
        f"{commit} || {{ restore; {init}/nginx reload >/dev/null 2>&1; echo {q(msgs['reverted'])}; exit 1; }}",
        *([f"{init}/dnsmasq reload"] if dns_cmds else []),
        f'rm -f "$B"; grep -qxF {CONF} {root}/etc/sysupgrade.conf 2>/dev/null || echo {CONF} >> {root}/etc/sysupgrade.conf',
        f"echo {q(msgs['ok'])}",
    ])


# ---------------------------------------------------------------- test z routeru (jen cteni)

def test_cmd(sites: list[dict], via_name: set[str] | None = None) -> str:
    """Router se zepta sam sebe – projde nginx i sluzba za nim. Vystup '<jmeno> <kod>': kod HTTP, 000 = neodpovida,
    001 = odpovedel jiny server (LuCI, jmeno neni v nginx), 002 = nejde otestovat (neni nc a jmeno nevede na router).
    1) nc na 127.0.0.1:80 s hlavickou Host (nejpresnejsi, pozna i odpoved LuCI) – BusyBox na OpenWrt ho mit nemusi.
       Vstup se drzi otevreny (sleep): BusyBox nc po konci stdin skonci driv, nez prijde odpoved.
    2) jinak wget (uclient-fetch) na http://<jmeno>/ – jen kdyz jmeno v DNS routeru vede na router (via_name);
       uclient-fetch hlavicku Host prepsat neumi a pri chybe pise 'HTTP error <kod>'."""
    parts = []
    for s in sites:
        if not (s["enabled"] and s["valid"]):
            continue
        n = q(s["name"])
        req = q(f"GET / HTTP/1.0\\r\\nHost: {s['name']}\\r\\nConnection: close\\r\\n\\r\\n")
        if via_name is not None and s["name"] in via_name:
            alt = (f"r=$(wget -T 5 -O /dev/null {q('http://' + s['name'] + '/')} 2>&1) && c=200 || "
                   "c=$(echo \"$r\" | awk '/HTTP error [0-9]/{print $NF; exit}')")
        else:
            alt = "c=002"
        parts.append("( r=; c=; if command -v nc >/dev/null 2>&1; then "
                     f"r=$({{ printf %b {req}; sleep 3; }} | nc -w 5 127.0.0.1 80 2>/dev/null | head -40); fi; "
                     "if [ -n \"$r\" ]; then "
                     "c=$(echo \"$r\" | awk '/^ *HTTP\\/[0-9.]+ [0-9][0-9][0-9]/{print $2; exit}'); "
                     "[ -n \"$c\" ] && ! echo \"$r\" | grep -qi '^ *x-owadmin-proxy:' && c=001; "
                     f"else {alt}; fi; echo {n} \"${{c:-000}}\" ) &")
    return "\n".join([*parts, "wait"]) if parts else "true"   # jmena paralelne (kazde ceka az ~5 s)


def parse_test(out: str) -> dict[str, str]:
    res = {}
    for line in (out or "").splitlines():
        p = line.strip().rsplit(" ", 1)
        if len(p) == 2 and re.fullmatch(r"\d{3}", p[1]) and norm_name(p[0]):
            res[p[0]] = p[1]
    return res


def code_ok(code: str) -> bool:
    """2xx/3xx = sluzba odpovida; 401/403 od sluzby taky (prihlaseni). 502/504 = nginx bezi, sluzba ne."""
    return code[:1] in ("2", "3") or code in ("401",)


# ---------------------------------------------------------------- demo

DEMO_UCI = {
    "owa_px_0a1b2c3d": {"_type": "site", "name": "jellyfin.docker.lan", "ip": "192.168.1.10", "port": "8096",
                        "ws": "0", "enabled": "1", "net": ["lan"]},
    "owa_px_1b2c3d4e": {"_type": "site", "name": "ha.docker.lan", "ip": "192.168.1.10", "port": "8123",
                        "ws": "1", "enabled": "1", "net": ["lan"]},
    "owa_px_2c3d4e5f": {"_type": "site", "name": "portainer.docker.lan", "ip": "192.168.1.10", "port": "9000",
                        "ws": "1", "enabled": "0", "net": ["lan"]},
}


def demo_text(model: dict[str, dict], conf_md5: str = "") -> str:
    return ("@@nginx\nnginx version: nginx/1.26.3\n@@pids\nnginx\n@@main\n/etc/nginx/uci.conf 1\n/var/lib/nginx/uci.conf 1\n"
            f"/etc/nginx/uci.conf.template 1\n@@nc\n/etc/nginx/uci.conf\n@@confsum\n{conf_md5}\n@@uci\n{dhcpmod.to_uci_pkg(model, PKG)}\n@@net\n{dhcpmod.DEMO_NET}\n@@end\n")


def demo_apply(model: dict[str, dict], info: dict):
    op, sid = info.get("op"), info.get("id", "")
    if op == "px_del":
        model.pop(sid, None)
    elif op == "px_toggle" and sid in model:
        model[sid]["enabled"] = "1" if info["enabled"] else "0"
    elif op in ("px_add", "px_edit"):
        d = info["data"]
        model[sid] = {"_type": "site", "name": d["name"], "ip": d["ip"], "port": str(d["port"]),
                      "ws": "1" if info["ws"] else "0", "enabled": "1" if info.get("enabled", True) else "0",
                      "net": list(d["nets"])}


def demo_test(sites: list[dict]) -> str:  # noqa: D401
    return "\n".join(f"{s['name']} {'000' if s['port'] == 9000 else ('502' if s['port'] % 7 == 0 else '200')}"
                     for s in sites if s["enabled"] and s["valid"])
