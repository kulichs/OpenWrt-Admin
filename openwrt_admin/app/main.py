"""OpenWrt-Admin - Home Assistant add-on."""
from __future__ import annotations

import asyncio
import datetime
import hashlib
import re
import ipaddress
import json
import math
import logging
import os
import secrets
import time
import unicodedata
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from urllib.parse import quote

import asyncssh
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from jinja2 import pass_context

from . import actions, devnames as devnamesmod, ha, i18n, maint, dhcp as dhcpmod, dns as dnsmod, firewall as fwmod, blocks as blockmod, portfwd as fwdmod, zones as zonemod, vlans as vlanmod, netwiz, proxy as pxmod, rules as rulemod, wg as wgmod, history as histmod, hostkeys, safeapply, radios as radiomod, services as svcmod, stats as statsmod, switch as switchmod, topology, wired as wiredmod
from .collector import APConfig, APState, band_of, collect_ap, collect_router, norm_band, parse_host_port
from . import collector
from .demo import demo_router, demo_scan, demo_states, demo_switch, demo_visitors
from .snmp import SnmpError

DATA = Path(os.environ.get("OWADMIN_DATA", "/data"))
OPTIONS = DATA / "options.json"
KEYFILE = DATA / "id_ed25519"
HISTFILE = DATA / "client_history.sqlite"   # historie Wi-Fi klientu (useky na AP)
HOSTKEYFILE = DATA / "known_hosts.json"      # otisky klicu SSH serveru (TOFU, hostkeys.py)
SEENFILE = DATA / "wired_seen.json"   # posledni zname misto kabelovych zarizeni (AP + port)
KNOWNFILE = DATA / "known_devices.json"  # MAC, ktere add-on uz videl (upozorneni na nova zarizeni)
NAMESFILE = DATA / "device_names.json"  # jmena zarizeni dana v aplikaci (Pojmenovat v historii)
UPDATESFILE = DATA / "updates.json"   # posledni kontrola aktualizaci
BACKUPS = DATA / "backups"            # zalohy konfigurace (sysupgrade -b) – soucast zaloh HA
INGRESS_IPS = {"172.30.32.2", "127.0.0.1"}
ALLOW_ALL = os.environ.get("OWADMIN_ALLOW_ALL") == "1"

logging.basicConfig(level=os.environ.get("OWADMIN_LOGLEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("openwrt_admin")
logging.getLogger("asyncssh").setLevel(logging.WARNING)

BASE_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=BASE_DIR / "templates")


# ---------------------------------------------------------------- konfigurace a klic

DEFAULT_PING = [{"name": "Cloudflare", "host": "1.1.1.1"}, {"name": "Google DNS", "host": "8.8.8.8"}]
TRAFFIC_SOURCES = ("auto", "nlbwmon", "conntrack", "off")

def load_options() -> dict:
    opts = {"aps": [], "ssh_user": "root", "poll_interval": 30, "dhcp_router": "", "router_name": "Router", "demo": False,
            "full_access": [], "read_access": [], "refresh_interval": 30, "language": "auto",
            "ha_names": True, "names": [], "notify_new_devices": True, "notify_service": "", "notify_random_mac": True,
            "update_check_hours": 12, "backup_interval_days": 7, "backup_keep": 10, "switches": [],
            "stats": True, "stats_interval": 5, "ping_targets": list(DEFAULT_PING), "ping_devices": True,
            "traffic_source": "auto", "top_clients": 10, "ha_sensors": False, "ha_sensors_interval": 30,
            "new_device_hours": 24, "radio_scan": False, "client_history_days": 30, "all_tabs": False}
    if OPTIONS.exists():
        opts.update(json.loads(OPTIONS.read_text()))
    return opts


def load_key() -> asyncssh.SSHKey:
    if not KEYFILE.exists():
        DATA.mkdir(parents=True, exist_ok=True)
        key = asyncssh.generate_private_key("ssh-ed25519", comment="ha-openwrt-admin")
        key.write_private_key(str(KEYFILE))
        KEYFILE.chmod(0o600)
        key.write_public_key(str(KEYFILE) + ".pub")
        log.info("Vygenerovan novy SSH klic %s", KEYFILE)
    return asyncssh.read_private_key(str(KEYFILE))


# ---------------------------------------------------------------- stav a poller

def split_devices(opts: dict) -> tuple[list[dict], dict | None]:
    """Jen definovana zarizeni ze seznamu `aps`: type ap (vychozi) / router.
    Zpetna kompatibilita: zastaraly `dhcp_router` bez zarizeni typu router -> zarizeni se stejnou IP
    se stane routerem; kdyz takove neni, vznikne router z `dhcp_router` + `router_name`."""
    items = [dict(i) for i in opts.get("aps") or []]
    router = next((i for i in items if i.get("type") == "router"), None)
    if router is None and opts.get("dhcp_router"):
        host, port = parse_host_port(str(opts["dhcp_router"]))
        router = next((i for i in items if i.get("host") == host), None)
        if router is None:
            router = {"name": str(opts.get("router_name") or "Router"), "host": host, "port": port}
        else:
            log.info("dhcp_router %s = zarizeni %s -> pouzije se jako router (doporuceno: type: router)", host, router["name"])
    extra = [i for i in items if i.get("type") == "router" and i is not router]
    for i in extra:
        log.warning("Vice zarizeni s type: router, %s se bere jako AP", i["name"])
    aps = [i for i in items if i is not router]
    return aps, router


class Store:
    def __init__(self):
        self.opts = load_options()
        self.key = load_key()
        self.pubkey = self.key.export_public_key().decode().strip()
        self.ap_items, self.router_item = split_devices(self.opts)
        self.aps: list[APState] = [APState(name=a["name"], host=a["host"]) for a in self.ap_items]
        # spravovane switche pres SNMP (jen cteni)
        self.switch_items: list[dict] = [dict(x) for x in self.opts.get("switches") or [] if x.get("name") and x.get("host")]
        self.switches: list[APState] = [APState(name=x["name"], host=x["host"], kind="switch") for x in self.switch_items]
        self.leases: dict[str, dict] = {}
        self.router: APState | None = (APState(name=self.router_item["name"], host=self.router_item["host"], kind="router")
                                       if self.router_item else None)
        self.last_poll = 0.0
        self.seen: dict[str, dict] = self._load_seen()
        self.ha_users: dict[str, dict] | None = None   # uzivatele HA {id: {username, name, admin}} (role bez seznamu)
        self.ha_users_err = ""
        self.armed: dict[str, float] = {}               # zarizeni -> do kdy na nem bezi pojistka (odpocet navratu)
        self.cfg_hash: dict[tuple[str, str], str] = {}  # (zarizeni, balik uci) -> md5 `uci show` z posledniho cteni
        hostkeys.init(None if self.opts.get("demo") else HOSTKEYFILE)
        days = int(self.opts.get("client_history_days", 30) or 0)
        try:
            self.history = histmod.History(None if self.opts.get("demo") else HISTFILE,
                                           max(days, 1) if self.opts.get("demo") else days)
        except Exception as e:  # noqa: BLE001 - bez historie, ale aplikace bezi
            log.warning("Historie klientu nejde otevrit (%s) - vypnuta", e)
            self.history = histmod.History(None, 0)
        self.history_demo_filled = False
        self.hist_wifi_seen: dict[str, float] = {}     # MAC -> kdy naposledy na Wi-Fi (viz hist_obs)
        self.wired_state: dict | None = None
        # jmena a IP zarizeni: {mac: {ip, hostname, src, lease}} – viz build_info()
        self.info: dict[str, dict] = {}
        self.ha_names: dict[str, str] = {}
        self.ha_status = "off"   # off / ok / chybova hlaska
        self.ha_fetched = 0.0
        self.lock = asyncio.Lock()
        self.ap_locks: dict[str, asyncio.Lock] = {}
        self.pending: dict[str, tuple[float, dict[str, list[actions.SsidChange]]]] = {}
        # udrzba
        self.known = maint.KnownDevices(KNOWNFILE) if not self.opts.get("demo") else maint.KnownDevices(Path("/nonexistent"))
        self.devnames = devnamesmod.DeviceNames(None if self.opts.get("demo") else NAMESFILE)
        if self.opts.get("demo"):   # ukazka jmena z aplikace (Historie -> Pojmenovat)
            self.devnames.data = {"02:00:00:00:10:04": {"name": "TV Office", "note": "old TV, usually off", "by": "admin",
                                                        "ts": time.time() - 5 * 86400}}
        self.updates: dict[str, dict] = self._load_json(UPDATESFILE) if not self.opts.get("demo") else {}
        self.upd_busy: set[str] = set()   # prave bezici kontrola aktualizaci
        self.versions: dict = {}        # https://downloads.openwrt.org/.versions.json
        self.versions_ts = 0.0
        self.ha_lang = ""
        self.notify_status = ""         # posledni chyba odeslani upozorneni
        self.backup_busy: set[str] = set()
        self.ban_meta: dict[str, dict] = {}  # mac -> {until, ssid} – blokace zadane z add-onu
        # statistiky (rychlosti, ping, top klienti) – jen v pameti, posledni hodina
        self.stats = statsmod.Stats(self.stats_interval)
        self.stats_conn: asyncssh.SSHClientConnection | None = None   # trvale SSH spojeni k routeru
        self.stats_last = 0.0
        self.demo_feed = statsmod.DemoFeed() if self.opts.get("demo") else None
        self.sensor_status = ""   # posledni vysledek odeslani senzoru do HA
        self.sensor_count = 0
        self._bad_hosts: set[str] = set()
        self.scans: dict[tuple[str, str], dict] = {}   # (ap, radio) -> {ts, cells, error} – sken okoli
        self.pending_cmds: dict[str, tuple[float, str, dict[str, list[str]]]] = {}  # token -> (ts, druh, {ap: prikazy})
        # sluzby, adblock, banIP – nacita se az pri otevreni stranky Sluzby (poller zustava lehky)
        self.svc: dict[str, dict] = {}                 # zarizeni -> vysledek services.parse_all
        self.svc_pending: dict[str, tuple[float, str, list[str], dict]] = {}  # token -> (ts, zarizeni, prikazy, info)
        self.svc_demo: dict[str, dict] = {}            # demo: stav adblocku/banIP po akcich
        self.dhcp: dict | None = None                  # DHCP routeru (dhcp.build) – nacita se se zalozkou DHCP
        self.dhcp_demo: dict = {k: dict(v) for k, v in dhcpmod.DEMO_UCI.items()}
        self.dhcp_demo_wan: list[str] = []            # demo: DNS na WAN
        self.fw: dict | None = None                    # firewall routeru (firewall.build)
        self.fw_demo: dict[str, bool] = {}             # demo: zapnuto/vypnuto pravidel a presmerovani
        self.fw_demo_blocks: dict[str, dict] = {}       # demo: blokace (sekce -> pravidlo + radky cronu)
        self.fw_demo_fwd: dict[str, dict | None] = {}   # demo: presmerovani portu (sekce -> data, None = smazano)
        self.fw_demo_zops: list[dict] = []              # demo: zmeny mapy zon (politiky, pruchody)
        self.vl: dict | None = None                     # prehled VLAN (router + AP)
        self.px: dict | None = None                     # reverse proxy na routeru (proxy.build)
        self.px_test: dict | None = None                # posledni test jmen z routeru {ts, codes}
        self.px_demo_md5: str | None = None             # demo: otisk "souboru na routeru"
        self.wg: dict | None = None                     # WireGuard na routeru (wg.build)
        self.wg_demo: dict = wgmod.demo_model()         # demo: uci network (jen WireGuard)
        self.px_demo: dict = {k: dict(v) for k, v in pxmod.DEMO_UCI.items()}   # demo: uci owadmin_proxy
        self.demo_net_cmds: list[str] = []              # demo: uci prikazy pruvodce siti (network/dhcp/firewall)
        self.demo_ap_cmds: dict[str, list[str]] = {}    # demo: VLAN pridane / odebrane na AP
        self.features: dict[str, list[str]] = {}         # posledni znamy stav volitelnych funkci (collector.FEAT_CMD)
        self.demo_features: list[str] = list(collector.FEATURES)
        self.demo_rule_cmds: list[str] = []             # demo: pravidla firewallu (nove, uprava, smazani, poradi)

    @staticmethod
    def _load_json(path: Path) -> dict:
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError):
            return {}

    @property
    def router_name(self) -> str:
        return self.router_item["name"] if self.router_item else ""

    def _cfg(self, item: dict) -> APConfig:
        """SSH uzivatel: u zarizeni `user`, jinak spolecny `ssh_user` (vychozi root)."""
        return APConfig(name=item["name"], host=item["host"], port=int(item.get("port") or 22),
                        user=str(item.get("user") or self.opts.get("ssh_user") or "root"))

    def router_cfg(self) -> APConfig | None:
        return self._cfg(self.router_item) if self.router_item else None

    def ap(self, name: str) -> APState:
        """AP nebo router podle jmena (vse, co ma stranku a akce)."""
        for d in [*self.aps, self.router, *self.switches]:
            if d is not None and d.name == name:
                return d
        raise HTTPException(404, "device not found")

    def cfg(self, name: str) -> APConfig:
        item = next((i for i in [*self.ap_items, self.router_item] if i and i["name"] == name), None)
        if not item:
            raise HTTPException(404, "device not found")
        return self._cfg(item)

    @property
    def router_ok(self) -> bool:
        return bool(self.router and self.router.online)

    @property
    def router_error(self) -> str | None:
        return self.router.error if self.router else None

    def ap_lock(self, name: str) -> asyncio.Lock:
        return self.ap_locks.setdefault(name, asyncio.Lock())

    def ssid_groups(self) -> list[dict]:
        """SSID napric AP: [{ssid, items:[{ap, section, device, band, network, hidden, disabled, ...}]}]."""
        groups: dict[str, list] = {}
        for ap in self.aps:
            bands = {r["name"]: r.get("band", "") for r in ap.radios}
            live = {s["radio"]: s for s in ap.ssids}
            for i in ap.wifi_ifaces:
                if i["mode"] not in ("ap", ""):
                    continue
                band = norm_band(bands.get(i["device"], "")) or \
                    band_of((live.get(i["device"]) or {}).get("freq"))
                groups.setdefault(i["ssid"], []).append({**i, "ap": ap.name, "band": band})
        return [{"ssid": k, "items": v} for k, v in sorted(groups.items(), key=lambda kv: kv[0].lower())]

    async def poll(self):
        async with self.lock:
            if self.opts.get("demo"):
                self.aps, self.leases = demo_states()
                if self.router:
                    self.router = demo_router(self.router.name, self.router.host)
                # ukazka "naposledy videno": vypnuta TV na portu 4 AP-Office
                self.seen = {"02:00:00:00:10:04": {"ap": "AP-Office", "port": "5", "ts": time.time() - 3 * 3600,
                                                   "hostname": "tv-office", "ip": "192.168.1.13"}}
                # ukazka jmen z HA: Wi-Fi klienti bez jmena (ESPHome s pevnou IP)
                nameless = [c["mac"] for a in self.aps for c in a.clients if c["mac"] not in self.leases]
                self.ha_names = {m: f"esp-{n}" for m, n in zip(nameless, ["teplomer-obyvak", "rele-garaz", "plyn"])}
                # jmena z HA i pro par zarizeni s DHCP (zbytek = „nezname“ v historii)
                byname = {l["hostname"]: m for m, l in self.leases.items() if l.get("hostname")}
                self.ha_names.update({byname[h]: n for h, n in [("phone-anna", "Telefon Anna"), ("laptop", "Notebook"),
                                                                 ("nas", "NAS"), ("homeassistant", "Home Assistant"),
                                                                 ("printer", "Tiskárna")] if h in byname})
                self.ha_status = "ok"
                if self.router:
                    self.router.arp.update({f"192.168.1.{60 + i}": m for i, m in enumerate(nameless)})
                    # rezervace pro zarizeni, ktera ted nejsou v siti (vypnuta / mimo Wi-Fi)
                    self.router.static_hosts = {"02:00:00:00:20:01": {"name": "tv-bedroom", "ip": "192.168.1.207"},
                                                "02:00:00:00:20:02": {"name": "phone-guest", "ip": "192.168.1.208"},
                                                "02:00:00:00:20:03": {"name": "xbox", "ip": "192.168.1.218"},
                                                "02:00:00:00:30:01": {"name": "mailserver", "ip": "192.168.100.7"}}
                self.info = self.build_info()
                if self.router:
                    self.router.mac = "02:00:00:00:00:01"
                sw_items = self.switch_items or [{"name": "Switch-Core", "host": "192.168.1.5"}]
                self.switches = [demo_switch(x["name"], x["host"], self.aps, "02:00:00:00:00:01") for x in sw_items[:1]]
                self.attach_router_to_switches()
                self.wired_state = wiredmod.locate(self.l2(), self.router, self.info, self.seen, known=self._known())
                self.stats.update_wifi(time.time(), self.aps)
                self.stats.update_radios(time.time(), self.aps)
                if not self.history_demo_filled:      # demo: 24 h vymyslene historie klientu (cteni se nezapisuje)
                    self.history_demo_filled = True
                    histmod.demo_fill(self.history, time.time(), [a.name for a in self.aps if a.online],
                                      self.hist_obs()[0], demo_visitors([a.name for a in self.aps if a.online],
                                                                         [s.name for s in self.switches],
                                                                         self.router.name if self.router else ""))
                for ap in self.aps:  # demo: hodina historie vytizeni kanalu
                    for r in ap.radios:
                        sv = r.get("survey")
                        ser = self.stats.radio_util.setdefault((ap.name, r["name"]), statsmod.Series(360)) if sv else None
                        if ser is not None and len(ser.d) < 2:
                            base = 100 * sv["busy"] / max(1, sv["active"])
                            for k in range(120, 0, -1):
                                ser.add(time.time() - k * 30, max(0.0, base * (0.7 + 0.6 * abs(math.sin(k / 9)))))
                # ukazka: zablokovany klient na HomeWiFi (oba AP)
                for ap in self.aps:
                    ap.bans_ok = ap.online
                    ap.bans = [{"mac": "02:00:00:00:40:01", "ifname": x["ifname"], "ssid": x["ssid"]}
                               for x in ap.ssids if x["ssid"] == "HomeWiFi"] if ap.online else []
                self.ban_meta.setdefault("02:00:00:00:40:01", {"until": time.time() + 2400, "ssid": "HomeWiFi"})
                # ukazka: nove zarizeni (stitek „nove“) a aktualizace
                self.known.data = {"02:00:00:00:30:01": {"first": time.time() - 2 * 3600, "last": time.time()}}
                for v in demo_visitors([], [], ""):  # nezname navstevy z historie = nove (upozorneni)
                    self.known.data.setdefault(v["mac"], {"first": time.time() - v["ago"][0] * 3600,
                                                          "last": time.time() - v["ago"][1] * 3600})
                self.versions = {"stable_version": "25.12.3", "oldstable_version": "24.10.6"}
                # ts mladsi nez boot demo AP (uptime ~2 h), jinak by vysledek byl "zastaraly" (updates_stale)
                self.updates = {a.name: {"ts": time.time() - 3600, "error": "", "pkgs": pk, "release": a.release}
                                for a, pk in zip(
                    [*([self.router] if self.router else []), *self.aps],
                    [[{"name": "dnsmasq-full", "old": "2.91-r1", "new": "2.91-r2"}],
                     [{"name": "hostapd-utils", "old": "2025.08.26~1", "new": "2025.08.26~2"},
                      {"name": "libubox20251010", "old": "2025.10.10~1", "new": "2025.10.10~2"}], [], []])}
                if self.router:     # demo: na routeru je vse (bez "+ Dalsi"); testy si stav meni
                    self.router.features = list(self.demo_features)
                self._remember_features()
                self.last_poll = time.time()
                return
            user = self.opts.get("ssh_user", "root")
            cfgs = [self._cfg(a) for a in self.ap_items]
            tasks = [collect_ap(c, self.key) for c in cfgs]
            rc = self.router_cfg()
            wake = self.wake_ips()
            n_sw = len(self.switch_items)
            tasks += [switchmod.collect_switch(x["name"], x["host"], str(x.get("community") or "public"),
                                               int(x.get("port") or 161)) for x in self.switch_items]
            if rc:
                tasks.append(collect_router(rc, self.key, wake=wake))
            res = await asyncio.gather(*tasks)
            if rc:
                self.router, leases = res.pop()
                self.leases = leases or self.leases
            self.switches = list(res[len(res) - n_sw:]) if n_sw else []
            self.aps = list(res[:len(res) - n_sw]) if n_sw else list(res)
            self.attach_router_to_switches()
            await self.refresh_ha()
            self.info = self.build_info()
            self.wired_state = wiredmod.locate(self.l2(), self.router, self.info, self.seen, known=self._known())
            self.stats.update_wifi(time.time(), self.aps)
            self.stats.update_radios(time.time(), self.aps)
            if self.history.enabled:
                try:
                    obs, online = self.hist_obs()
                    await asyncio.to_thread(self.history.observe, time.time(), obs, online)
                except Exception as e:  # noqa: BLE001 - historie nesmi shodit cteni
                    log.warning("Historie klientu: %s", e)
            self._save_seen()
            self._remember_features()
            self.drop_stale_updates()
            self.last_poll = time.time()
        await self.track_new()

    # ------------------------------------------------------------ statistiky
    @property
    def stats_interval(self) -> int:
        try:
            return min(60, max(2, int(self.opts.get("stats_interval", 5) or 5)))
        except (TypeError, ValueError):
            return 5

    @property
    def stats_on(self) -> bool:
        return bool(self.opts.get("stats", True))

    @property
    def traffic_source(self) -> str:
        v = str(self.opts.get("traffic_source") or "auto")
        return v if v in TRAFFIC_SOURCES else "auto"

    def ping_plan(self) -> list[tuple[str, str, str, str]]:
        """[(klic, jmeno, adresa, druh)] – co pinga router: cile z `ping_targets` (internet), a s `ping_devices`
        i brana poskytovatele (WAN gateway), AP a switche. Jen zadane nebo zname adresy, zadne skenovani."""
        out, keys = [], set()

        def add(key, name, host, kind):
            host = str(host or "").strip()
            if not statsmod.valid_host(host):
                if host and host not in self._bad_hosts:
                    self._bad_hosts.add(host)
                    log.warning("Ping: neplatna adresa %r (%s) se preskoci", host, name)
                return
            k, n = key, 2
            while k in keys:
                k, n = f"{key}_{n}", n + 1
            keys.add(k)
            out.append((k, str(name or host), host, kind))
        for x in self.opts.get("ping_targets") or []:
            if isinstance(x, dict):
                add("net:" + statsmod.slug(str(x.get("name") or x.get("host") or "")), x.get("name"), x.get("host"), "internet")
        if self.opts.get("ping_devices", True):
            wan = next((i for i in (self.router.interfaces if self.router else []) if i.get("wan") and i.get("gateway")), None)
            if wan:
                add("gw", "WAN gateway", wan["gateway"], "gateway")
            for d in [*self.switches, *self.aps]:
                add("dev:" + statsmod.slug(d.name), d.name, d.host.split(":")[0], "device")
        return out

    def internet_keys(self) -> list[str]:
        return [k for k, p in self.stats.pings.items() if p.kind == "internet"]

    def is_local_fn(self):
        resolve = topology.net_resolver(self.router)
        return lambda ip: resolve(ip) is not None

    def resolve_host(self, mac: str, ip: str) -> dict:
        """Jmeno a IP klienta podle MAC (nlbwmon) nebo IP (conntrack)."""
        if mac and mac in self.info:
            e = self.info[mac]
            return {"hostname": e.get("hostname", ""), "ip": e.get("ip", "") or ip, "mac": mac}
        if ip:
            for m, e in self.info.items():
                if e.get("ip") == ip:
                    return {"hostname": e.get("hostname", ""), "ip": ip, "mac": m}
        return {"hostname": "", "ip": ip, "mac": mac}

    async def _stats_conn(self, rc: APConfig) -> asyncssh.SSHClientConnection:
        if self.stats_conn is None:
            conn = await asyncssh.connect(rc.host, port=rc.port, username=rc.user, client_keys=[self.key],
                                          known_hosts=None, connect_timeout=10, keepalive_interval=30)
            hostkeys.verify(conn, rc.host, rc.port)
            self.stats_conn = conn
        return self.stats_conn

    def _stats_close(self):
        if self.stats_conn is not None:
            try:
                self.stats_conn.close()
            except Exception:  # noqa: BLE001
                pass
            self.stats_conn = None

    async def _stats_router(self, now: float, plan: list[tuple]):
        rc = self.router_cfg()
        if not rc:
            return
        rp = self.stats.ping_target("router", rc.name, rc.host, "router")
        cmd = statsmod.router_cmd([p[2] for p in plan], self.traffic_source)
        try:
            conn = await self._stats_conn(rc)
            t0 = time.monotonic()
            await asyncio.wait_for(conn.run("true", check=False), 5)
            rp.add(now, round((time.monotonic() - t0) * 1000, 1))
            res = await asyncio.wait_for(conn.run(cmd, check=False), 20)
            out = res.stdout if isinstance(res.stdout, str) else (res.stdout or b"").decode(errors="replace")
            self.stats.feed_router(now, out, [p[0] for p in plan], self.is_local_fn())
        except (OSError, asyncssh.Error, asyncio.TimeoutError) as e:
            rp.add(now, None)
            self.stats.router_error = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
            log.debug("Statistiky z routeru: %s", self.stats.router_error)
            self._stats_close()

    async def _stats_switch(self, now: float, item: dict, sw: APState):
        try:
            c = await switchmod.read_counters(item["host"], str(item.get("community") or "public"), int(item.get("port") or 161))
            self.stats.feed_switch(now, sw.name, c, sw.ports)
        except (OSError, SnmpError) as e:
            self.stats.switch_errors[sw.name] = f"{type(e).__name__}: {e}"

    def _demo_clients(self) -> list[tuple[str, str]]:
        ap_macs = {a.mac for a in self.l2() if a.mac}
        return [(m, e["ip"]) for m, e in self.info.items() if e.get("ip") and m not in ap_macs][:30]

    def _demo_tick(self, ts: float, dt: float, plan: list[tuple]):
        text = self.demo_feed.router_text(ts, [p[2] for p in plan], dt, self._demo_clients())
        self.stats.feed_router(ts, text, [p[0] for p in plan], self.is_local_fn())
        if self.router:
            self.stats.ping_target("router", self.router.name, self.router.host, "router").add(ts, round(1.5 + (ts % 7) / 10, 1))
        for sw in self.switches:
            self.stats.feed_switch(ts, sw.name, self.demo_feed.switch_counters(ts, sw.name, sw.ports, dt), sw.ports)

    async def stats_tick(self):
        if not self.stats_on:
            return
        now = time.time()
        plan = self.ping_plan()
        for k, name, host, kind in plan:
            self.stats.ping_target(k, name, host, kind)
        self.stats.prune_pings({p[0] for p in plan} | ({"router"} if self.router_item else set()))
        if self.opts.get("demo"):
            if not self.last_poll:
                return
            step = self.stats_interval
            if not self.stats_last:  # demo: rovnou hodina historie (grafy, screenshoty)
                for k in range(statsmod.HISTORY // step, 0, -1):
                    self._demo_tick(now - k * step, step, plan)
            else:
                self._demo_tick(now, now - self.stats_last, plan)
            self.stats_last = now
            return
        tasks = [self._stats_router(now, plan)]
        for item in self.switch_items:
            sw = next((x for x in self.switches if x.name == item["name"]), None)
            if sw and sw.online and sw.ports:
                tasks.append(self._stats_switch(now, item, sw))
        await asyncio.gather(*tasks)
        self.stats_last = now

    def router_ifaces(self) -> list[dict]:
        """Rozhrani routeru se statistikami: WAN, LAN, VLANy, pak ostatni (tunely); bez loopbacku.
        Vic rozhrani na jednom zarizeni (wan + wan6 na eth0) = jeden radek, prednost ma zapnute."""
        if not self.router:
            return []
        cand = sorted((i for i in self.router.interfaces if i.get("device") in self.stats.ifaces),
                      key=lambda i: (not i.get("up"), "6" in i["name"], i["name"]))
        out, seen = [], set()
        for i in cand:
            if i["device"] not in seen:
                seen.add(i["device"])
                out.append(i)
        return sorted(out, key=lambda i: (not i.get("wan"), i["name"] != "lan", i.get("vlan") is None, i.get("vlan") or 0, i["name"]))

    def wan_load(self) -> tuple | None:
        wan = next((i for i in self.router_ifaces() if i.get("wan") and i.get("up")), None)
        return self.stats.iface_rate(wan["device"]) if wan else None

    def link_loads(self) -> dict[str, tuple]:
        """Provoz na privodu kazdeho AP/switche (z citacu portu switche): {jmeno: (k zarizeni, od zarizeni)}."""
        out: dict[str, tuple] = {}
        if self.wan_load():
            out["__wan__"] = self.wan_load()
        w = self.wired_state or {}
        parents = w.get("parent") or {}
        by_name = {x.name: x for x in self.l2()}
        for a in self.l2():
            par = by_name.get(parents.get(a.name, ""))
            if par is not None and par.kind == "switch" and a.mac:
                port = wiredmod.analyze(par, self.router)["local"].get(a.mac)
                if port:
                    d, u = self.stats.port_rate(par.name, port.split(":")[1])
                    if d is not None:
                        out[a.name] = (d, u)
            elif a.kind == "switch" and a.online:
                up = wiredmod.uplink_port(a, self.router)
                if up:
                    d, u = self.stats.port_rate(a.name, up["num"])
                    if d is not None:  # uplink: in do switche = smerem dolu od routeru
                        out[a.name] = (u, d)
        return out

    def stats_view(self) -> dict:
        st = self.stats
        ifaces = []
        for i in self.router_ifaces():
            e = st.ifaces[i["device"]]
            ifaces.append({**i, "rx": e["rx"].last, "tx": e["tx"].last, "pps": e["pps"].last,
                           "peak_rx": e["rx"].peak(), "peak_tx": e["tx"].peak(),
                           "spark": statsmod.spark([e["rx"].values(), e["tx"].values()], 220, 34)})
        wan = next((x for x in ifaces if x.get("wan")), None)
        groups = {"internet": [], "gateway": [], "router": [], "device": []}
        for p in st.pings.values():
            groups.setdefault(p.kind, []).append(p)
        inet = groups["internet"]
        top = st.top_clients(int(self.opts.get("top_clients", 10) or 10), self.resolve_host)
        tmax = max((r["down"] for r in top), default=0) or 1
        wifi = []
        for c in self.all_clients():
            r = st.wifi.get((c["ap"], c["mac"]))
            if r and r[0] + r[1] > 0:
                wifi.append({**c, "down": r[0], "up": r[1]})
        wifi.sort(key=lambda c: -(c["down"] + c["up"]))
        port_devs = {}
        for sw in self.switches:
            for p in self.port_table(sw):
                port_devs[(sw.name, p["num"])] = {"alias": p.get("alias", ""), "speed": p.get("speed", 0),
                                                  "devices": [d.get("hostname") or d.get("mac") for d in p["devices"]]}
        ports = []
        for r in st.busiest_ports(12):
            e = r.pop("series")
            ports.append({**r, **port_devs.get((r["switch"], r["num"]), {}),
                          "spark": statsmod.spark([e["down"].values(), e["up"].values()], 160, 28)})
        return {"ifaces": ifaces, "wan": wan, "temps": st.temps, "temp": st.temp.last,
                "temp_spark": statsmod.spark([st.temp.values()], 120, 28, vmax=max(80.0, st.temp.peak()), area=False),
                "load": st.load, "pings": groups, "inet_ok": any(p.ok for p in inet) if inet else None,
                "inet_ms": min((p.last for p in inet if p.last is not None), default=None),
                "top": top, "top_max": tmax, "source": st.traffic.source, "wifi": wifi[:10],
                "ports": ports, "router_error": st.router_error, "switch_errors": st.switch_errors,
                "updated": st.router_ts, "interval": self.stats_interval}

    def _remember_features(self):
        """Offline zarizeni (features None) si necha posledni znamy stav – zalozky neblikaji."""
        for d in [self.router, *self.aps]:
            if d is not None and d.features is not None:
                self.features[d.name] = list(d.features)

    def feat(self, name: str) -> list[str] | None:
        """Co je na zarizeni nainstalovane; None = nevime nebo volba all_tabs -> ukazat vsechno."""
        if self.opts.get("all_tabs"):
            return None
        return self.features.get(name)

    def has(self, name: str, feature: str) -> bool:
        f = self.feat(name)
        return f is None or feature in f

    def missing(self, name: str) -> list[str]:
        f = self.features.get(name)
        return [] if f is None else [x for x in collector.FEATURES if x not in f]

    async def publish_sensors(self):
        top = self.stats.top_clients(int(self.opts.get("top_clients", 10) or 10), self.resolve_host)
        ents = statsmod.ha_entities(self.stats, self.router.name if self.router else "router", self.router_ifaces(), top,
                                    self.switches, self.internet_keys(), radiomod.radio_rows(self.aps, self.stats.util()),
                                    self.aps)
        try:
            if self.router and self.has(self.router.name, "wg"):
                await self.load_wg(max_age=50)
            ents += wgmod.ha_entities(self.wg if self.wg and "ifaces" in self.wg else None, statsmod.slug)
        except Exception as e:  # noqa: BLE001 - senzory jsou bonus
            log.warning("WireGuard senzory: %s", e)
        self.sensor_count = len(ents)
        if self.opts.get("demo") or not os.environ.get("SUPERVISOR_TOKEN"):
            self.sensor_status = "demo"
            return
        try:
            await asyncio.to_thread(ha.set_states, ents)
            self.sensor_status = "ok"
        except Exception as e:  # noqa: BLE001 - senzory jsou bonus
            self.sensor_status = f"{type(e).__name__}: {e}"
            log.warning("Senzory do HA: %s", self.sensor_status)

    # ------------------------------------------------------------ radia
    def own_ids(self) -> tuple[set[str], set[str]]:
        """BSSID a SSID vlastnich AP (pro odliseni od sousedu ve skenu)."""
        bss = {b for a in self.aps for r in a.radios for b in r.get("bssids") or []}
        ssids = {x["ssid"] for a in self.aps for x in a.ssids if x.get("ssid")}
        return bss, ssids

    def mark_own(self, cells: list[dict]) -> list[dict]:
        bss, ssids = self.own_ids()
        names = {b: a.name for a in self.aps for r in a.radios for b in r.get("bssids") or []}
        for c in cells:
            c["own"] = c["bssid"] in bss or (bool(c["essid"]) and c["essid"] in ssids)
            c["own_ap"] = names.get(c["bssid"], "")
        return cells

    async def scan_radio(self, ap: APState, radio: dict) -> dict:
        ifn = next(iter(radio.get("ifnames") or []), "")
        key = (ap.name, radio["name"])
        if self.opts.get("demo"):
            await asyncio.sleep(1)
            res = {"ts": time.time(), "cells": self.mark_own(demo_scan(radio)), "error": ""}
        else:
            try:
                cmd = radiomod.scan_cmd(ifn)
            except ValueError:
                res = {"ts": time.time(), "cells": [], "error": "no interface"}
            else:
                async with self.ap_lock(ap.name):
                    r = await actions.run(self.cfg(ap.name), self.key, cmd, timeout=40)
                cells = radiomod.parse_scan(r.output) if r.ok else []
                res = {"ts": time.time(), "cells": self.mark_own(cells),
                       "error": "" if cells else (r.output.strip().splitlines() or ["?"])[-1][:200]}
        self.scans[key] = res
        log.info("Sken %s %s: %d siti%s", ap.name, radio["name"], len(res["cells"]),
                 f" ({res['error']})" if res["error"] else "")
        return res

    def radio(self, ap_name: str, radio_name: str) -> tuple[APState, dict] | None:
        a = next((x for x in self.aps if x.name == ap_name and x.online), None)
        r = next((x for x in (a.radios if a else []) if x["name"] == radio_name), None)
        return (a, r) if r else None

    def scan_cells(self) -> list[dict]:
        """Vysledky vsech skenu dohromady (kazda cizi sit jednou, nejsilnejsi signal)."""
        merged: dict[str, dict] = {}
        for sc in self.scans.values():
            for c in sc.get("cells") or []:
                if c["bssid"] not in merged or (c["signal"] or -200) > (merged[c["bssid"]]["signal"] or -200):
                    merged[c["bssid"]] = c
        return list(merged.values())

    def add_pending(self, kind: str, plan: dict[str, list[str]]) -> str:
        now = time.time()
        self.pending_cmds = {k: v for k, v in self.pending_cmds.items() if now - v[0] < 600}
        token = secrets.token_urlsafe(16)
        self.pending_cmds[token] = (now, kind, plan)
        return token

    def svc_devices(self) -> list[APState]:
        """Zarizeni s OpenWrt (router + AP), switche ne."""
        return [d for d in [self.router, *self.aps] if d is not None and d.kind != "switch"]

    async def load_services(self, only: str | None = None, max_age: float = 15.0, force: bool = False):
        """Nacte sluzby zarizeni (only = jen jedno). Jen cteni – do syslogu zarizeni se nic nezapisuje."""
        now = time.time()

        async def one(d: APState):
            if only and d.name != only:
                return
            if not force and now - (self.svc.get(d.name) or {}).get("ts", 0) < max_age:
                return
            if self.opts.get("demo"):
                text = svcmod.demo_text(d.name, d.kind == "router", self.svc_demo.get(d.name))
                self.svc[d.name] = svcmod.parse_all(text)
                return
            if not d.online:
                self.svc[d.name] = {"ts": now, "services": [], "adblock": None, "banip": None, "error": d.error or "offline"}
                return
            r = await actions.run(self.cfg(d.name), self.key, svcmod.SVC_CMD, timeout=30, audit=False)
            res = svcmod.parse_all(r.output)
            if res["error"] and not r.ok:
                res["error"] = r.output[-300:]
            self.svc[d.name] = res
        await asyncio.gather(*(one(d) for d in self.svc_devices()))

    def _take_hash(self, dev: str, out: str) -> str:
        """Odriznout otisky konfigurace z vystupu cteni a zapamatovat si je (kontrola zastaraleho nahledu)."""
        out, hashes = safeapply.split_hash(out)
        for pkg in ("network", "dhcp", "firewall", pxmod.PKG):
            if pkg in hashes:
                self.cfg_hash[(dev, pkg)] = hashes[pkg]
        return out

    def cfg_base(self, dev: str, pkgs: list[str]) -> dict[str, str]:
        """Otisky balicku zarizeni z posledniho cteni (ze kterych nahled vznikl); neznamy balik se nekontroluje."""
        return {p: self.cfg_hash[(dev, p)] for p in pkgs if (dev, p) in self.cfg_hash}

    async def load_dhcp(self, max_age: float = 60.0, force: bool = False):
        """DHCP routeru (jen cteni, bez zapisu do logu routeru)."""
        r = self.router
        if not r or (not force and self.dhcp and time.time() - self.dhcp["ts"] < max_age):
            return
        if self.opts.get("demo"):
            extra = "\n".join(l for l in netwiz.uci_sim("", self.demo_net_cmds, "network").splitlines()
                              if re.match(r"network\.\w+(=interface|\.(proto|ipaddr|netmask)=)", l))
            self.dhcp = dhcpmod.build(dhcpmod.demo_text(self.dhcp_demo, self.leases, self.dhcp_demo_wan, extra))
            return
        if not r.online:
            self.dhcp = {"ts": time.time(), "error": r.error or "offline"}
            return
        res = await actions.run(self.cfg(r.name), self.key, dhcpmod.READ_CMD + "\n" + safeapply.hash_cmd(["dhcp"]),
                                timeout=30, audit=False)
        out = self._take_hash(r.name, res.output)
        m = dhcpmod.build(out)
        if m["error"] and not res.ok:
            m["error"] = res.output[-300:]
        self.dhcp = m

    async def load_fw(self, max_age: float = 60.0, force: bool = False):
        """Firewall routeru – jen cteni (bez zapisu do logu routeru)."""
        r = self.router
        if not r or (not force and self.fw and time.time() - self.fw["ts"] < max_age):
            return
        if self.opts.get("demo"):
            now = time.strftime("%Y-%m-%d %H:%M")
            extra = ""
            cron = []
            for sid, b in self.fw_demo_blocks.items():
                extra += (f"firewall.{sid}=rule\nfirewall.{sid}.name='OWA: {b['label']}'\nfirewall.{sid}.src='*'\n"
                          f"firewall.{sid}.dest='wan'\nfirewall.{sid}.target='REJECT'\nfirewall.{sid}.enabled='{1 if b['enabled'] else 0}'\n"
                          f"firewall.{sid}.src_mac=" + " ".join(f"'{x.upper()}'" for x in b["macs"]) + "\n")
                cron += b["lines"]
            text = zonemod.demo_text(fwdmod.demo_lines(self.fw_demo_fwd, fwmod.DEMO), self.fw_demo_zops)
            if self.demo_net_cmds:
                text = netwiz.uci_sim(text, self.demo_net_cmds, "firewall")
            if self.demo_rule_cmds:
                text = netwiz.uci_sim(text, self.demo_rule_cmds, "firewall")
            text = text.replace("@@dispatch", extra + "@@dispatch").replace(
                "@@end", "@@cron\n" + "\n".join(cron) + f"\n@@now\n{now}\n@@end")
            m = fwmod.build(text)
            for it in m["rules"] + m["redirects"]:
                if it["id"] in self.fw_demo:
                    it["enabled"] = self.fw_demo[it["id"]]
            self.fw = m
            return
        if not r.online:
            self.fw = {"ts": time.time(), "error": r.error or "offline"}
            return
        res = await actions.run(self.cfg(r.name), self.key, fwmod.READ_CMD + "\n" + safeapply.hash_cmd(["firewall"]),
                                timeout=30, audit=False)
        out = self._take_hash(r.name, res.output)
        m = fwmod.build(out)
        if m["error"] and not res.ok:
            m["error"] = res.output[-300:]
        self.fw = m

    async def load_px(self, max_age: float = 60.0, force: bool = False):
        """Reverse proxy na routeru (nginx + owadmin_proxy) – jen cteni, bez zapisu do logu routeru."""
        r = self.router
        if not r or (not force and self.px and time.time() - self.px["ts"] < max_age):
            return
        if self.opts.get("demo"):
            m = pxmod.build(pxmod.demo_text(self.px_demo))   # demo: soubor na "routeru" = posledni ulozeny stav
            if self.px_demo_md5 is None:
                self.px_demo_md5 = hashlib.md5(pxmod.render_conf(m["sites"], m["nets"]).encode()).hexdigest()
            m["conf_md5"] = self.px_demo_md5
            self.px = m
            return
        if not r.online:
            self.px = {"ts": time.time(), "error": r.error or "offline"}
            return
        res = await actions.run(self.cfg(r.name), self.key, pxmod.READ_CMD + "\n" + safeapply.hash_cmd([pxmod.PKG]),
                                timeout=30, audit=False)
        m = pxmod.build(self._take_hash(r.name, res.output))
        if m["error"] and not res.ok:
            m["error"] = res.output[-300:]
        self.px = m

    async def load_wg(self, max_age: float = 60.0, force: bool = False):
        """WireGuard na routeru – jen cteni, bez soukromych klicu a PSK (wg.READ_CMD), bez zapisu do logu routeru."""
        r = self.router
        if not r or (not force and self.wg and time.time() - self.wg["ts"] < max_age):
            return
        if self.opts.get("demo"):
            self.wg = wgmod.build(wgmod.demo_text(self.wg_demo))
            return
        if not r.online:
            self.wg = {"ts": time.time(), "error": r.error or "offline"}
            return
        res = await actions.run(self.cfg(r.name), self.key, wgmod.READ_CMD + "\n" + safeapply.hash_cmd(["network"]),
                                timeout=30, audit=False)
        m = wgmod.build(self._take_hash(r.name, res.output))
        if m["error"] and not res.ok:
            m["error"] = res.output[-300:]
        self.wg = m

    async def load_vlans(self, max_age: float = 60.0, force: bool = False):
        """Prehled VLAN: site a SSID routeru a vsech AP (jen cteni, bez zapisu do logu zarizeni)."""
        if not force and self.vl and time.time() - self.vl["ts"] < max_age:
            return
        devs_in = [*([self.router] if self.router else []), *self.aps]

        async def one(d) -> dict:
            is_router = d is self.router
            if self.opts.get("demo"):
                text = vlanmod.DEMO.get("router" if is_router else d.name, "")
                if is_router and self.demo_net_cmds:
                    text = netwiz.uci_sim(text, self.demo_net_cmds, "network")
                if not is_router and self.demo_ap_cmds.get(d.name):
                    text = netwiz.uci_sim(text, self.demo_ap_cmds[d.name], "network")
                    text = netwiz.uci_sim(text, self.demo_ap_cmds[d.name], "wireless")
                if not d.online or not text:
                    return {**vlanmod.build_device(d.name, "", is_router), "error": d.error or "offline"}
                return vlanmod.build_device(d.name, text, is_router)
            if not d.online:
                return {**vlanmod.build_device(d.name, "", is_router), "error": d.error or "offline"}
            res = await actions.run(self.cfg(d.name), self.key, vlanmod.READ_CMD + "\n" + safeapply.hash_cmd(["network"]),
                                    timeout=25, audit=False)
            dv = vlanmod.build_device(d.name, self._take_hash(d.name, res.output), is_router)
            if dv["error"] and not res.ok:
                dv["error"] = res.output[-300:]
            return dv

        devs = list(await asyncio.gather(*(one(d) for d in devs_in)))
        macs = {a.name: a.mac for a in self.aps if a.mac}
        if self.router:
            macs[self.router.name] = self.router_mac()
        sws = [vlanmod.switch_view({"name": sw.name, "error": sw.error if not sw.online else "", "ports": sw.ports,
                                    "arl": sw.arl or {}}, devs, macs) for sw in self.switches]
        rows, issues = vlanmod.compare(devs, sws)
        self.vl = {"ts": time.time(), "devs": devs, "sws": sws, "rows": rows, "issues": issues}

    def arp_ips(self) -> set[str]:
        """IP, ktere router vidi v ARP (i zarizeni s pevnou IP mimo DHCP) – navrh volne IP je vynecha."""
        return set((self.router.arp or {}).keys()) if self.router else set()

    def add_svc_pending(self, ap: str, cmds: list[str], info: dict) -> str:
        now = time.time()
        kind = info.get("uci")   # otisk konfigurace, ze ktere nahled vznikl -> pri Pouzit se overi na zarizeni
        if kind == "firewall":
            info["base"] = {ap: self.cfg_base(ap, ["firewall"])}
        elif kind == "dhcp":
            info["base"] = {ap: self.cfg_base(ap, ["dhcp"])}
        elif kind == "proxy":
            info["base"] = {ap: self.cfg_base(ap, [pxmod.PKG, *(["dhcp"] if info.get("dns") else [])])}
        elif kind == "wg":
            info["base"] = {ap: self.cfg_base(ap, ["network"])}
        elif kind == "wgnet":
            info["base"] = {ap: self.cfg_base(ap, ["network", "firewall"])}
        elif kind == "net":
            info["base"] = {ap: self.cfg_base(ap, ["network", "dhcp", "firewall"])}
        elif kind == "apnet":
            info["base"] = {n: self.cfg_base(n, ["network"]) for n in info.get("per_ap") or {}}
        self.svc_pending = {k: v for k, v in self.svc_pending.items() if now - v[0] < 600}
        token = secrets.token_urlsafe(16)
        self.svc_pending[token] = (now, ap, cmds, info)
        return token

    def demo_svc_apply(self, ap: str, info: dict):
        """Demo: zmena stavu po akci, aby stranka ukazala vysledek."""
        st = self.svc_demo.setdefault(ap, {})
        cur = self.svc.get(ap) or {}
        adb, ban = cur.get("adblock") or {}, cur.get("banip") or {}
        st.setdefault("adb_allow", list(adb.get("allow", []))); st.setdefault("adb_block", list(adb.get("block", [])))
        st.setdefault("ban_allow", list(ban.get("allow", []))); st.setdefault("ban_block", list(ban.get("block", [])))
        op = info.get("op")
        if op == "adb_suspend":
            m = int(info.get("minutes") or 0)
            st["adb_paused_until"] = time.time() + m * 60 if m else -1
        elif op in ("adb_resume", "adb_reload"):
            st["adb_paused_until"] = 0
        elif op == "adb_cron_set":
            st["adb_cron"] = info["line"]
        elif op == "adb_cron_del":
            st["adb_cron"] = ""
        elif op in ("adb_list", "ban_list"):
            pre = "adb" if op == "adb_list" else "ban"
            lst, other = st[f"{pre}_{info['target']}"], st[f"{pre}_{'block' if info['target'] == 'allow' else 'allow'}"]
            if info["action"] == "add":
                if info["value"] not in lst:
                    lst.append(info["value"])
                if info["value"] in other:
                    other.remove(info["value"])
            elif info["value"] in lst:
                lst.remove(info["value"])

    def radios_edit(self, plan: list[dict] | None) -> list[dict]:
        """Radky formulare pro upravu radii: moznosti z iwinfo a predvyplnena hodnota (navrh nebo nastaveni)."""
        pl = {(p["ap"], p["radio"]): p for p in plan or []}
        out = []
        for a in self.aps:
            if not a.online:
                continue
            for r in a.radios:
                p = pl.get((a.name, r["name"]))
                cfg_ch, cfg_ht, cfg_tx = str(r.get("channel", "")), str(r.get("htmode") or ""), str(r.get("txpower") or "auto")
                out.append({"ap": a.name, "radio": r["name"], "band": r.get("band", ""), "up": r.get("up"),
                            "channels": radiomod.channel_options(r), "htmodes": radiomod.htmode_options(r),
                            "txpowers": radiomod.txpower_options(r), "cfg_channel": cfg_ch, "cfg_htmode": cfg_ht,
                            "cfg_txpower": cfg_tx,
                            # z navrhu jen to, co navrh opravdu meni (kanal i pri "auto" – navrh = pevny kanal)
                            "sel_channel": str(p["new"]["channel"]) if p and (p["new"]["channel"] != p["cur"]["channel"]
                                                                              or cfg_ch in ("auto", "0")) else cfg_ch,
                            "sel_htmode": p["new"]["htmode"] if p and p["new"]["htmode"] != p["cur"]["htmode"] else cfg_ht,
                            "sel_txpower": str(p["new"]["txpower"]) if p and p["new"]["txpower"] is not None
                            and p["new"]["txpower"] != p["cur"]["txpower"] else cfg_tx,
                            "why": p["why"] if p else [], "planned": bool(p and p["changed"])})
        return out

    def radios_view(self) -> dict:
        rows = radiomod.radio_rows(self.aps, self.stats.util())
        for r in rows:
            ser = self.stats.radio_util.get((r["ap"], r["radio"]))
            r["util_avg"] = ser.avg() if ser else None
            r["spark"] = statsmod.spark([ser.values()], 140, 26, vmax=100) if ser and len(ser.d) > 1 else None
            r["scan"] = self.scans.get((r["ap"], r["radio"]))
        bands = sorted({r["band"] for r in rows if r["band"]}, key=lambda b: (b[:1] != "2", b))
        cells = self.scan_cells()
        return {"rows": rows, "warnings": radiomod.warnings(rows) + radiomod.scan_warnings(rows, self.scans),
                "maps": [radiomod.channel_map(rows, b, cells) for b in bands],
                "offline": [a.name for a in self.aps if not a.online],
                "scan_on": bool(self.opts.get("radio_scan") or self.opts.get("demo")), "scanned": bool(self.scans)}

    # ------------------------------------------------------------ switche
    def l2(self) -> list[APState]:
        """Zarizeni s tabulkou MAC adres pro umisteni kabelovych zarizeni: switche a AP."""
        return [*self.switches, *self.aps]

    def router_mac(self) -> str:
        if self.router and self.router.mac:
            return self.router.mac
        ip = self.router.host.split(":")[0] if self.router else ""
        return next((a.arp[ip] for a in self.aps if ip and ip in a.arp), "")

    def attach_router_to_switches(self):
        """Switch nema ARP: uplink pozna podle MAC routeru (z routeru nebo z ARP tabulky AP)."""
        mac = self.router_mac()
        ip = self.router.host.split(":")[0] if self.router else ""
        for sw in self.switches:
            sw.arp = {ip: mac} if ip and mac else {}

    # ------------------------------------------------------------ nova zarizeni
    def _t(self):
        lang = self.opts.get("language") if self.opts.get("language") in i18n.LANGUAGES else (i18n.normalize(self.ha_lang) or "en")
        return i18n.translator(lang)

    def where(self, l: dict, t) -> str:
        e = ha.md_escape
        if l.get("ap"):
            return t("notify.where_wifi", ap=e(l["ap"]), ssid=e(l.get("ssid", "")))
        if l.get("cable_ap"):
            return t("notify.where_port", ap=e(l["cable_ap"]), port=e(l.get("cable_port", "?")))
        return t("notify.where_router")

    async def track_new(self):
        """MAC v siti, ktere add-on jeste nevidel -> notifikace v HA. AP a router se nepocitaji."""
        try:
            leases = {l["mac"]: l for l in self.lease_list(self.wired_state)}
            present = self.present(self.wired_state) - (self.wired_state or {}).get("ap_macs", set())
            new = self.known.update(present)
            self.known.save()
        except Exception:  # noqa: BLE001
            log.exception("track_new")
            return
        if not new or not self.opts.get("notify_new_devices", True):
            return
        if not self.opts.get("notify_random_mac", True):
            new = [m for m in new if not maint.is_random_mac(m)]
        if not new:
            return
        if not self.ha_lang and self.opts.get("language", "auto") == "auto":
            self.ha_lang = await ha.ha_language()
        t = self._t()
        lines = []
        for m in new:
            l = leases.get(m, {"mac": m})
            net = ("LAN" if l.get("vlan") is None else f"VLAN {l['vlan']}") + (f" ({l['iface']})" if l.get("iface") else "") \
                if l.get("known_net") else ""
            parts = [f"**{ha.md_escape(l.get('hostname') or t('notify.unknown'))}**", f"`{m}`", ha.md_escape(l.get("ip", "")),
                     ha.md_escape(net), self.where(l, t)]
            if maint.is_random_mac(m):
                parts.append(t("notify.random_mac"))
            lines.append(" · ".join(p for p in parts if p))
            log.info("Nove zarizeni: %s", lines[-1])
        title = t("notify.title", n=len(new))
        msg = "\n".join(f"- {x}" for x in lines[:20]) + (f"\n- … +{len(lines) - 20}" if len(lines) > 20 else "")
        try:
            await ha.notify(title, msg, notification_id="openwrt_admin_new_" + new[0].replace(":", ""),
                            service=self.opts.get("notify_service", ""))
            self.notify_status = "ok"
        except Exception as e:  # noqa: BLE001
            self.notify_status = f"{type(e).__name__}: {e}"
            log.warning("Upozorneni do HA se nepodarilo odeslat: %s", self.notify_status)

    # ------------------------------------------------------------ aktualizace a zalohy
    def managed(self) -> list[APState]:
        return [d for d in [self.router, *self.aps] if d is not None]

    def fresh_updates(self, d: APState) -> dict:
        """Vysledek kontroly aktualizaci, jen kdyz neni zastaraly (sysupgrade / restart od kontroly), jinak {}."""
        u = self.updates.get(d.name) or {}
        return {} if maint.updates_stale(u, d.release, d.uptime, d.updated) else u

    def update_info(self, d: APState) -> dict:
        """Pro sablony: {checked, pkgs, count, error, release}."""
        u = self.fresh_updates(d)
        return {"checked": u.get("ts", 0), "pkgs": u.get("pkgs") or [], "count": len(u.get("pkgs") or []),
                "error": u.get("error", ""), "release": maint.newer_release(d.release, self.versions) if self.versions else ""}

    def updates_total(self) -> int:
        return sum(len(self.fresh_updates(d).get("pkgs") or []) for d in self.managed())

    def drop_stale_updates(self) -> list[str]:
        """Po cteni: zahodit vysledky kontroly z doby pred sysupgrade / restartem a hned naplanovat novou kontrolu."""
        if self.opts.get("demo"):
            return []
        dropped = [d for d in self.managed() if maint.updates_stale(self.updates.get(d.name), d.release, d.uptime, d.updated)]
        if not dropped:
            return []
        for d in dropped:
            log.info("Aktualizace %s: vysledek kontroly je starsi nez firmware/restart zarizeni, zahazuji", d.name)
            self.updates.pop(d.name, None)
        self.save_updates()
        if int(self.opts.get("update_check_hours", 12) or 0) > 0:
            for d in dropped:
                if d.online and d.name not in self.upd_busy:
                    asyncio.create_task(self.check_one(d))
        return [d.name for d in dropped]

    def save_updates(self):
        try:
            tmp = UPDATESFILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.updates))
            tmp.replace(UPDATESFILE)
        except OSError as e:
            log.warning("Nelze ulozit %s: %s", UPDATESFILE, e)

    async def check_one(self, d: APState):
        if self.opts.get("demo"):
            return
        if d.name in self.upd_busy:
            return
        self.upd_busy.add(d.name)
        try:
            async with self.ap_lock(d.name):
                res = await maint.check_updates(self.cfg(d.name), self.key, d.pkg or "apk")
        finally:
            self.upd_busy.discard(d.name)
        # po cteni behem kontroly muze byt APState novy objekt; offline cteni ma release prazdny
        cur = next((x for x in self.managed() if x.name == d.name), d)
        res["release"] = cur.release or d.release   # firmware v dobe kontroly (maint.updates_stale)
        self.updates[d.name] = res
        self.save_updates()
        log.info("Aktualizace %s: %d balicku%s", d.name, len(self.updates[d.name]["pkgs"]),
                 f" ({self.updates[d.name]['error']})" if self.updates[d.name]["error"] else "")

    async def refresh_versions(self):
        if time.time() - self.versions_ts < 6 * 3600:
            return
        self.versions_ts = time.time()
        try:
            self.versions = await asyncio.to_thread(maint.fetch_versions)
        except Exception as e:  # noqa: BLE001 - bez internetu jen nebude videt nova verze
            log.info("Verze OpenWrt nezjisteny: %s", e)

    def backups(self, d: APState) -> list[dict]:
        return maint.list_backups(BACKUPS, d.name)

    async def backup_one(self, d: APState) -> tuple[bool, str]:
        if d.name in self.backup_busy:
            return False, "busy"
        self.backup_busy.add(d.name)
        try:
            async with self.ap_lock(d.name):
                ok, msg = await maint.backup(self.cfg(d.name), self.key, BACKUPS, d.name,
                                             int(self.opts.get("backup_keep", 10) or 10))
        finally:
            self.backup_busy.discard(d.name)
        log.info("Zaloha %s: %s", d.name, msg if ok else "chyba: " + msg)
        return ok, msg

    async def maintenance(self):
        """Jednou za cas: kontrola aktualizaci a automaticke zalohy (postupne, ne naraz)."""
        if self.opts.get("demo"):
            return
        now = time.time()
        hours = int(self.opts.get("update_check_hours", 12) or 0)
        if hours > 0:
            await self.refresh_versions()
            for d in self.managed():
                if d.online and now - (self.updates.get(d.name) or {}).get("ts", 0) > hours * 3600:
                    await self.check_one(d)
        days = int(self.opts.get("backup_interval_days", 7) or 0)
        if days > 0:
            for d in self.managed():
                last = next(iter(self.backups(d)), None)
                if d.online and (not last or now - last["ts"] > days * 86400):
                    await self.backup_one(d)

    def bans(self, ap_name: str | None = None) -> list[dict]:
        """Zablokovani klienti: z hostapd list_bans; u AP bez list_bans (starsi hostapd) podle toho, co zadal add-on."""
        now = time.time()
        self.ban_meta = {m: v for m, v in self.ban_meta.items() if v["until"] > now}
        rows: dict[tuple, dict] = {}
        for a in self.aps:
            if not a.online:
                continue
            items = list(a.bans)
            if not a.bans_ok:  # nevime – ukazat blokace zadane z add-onu na AP s tim SSID
                items += [{"mac": m, "ifname": x["ifname"], "ssid": v["ssid"]} for m, v in self.ban_meta.items()
                          for x in a.ssids if x["ssid"] == v["ssid"]]
            for b in items:
                r = rows.setdefault((b["mac"], b["ssid"]), {"mac": b["mac"], "ssid": b["ssid"], "aps": [],
                                                            "until": (self.ban_meta.get(b["mac"]) or {}).get("until", 0),
                                                            "hostname": (self.info.get(b["mac"]) or {}).get("hostname", "")})
                if a.name not in r["aps"]:
                    r["aps"].append(a.name)
        out = sorted(rows.values(), key=lambda r: (r["hostname"] or "~" + r["mac"]).lower())
        return [r for r in out if ap_name is None or ap_name in r["aps"]]

    WAKE_EVERY = 240  # s; switch zapomina MAC po ~5 min, castejsi ping neni potreba
    _last_wake = 0.0

    def wake_ips(self) -> list[str]:
        """IP kabelovych zarizeni, ktera router vidi, ale zadny AP je nema na portu (switch je zapomnel).
        Router je pingne -> pri dalsim nacteni je switch AP zase zna. Jen kdyz nejaky AP umi tabulku switche."""
        if not self.router or not self.router.online or not any(a.arl for a in self.l2()) or self.wired_state is None:
            return []
        now = time.time()
        if now - self._last_wake < self.WAKE_EVERY:
            return []
        self._last_wake = now
        try:
            return [l["ip"] for l in self.lease_list(self.wired_state)
                    if l["online"] and l["ip"] and not l["ap"] and not l["cable_ap"] and not l["is_ap"]
                    and l["known_net"] and l["ip"] != self.router.host.split(":")[0]]
        except Exception:  # diagnosticka vec, nesmi shodit sber
            log.exception("wake_ips")
            return []

    def port_table(self, ap) -> list[dict]:
        """Fyzicke porty zarizeni pro stranku AP/routeru: stav, rychlost, role a zarizeni na portu."""
        if not ap.online or not ap.ports:
            return []
        a = wiredmod.analyze(ap, self.router) if ap.arl else {"uplink": set(), "cpu": set(), "local": {}}
        up = wiredmod.uplink_port(ap, self.router) if ap.kind != "router" else None
        wan_devs = {i.get("device") for i in ap.interfaces if i.get("wan")}
        on_port: dict[str, list[dict]] = {}
        w = self.wired_state or {}
        for d in (w.get("by_ap") or {}).get(ap.name, []):
            on_port.setdefault(str(d["port"]), []).append(d)
        parents = (self.wired_state or {}).get("parent") or {}
        ap_names = {x.mac: x.name for x in self.l2() if x.mac and x is not ap and parents.get(x.name) == ap.name}
        for mac, port in a["local"].items():  # AP zapojene za timto AP
            if mac in ap_names:
                on_port.setdefault(port.split(":")[1], []).append({"mac": mac, "hostname": ap_names[mac], "ap": True})
        # na uplink portu: nadrazene zarizeni (switch / AP), jinak router
        par = (w.get("parent") or {}).get(ap.name) or (self.router.name if self.router and ap.kind != "router" else "")
        out = []
        for p in ap.ports:
            if p["id"] in a["cpu"]:
                role = "cpu"
            elif p["id"] in a["uplink"] or (up and p["id"] == up["id"]):
                role = "uplink"
            elif p["id"] in wan_devs:
                role = "wan"
            else:
                role = "local" if p["kind"] == "switch" or ap.kind != "router" else "lan"
            devs = on_port.get(p["num"], []) if p["kind"] == "switch" else []
            if role == "uplink" and par:
                devs = [{"mac": "", "hostname": par, "ap": True}] + devs
            row = {**p, "role": role, "label": wiredmod.speed_label(p["speed"]), "devices": devs}
            if ap.kind == "switch":  # provoz z citacu SNMP (statistiky)
                row["load_down"], row["load_up"] = self.stats.port_rate(ap.name, p["num"])
            out.append(row)
        return out

    def switch_diag(self, ap) -> dict | None:
        """Diagnostika switche AP pro stranku AP: porty, MAC, uplink/CPU, pamet 'naposledy videno'."""
        if not ap.online:
            return None
        info = self.info or {}
        a = wiredmod.analyze(ap, self.router)
        wifi = {c["mac"] for x in self.aps for c in x.clients}
        ap_macs = {x.mac: x.name for x in self.l2() if x.mac}
        if self.router and self.router.mac:
            ap_macs[self.router.mac] = self.router.name
        ports = []
        for port in sorted(ap.arl, key=lambda p: (p.split(":")[0], int(p.split(":")[1]) if p.split(":")[1].isdigit() else 99)):
            role = "uplink" if port in a["uplink"] else ("cpu" if port in a["cpu"] else "local")
            macs = []
            for m in ap.arl[port]:
                e = info.get(m) or {}
                macs.append({"mac": m, "name": e.get("hostname") or ap_macs.get(m, ""), "ip": e.get("ip", ""),
                             "gw": m in a["gw_macs"], "wifi": m in wifi, "ap": m in ap_macs})
            ports.append({"port": port, "num": port.split(":")[1], "role": role, "macs": macs})
        mem = []
        for m, v in (self.seen or {}).items():
            if v.get("ap") == ap.name:
                e = info.get(m) or {}
                mem.append({"mac": m, "name": e.get("hostname") or v.get("hostname", ""), "ip": e.get("ip") or v.get("ip", ""),
                            "port": v.get("port", "?"), "ts": v.get("ts", 0),
                            "live": m in a["local"]})
        mem.sort(key=lambda x: (str(x["port"]), x["name"] or "~"))
        return {"has_arl": bool(ap.arl), "gw_ip": a["gw_ip"], "gw_found": bool(a["gw_macs"]),
                "uplink": bool(a["uplink"]), "ports": ports, "memory": mem}

    def devices(self) -> list[dict]:
        """Vsechna spravovana zarizeni (AP + router) pro souhrn na prehledu."""
        out = [{"name": a.name, "online": a.online} for a in [*self.switches, *self.aps]]
        if self.router:
            out.insert(0, {"name": self.router.name, "online": self.router.online})
        return out

    # ------------------------------------------------------------ historie (Wi-Fi i kabel)
    WIFI_MEMORY = 86400   # s – MAC videna na Wi-Fi se tak dlouho nebere jako kabel u routeru (AP muze byt offline)
    WIFI_CABLE_GAP = 600  # s – MAC videna na Wi-Fi se tak dlouho nebere jako kabel na portu (switch ji jeste pamatuje)

    def is_unknown(self, mac: str) -> bool:
        """Nezname zarizeni = bez jmena od spravce: neni v names, v aplikaci, v registru HA ani nema rezervaci na routeru.
        (src se na to nehodi – aktivni zapujcka prepise "static" na "dhcp".)"""
        if (self.info.get(mac) or {}).get("src", "") in ("manual", "app", "ha"):
            return False
        if mac in self.devnames.data:
            return False
        return not (self.router and mac in self.router.static_hosts)

    def hist_obs(self) -> tuple[list[dict], set[str]]:
        """Jedno cteni pro historii: Wi-Fi klienti, kabelova zarizeni na portech AP / switchu (wired.locate) a zarizeni
        jen v ARP routeru (port neznamy). Kazde se siti = rozhrani routeru podle IP. -> (zaznamy, jmena online zarizeni).
        Kabel na portu, za kterym je jine spravovane AP / switch, je "weak": jen prodlouzi uz otevreny usek na kabelu
        (AP MAC zapomnel driv nez switch nad nim -> jinak falesne prepojeni)."""
        resolve = topology.net_resolver(self.router)
        now = time.time()
        w = self.wired_state or {"by_ap": {}, "ap_macs": set()}
        router_on = bool(self.router and self.router.online)
        router_arp = set(self.router.arp.values()) if router_on else set()
        wifi_seen = self.hist_wifi_seen
        out: list[dict] = []
        seen: set[str] = set()

        def add(mac: str, c: dict):
            ip = (self.info.get(mac) or {}).get("ip", "")
            n = resolve(ip) if ip else None
            out.append({**c, "ip": ip, "net": (n or {}).get("iface", ""), "vlan": (n or {}).get("vlan")})
            seen.add(mac)
        for a in self.aps:
            if a.online:
                for c in a.clients:
                    wifi_seen[c["mac"]] = now
                    add(c["mac"], {**c, "kind": "wifi", "ssid_net": c.get("network", "")})
        for m, ts in list(wifi_seen.items()):
            if now - ts > self.WIFI_MEMORY:
                del wifi_seen[m]
        infra = set(w.get("ap_macs") or ()) | {x.mac for x in [*self.aps, *self.switches] if x.mac}
        l2 = {x.name: x for x in [*self.switches, *self.aps]}
        trunk: dict[str, set[str]] = {}            # zarizeni -> porty, za kterymi je jine spravovane AP / switch
        for name in w["by_ap"]:
            x = l2.get(name)
            loc = wiredmod.local_ports(x, self.router) if x is not None and x.online else {}
            trunk[name] = {pid.split(":")[-1] for m, pid in loc.items() if m in infra and m != x.mac}
        for owner, devs in w["by_ap"].items():
            for d in devs:
                # zapamatovane misto (switch MAC zapomnel) jen kdyz ho router porad zna
                if d["mac"] in seen or (d.get("stale") and d["mac"] not in router_arp):
                    continue
                if now - wifi_seen.get(d["mac"], 0) < self.WIFI_CABLE_GAP:   # telefon na chvili mimo Wi-Fi
                    continue
                c = {"mac": d["mac"], "ap": owner, "ifname": str(d["port"]), "kind": "wired"}
                if str(d["port"]) in trunk.get(owner, ()):
                    c["weak"] = True
                add(d["mac"], c)
        if router_on:
            for mac in router_arp:
                if mac in seen or mac in infra or mac in wifi_seen:
                    continue
                add(mac, {"mac": mac, "ap": self.router.name, "ifname": "", "kind": "wired", "weak": True})
        online = {x.name for x in [*self.aps, *self.switches] if x.online} | ({self.router.name} if router_on else set())
        return out, online

    def _load_seen(self) -> dict:
        if self.opts.get("demo"):
            return {}
        try:
            return json.loads(SEENFILE.read_text())
        except (OSError, ValueError):
            return {}

    def _save_seen(self):
        try:
            tmp = SEENFILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.seen))
            tmp.replace(SEENFILE)
        except OSError as e:
            log.warning("Nelze ulozit %s: %s", SEENFILE, e)

    HA_REFRESH = 600  # s

    async def refresh_ha(self, force: bool = False):
        if not self.opts.get("ha_names", True):
            self.ha_names, self.ha_status = {}, "off"
            return
        if not force and time.time() - self.ha_fetched < self.HA_REFRESH:
            return
        self.ha_fetched = time.time()
        try:
            names = await ha.fetch_names()
            if names or os.environ.get("SUPERVISOR_TOKEN"):
                self.ha_names, self.ha_status = names, "ok"
            else:
                self.ha_status = "off"
        except Exception as e:  # noqa: BLE001 - jmena z HA jsou jen bonus
            self.ha_status = f"{type(e).__name__}: {e}"
            log.warning("Jmena z Home Assistantu: %s", self.ha_status)

    def build_info(self) -> dict[str, dict]:
        """MAC -> {ip, hostname, src, lease}. Jmeno: rucne (names) > aplikace (devnames) > Home Assistant > DHCP lease > rezervace
        na routeru. IP: DHCP lease > rezervace > ARP routeru > ARP AP (zarizeni s pevnou IP)."""
        info: dict[str, dict] = {}

        def get(mac):
            return info.setdefault(mac, {"ip": "", "hostname": "", "src": "", "lease": False})
        for ap in self.aps:
            for ip, mac in ap.arp.items():
                if not get(mac)["ip"]:
                    get(mac)["ip"] = ip
        if self.router:
            for ip, mac in self.router.arp.items():
                get(mac)["ip"] = ip
            for mac, h in self.router.static_hosts.items():
                e = get(mac)
                if h.get("ip"):
                    e["ip"] = h["ip"]
                if h.get("name"):
                    e["hostname"], e["src"] = h["name"], "static"
        for mac, l in self.leases.items():
            e = get(mac)
            e["lease"] = True
            if l.get("ip"):
                e["ip"] = l["ip"]
            if l.get("hostname"):
                e["hostname"], e["src"] = l["hostname"], "dhcp"
        for mac, name in self.ha_names.items():
            e = get(mac)
            e["hostname"], e["src"] = name, "ha"
        for mac, name in self.devnames.names().items():   # Pojmenovat v historii (prednost pred HA, ne pred names)
            e = get(mac)
            e["hostname"], e["src"] = name, "app"
        for n in self.opts.get("names") or []:
            mac = str(n.get("mac", "")).strip().lower().replace("-", ":")
            if len(mac) == 17 and n.get("name"):
                e = get(mac)
                e["hostname"], e["src"] = str(n["name"]), "manual"
        return info

    def present(self, wired: dict | None = None) -> set[str]:
        """MAC, ktere jsou ted opravdu v siti: ARP routeru/AP (kompletni zaznam), Wi-Fi klienti, MAC na portu
        switche. Staticke rezervace a stare DHCP leases o pritomnosti nerikaji nic."""
        p = {c["mac"] for a in self.aps for c in a.clients}
        for a in [*self.aps, self.router]:
            if a is not None:
                p |= set(a.arp.values())
        w = wired or self.wired_state or {}
        for devs in (w.get("by_ap") or {}).values():
            p |= {d["mac"] for d in devs if not d.get("stale")}
        return p

    def _known(self) -> set[str]:
        """MAC, ktere router porad zna (DHCP lease nebo ARP) – pro drzeni 'naposledy videno'."""
        k = set(self.leases)
        if self.router:
            k |= set(self.router.arp.values())
        return k

    def wired(self) -> dict:
        if self.wired_state is None:
            self.info = self.info or self.build_info()
            self.wired_state = wiredmod.locate(self.l2(), self.router, self.info, self.seen, known=self._known())
        return self.wired_state

    def lease_list(self, wired: dict | None = None) -> list[dict]:
        """Zarizeni, ktera zna router (DHCP lease, rezervace, ARP), s Wi-Fi AP/SSID/pasmem nebo AP+portem LAN."""
        wifi = {c["mac"]: c for a in self.aps for c in a.clients}
        wired = wired or self.wired()
        cable = {d["mac"]: (ap, d["port"], d.get("stale")) for ap, devs in wired["by_ap"].items() for d in devs}
        macs = set(self.leases)
        if self.router:
            macs |= set(self.router.arp.values()) | {m for m, h in self.router.static_hosts.items() if h.get("ip")}
        present = self.present(wired)
        resolve = topology.net_resolver(self.router)
        out = []
        for mac in macs:
            e = self.info.get(mac) or {"ip": "", "hostname": "", "src": "", "lease": mac in self.leases}
            c = wifi.get(mac)
            cab = cable.get(mac)
            out.append({"mac": mac, "ip": e["ip"], "hostname": e["hostname"], "src": e["src"], "static": not e["lease"],
                        "ap": c["ap"] if c else "", "ssid": c["ssid"] if c else "", "band": c.get("band", "") if c else "",
                        "cable_ap": cab[0] if cab else "", "cable_port": cab[1] if cab else "",
                        "cable_stale": cab[2] if cab else None,
                        "is_ap": mac in wired["ap_macs"], "online": mac in present})
            n = resolve(e["ip"]) if e["ip"] else None
            out[-1].update(iface=(n or {}).get("iface", ""), vlan=(n or {}).get("vlan"), known_net=bool(n),
                           first_seen=self.known.first_seen(mac))

        def ipkey(x):
            try:
                return (0, tuple(int(p) for p in x["ip"].split(".")))
            except ValueError:
                return (1, x["ip"])
        return sorted(out, key=ipkey)

    def key_limits(self) -> dict:
        """Omezeni klice aplikace na zarizenich (Nastaveni): odkud aplikace prichazi, co je na zarizeni, navrh."""
        devs = [d for d in [*([self.router] if self.router else []), *self.aps] if d.kind != "switch"]
        rows, ips = [], []
        for d in devs:
            gated = collector.GATE in (d.key_opts or "")
            rows.append({"name": d.name, "online": d.online, "from": d.ssh_from, "found": d.key_found, "opts": d.key_opts,
                         "gated": gated, "allow": d.gate_allow, "script": d.gate_script})
            if d.online and d.ssh_from and d.ssh_from not in ips:
                ips.append(d.ssh_from)
        for r in rows:
            for ip in r["allow"]:
                if r["gated"] and ip not in ips:
                    ips.append(ip)    # uz povolene adresy neztratit (napr. druhe rozhrani HA)
        parts = self.pubkey.split()
        return {"rows": rows, "ips": ips, "keytype": parts[0] if parts else "", "keyb64": parts[1] if len(parts) > 1 else "",
                "all_gated": bool(rows) and all(r["gated"] for r in rows if r["online"]), "gate": collector.GATE,
                "allow_file": collector.GATE_ALLOW}

    def hostkey_changes(self) -> dict[str, dict]:
        """Zarizeni, jejichz klic SSH se zmenil (spojeni odmitnuto) -> {host:port: {name, old, new, ...}}."""
        if hostkeys.STORE is None or not hostkeys.STORE.changed:
            return {}
        names = {hostkeys.hostport(c["host"], int(c.get("port") or 22)): c["name"]
                 for c in [*self.ap_items, *([self.router_item] if self.router_item else [])]}
        return {hp: {**c, "name": names.get(hp, hp)} for hp, c in hostkeys.STORE.changed.items()}

    async def load_users(self):
        """Uzivatele HA pro role: kdo je administrator (prazdne full_access/read_access) a kontrola jmen v seznamech."""
        try:
            users = await ha.fetch_users()
            if users is not None:
                self.ha_users, self.ha_users_err = users, ""
        except Exception as e:  # noqa: BLE001 - bez seznamu: neadmin jen cteni
            self.ha_users_err = f"{type(e).__name__}: {e}"
            log.warning("Uzivatele HA nejde nacist: %s", self.ha_users_err)

    def all_clients(self) -> list[dict]:
        out = []
        for ap in self.aps:
            for c in ap.clients:
                e = self.info.get(c["mac"]) or self.leases.get(c["mac"], {})
                r = self.stats.wifi.get((ap.name, c["mac"]))
                out.append({**c, "ip": e.get("ip", ""), "hostname": e.get("hostname", ""), "src": e.get("src", ""),
                            "first_seen": self.known.first_seen(c["mac"]),
                            "down_bps": r[0] if r else None, "up_bps": r[1] if r else None})
        return sorted(out, key=lambda c: (c["hostname"] or "~" + c["mac"]).lower())


store: Store | None = None


async def poller():
    while True:
        try:
            await store.poll()
        except Exception:  # noqa: BLE001 - poller nesmi umrit
            log.exception("Chyba pri sberu dat")
        await asyncio.sleep(max(10, int(store.opts.get("poll_interval", 30))))


async def users_loop():
    while True:
        await store.load_users()
        await asyncio.sleep(300 if store.ha_users is not None else 60)


async def maintainer():
    await asyncio.sleep(60)  # nejdriv at se nactou zarizeni
    while True:
        try:
            await store.maintenance()
        except Exception:  # noqa: BLE001
            log.exception("Chyba pri udrzbe (aktualizace/zalohy)")
        await asyncio.sleep(600)


async def stats_loop():
    await asyncio.sleep(3)
    while True:
        t0 = time.monotonic()
        try:
            await store.stats_tick()
        except Exception:  # noqa: BLE001
            log.exception("Chyba pri sberu statistik")
        await asyncio.sleep(max(1.0, store.stats_interval - (time.monotonic() - t0)))


async def sensors_loop():
    await asyncio.sleep(20)
    while True:
        if store.opts.get("ha_sensors") and store.stats_on:
            try:
                await store.publish_sensors()
            except Exception:  # noqa: BLE001
                log.exception("Chyba pri odesilani senzoru")
        try:
            iv = max(10, int(store.opts.get("ha_sensors_interval", 30) or 30))
        except (TypeError, ValueError):
            iv = 30
        await asyncio.sleep(iv)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global store
    store = Store()
    log.info("AP: %s, router: %s, demo: %s",
             ", ".join(f"{a['name']}={a['host']}" for a in store.ap_items) or "-",
             (f"{store.router_item['name']}={store.router_item['host']}" if store.router_item else "-"),
             store.opts.get("demo"))
    tasks = [asyncio.create_task(poller()), asyncio.create_task(maintainer()), asyncio.create_task(users_loop()),
             asyncio.create_task(stats_loop()), asyncio.create_task(sensors_loop())]
    yield
    for task in tasks:
        task.cancel()
    store._stats_close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


# ---------------------------------------------------------------- uzivatel a role
# Ingress (Supervisor) posila identitu prihlaseneho uzivatele HA v hlavickach.
# Add-on je dostupny jen z Ingress IP, takze hlavicky nastavuje HA, ne prohlizec.
H_USER_ID, H_USER_NAME, H_USER_DISPLAY = "X-Remote-User-Id", "X-Remote-User-Name", "X-Remote-User-Display-Name"
ROLE_KEYS = {"full": "role.full", "read": "role.read", "none": "role.none"}


def identify(request: Request, t) -> dict:
    """Role podle UZIVATELSKEHO JMENA (nebo ID) uzivatele HA. Zobrazovane jmeno si uzivatel meni sam v profilu,
    proto se pro role nebere (jen se ukazuje). Prazdne seznamy: plny pristup jen administratori HA."""
    h = request.headers
    user = {"id": h.get(H_USER_ID, ""), "name": h.get(H_USER_NAME, "") or os.environ.get("OWADMIN_DEV_USER", ""),
            "display": h.get(H_USER_DISPLAY, "")}
    full = {u.strip().lower() for u in store.opts.get("full_access") or [] if u.strip()}
    read = {u.strip().lower() for u in store.opts.get("read_access") or [] if u.strip()}
    names = {user["name"].lower(), user["id"].lower()} - {""}
    hu = (store.ha_users or {}).get(user["id"]) if user["id"] else None
    if not full and not read:
        if hu is not None:
            role, why = ("full", t("why.no_roles_admin")) if hu["admin"] else ("read", t("why.no_roles_user"))
        elif store.ha_users is None and not os.environ.get("SUPERVISOR_TOKEN"):
            role, why = "full", t("why.no_roles")          # mimo HA (vyvoj, demo na pocitaci) – neni koho se zeptat
        else:
            role, why = "read", t("why.no_roles_unknown")
    elif not names:
        role, why = "read", t("why.no_user")
    elif names & full:
        role, why = "full", t("why.in_full")
    elif names & read:
        role, why = "read", t("why.in_read")
    elif user["display"].lower() in full | read:
        role, why = "none", t("why.display_only", d=user["display"], u=user["name"] or user["id"])
    else:
        role, why = "none", t("why.not_listed")
    return {**user, "role": role, "why": why, "label": t(ROLE_KEYS[role])}


def role_entry_issues() -> list[dict]:
    """Polozky full_access / read_access, ktere neodpovidaji zadnemu uzivatelskemu jmenu ani ID v HA
    (typicky zobrazovane jmeno z doby pred 0.32.1) -> [{entry, list, username}]."""
    if not store.ha_users:
        return []
    known = {u["username"] for u in store.ha_users.values() if u["username"]} | {i.lower() for i in store.ha_users}
    out = []
    for lst in ("full_access", "read_access"):
        for e in store.opts.get(lst) or []:
            k = e.strip().lower()
            if k and k not in known:
                hit = next((u for u in store.ha_users.values() if u["name"].strip().lower() == k), None)
                out.append({"entry": e.strip(), "list": lst, "username": (hit or {}).get("username", "")})
    return out


# ---------------------------------------------------------------- jazyk
LANG_COOKIE = "owadmin_lang"        # rucni volba v tomto prohlizeci (stranka Nastaveni)
LANG_HA_COOKIE = "owadmin_lang_ha"  # jazyk uzivatele HA, nastavuje skript v base.html z localStorage


def pick_language(request: Request) -> tuple[str, str]:
    """(kod jazyka, zdroj): browser > config > auto (jazyk HA) > Accept-Language > en."""
    lang = i18n.normalize(request.cookies.get(LANG_COOKIE))
    if lang:
        return lang, "browser"
    cfg = i18n.normalize(str(store.opts.get("language") or "auto")) if store else ""
    if cfg:
        return cfg, "config"
    lang = i18n.normalize(request.cookies.get(LANG_HA_COOKIE))
    if lang:
        return lang, "auto"
    return (i18n.from_accept_language(request.headers.get("Accept-Language")) or i18n.DEFAULT), "auto"


@app.middleware("http")
async def ingress_only(request: Request, call_next):
    if not ALLOW_ALL and request.client and request.client.host not in INGRESS_IPS:
        return JSONResponse({"detail": "Pouze pres Home Assistant Ingress"}, status_code=403)
    if request.url.path.startswith("/static/") or store is None:
        return await call_next(request)
    lang, source = pick_language(request)
    t = i18n.translator(lang)
    request.state.lang, request.state.lang_source, request.state.t = lang, source, t
    user = identify(request, t)
    request.state.user = user
    actions.ACTOR.set(user["name"] or user["display"] or "")  # do syslogu zarizeni pri akcich
    if user["role"] == "none":
        log.warning("Odepreno: %s (%s) %s %s", user["name"] or "?", user["display"], request.method, request.url.path)
        base = request.headers.get("X-Ingress-Path", "").rstrip("/")
        return templates.TemplateResponse(request, "denied.html", {"base": base, "user": user, "t": t, "lang": lang},
                                          status_code=403)
    return await call_next(request)


def require_full(request: Request):
    if request.state.user["role"] != "full":
        raise HTTPException(403, request.state.t("msg.no_permission"))


def who(request: Request) -> str:
    u = request.state.user
    return u["name"] or u["display"] or "?"


# ---------------------------------------------------------------- sablony

def fmt_bytes(n) -> str:
    if n is None:
        return "–"
    n = float(n)
    for unit in ("B", "kB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


@pass_context
def fmt_duration(ctx, s) -> str:
    if s is None:
        return "–"
    t = ctx.get("t") or i18n.translator(i18n.DEFAULT)
    s = int(s)
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, _ = divmod(s, 60)
    if d:
        return t("fmt.d_h", d=d, h=h)
    if h:
        return t("fmt.h_m", h=h, m=m)
    return t("fmt.m", m=m)


@pass_context
def fmt_interval(ctx, v) -> str:
    t = ctx.get("t") or i18n.translator(i18n.DEFAULT)
    v = int(v or 0)
    if v <= 0:
        return t("setup.refresh_off")
    return t("fmt.sec", s=v) if v < 60 else t("fmt.min", m=v // 60)


def fmt_rate(kbit) -> str:
    if not kbit:
        return "–"
    return f"{kbit / 1000:.0f} Mb/s"


def signal_class(sig) -> str:
    if sig is None:
        return ""
    return "good" if sig >= -60 else "ok" if sig >= -72 else "bad"


def fmt_clock(ts, fmt: str = "%d.%m. %H:%M") -> str:
    return time.strftime(fmt, time.localtime(ts)) if ts else "–"


@pass_context
def ago(ctx, ts) -> str:
    t = ctx.get("t") or i18n.translator(i18n.DEFAULT)
    if not ts:
        return t("fmt.never")
    s = int(time.time() - ts)
    if s < 120:
        return t("fmt.ago_s", s=s)
    if s < 7200:
        return t("fmt.ago_m", m=s // 60)
    if s < 172800:
        return t("fmt.ago_h", h=s // 3600)
    return t("fmt.ago_d", d=s // 86400)


@pass_context
def fmt_band(ctx, b) -> str:
    """Pasmo se interne drzi jako '2,4 GHz'; v jazycich s desetinnou teckou '2.4 GHz'."""
    b = b or ""
    return b if ctx.get("lang", "cs") == "cs" else b.replace(",", ".")


templates.env.filters.update(band=fmt_band, bytes=fmt_bytes, duration=fmt_duration, rate=fmt_rate, interval=fmt_interval,
                             sigclass=signal_class, ago=ago, clock=fmt_clock)
templates.env.filters["speed"] = lambda mbps: (f"{mbps / 1000:g} Gb/s" if mbps >= 1000 else f"{mbps} Mb/s") if mbps else "–"
templates.env.filters["left"] = lambda ts: max(0, int(ts - time.time()))  # zbyva sekund
templates.env.filters["bps"] = statsmod.fmt_bps
templates.env.tests["overlay_low"] = maint.overlay_low   # malo mista na overlay – upgrade balicku blokovat
templates.env.tests["risky_pkg"] = maint.is_risky   # balicky svazane s jadrem (kmod-…) – nevybirat automaticky
templates.env.filters["ms"] = lambda v: "–" if v is None else (f"{v:.1f} ms" if v < 10 else f"{v:.0f} ms")
def new_hours() -> int:
    """Jak dlouho ma zarizeni stitek „nove“ (volba new_device_hours, 0 = nikdy)."""
    try:
        return max(0, int(store.opts.get("new_device_hours", 24))) if store else 24
    except (TypeError, ValueError):
        return 24


templates.env.tests["recent"] = lambda ts, hours=None: bool(ts) and time.time() - ts < (new_hours() if hours is None else hours) * 3600
# verze statickych souboru do URL – prohlizec/Ingress jinak drzi stare style.css z cache
STATIC_VER = hashlib.md5(b"".join((BASE_DIR / "static" / f).read_bytes() for f in ("style.css", "htmx.min.js"))).hexdigest()[:10]


REFRESH_CHOICES = [0, 10, 15, 30, 60, 120, 300]
REFRESH_COOKIE = "owadmin_refresh"


def refresh_interval(request: Request) -> tuple[int, bool]:
    """(interval v s, 0 = vypnuto; True = vlastni hodnota prohlizece z cookie)."""
    c = request.cookies.get(REFRESH_COOKIE, "")
    if c.isdigit() and int(c) in REFRESH_CHOICES:
        return int(c), True
    try:
        v = int(store.opts.get("refresh_interval", 30))
    except (TypeError, ValueError):
        v = 30
    return (0 if v <= 0 else max(5, v)), False


def render(request: Request, name: str, **ctx):
    base = request.headers.get("X-Ingress-Path", "").rstrip("/")
    refresh, refresh_own = refresh_interval(request)
    return templates.TemplateResponse(request, name, {
        "base": base, "store": store, "now": time.time(), "autorefresh": True, "static_ver": STATIC_VER,
        "refresh": refresh, "refresh_own": refresh_own, "refresh_choices": REFRESH_CHOICES, "refresh_cookie": REFRESH_COOKIE,
        "t": request.state.t, "lang": request.state.lang, "lang_source": request.state.lang_source,
        "languages": i18n.NAMES, "lang_cookie": LANG_COOKIE, "lang_ha_cookie": LANG_HA_COOKIE,
        "user": request.state.user, "can_edit": request.state.user["role"] == "full", **ctx})


# ---------------------------------------------------------------- stranky

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    clients = store.all_clients()
    return render(request, "dashboard.html", page="dashboard", clients=clients, devices=store.devices())


@app.get("/clients", response_class=HTMLResponse)
async def clients_page(request: Request, q: str = "", ssid: str = "", ap: str = "", band: str = ""):
    clients = store.all_clients()
    if q:
        ql = q.lower()
        clients = [c for c in clients if ql in c["mac"] or ql in c["hostname"].lower() or ql in c["ip"]]
    if band:
        clients = [c for c in clients if c.get("band") == band]
    if ssid:
        clients = [c for c in clients if c["ssid"] == ssid]
    if ap:
        clients = [c for c in clients if c["ap"] == ap]
    ssids = sorted({c["ssid"] for a in store.aps for c in a.clients})
    return render(request, "clients.html", page="clients", clients=clients,
                  q=q, ssid=ssid, ap=ap, band=band, ssids=ssids,
                  bands=sorted({c.get("band") for a in store.aps for c in a.clients if c.get("band")}))


HIST_PERIODS = {"24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400}
HIST_COLORS = ["#2a7de1", "#e8833a", "#2fa36b", "#b05cc8", "#d64545", "#1fa5a5", "#8a8f2a", "#6b6f80"]


HIST_SHOW = ("", "wifi", "wired", "unknown")


def hist_net(x: dict) -> dict:
    """Sit useku: {iface, vlan, ssid_net} – rozhrani routeru podle IP; bez IP aspon sit SSID na AP."""
    return {"iface": x.get("net") or "", "vlan": x.get("vlan"), "ssid_net": x.get("ssid_net") or ""}


def hist_place(x: dict) -> tuple:
    """Kde se zarizeni pripojilo (pro seznam mist): Wi-Fi = (AP, SSID), kabel = (zarizeni, port)."""
    return ("wired", x["ap"], x.get("port") or "") if x.get("kind") == "wired" else ("wifi", x["ap"], x.get("ssid") or "")


@app.get("/history", response_class=HTMLResponse)
async def history_page(request: Request, period: str = "24h", mac: str = "", q: str = "", ap: str = "", roam: str = "",
                       show: str = ""):
    h = store.history
    now = time.time()
    period = period if period in HIST_PERIODS else "24h"
    show = show if show in HIST_SHOW else ""
    since = now - HIST_PERIODS[period]
    segs = await asyncio.to_thread(h.segments, since, now, mac or None) if h.enabled else {}
    first = await asyncio.to_thread(h.first_seen, list(segs)) if h.enabled and show == "unknown" else {}
    aps = [a.name for a in [*([store.router] if store.router else []), *store.switches, *store.aps]]
    for m in segs.values():
        for x in m:
            if x["ap"] not in aps:
                aps.append(x["ap"])
    used = {x["ap"] for m in segs.values() for x in m}
    shown = [a for a in aps if a in used or any(x.name == a for x in store.aps)]   # AP vzdy, switch/router jen s daty
    colors = {a: HIST_COLORS[i % len(HIST_COLORS)] for i, a in enumerate(shown)}
    span = now - since
    rows = []
    for m, ss in segs.items():
        e = store.info.get(m) or store.leases.get(m, {})
        name = e.get("hostname", "")
        ip = e.get("ip", "") or next((x["ip"] for x in reversed(ss) if x.get("ip")), "")
        if q and q.lower() not in (m + " " + name + " " + ip + " " + " ".join(x.get("net", "") for x in ss)).lower():
            continue
        if ap and not any(x["ap"] == ap for x in ss):
            continue
        if show in ("wifi", "wired") and not any(x.get("kind", "wifi") == show for x in ss):
            continue
        if show == "unknown" and not store.is_unknown(m):
            continue
        sm = histmod.summary(ss, since, now)
        if roam and not sm["roams"]:
            continue
        bars = []
        for x in ss:
            a, b = max(x["start"], since), min(x["end"], now)
            if b <= a:
                continue
            bars.append({**x, "x": (a - since) / span * 1000, "w": max((b - a) / span * 1000, 0.8),
                         "color": colors.get(x["ap"], "#888"), "dur": b - a})
        nets, places, net_keys = [], [], set()
        for x in reversed(ss):              # od nejnovejsiho
            n, p = hist_net(x), hist_place(x)
            key = (n["iface"], n["vlan"]) if n["iface"] else ("", n["ssid_net"])   # Wi-Fi a kabel ve stejne siti = jednou
            if (n["iface"] or n["ssid_net"]) and key not in net_keys:
                net_keys.add(key)
                nets.append(n)
            if p not in places:
                places.append(p)
        fs = [t for t in (store.known.first_seen(m), first.get(m)) if t]
        rows.append({"mac": m, "name": name, "ip": ip, "sum": sm, "bars": bars, "nets": nets, "places": places,
                     "first": min(fs) if fs else None, "new": store.known.first_seen(m), "last": ss[-1]["end"], "open": ss[-1]["open"],
                     "wired": all(x.get("kind") == "wired" for x in ss), "src": e.get("src", ""),
                     "dn": store.devnames.get(m)})
    if show == "unknown":
        rows.sort(key=lambda r: (not r["open"], -r["last"]))
    else:
        rows.sort(key=lambda r: (-r["sum"]["roams"], (r["name"] or "~" + r["mac"]).lower()))
    ticks = []
    step = 3 * 3600 if period == "24h" else 86400 if period == "7d" else 5 * 86400
    t0 = (int(since) // step + 1) * step
    for tt in range(t0, int(now), step):
        ticks.append({"x": (tt - since) / span * 1000, "t": tt})
    evs = histmod.events(segs.get(mac.lower(), [])) if mac else []
    sel = None
    if mac and devnamesmod.norm_mac(mac):
        m = devnamesmod.norm_mac(mac)
        last = (segs.get(m) or [{}])[-1]
        sel = {"mac": m, "name": (store.info.get(m) or {}).get("hostname", ""), "dn": store.devnames.get(m),
               "unknown": store.is_unknown(m), "net": last.get("net") or ""}
    return render(request, "history.html", sel=sel, page="history", rows=rows, period=period, periods=list(HIST_PERIODS),
                  mac=mac.lower(), q=q, ap=ap, roam=roam, show=show, shows=list(HIST_SHOW), colors=colors, ticks=ticks,
                  events=evs[:100], events_more=max(0, len(evs) - 100),
                  enabled=h.enabled, days=h.days, oldest=h.oldest(), since=since, step=step)


@app.get("/ap/{name}", response_class=HTMLResponse)
async def ap_page(request: Request, name: str):
    ap = store.ap(name)
    if ap.kind == "router":
        leases = store.lease_list()
        counts: dict[str, int] = {}
        for l in leases:
            if l["online"] and l["iface"]:
                counts[l["iface"]] = counts.get(l["iface"], 0) + 1
        return render(request, "router.html", page="ap:" + name, ap=ap, leases=leases, iface_counts=counts,
                      ports=store.port_table(ap))
    if ap.kind == "switch":
        return render(request, "switch.html", page="ap:" + name, ap=ap, ports=store.port_table(ap),
                      diag=store.switch_diag(ap), sw=next((x for x in store.switch_items if x["name"] == name), {}))
    clients = [c for c in store.all_clients() if c["ap"] == name]
    return render(request, "ap.html", page="ap:" + name, ap=ap, clients=clients, diag=store.switch_diag(ap),
                  ports=store.port_table(ap))


@app.get("/map", response_class=HTMLResponse)
async def map_page(request: Request, clients: str = "1", empty: str = "0"):
    show_clients, show_empty = clients != "0", empty == "1"
    w = store.wired()
    router_wired = [l for l in store.lease_list(w)
                    if l["online"] and not l["ap"] and not l["cable_ap"] and not l["is_ap"]
                    and (l["known_net"] or not l["ip"] or not store.router)]  # IP mimo LAN/VLAN routeru (WAN) ne
    speeds = {}
    l2 = store.l2()
    for a in l2:
        up = wiredmod.uplink_port(a, store.router) if a.online else None
        if up and up["speed"]:
            speeds[a.name] = up["speed"]
    ap_wired = {}
    resolve = topology.net_resolver(store.router)
    for name, devs in w["by_ap"].items():
        a = next((x for x in l2 if x.name == name), None)
        ap_wired[name] = []
        for d in devs:
            e = {**d, "speed": ((wiredmod.port_by_num(a, d["port"]) or {}).get("speed", 0) if a and not d.get("stale") else 0)}
            if a is not None and a.kind == "switch" and not d.get("stale"):
                e["load"] = store.stats.port_rate(a.name, d["port"])  # provoz na portu switche
            n = resolve(d["ip"]) if d.get("ip") else None
            if n:
                e["vlan"] = n["vlan"]  # barva podle site (DMZ, IoT…)
            ap_wired[name].append(e)
    topo = topology.build(store.router, l2, router_wired, request.state.t, clients=store.all_clients(),
                          show_clients=show_clients, show_empty=show_empty,
                          ap_wired=ap_wired, parent=w["parent"], speeds=speeds,
                          loads=store.link_loads() if store.stats_on else {})
    return render(request, "map.html", page="map", topo=topo, show_clients=show_clients, show_empty=show_empty)


@app.get("/radios", response_class=HTMLResponse)
async def radios_page(request: Request, plan: str = "", dfs: str = ""):
    """plan=1: formular predvyplneny navrhem (kanaly, sirky, vykon) – stranka se pak sama neobnovuje."""
    pl = radiomod.propose(store.aps, store.scan_cells(), dfs_ok=dfs == "1") if plan == "1" else None
    countries = sorted({str(r.get("country") or "") for a in store.aps for r in a.radios} - {""})
    return render(request, "radios.html", page="radios", rv=store.radios_view(), edit=store.radios_edit(pl),
                  plan=pl, plan_dfs=dfs == "1", countries=countries, autorefresh=not pl)


@app.post("/radios/preview", response_class=HTMLResponse)
async def radios_preview(request: Request):
    require_htmx(request)
    t = request.state.t
    title = t("preview.title")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    form = await request.form()
    country = str(form.get("country") or "").strip().upper() or None
    plan: dict[str, list[str]] = {}
    rows = []
    for a in store.aps:
        if not a.online:
            continue
        for r in a.radios:
            k = f"{a.name}|{r['name']}"
            if f"{k}|channel" not in form:
                continue
            ch, ht, tx = (str(form.get(f"{k}|{f}") or "") for f in ("channel", "htmode", "txpower"))
            new = {"channel": ch if ch and ch != str(r.get("channel", "")) else None,
                   "htmode": ht if ht and ht != str(r.get("htmode") or "") else None,
                   "txpower": tx if tx and tx != str(r.get("txpower") or "auto") else None,
                   "country": country if country and country != str(r.get("country") or "") else None}
            if not any(new.values()):
                continue
            err = radiomod.validate_radio(r, *new.values())
            if err:
                return result(request, title, actions.Result(False, f"{a.name} {r['name']}: {t(err)}"))
            cmds = radiomod.radio_cmds(r["name"], *new.values())
            plan.setdefault(a.name, []).extend(cmds)
            old = {"channel": r.get("channel"), "htmode": r.get("htmode"), "txpower": r.get("txpower") or "auto",
                   "country": r.get("country") or "–"}
            rows.append({"ap": a.name, "label": f"{r['name']} · {r.get('band', '')}",
                         "changes": [f"{t('radio.f_' + f)}: {old[f]} → {v}" for f, v in new.items() if v is not None],
                         "cmds": cmds,
                         "dfs": new["channel"] not in (None, "auto") and radiomod.is_dfs(int(new["channel"]))})
    if not rows:
        return result(request, title, actions.Result(False, t("msg.no_change")))
    token = store.add_pending("radio", plan)
    note = t("radio.apply_note") + (" " + t("radio.apply_dfs_note") if any(x["dfs"] for x in rows) else "")
    return render(request, "_cmd_preview.html", rows=rows, token=token, note=note)


@app.post("/pending/apply", response_class=HTMLResponse)
async def pending_apply(request: Request, token: str = Form(...)):
    """Provede cekajici uci zmenu (radia, nove SSID) po nahledu – na kazdem AP zvlast, AP paralelne."""
    require_htmx(request)
    t = request.state.t
    title = t("preview.apply_title")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    entry = store.pending_cmds.pop(token, None)
    if not entry or time.time() - entry[0] > 600:
        return result(request, title, actions.Result(False, t("msg.preview_expired")))
    _, kind, plan = entry
    log.info("%s: %s na %s", who(request), kind, ", ".join(plan))
    if store.opts.get("demo"):
        await asyncio.sleep(1)
        if kind == "new-ssid":
            for ap, cmds in plan.items():
                store.demo_ap_cmds.setdefault(ap, []).extend(cmds)
            store.vl = None
        return result(request, title, actions.Result(True, "\n".join(f"{ap}: OK (demo)" for ap in plan)))

    async def one(ap_name, cmds):
        async with store.ap_lock(ap_name):
            r = await actions.apply_uci(store.cfg(ap_name), store.key, cmds, t)
        return f"== {ap_name} ==\n{r.output}", r.ok

    res = await asyncio.gather(*(one(a, c) for a, c in plan.items()))

    async def repoll():
        await asyncio.sleep(10)  # wifi reload chvili trva
        await store.poll()
    asyncio.create_task(repoll())
    return result(request, title, actions.Result(all(ok for _, ok in res), "\n\n".join(o for o, _ in res)))


@app.post("/ssids/new/preview", response_class=HTMLResponse)
async def ssid_new_preview(request: Request, ssid: str = Form(""), key: str = Form(""), encryption: str = Form("psk2"),
                           network: str = Form(""), hidden: str = Form("")):
    """Nove SSID na vybranych radiich (nova wifi-iface sekce). Heslo se do stranky ani logu nevraci."""
    require_htmx(request)
    t = request.state.t
    title = t("preview.title")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    form = await request.form()
    targets = form.getlist("target")  # "ap|radio"
    plan: dict[str, list[str]] = {}
    rows = []
    if network.startswith("vlan:"):
        await store.load_vlans(max_age=SVC_FRESH)
    opts = _net_options(t) if network.startswith("vlan:") else []
    net_label = next((o["label"] for o in opts if o["value"] == network), network)
    for target in targets:
        ap_name, _, radio_name = target.partition("|")
        ar = store.radio(ap_name, radio_name)
        if not ar:
            continue
        a, r = ar
        ifname = _resolve_net(network, a, opts)
        if not ifname:
            key = "ssid.err_vlan_missing" if network.startswith("vlan:") else "ssid.err_network"
            return result(request, title, actions.Result(False, t(key, ap=a.name, net=net_label)))
        if any(w["ssid"] == ssid and w["device"] == r["name"] for w in a.wifi_ifaces):
            return result(request, title, actions.Result(False, t("ssid.err_exists", ap=a.name, ssid=ssid, radio=r["name"])))
        existing = {w["section"] for w in a.wifi_ifaces} | {p.split("=")[0].split(".")[1] for p in plan.get(a.name, [])
                                                              if p.endswith("=wifi-iface")}
        n = actions.NewSsid(device=r["name"], ssid=ssid, key=key, encryption=encryption, network=ifname,
                            hidden=hidden == "1")
        n.section = actions.new_section(ssid, r["name"], existing)
        err = actions.validate_new(n, t)
        if err:
            return result(request, title, actions.Result(False, err))
        cmds = actions.new_ssid_cmds(n)
        plan.setdefault(a.name, []).extend(cmds)
        rows.append({"ap": a.name, "label": f"{r['name']} · {r.get('band', '')}",
                     "changes": [t("ssid.new_row", ssid=ssid, net=ifname + (f" · {net_label}" if net_label != ifname else ""),
                                   enc=encryption)], "cmds": [actions.mask(c) for c in cmds]})
    if not rows:
        return result(request, title, actions.Result(False, t("ssid.err_no_target")))
    token = store.add_pending("new-ssid", plan)
    return render(request, "_cmd_preview.html", rows=rows, token=token, note=t("ssid.new_note"))


@app.post("/radios/scan", response_class=HTMLResponse)
async def radios_scan(request: Request, ap: str = Form(""), radio: str = Form("")):
    """Sken okolnich siti (iwinfo <if> scan) – jen s volbou radio_scan a plnym pristupem.
    Radio na chvili odskoci z kanalu, klienti muzou zaznamenat kratky vypadek."""
    require_htmx(request)
    t = request.state.t
    title = t("radio.scan")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    if not (store.opts.get("radio_scan") or store.opts.get("demo")):
        return result(request, title, actions.Result(False, t("radio.scan_disabled")))
    targets = [(a, r) for a in store.aps if a.online for r in a.radios
               if r.get("up") and (not ap or a.name == ap) and (not radio or r["name"] == radio)]
    if not targets:
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    log.info("%s: sken okoli %s", who(request), ", ".join(f"{a.name}/{r['name']}" for a, r in targets))
    by_ap: dict[str, list] = {}
    for a, r in targets:
        by_ap.setdefault(a.name, []).append((a, r))

    async def per_ap(lst):  # na jednom AP postupne, AP navzajem paralelne
        return [await store.scan_radio(a, r) for a, r in lst]
    res = [x for lst in await asyncio.gather(*(per_ap(v) for v in by_ap.values())) for x in lst]
    resp = result(request, title, actions.Result(all(not x["error"] for x in res),
                                                 t("radio.scan_done", n=sum(len(x["cells"]) for x in res))))
    resp.headers["HX-Refresh"] = "true"
    return resp


@app.get("/services")
async def services_redirect(request: Request):
    """Stara adresa (0.18.0) – sluzby jsou ted zalozka u kazdeho zarizeni."""
    devs = store.svc_devices()
    base = request.headers.get("X-Ingress-Path", "").rstrip("/")
    return RedirectResponse(f"{base}/ap/{quote(devs[0].name)}/services" if devs else f"{base}/", status_code=303)


def _svc_data(ap: APState) -> dict:
    return {"name": ap.name, "kind": ap.kind, "online": ap.online, **(store.svc.get(ap.name) or {})}


SVC_FRESH = 60.0  # s – do te doby se zalozka ukaze hned z pameti (po akci se nacita vzdy znovu)


@app.get("/ap/{name}/services", response_class=HTMLResponse)
async def device_services(request: Request, name: str):
    """Zalozka Sluzby: s cerstvymi daty hned, jinak stranka hned a obsah se dotahne (/services/body)."""
    ap = store.ap(name)
    if ap.kind == "switch":
        raise HTTPException(404, "device not found")
    fresh = time.time() - (store.svc.get(name) or {}).get("ts", 0) < SVC_FRESH
    return render(request, "services.html", page="ap:" + name, ap=ap, d=_svc_data(ap) if fresh else None,
                  autorefresh=False)


@app.get("/ap/{name}/services/body", response_class=HTMLResponse)
async def device_services_body(request: Request, name: str):
    ap = store.ap(name)
    if ap.kind == "switch":
        raise HTTPException(404, "device not found")
    await store.load_services(only=name, max_age=SVC_FRESH)
    return render(request, "_services_body.html", ap=ap, d=_svc_data(ap))


async def dhcp_apply(ap: str, cmds: list[str], summary: str, t, script: str | None = None,
                     base: dict[str, str] | None = None) -> actions.Result:
    """Zmena DHCP: pred prvni zmenou dne zaloha konfigurace routeru, pak uci + commit + reload dnsmasq."""
    dev = store.ap(ap)
    out = []
    today = time.strftime("%Y-%m-%d")
    if not any(time.strftime("%Y-%m-%d", time.localtime(b["ts"])) == today for b in store.backups(dev)):
        ok, msg = await store.backup_one(dev)
        out.append(t("dhcp.backup_done", file=msg) if ok else t("dhcp.backup_failed", err=msg))
        if not ok and msg != "busy":
            return actions.Result(False, "\n".join(out))
    lock = store.ap_lock(ap)
    async with lock:
        r = await actions.run(store.cfg(ap), store.key,
                              safeapply.guard(base) + (script or dhcpmod.apply_script(cmds, t("msg.reverted"))),
                              timeout=120 if script else 60, t=t, summary=f"{summary} ({ap})")
    if "STALE" in r.output.splitlines()[-1:]:
        r.output = t("msg.stale")
    r.output = "\n".join([*out, r.output])
    return r


def _dhcp_ctx(ap: APState) -> dict:
    m = store.dhcp or {}
    if not m.get("hosts") and m.get("error"):
        return {"m": m}
    online = {x["mac"]: x["online"] for x in store.lease_list()}
    reserved = {mac for h in m["hosts"] for mac in h["macs"]}
    suggest = {n: dhcpmod.suggest_ip(m, n, store.arp_ips()) for n in m["_nets"]}
    names = {x["mac"]: x["hostname"] for x in store.lease_list() if x["hostname"]}
    leases = [{**l, "name": l["hostname"] or names.get(l["mac"], ""), "reserved": l["mac"] in reserved,
               "left": l["expires"] - m["now"]} for l in m["leases"]]
    pools = [p for p in m["pools"] if not p["wan"] and p["subnet"]]
    for nd in m["no_dhcp"]:
        size = ipaddress.ip_network(nd["subnet"]).num_addresses
        start = 100 if size > 200 else 2
        nd["default_start"], nd["default_limit"] = start, max(1, min(150, size - start - 2))
    apk = m.get("apknew") or []
    apk_dhcp = [f for f in apk if f.rsplit("/", 1)[-1].split(".")[0].split("-")[0] == "dhcp"]
    apk_other = [f for f in apk if f not in apk_dhcp]
    return {"m": m, "online": online, "suggest": suggest, "leases": leases, "pools": pools,
            "apk_dhcp": apk_dhcp, "apk_other": apk_other,
            "nets": [n for n in m["_nets"] if not n.startswith("wan")], "tight": [p for p in pools if p["size"] and not p["ignore"] and p["free"] <= 5]}


def dhcp_prefill(mac: str, hn: str, net: str) -> dict:
    """Predvyplneni nove rezervace (odkaz z historie): jen platne hodnoty, jmeno prevedene na DHCP jmeno."""
    out = {}
    if devnamesmod.norm_mac(mac):
        out["mac"] = devnamesmod.norm_mac(mac)
    h = re.sub(r"-+", "-", re.sub(r"[^A-Za-z0-9-]", "-", unicodedata.normalize("NFKD", hn or "")
                                  .encode("ascii", "ignore").decode())).strip("-")[:63]
    if h:
        out["hn"] = h
    if re.fullmatch(r"[A-Za-z0-9_.-]{1,32}", net or ""):
        out["net"] = net
    return out


@app.get("/ap/{name}/dhcp", response_class=HTMLResponse)
async def device_dhcp(request: Request, name: str, mac: str = "", hn: str = "", net: str = ""):
    ap = store.ap(name)
    if ap.kind != "router":
        raise HTTPException(404, "device not found")
    fresh = store.dhcp and time.time() - store.dhcp["ts"] < SVC_FRESH
    return render(request, "dhcp.html", page="ap:" + name, ap=ap, ready=bool(fresh), autorefresh=False,
                  pre=dhcp_prefill(mac, hn, net), **(_dhcp_ctx(ap) if fresh else {}))


@app.get("/ap/{name}/dhcp/body", response_class=HTMLResponse)
async def device_dhcp_body(request: Request, name: str, mac: str = "", hn: str = "", net: str = ""):
    ap = store.ap(name)
    if ap.kind != "router":
        raise HTTPException(404, "device not found")
    await store.load_dhcp(max_age=SVC_FRESH)
    return render(request, "_dhcp_body.html", ap=ap, pre=dhcp_prefill(mac, hn, net), **_dhcp_ctx(ap))


def _dns_ctx(ap: APState) -> dict:
    m = store.dhcp or {}
    if not m.get("dnsmasq") and m.get("error"):
        return {"m": m}
    dom = m["dnsmasq"].get("domain") or ""
    hostnames = sorted({h["name"] for h in m["hosts"] if h["name"] and h["dns"]}, key=str.lower)
    return {"m": m, "dm": m["dnsmasq"], "wan": m["wan"], "dom": dom, "hostnames": hostnames, "presets": dnsmod.PRESETS,
            "known": sorted(dnsmod.local_names(m))}


@app.get("/ap/{name}/dns", response_class=HTMLResponse)
async def device_dns(request: Request, name: str):
    ap = store.ap(name)
    if ap.kind != "router":
        raise HTTPException(404, "device not found")
    fresh = store.dhcp and time.time() - store.dhcp["ts"] < SVC_FRESH
    return render(request, "dns.html", page="ap:" + name, ap=ap, ready=bool(fresh), autorefresh=False,
                  **(_dns_ctx(ap) if fresh else {}))


@app.get("/ap/{name}/dns/body", response_class=HTMLResponse)
async def device_dns_body(request: Request, name: str):
    ap = store.ap(name)
    if ap.kind != "router":
        raise HTTPException(404, "device not found")
    await store.load_dhcp(max_age=SVC_FRESH)
    return render(request, "_dns_body.html", ap=ap, **_dns_ctx(ap))


# ---------------------------------------------------------------- reverse proxy (nginx na routeru)

def _px_ctx(ap: APState, t) -> dict:
    m = store.px or {}
    if m.get("error") and "sites" not in m:
        return {"px": m}
    dm = store.dhcp or {}
    known = dnsmod.local_names(dm) if dm.get("dnsmasq") else set()
    tg: dict[str, str] = {}
    for ip, n in [*((h["ip"], h["name"]) for h in dm.get("hosts", [])), *((l["ip"], l["hostname"]) for l in dm.get("leases", []))]:
        if pxmod.norm_ip(ip) and not tg.get(ip):
            tg[ip] = n or ""
    targets = sorted(tg.items(), key=lambda x: ipaddress.ip_address(x[0]))
    nets = [{"name": k, "subnet": str(v["net"]), "ip": str(v["ip"])} for k, v in m["nets"].items()]
    return {"px": m, "nets": nets, "default_net": "lan" if "lan" in m["nets"] else (nets[0]["name"] if nets else ""),
            "pre": pxmod.precheck(m, t), "exposed": pxmod.exposure(store.fw, t), "known": known,
            "stale": pxmod.conf_stale(m),
            "dns": {s["name"]: pxmod.dns_state(dm, s["name"], pxmod.router_ips(m)) for s in m["sites"]},
            "targets": targets, "conf_path": pxmod.CONF, "test": store.px_test}


@app.get("/ap/{name}/more", response_class=HTMLResponse)
async def device_more(request: Request, name: str):
    """"+ Dalsi": volitelne funkce, ktere na routeru chybi, s postupem instalace (aplikace nic neinstaluje)."""
    ap = store.ap(name)
    if ap.kind != "router":
        raise HTTPException(404, "device not found")
    return render(request, "more.html", page="ap:" + name, ap=ap, autorefresh=False, missing=store.missing(name),
                  known=name in store.features)


@app.post("/ap/{name}/more/recheck", response_class=HTMLResponse)
async def device_more_recheck(request: Request, name: str):
    """Zkontrolovat znovu (po instalaci): jen cteni, hned misto cekani na dalsi cteni zarizeni."""
    require_htmx(request)
    t = request.state.t
    ap = store.ap(name)
    if request.state.user["role"] != "full":
        return result(request, t("more.recheck"), actions.Result(False, t("msg.no_permission")))
    if ap.kind != "router":
        return result(request, t("more.recheck"), actions.Result(False, t("msg.bad_request")))
    if store.opts.get("demo"):
        f = list(store.demo_features)
    else:
        r = await actions.run(store.cfg(name), store.key, collector.FEAT_CMD, timeout=20, t=t, audit=False)
        f = collector.parse_features(r.output) if r.ok else None
    if f is None:
        return result(request, t("more.recheck"), actions.Result(False, t("more.recheck_failed")))
    store.features[name] = f
    ap.features = f
    store.wg = None if "wg" in f else store.wg        # nove nainstalovane: nacist znovu
    store.px = None if "proxy" in f else store.px
    resp = result(request, t("more.recheck"), actions.Result(True, t("more.recheck_ok")))
    resp.headers["HX-Refresh"] = "true"
    return resp


@app.get("/ap/{name}/proxy", response_class=HTMLResponse)
async def device_proxy(request: Request, name: str):
    ap = store.ap(name)
    if ap.kind != "router":
        raise HTTPException(404, "device not found")
    fresh = store.px and store.fw and store.dhcp and \
        time.time() - min(store.px["ts"], store.fw["ts"], store.dhcp["ts"]) < SVC_FRESH
    return render(request, "proxy.html", page="ap:" + name, ap=ap, ready=bool(fresh), autorefresh=False,
                  **(_px_ctx(ap, request.state.t) if fresh else {}))


@app.get("/ap/{name}/proxy/body", response_class=HTMLResponse)
async def device_proxy_body(request: Request, name: str):
    ap = store.ap(name)
    if ap.kind != "router":
        raise HTTPException(404, "device not found")
    await asyncio.gather(store.load_px(max_age=SVC_FRESH), store.load_fw(max_age=SVC_FRESH),
                         store.load_dhcp(max_age=SVC_FRESH))
    return render(request, "_proxy_body.html", ap=ap, **_px_ctx(ap, request.state.t))


@app.post("/proxy/test", response_class=HTMLResponse)
async def proxy_test(request: Request):
    """Router se zepta sam sebe na kazde jmeno (jen cteni, smi i uzivatel jen pro cteni)."""
    require_htmx(request)
    t = request.state.t
    await store.load_px(max_age=SVC_FRESH)
    m = store.px or {}
    if not store.router or "sites" not in m:
        return result(request, t("px.test"), actions.Result(False, t("msg.bad_request")))
    if store.opts.get("demo"):
        out = pxmod.demo_test(m["sites"])
    else:
        await store.load_dhcp(max_age=SVC_FRESH)
        rips = pxmod.router_ips(m)
        via = {s["name"] for s in m["sites"] if pxmod.dns_state(store.dhcp or {}, s["name"], rips)["state"] == "router"}
        r = await actions.run(store.cfg(store.router.name), store.key, pxmod.test_cmd(m["sites"], via), timeout=90, t=t,
                              audit=False)
        if not r.ok and not pxmod.parse_test(r.output):
            return result(request, t("px.test"), r)
        out = r.output
    store.px_test = {"ts": time.time(), "codes": pxmod.parse_test(out)}
    return render(request, "_proxy_test.html", test=store.px_test, px=m)


async def proxy_apply(ap: str, cmds: list[str], summary: str, t, script: str,
                      base: dict[str, str] | None = None) -> actions.Result:
    """Zmena proxy: pred prvni zmenou dne zaloha routeru, pak skript (nginx -t, reload, commit, pri chybe navrat)."""
    dev = store.ap(ap)
    out = []
    today = time.strftime("%Y-%m-%d")
    if not any(time.strftime("%Y-%m-%d", time.localtime(b["ts"])) == today for b in store.backups(dev)):
        ok, msg = await store.backup_one(dev)
        out.append(t("dhcp.backup_done", file=msg) if ok else t("dhcp.backup_failed", err=msg))
        if not ok and msg != "busy":
            return actions.Result(False, "\n".join(out))
    busy = armed_left(ap)
    if busy:   # navrat pojistky by vratil i dhcp (DNS jmeno)
        return actions.Result(False, "\n".join([*out, t("safe.busy", s=busy)]))
    lock = store.ap_lock(ap)
    async with lock:
        r = await actions.run(store.cfg(ap), store.key, safeapply.guard(base) + script, timeout=90, t=t,
                              summary=f"{summary} ({ap})")
    if "STALE" in r.output.splitlines()[-1:]:
        r.output = t("msg.stale")
    r.output = "\n".join([*out, r.output])
    return r


def _px_dns(m: dict, dm: dict, name: str, nets: list[str], t) -> tuple[list[str], list[dict], list[str], list[str]]:
    """DNS jmeno sluzby proxy -> IP routeru: (prikazy, demo operace, varovani, popis zmen)."""
    if not dm.get("dnsmasq"):
        return [], [], [t("px.dns_unknown")], []
    rips = pxmod.router_ips(m)
    st = pxmod.dns_state(dm, name, rips)
    if st["state"] == "lease":
        return [], [], [t("px.dns_lease", name=name)], []
    ip = pxmod.dns_ip(m, nets)
    cmds, demo, ch = pxmod.dns_plan(dm, name, ip, rips)
    warns = [t("px.dns_was_other", name=name, old=", ".join(st["ips"]), ip=ip)] if st["state"] == "other" else []
    return cmds, demo, warns, [t(k, **a) for k, a in ch]


@app.post("/proxy/preview", response_class=HTMLResponse)
async def proxy_preview(request: Request):
    """Nahled zmeny proxy: uci prikazy + cely novy soubor pro nginx. Chyby zastavi, varovani se jen ukazou."""
    require_htmx(request)
    t = request.state.t
    title = t("preview.title")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    r = store.router
    if not r:
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    await asyncio.gather(store.load_px(max_age=SVC_FRESH), store.load_fw(max_age=SVC_FRESH),
                         store.load_dhcp(max_age=SVC_FRESH))
    m, dm = store.px or {}, store.dhcp or {}
    if "sites" not in m:
        return result(request, title, actions.Result(False, m.get("error") or t("msg.bad_request")))
    form = await request.form()
    op = str(form.get("op") or "")
    sid = str(form.get("id") or "")
    cur = next((s for s in m["sites"] if s["id"] == sid), None)
    warns: list[str] = []
    dns_cmds: list[str] = []
    dns_demo: list[dict] = []
    d, ws, enabled = None, False, True
    if op in ("px_add", "px_edit"):
        if op == "px_edit" and not cur:
            return result(request, title, actions.Result(False, t("msg.bad_request")))
        if op == "px_add":
            sid = pxmod.new_id({s["id"] for s in m["sites"]})
        nets = [str(x) for x in form.getlist("net")]
        errs, warns, d = pxmod.check_site(m, str(form.get("name") or ""), str(form.get("ip") or ""),
                                          form.get("port"), nets, sid if cur else None, t, pxmod.exposure(store.fw, t))
        if errs:
            return result(request, title, actions.Result(False, "\n".join(errs)))
        ws = form.get("ws") == "1"
        enabled = cur["enabled"] if cur else True
        if cur and (cur["name"], cur["ip"], cur["port"], cur["ws"], cur["nets"]) == \
                (d["name"], d["ip"], d["port"], ws, d["nets"]):
            return result(request, title, actions.Result(False, t("msg.no_change")))
        cmds = pxmod.site_cmds(sid, d, ws, enabled)
        target = f"{d['name']} → {d['ip']}:{d['port']}"
        changes = [t("px.do_add" if not cur else "px.do_edit", site=target, nets=", ".join(d["nets"]))]
        if form.get("dns") == "1":
            dns_cmds, dns_demo, warns2, ch2 = _px_dns(m, dm, d["name"], d["nets"], t)
            warns += warns2
            changes += ch2
    elif op == "px_dns" and cur:
        errs = pxmod.precheck(m, t)
        if errs:
            return result(request, title, actions.Result(False, "\n".join(errs)))
        cmds = []
        dns_cmds, dns_demo, warns, changes = _px_dns(m, dm, cur["name"], cur["nets"], t)
        if not dns_cmds:
            return result(request, title, actions.Result(False, "\n".join(warns) or t("msg.no_change")))
        enabled = cur["enabled"]
    elif op == "px_regen":
        errs = pxmod.precheck(m, t)
        if errs:
            return result(request, title, actions.Result(False, "\n".join(errs)))
        cmds = []
        changes = [t("px.do_regen")]
    elif op in ("px_toggle", "px_del") and cur:
        errs = pxmod.precheck(m, t)
        enabled = form.get("enable") == "1"
        if op == "px_toggle" and enabled:
            errs += pxmod.exposure(store.fw, t)
        if errs:
            return result(request, title, actions.Result(False, "\n".join(errs)))
        if op == "px_toggle":
            if enabled == cur["enabled"]:
                return result(request, title, actions.Result(False, t("msg.no_change")))
            cmds = pxmod.toggle_cmds(sid, enabled)
            changes = [t("px.do_on" if enabled else "px.do_off", name=cur["name"])]
        else:
            cmds = pxmod.del_cmds(sid)
            changes = [t("px.do_del", name=cur["name"])]
            rips = pxmod.router_ips(m)
            for dom in dm.get("domains", []):   # DNS jmeno, ktere ukazuje na router, uz k nicemu neni
                if dom["name"].lower() == cur["name"] and dom["ip"] in rips:
                    dns_cmds += dnsmod.del_cmds(dom["id"])
                    dns_demo.append({"op": "dom_del", "id": dom["id"]})
                    changes.append(t("px.do_dns_del", name=dom["name"], ip=dom["ip"]))
    else:
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    new_sites = m["sites"] if op in ("px_dns", "px_regen") else pxmod.apply_sites(m["sites"], op, sid, d, ws, enabled)
    conf = pxmod.render_conf(new_sites, m["nets"])
    script = pxmod.apply_script(cmds, conf, dns_cmds, {"ok": t("px.applied"), "reverted": t("msg.reverted"),
                                                       "test_failed": t("px.test_failed"),
                                                       "not_running": t("px.not_running")})
    info = {"op": op, "uci": "proxy", "id": sid, "data": d, "ws": ws, "enabled": enabled, "dns": bool(dns_cmds),
            "dns_demo": dns_demo, "script": script, "changes": changes, "conf": conf}
    token = store.add_svc_pending(r.name, [*cmds, *dns_cmds], info)
    shown = [*cmds, *dns_cmds, "", f"# {pxmod.CONF}", *conf.rstrip("\n").splitlines(), "",
             "nginx -t && /etc/init.d/nginx reload", f"uci commit {pxmod.PKG}" + (" && uci commit dhcp && /etc/init.d/dnsmasq reload"
                                                                              if dns_cmds else "")]
    return render(request, "_svc_preview.html", ap=r.name, cmds=shown, changes=changes, token=token,
                  note=t("px.note"), warns=warns)


# ---------------------------------------------------------------- WireGuard (router)

def _wg_ctx() -> dict:
    m = store.wg or {}
    if "ifaces" not in m:
        return {"wg": m}
    ports = {n: wgmod.port_open(store.fw, i["port"]) for n, i in m["ifaces"].items()}
    zones = {n: (wgmod.zone_of(store.fw, n) or {}).get("name", "") for n in m["ifaces"]}
    return {"wg": m, "wg_ports": ports, "wg_zones": zones, "wg_fw": bool(store.fw and store.fw.get("zones")),
            "wg_lan": (wgmod.lan_zone(store.fw) or {}).get("name", ""), "wg_suggest": wgmod.suggest_net(m),
            "wg_install": wgmod.INSTALL, "now": time.time()}


@app.get("/ap/{name}/wg", response_class=HTMLResponse)
async def device_wg(request: Request, name: str):
    ap = store.ap(name)
    if ap.kind != "router":
        raise HTTPException(404, "device not found")
    fresh = store.wg and store.fw and time.time() - min(store.wg["ts"], store.fw["ts"]) < SVC_FRESH
    return render(request, "wg.html", page="ap:" + name, ap=ap, ready=bool(fresh), autorefresh=False,
                  **(_wg_ctx() if fresh else {}))


@app.get("/ap/{name}/wg/body", response_class=HTMLResponse)
async def device_wg_body(request: Request, name: str):
    ap = store.ap(name)
    if ap.kind != "router":
        raise HTTPException(404, "device not found")
    await asyncio.gather(store.load_wg(max_age=SVC_FRESH), store.load_fw(max_age=SVC_FRESH))
    return render(request, "_wg_body.html", ap=ap, **_wg_ctx())


@app.post("/wg/preview", response_class=HTMLResponse)
async def wg_preview(request: Request):
    """Nahled zmeny WireGuardu. Klice novych peeru vznikaji az na routeru pri Pouzit (v nahledu jen $PRIV/$PSK)."""
    require_htmx(request)
    t = request.state.t
    title = t("preview.title")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    r = store.router
    if not r:
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    await asyncio.gather(store.load_wg(max_age=SVC_FRESH), store.load_fw(max_age=SVC_FRESH))
    m = store.wg or {}
    if "ifaces" not in m:
        return result(request, title, actions.Result(False, m.get("error") or t("msg.bad_request")))
    form = await request.form()
    op = str(form.get("op") or "")
    msgs = {"ok": t("wg.applied"), "reverted": t("msg.reverted"), "keys": t("wg.err_keys"),
            "no_wg": t("wg.err_no_wg"), "live_failed": t("wg.live_failed")}
    warns: list[str] = []
    info: dict = {"op": op, "uci": "wg"}
    if op == "wg_add":
        errs, d = wgmod.check_add(m, {k: str(form.get(k) or "") for k in
                                      ("iface", "name", "endpoint", "mode", "pubkey", "tunnel", "dns")}, t)
        if errs:
            return result(request, title, actions.Result(False, "\n".join(errs)))
        shown, script = wgmod.add_script(m, d, msgs)
        changes = [t("wg.do_add", name=d["name"], ip=d["ip"], iface=d["iface"])]
        info.update(data=d, model=m)
        if d["mode"] == "qr":
            warns.append(t("wg.note_qr"))
        if wgmod.port_open(store.fw, m["ifaces"][d["iface"]]["port"]) is False:
            warns.append(t("wg.warn_port", port=m["ifaces"][d["iface"]]["port"]))
    elif op in ("wg_toggle", "wg_del"):
        peer = next((p for p in m["peers"] if p["id"] == str(form.get("id") or "")), None)
        if not peer or not wgmod.valid_key(peer["pubkey"]):
            return result(request, title, actions.Result(False, t("msg.bad_request")))
        if op == "wg_toggle":
            on = form.get("enable") == "1"
            if on == (not peer["disabled"]):
                return result(request, title, actions.Result(False, t("msg.no_change")))
            shown, script = wgmod.toggle_script(peer, on, msgs)
            changes = [t("wg.do_on" if on else "wg.do_off", name=peer["name"])]
            info.update(id=peer["id"], enable=on)
        else:
            shown, script = wgmod.delete_script(peer, msgs)
            changes = [t("wg.do_del", name=peer["name"])]
            info.update(id=peer["id"])
    elif op in ("wg_iface_add", "wg_iface_set"):
        create = op == "wg_iface_add"
        errs, ws, d = wgmod.check_iface(m, store.fw, {k: str(form.get(k) or "") for k in
                                                      ("iface", "address", "port", "endpoint", "zone", "open")}, t, create)
        if errs:
            return result(request, title, actions.Result(False, "\n".join(errs)))
        ncmds, fcmds = wgmod.iface_cmds(d)
        changes = [t("wg.do_iface_add" if create else "wg.do_iface_set", iface=d["iface"], addr=d["address"], port=d["port"])]
        if d["zone"] == "lan":
            changes.append(t("wg.do_zone_lan", iface=d["iface"], zone=d["lan_name"]))
        elif d["zone"] == "own":
            changes.append(t("wg.do_zone_own", zone=d["own_name"], to=", ".join(x for x in (d["lan_name"], d["wan_zone"]) if x)))
        if d["open"]:
            changes.append(t("wg.do_open", port=d["port"]))
        info = {"op": op, "uci": "wgnet", "data": d, "fw_cmds": fcmds,
                "reload": wgmod.iface_reload(d, bool(fcmds)), "changes": changes}
        shown = ncmds + fcmds
        token = store.add_svc_pending(r.name, shown, info)
        return render(request, "_svc_preview.html", ap=r.name, cmds=shown, changes=changes, token=token,
                      note=t("wg.note_iface"), warns=ws)
    else:
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    info.update(script=script, changes=changes)
    token = store.add_svc_pending(r.name, shown, info)
    return render(request, "_svc_preview.html", ap=r.name, cmds=shown, changes=changes, token=token,
                  note=t("wg.note"), warns=warns)


@app.post("/dns/lookup", response_class=HTMLResponse)
async def dns_lookup(request: Request, name: str = Form("")):
    """Test prekladu pres dnsmasq na routeru – jen cteni, smi i uzivatel jen pro cteni."""
    require_htmx(request)
    t = request.state.t
    n = dnsmod.norm_name(name)
    if not n or not store.router:
        return result(request, t("dns.lookup"), actions.Result(False, t("dns.err_name")))
    if store.opts.get("demo"):
        out, ok = dnsmod.demo_lookup(store.dhcp or {}, n), True
    else:
        r = await actions.run(store.cfg(store.router.name), store.key, dnsmod.lookup_cmd(n), timeout=20, t=t, audit=False)
        out, ok = r.output, r.ok
    res = dnsmod.parse_lookup(out)
    return render(request, "_dns_lookup.html", qname=n, res=res, out=out, ok=ok)


async def _upstream_tests(servers: list[str], t) -> dict[str, bool]:
    """Router se zepta kazdeho noveho serveru (jen cteni). Demo: 192.0.2.x a 198.51.100.x neodpovi."""
    if not servers:
        return {}
    if store.opts.get("demo"):
        return {x: not x.startswith(("192.0.2.", "198.51.100.")) for x in servers if "#" not in x}
    r = await actions.run(store.cfg(store.router.name), store.key, dnsmod.test_cmd(servers), timeout=40, t=t, audit=False)
    return dnsmod.parse_test(r.output)


async def _upstream_plan(t, form, m: dict, op: str):
    """Nadrazene DNS: v dnsmasq (dns_up, fwd_add, fwd_del) nebo na WAN (wan_dns). Vraci
    (prikazy, co ukazat v nahledu, zmeny, varovani, info) nebo chybovou zpravu."""
    dm, wan = m["dnsmasq"], m["wan"]
    warns: list[str] = []
    servers, forwards = list(dm["servers"]), list(dm["forwards"])
    if op in ("dns_up", "wan_dns"):
        raw = dnsmod.split_list(str(form.get("servers") or ""))
        servers = []
        for x in raw:
            v = dnsmod.norm_server(x)
            if not v:
                return t("dns.err_server", s=x)
            if v not in servers:
                servers.append(v)
        if len(servers) > 8:
            return t("dns.err_too_many")
    elif op == "fwd_add":
        v = dnsmod.norm_forward(str(form.get("domain") or ""), str(form.get("server") or ""))
        if not v:
            return t("dns.err_forward")
        if v in forwards:
            return t("msg.no_change")
        forwards.append(v)
    elif op == "fwd_del":
        v = str(form.get("value") or "")
        if v not in forwards:
            return t("msg.bad_request")
        forwards.remove(v)
    if op == "wan_dns":
        if not wan["exists"]:
            return t("dns.err_no_wan")
        if servers == wan["dns"]:
            return t("msg.no_change")
    elif servers == dm["servers"] and forwards == dm["forwards"]:
        return t("msg.no_change")
    new = [x for x in servers if x not in (wan["dns"] if op == "wan_dns" else dm["servers"])]
    if op == "fwd_add":
        new = [forwards[-1].rsplit("/", 1)[-1]]
    tests = await _upstream_tests(new, t)
    bad = [x for x, ok in tests.items() if not ok]
    if bad:
        warns.append(t("dns.warn_noanswer", s=", ".join(bad)))
    if servers and op in ("dns_up", "wan_dns") and tests and all(not v for v in tests.values()) \
            and len(tests) == len([x for x in servers if "#" not in x]):
        return t("dns.err_none_answer")
    if any("#" in x for x in servers):
        warns.append(t("dns.warn_port"))
    if op == "wan_dns":
        cmds = dnsmod.wan_dns_cmds(wan["proto"], servers)
        script = dnsmod.detached(dnsmod.checked_script(cmds, dnsmod.wan_rollback(wan), "network", "/etc/init.d/network reload",
                                                       3, t("dns.applied_ok"), t("dns.rolled_back"), t("msg.reverted")))
        if dm["noresolv"] and dm["servers"]:
            warns.append(t("dns.warn_wan_unused"))
        shown = [*cmds, "uci commit network", "/etc/init.d/network reload", t("dns.shown_check")]
        changes = [t("dns.do_wan", s=", ".join(servers) or t("dns.provider"))]
        return cmds, shown, changes, warns, {"script": script, "servers": servers}
    cmds = dnsmod.dnsmasq_servers_cmds(dm["id"], servers, forwards)
    script = dnsmod.checked_script(cmds, dnsmod.dnsmasq_rollback(dm), "dhcp", "/etc/init.d/dnsmasq reload", 1,
                                   t("dns.applied_ok"), t("dns.rolled_back"), t("msg.reverted"))
    shown = [*cmds, "uci commit dhcp", "/etc/init.d/dnsmasq reload", t("dns.shown_check")]
    if op == "dns_up":
        changes = [t("dns.do_up", s=", ".join(servers)) if servers else t("dns.do_up_wan")]
    elif op == "fwd_add":
        changes = [t("dns.do_fwd", v=forwards[-1])]
    else:
        changes = [t("dns.do_fwd_del", v=str(form.get("value")))]
    return cmds, shown, changes, warns, {"script": script, "servers": servers, "forwards": forwards}


def armed_left(ap: str) -> int:
    """Kolik sekund jeste na zarizeni bezi pojistka jine zmeny (0 = nic)."""
    left = int(store.armed.get(ap, 0) - time.time())
    if left <= 0:
        store.armed.pop(ap, None)
        return 0
    return left


async def safe_apply(ap: str, pkgs: list[str], cmds: list[str], reload: list[str], summary: str, t,
                     check: str | None = None, timeout: int = 90, files: list[str] | None = None,
                     base: dict[str, str] | None = None) -> actions.Result:
    """Ulozit s pojistkou: zaloha dne, odpocet na zarizeni, zmena na pozadi, nove spojeni a potvrzeni.
    Kdyz se aplikace po zmene nepripoji, zarizeni se po `timeout` s samo vrati."""
    dev = store.ap(ap)
    out = []
    today = time.strftime("%Y-%m-%d")
    if not any(time.strftime("%Y-%m-%d", time.localtime(b["ts"])) == today for b in store.backups(dev)):
        ok, msg = await store.backup_one(dev)
        out.append(t("dhcp.backup_done", file=msg) if ok else t("dhcp.backup_failed", err=msg))
        if not ok and msg != "busy":
            return actions.Result(False, "\n".join(out))
    busy = armed_left(ap)
    if busy:   # jina zmena ceka na potvrzeni: jeji navrat by vratil i tuhle (zaloha je pred ni)
        return actions.Result(False, "\n".join([*out, t("safe.busy", s=busy)]))
    tok = safeapply.new_token()
    store.armed[ap] = time.time() + 75     # do odpoctu na zarizeni (arm + potvrzeni), upresni se nize
    lock = store.ap_lock(ap)
    confirmed = armed_ok = False
    try:
        async with lock:
            r = await actions.run(store.cfg(ap), store.key, safeapply.arm_script(tok, pkgs, cmds, reload, timeout, check=check, files=files,
                                                                                   cfg_base=base),
                                  timeout=60, t=t, summary=f"{summary} ({ap})")
        if "STALE" in r.output.splitlines()[-1:]:
            return actions.Result(False, "\n".join([*out, t("msg.stale")]))
        if not r.ok or f"ARMED {tok}" not in r.output:
            return actions.Result(False, "\n".join([*out, t("safe.failed"), r.output[-400:]]))
        armed_ok = True
        store.armed[ap] = time.time() + timeout + 10    # nepotvrzene: zarizeni se vrati nejpozdeji tehdy
        out.append(t("safe.armed", s=timeout))
        await asyncio.sleep(4)
        deadline = time.time() + timeout - 15
        while time.time() < deadline:
            c = await actions.run(store.cfg(ap), store.key, safeapply.confirm_cmd(tok), timeout=10, t=t, audit=False)
            if c.ok and "CONFIRMED" in c.output:
                confirmed = True
                out.append(t("safe.confirmed"))
                return actions.Result(True, "\n".join(out))
            if c.ok and "GONE" in c.output:
                confirmed = True        # uz vraceno / smazano – na nic se neceka
                break
            await asyncio.sleep(5)
        out.append(t("safe.not_confirmed", s=timeout))
        return actions.Result(False, "\n".join(out))
    finally:
        if confirmed or not armed_ok:   # nepotvrzena zmena: drzet do navratu na zarizeni (expirace v store.armed)
            store.armed.pop(ap, None)


def _fw_ctx(ap: APState, block_mac: str = "") -> dict:
    m = store.fw or {}
    if m.get("error") and not m.get("zones"):
        return {"fw": m}
    devs = {}
    for x in store.lease_list():
        devs[x["mac"]] = {"mac": x["mac"], "name": x["hostname"] or "", "ip": x.get("ip", ""), "online": x["online"]}
    for h in (store.dhcp or {}).get("hosts", []):
        for mac in h["macs"]:
            devs.setdefault(mac, {"mac": mac, "name": h["name"], "ip": h["ip"], "online": False})
            if not devs[mac]["name"]:
                devs[mac]["name"] = h["name"]
    names = {k: v["name"] for k, v in devs.items()}
    now = blockmod.parse_now(m.get("now_str", ""))
    blocks = blockmod.collect(m, m.get("cron", []), now, names)
    device_list = sorted(devs.values(), key=lambda d: ((d["name"] or "~").lower(), d["mac"]))
    return {"fw": m, "blocks": blocks, "devices": device_list, "router_now": m.get("now_str", ""),
            "block_mac": blockmod_norm_mac(block_mac), "days": blockmod.DAYS}


def blockmod_norm_mac(s: str) -> str:
    return dhcpmod.norm_mac(s) or "" if s else ""


@app.get("/ap/{name}/firewall", response_class=HTMLResponse)
async def device_firewall(request: Request, name: str):
    ap = store.ap(name)
    if ap.kind != "router":
        raise HTTPException(404, "device not found")
    fresh = store.fw and time.time() - store.fw["ts"] < SVC_FRESH
    block = request.query_params.get("block", "")
    return render(request, "firewall.html", page="ap:" + name, ap=ap, ready=bool(fresh), autorefresh=False,
                  block_q=block, **(_fw_ctx(ap, block) if fresh else {}))


@app.get("/ap/{name}/firewall/body", response_class=HTMLResponse)
async def device_firewall_body(request: Request, name: str):
    ap = store.ap(name)
    if ap.kind != "router":
        raise HTTPException(404, "device not found")
    await store.load_fw(max_age=SVC_FRESH)
    if not store.dhcp:
        await store.load_dhcp(max_age=SVC_FRESH)  # jmena ze statickych zapujcek
    return render(request, "_firewall_body.html", ap=ap, **_fw_ctx(ap, request.query_params.get("block", "")))


async def _block_preview(request: Request, t, m: dict):
    """Blokace zarizeni: nova (trvale / ted na dobu / do casu / rozvrh) nebo zruseni vlastni blokace."""
    title = t("preview.title")
    form = await request.form()
    op = str(form.get("op") or "")
    r = store.router
    if op == "block_del":
        sid = str(form.get("id") or "")
        it = next((x for x in m["rules"] if x["id"] == sid), None)
        if not it or not blockmod.SID_RE.match(sid):
            return result(request, title, actions.Result(False, t("msg.bad_request")))
        cmds = blockmod.delete_cmds(sid)
        changes = [t("blk.do_del", name=it["name"][5:] if it["name"].startswith("OWA: ") else it["name"])]
        token = store.add_svc_pending(r.name, cmds, {"op": "block_del", "uci": "firewall", "id": sid, "cron": True,
                                                     "changes": changes})
        return render(request, "_svc_preview.html", ap=r.name, cmds=[*cmds, "uci commit firewall", fwmod.CHECK,
                      *blockmod.reload_cmds(True), t("safe.shown")], changes=changes, token=token, note=t("fw.note"))
    macs = []
    for raw in re.split(r"[\s,;]+", str(form.get("macs") or "") + " " + " ".join(form.getlist("mac"))):
        if raw.strip():
            mac = dhcpmod.norm_mac(raw)
            if not mac:
                return result(request, title, actions.Result(False, t("dhcp.err_mac")))
            if mac not in macs:
                macs.append(mac)
    if not macs:
        return result(request, title, actions.Result(False, t("blk.err_nomac")))
    wan = m.get("wan_zone") or ""
    if not wan:
        return result(request, title, actions.Result(False, t("blk.err_nowan")))
    label = re.sub(r"[^\w .:+-]", "", str(form.get("label") or "").strip())[:40]
    names = {x["mac"]: x["hostname"] for x in store.lease_list() if x["hostname"]}
    for h in (store.dhcp or {}).get("hosts", []):
        for mac in h["macs"]:
            names.setdefault(mac, h["name"])
    if not label:
        label = ", ".join(names.get(x) or x.upper() for x in macs)[:40]
    now = blockmod.parse_now(m.get("now_str", "")) or datetime.datetime.now()
    mode = str(form.get("mode") or "permanent")
    lines: list[str] = []
    enabled = True
    sid = blockmod.new_sid()
    warns = []
    if mode == "for":
        try:
            minutes = int(form.get("minutes") or 0)
        except ValueError:
            minutes = 0
        if not 5 <= minutes <= 14 * 24 * 60:
            return result(request, title, actions.Result(False, t("blk.err_duration")))
        until = now + datetime.timedelta(minutes=minutes)
        lines = [blockmod.until_line(sid, until)]
        when = t("blk.when_until", t=until.strftime("%d.%m. %H:%M"))
    elif mode == "until":
        until = blockmod.parse_until(str(form.get("until") or ""))
        if not until or until <= now + datetime.timedelta(minutes=1) or until > now + datetime.timedelta(days=60):
            return result(request, title, actions.Result(False, t("blk.err_until", now=now.strftime("%d.%m. %H:%M"))))
        lines = [blockmod.until_line(sid, until)]
        when = t("blk.when_until", t=until.strftime("%d.%m. %H:%M"))
    elif mode == "schedule":
        start, stop = blockmod.norm_time(str(form.get("start") or "")), blockmod.norm_time(str(form.get("stop") or ""))
        days = [d for d in blockmod.DAYS if form.get("day_" + d) == "1"]
        if not start or not stop or start == stop or not days:
            return result(request, title, actions.Result(False, t("blk.err_schedule")))
        lines = blockmod.schedule_lines(sid, start, stop, days)
        enabled = blockmod.in_window(now, start, stop, days)
        when = t("blk.when_schedule", start=start, stop=stop, days=", ".join(t("day." + d) for d in days))
        warns.append(t("blk.now_on") if enabled else t("blk.now_off"))
    elif mode == "permanent":
        when = t("blk.when_permanent")
    else:
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    for b in blockmod.collect(m, m.get("cron", []), now, names):
        hit = [x for x in macs if x.upper() in [y.upper() for y in b["macs"]]]
        if hit and b["enabled"]:
            warns.append(t("blk.warn_already", name=b["name"]))
    for x in macs:
        if x[1] in "26ae":
            warns.append(t("blk.warn_random", mac=x.upper()))
    crits = [t(k, **a) for k, a in fwdmod.lockout_block(m, macs, (r.arp or {}))]
    cmds = blockmod.create_cmds(sid, label, macs, wan, enabled, lines)
    changes = [t("blk.do_add", name=label, when=when)]
    token = store.add_svc_pending(r.name, cmds, {"op": "block_add", "uci": "firewall", "cron": bool(lines), "id": sid,
                                                 "label": label, "macs": macs, "enabled": enabled, "lines": lines,
                                                 "changes": changes})
    return render(request, "_svc_preview.html", ap=r.name, cmds=[*cmds, "uci commit firewall", fwmod.CHECK,
                  *blockmod.reload_cmds(bool(lines)), t("safe.shown")], changes=changes, token=token,
                  note=t("blk.note"), warns=warns, crits=crits, danger=bool(crits))


@app.post("/firewall/preview", response_class=HTMLResponse)
async def firewall_preview(request: Request, op: str = Form(""), id: str = Form(""), enable: str = Form("")):
    """Nahled zmeny firewallu (zatim zapnout/vypnout pravidlo nebo presmerovani)."""
    require_htmx(request)
    t = request.state.t
    title = t("preview.title")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    r, m = store.router, store.fw
    if not r or not m or m.get("error") and not m.get("zones"):
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    if m.get("fwver", "fw4") != "fw4":
        return result(request, title, actions.Result(False, t("fw.w_fw3")))
    if op in ("block_add", "block_del"):
        return await _block_preview(request, t, m)
    if op in ("fwd_add", "fwd_edit", "fwd_del"):
        return await _fwd_preview(request, t, m, op)
    if op == "matrix":
        return await _matrix_preview(request, t, m)
    if op in ("rule_add", "rule_edit", "rule_del", "rule_move"):
        return await _rule_preview(request, t, m, op)
    if op != "toggle":
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    it = next((x for x in m["rules"] + m["redirects"] if x["id"] == id), None)
    if not it:
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    on = enable == "1"
    if on == it["enabled"]:
        return result(request, title, actions.Result(False, t("msg.no_change")))
    cmds = fwmod.toggle_cmds(it["id"], on)
    changes = [t("fw.do_on" if on else "fw.do_off", name=it["name"])]
    warns = []
    if it in m["redirects"]:
        if on:
            warns.append(t("fw.warn_open", name=it["name"], port=fwmod.fmt_ports(it["src_dport"])))
        crits = [t(k, **a) for k, a in fwdmod.lockout_redirect(m, it)] if on else []
    else:
        crits = [t(k, **a) for k, a in fwdmod.lockout_rule(m, it, on)]
    token = store.add_svc_pending(r.name, cmds, {"op": "fw_toggle", "uci": "firewall", "id": it["id"], "enable": on,
                                                 "changes": changes})
    shown = [*cmds, "uci commit firewall", fwmod.CHECK, *fwmod.RELOAD, t("safe.shown")]
    return render(request, "_svc_preview.html", ap=r.name, cmds=shown, changes=changes, token=token,
                  note=t("fw.note"), warns=warns, crits=crits, danger=bool(crits))


DEFAULT_RULES = {"Allow-DHCP-Renew", "Allow-Ping", "Allow-IGMP", "Allow-DHCPv6", "Allow-MLD", "Allow-ICMPv6-Input",
                 "Allow-ICMPv6-Forward", "Allow-IPSec-ESP", "Allow-ISAKMP"}


def _rule_desc(t, d: dict) -> str:
    """Lidsky popis pravidla: odkud [IP/MAC] → kam [IP], protokol port: akce."""
    src = (t("rl.any_zone") if d["src"] == "*" else d["src"]) + (f" [{', '.join(d['src_ip'] + d['src_mac'])}]"
                                                                  if d["src_ip"] or d["src_mac"] else "")
    dest = (t("fw.router") if not d["dest"] else t("rl.any_zone") if d["dest"] == "*" else d["dest"]) + \
        (f" [{', '.join(d['dest_ip'])}]" if d["dest_ip"] else "")
    what = ("/".join(d["proto"]) if d["proto"] and d["proto"] != ["all"] else t("rl.any_proto")) + \
        (f" {d['dest_port']}" if d["dest_port"] else "")
    return f"{src} → {dest}, {what}: {d['target']}"


async def _rule_preview(request: Request, t, m: dict, op: str):
    """Pravidla firewallu: nove (s pozici), uprava, smazani, posun. Vse s pojistkou."""
    title = t("preview.title")
    form = await request.form()
    r = store.router
    rid = str(form.get("id") or "")
    old = next((x for x in m["rules"] if x["id"] == rid), None)
    if op != "rule_add" and (not old or not rulemod.SID_RE.match(rid)):
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    crit_k, warn_k = [], []
    if op == "rule_del":
        cmds = [f"uci delete firewall.{rid}"]
        changes = [t("rl.do_del", name=old["name"], desc=_rule_desc(t, old))]
        if old["target"] == "ACCEPT":
            crit_k += fwdmod.lockout_rule(m, old, None)
        if old["name"] in DEFAULT_RULES:
            warn_k.append(("rl.w_default", {"name": old["name"]}))
    elif op == "rule_move":
        direction = str(form.get("dir") or "")
        nb = rulemod.neighbour(m, rid, direction)
        if direction not in ("up", "down") or not nb:
            return result(request, title, actions.Result(False, t("msg.bad_request")))
        cmds = [rulemod.reorder_cmd(rid, nb["pos"])]
        changes = [t("rl.do_up" if direction == "up" else "rl.do_down", name=old["name"], other=nb["name"])]
        if (nb["target"] == "ACCEPT") != (old["target"] == "ACCEPT"):
            warn_k.append(("rl.w_move_matters", {"name": old["name"], "other": nb["name"]}))
    else:
        if op == "rule_edit" and old["extra"]:
            return result(request, title, actions.Result(False, t("rl.err_extra", opts=", ".join(old["extra"]))))
        data_in = {k: str(form.get(k) or "") for k in ("name", "src", "dest", "proto", "target", "src_ip", "dest_ip",
                                                       "src_mac", "dest_port")}
        errs, crit_k, warn_k, d = rulemod.check(m, data_in, old if op == "rule_edit" else None)
        if errs:
            return result(request, title, actions.Result(False, "\n".join(t(k, **a) for k, a in errs)))
        if op == "rule_add":
            sid = rulemod.new_sid()
            cmds = rulemod.set_cmds(sid, d, new=True)
            where = str(form.get("position") or "end")
            first = m["rules"][0] if m["rules"] else None
            before = first if where == "start" else next((x for x in m["rules"] if x["id"] == where), None)
            if where not in ("end", "start") and not before:
                return result(request, title, actions.Result(False, t("msg.bad_request")))
            pos = before["pos"] - 0.5 if before else 10 ** 9
            if before:
                cmds.append(rulemod.reorder_cmd(sid, before["pos"]))
            changes = [t("rl.do_add", desc=_rule_desc(t, d), name=d["name"]),
                       t("rl.at_end") if not before else t("rl.before", name=before["name"])]
            warn_k += rulemod.order_issues(m, d, pos)
        else:
            cmds = rulemod.set_cmds(rid, d, new=False)
            changes = [t("rl.do_edit", name=old["name"], old=_rule_desc(t, old), new=_rule_desc(t, d))]
            warn_k += rulemod.order_issues(m, d, old["pos"], own_id=rid)
            if not old["enabled"]:
                warn_k.append(("fwd.w_still_off", {}))
    crits = [t(k, **a) for k, a in crit_k]
    warns = [t(k, **a) for k, a in warn_k]
    token = store.add_svc_pending(r.name, cmds, {"op": op, "uci": "firewall", "changes": changes})
    shown = [*cmds, "uci commit firewall", fwmod.CHECK, *fwmod.RELOAD, t("safe.shown")]
    return render(request, "_svc_preview.html", ap=r.name, cmds=shown, changes=changes, token=token, note=t("rl.note"),
                  warns=warns, crits=crits, danger=bool(crits) or op == "rule_del")


async def _matrix_preview(request: Request, t, m: dict):
    """Mapa zon: vic zaskrtnutych zmen najednou -> jeden nahled a jedna pojistka."""
    title = t("preview.title")
    form = await request.form()
    r = store.router
    changes = zonemod.parse_changes(form.getlist("ch"), m)
    if changes is None:
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    if not changes:
        return result(request, title, actions.Result(False, t("msg.no_change")))
    try:
        cmds = zonemod.cmds_for(changes, m)
    except ValueError:
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    crit_k, warn_k, desc_k = zonemod.risks(changes, m)
    lines = [t(k, **a) for k, a in desc_k]
    token = store.add_svc_pending(r.name, cmds, {"op": "matrix", "uci": "firewall", "changes": lines})
    return render(request, "_svc_preview.html", ap=r.name, cmds=[*cmds, "uci commit firewall", fwmod.CHECK,
                  *fwmod.RELOAD, t("safe.shown")], changes=lines, token=token, note=t("zm.note"),
                  warns=[t(k, **a) for k, a in warn_k], crits=[t(k, **a) for k, a in crit_k], danger=bool(crit_k))


async def _fwd_preview(request: Request, t, m: dict, op: str):
    """Presmerovani portu: nove, uprava, smazani. Chyby zastavi, varovani a rizika odriznuti se ukazou."""
    title = t("preview.title")
    form = await request.form()
    r = store.router
    sid = str(form.get("id") or "")
    old = None
    if op in ("fwd_edit", "fwd_del"):
        old = next((x for x in m["redirects"] if x["id"] == sid), None)
        if not old or not fwdmod.SID_RE.match(sid):
            return result(request, title, actions.Result(False, t("msg.bad_request")))
    if op == "fwd_del":
        cmds = fwdmod.delete_cmds(sid)
        changes = [t("fwd.do_del", name=old["name"], port=old["src_dport"], to=f"{old['dest_ip'] or 'router'}:{old['dest_port']}")]
        token = store.add_svc_pending(r.name, cmds, {"op": "fwd_del", "uci": "firewall", "id": sid, "changes": changes})
        return render(request, "_svc_preview.html", ap=r.name, cmds=[*cmds, "uci commit firewall", fwmod.CHECK,
                      *fwmod.RELOAD, t("safe.shown")], changes=changes, token=token, note=t("fw.note"))
    data_in = {k: str(form.get(k) or "") for k in ("name", "proto", "src_dport", "dest_ip", "dest_port", "src_ip")}
    static_ips = {h["ip"] for h in (store.dhcp or {}).get("hosts", []) if h.get("ip")}
    errs, warns_k, d = fwdmod.check(m, data_in, sid if old else None, static_ips)
    if errs:
        return result(request, title, actions.Result(False, "\n".join(t(k, **a) for k, a in errs)))
    if old:
        d["src"] = old["src"] or d["src"]
        if not fwdmod.changed(old, d):
            return result(request, title, actions.Result(False, t("msg.no_change")))
    else:
        sid = fwdmod.new_sid()
    cmds = fwdmod.set_cmds(sid, d, new=not old)
    to = f"{d['dest_ip']}:{d['dest_port']}"
    changes = [t("fwd.do_edit" if old else "fwd.do_add", name=d["name"], port=f"{d['src_dport']}/{'+'.join(d['proto'])}",
                 to=to, zone=d["dest"])]
    if d["src_ip"]:
        changes.append(t("fwd.only_from", src=d["src_ip"]))
    warns = [t(k, **a) for k, a in warns_k]
    if old and not old["enabled"]:
        warns.append(t("fwd.w_still_off"))
    crits = [t(k, **a) for k, a in fwdmod.lockout_redirect(m, d)]
    token = store.add_svc_pending(r.name, cmds, {"op": op, "uci": "firewall", "id": sid, "data": d,
                                                 "enabled": old["enabled"] if old else True, "changes": changes})
    return render(request, "_svc_preview.html", ap=r.name, cmds=[*cmds, "uci commit firewall", fwmod.CHECK,
                  *fwmod.RELOAD, t("safe.shown")], changes=changes, token=token, note=t("fwd.note"),
                  warns=warns, crits=crits, danger=bool(crits))


@app.post("/dhcp/preview", response_class=HTMLResponse)
async def dhcp_preview(request: Request):
    """Nahled zmeny DHCP (staticka zapujcka, rozsah). Chyby zastavi, varovani se jen ukazou."""
    require_htmx(request)
    t = request.state.t
    title = t("preview.title")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    r = store.router
    m = store.dhcp
    if not r or not m or not m.get("hosts") and m.get("error"):
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    form = await request.form()
    op = str(form.get("op") or "")
    info: dict = {"op": op, "uci": "dhcp"}
    warns: list[str] = []
    if op in ("host_add", "host_edit"):
        name = str(form.get("name") or "").strip()
        raw_mac = str(form.get("mac") or "")
        mac = dhcpmod.norm_mac(raw_mac) if raw_mac.strip() else ""
        ip = str(form.get("ip") or "").strip()
        dns = form.get("dns") == "1"
        h = None
        if op == "host_edit":
            h = next((x for x in m["hosts"] if x["id"] == str(form.get("id") or "")), None)
            if not h:
                return result(request, title, actions.Result(False, t("msg.bad_request")))
            if not raw_mac.strip():
                mac = h["macs"][0] if h["macs"] else ""
        if mac is None:
            return result(request, title, actions.Result(False, t("dhcp.err_mac")))
        errs, warns = dhcpmod.check_host(m, name, mac, ip, h["id"] if h else None, t)
        if errs:
            return result(request, title, actions.Result(False, "\n".join(errs)))
        cmds = dhcpmod.host_add_cmds(name, mac, ip, dns) if op == "host_add" else dhcpmod.host_edit_cmds(h, name, mac, ip, dns)
        if not cmds:
            return result(request, title, actions.Result(False, t("msg.no_change")))
        info.update(name=name, mac=mac, ip=ip, dns=dns, id=h["id"] if h else "")
        changes = [t("dhcp.do_add", name=name, mac=mac.upper(), ip=ip) if op == "host_add" else
                   t("dhcp.do_edit", name=h["name"], new=f"{name} · {mac.upper()} · {ip}" + (" · DNS" if dns else ""))]
    elif op == "host_del":
        h = next((x for x in m["hosts"] if x["id"] == str(form.get("id") or "")), None)
        if not h:
            return result(request, title, actions.Result(False, t("msg.bad_request")))
        cmds = dhcpmod.host_del_cmds(h)
        info.update(id=h["id"])
        changes = [t("dhcp.do_del", name=h["name"] or h["id"], ip=h["ip"])]
    elif op == "pool":
        iface = str(form.get("iface") or "")
        if not dhcpmod.NET_RE.match(iface):
            return result(request, title, actions.Result(False, t("msg.bad_request")))
        p = next((x for x in m["pools"] if x["iface"] == iface), None)
        try:
            start, limit = int(form.get("start") or 0), int(form.get("limit") or 0)
        except ValueError:
            return result(request, title, actions.Result(False, t("dhcp.err_range", max="?")))
        leasetime = str(form.get("leasetime") or "").strip()
        enabled = form.get("enabled") == "1"
        errs = dhcpmod.check_pool(m, iface, start, limit, leasetime, t)
        if errs:
            return result(request, title, actions.Result(False, "\n".join(errs)))
        cmds = dhcpmod.pool_cmds(p, iface, start, limit, leasetime, enabled)
        if not cmds:
            return result(request, title, actions.Result(False, t("msg.no_change")))
        reserved_out = [h for h in m["hosts"] if h["net"] == iface]
        n = m["_nets"][iface]["net"]
        rng = dhcpmod.pool_range(n, start, limit)
        if rng:
            inside = [h["name"] for h in reserved_out if dhcpmod._in(h["ip"], int(rng[0]), int(rng[1]))]
            if inside:
                warns.append(t("dhcp.warn_pool_res", n=len(inside)))
        if p and not enabled and not p["ignore"]:
            warns.append(t("dhcp.warn_disable", net=iface))
        info.update(iface=iface, sid=p["id"] if p else iface, start=start, limit=limit, leasetime=leasetime, enabled=enabled)
        changes = [t("dhcp.do_pool", net=iface, first=str(rng[0]) if rng else "?", last=str(rng[1]) if rng else "?",
                     lt=leasetime) + ("" if enabled else " · " + t("dhcp.disabled"))]
    elif op in ("dom_add", "dom_edit"):
        name = (str(form.get("name") or "").strip()).rstrip(".")
        ip = str(form.get("ip") or "").strip()
        d = None
        if op == "dom_edit":
            d = next((x for x in m["domains"] if x["id"] == str(form.get("id") or "")), None)
            if not d:
                return result(request, title, actions.Result(False, t("msg.bad_request")))
        errs, warns = dnsmod.check_domain(m, name, ip, d["id"] if d else None, t)
        if errs:
            return result(request, title, actions.Result(False, "\n".join(errs)))
        ip = dnsmod.norm_addr(ip)
        cmds = dnsmod.domain_add_cmds(name, ip) if not d else dnsmod.domain_edit_cmds(d, name, ip)
        if not cmds:
            return result(request, title, actions.Result(False, t("msg.no_change")))
        info.update(name=name, ip=ip, id=d["id"] if d else "")
        changes = [t("dns.do_add", name=name, ip=ip) if not d else t("dns.do_edit", old=d["name"], name=name, ip=ip)]
    elif op in ("cname_add", "cname_edit"):
        cname = (str(form.get("cname") or "").strip()).rstrip(".")
        target = (str(form.get("target") or "").strip()).rstrip(".")
        c = None
        if op == "cname_edit":
            c = next((x for x in m["cnames"] if x["id"] == str(form.get("id") or "")), None)
            if not c:
                return result(request, title, actions.Result(False, t("msg.bad_request")))
        errs, warns = dnsmod.check_cname(m, cname, target, c["id"] if c else None, t)
        if errs:
            return result(request, title, actions.Result(False, "\n".join(errs)))
        cmds = dnsmod.cname_add_cmds(cname, target) if not c else dnsmod.cname_edit_cmds(c, cname, target)
        if not cmds:
            return result(request, title, actions.Result(False, t("msg.no_change")))
        info.update(cname=cname, target=target, id=c["id"] if c else "")
        changes = [t("dns.do_cname", cname=cname, target=target) if not c else
                   t("dns.do_cname_edit", old=c["cname"], cname=cname, target=target)]
    elif op in ("dom_del", "cname_del"):
        sid = str(form.get("id") or "")
        it = next((x for x in (m["domains"] if op == "dom_del" else m["cnames"]) if x["id"] == sid), None)
        if not it:
            return result(request, title, actions.Result(False, t("msg.bad_request")))
        cmds = dnsmod.del_cmds(sid)
        info.update(id=sid)
        changes = [t("dns.do_del", name=it["name"], ip=it["ip"]) if op == "dom_del" else
                   t("dns.do_cname_del", cname=it["cname"], target=it["target"])]
    elif op in ("dns_up", "fwd_add", "fwd_del", "wan_dns"):
        plan = await _upstream_plan(t, form, m, op)
        if isinstance(plan, str):
            return result(request, title, actions.Result(False, plan))
        cmds, shown, changes, warns, extra = plan
        info.update(extra)
        token = store.add_svc_pending(r.name, cmds, {**info, "changes": changes})
        return render(request, "_svc_preview.html", ap=r.name, cmds=shown, changes=changes, token=token,
                      note=t("dns.note_wan" if op == "wan_dns" else "dns.note_up"), warns=warns,
                      danger=op == "wan_dns")
    else:
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    token = store.add_svc_pending(r.name, cmds, {**info, "changes": changes})
    return render(request, "_svc_preview.html", ap=r.name, cmds=[*cmds, "uci commit dhcp", "/etc/init.d/dnsmasq reload"],
                  changes=changes, token=token, note=t("dns.note" if op[:3] in ("dom", "cna") else "dhcp.note"),
                  warns=warns)


def _svc_plan(t, form) -> tuple[str, list[str], dict, list[str]] | str:
    """Z formulare akce -> (zarizeni, prikazy, info pro log/demo, popis zmeny) nebo chybovy klic."""
    ap, op = str(form.get("ap") or ""), str(form.get("op") or "")
    sv = store.svc.get(ap)
    if not sv:
        return "msg.bad_request"
    info: dict = {"op": op}
    if op == "svc":
        svc = svcmod.valid_service(str(form.get("name") or ""), sv.get("services") or [])
        action = str(form.get("action") or "")
        cmds = svcmod.svc_cmds(svc, action) if svc else None
        if not cmds:
            return "svc.err_action"
        info.update(name=svc["name"], action=action)
        return ap, cmds, info, [t("svc.do_" + action, name=svc["name"])]
    adb, ban = sv.get("adblock"), sv.get("banip")
    if op.startswith("adb_") and not adb or op.startswith("ban_") and not ban:
        return "msg.bad_request"
    if op == "adb_suspend":
        try:
            m = max(0, min(int(form.get("minutes") or 0), 7 * 24 * 60))
        except ValueError:
            return "msg.bad_request"
        info["minutes"] = m
        return ap, svcmod.adb_suspend_cmds(m), info, [t("adb.do_suspend", m=m) if m else t("adb.do_suspend_forever")]
    if op == "adb_resume":
        return ap, svcmod.adb_resume_cmds(), info, [t("adb.do_resume")]
    if op == "adb_reload":
        return ap, svcmod.adb_reload_cmds(), info, [t("adb.do_reload")]
    if op == "ban_reload":
        return ap, ["/etc/init.d/banip reload"], info, [t("ban.do_reload")]
    if op == "adb_cron_set":
        m = re.match(r"^([01]?\d|2[0-3]):([0-5]\d)$", str(form.get("time") or "").strip())
        days = [d for d in form.getlist("days") if d in svcmod.CRON_DOW]
        if not m or not days:
            return "adb.err_cron"
        hh, mm = int(m.group(1)), int(m.group(2))
        cmds = svcmod.adb_cron_cmds(hh, mm, days)
        info.update(line=svcmod.adb_cron_line(hh, mm, days), crond=adb.get("crond", True),
                    foreign=len([c for c in adb.get("cron", []) if not c["own"]]))
        when = t("adb.cron_daily") if len(days) == 7 else " ".join(t("day." + d) for d in svcmod.CRON_DOW if d in days)
        return ap, cmds, info, [t("adb.do_cron", time=f"{hh:02d}:{mm:02d}", when=when)]
    if op == "adb_cron_del":
        return ap, svcmod.adb_cron_del_cmds(), info, [t("adb.do_cron_del")]
    if op in ("adb_list", "ban_list"):
        kind = "adblock" if op == "adb_list" else "banip"
        target, action = str(form.get("target") or ""), str(form.get("action") or "add")
        raw = str(form.get("value") or "")
        value = svcmod.norm_domain(raw) if kind == "adblock" else svcmod.norm_ip(raw)
        if not value:
            return "adb.err_domain" if kind == "adblock" else "ban.err_ip"
        cmds = svcmod.list_cmds(kind, target, action, value, reload=kind == "adblock" or bool(ban and ban["enabled"]))
        if not cmds:
            return "msg.bad_request"
        info.update(target=target, action=action, value=value)
        return ap, cmds, info, [t(f"list.{action}_{target}", v=value)]
    return "msg.bad_request"


@app.post("/services/preview", response_class=HTMLResponse)
async def services_preview(request: Request):
    """Nahled akce na sluzbe / adblocku / banIP – prikazy se ukazou, provedou se az po Pouzit."""
    require_htmx(request)
    t = request.state.t
    title = t("preview.title")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    form = await request.form()
    plan = _svc_plan(t, form)
    if isinstance(plan, str):
        return result(request, title, actions.Result(False, t(plan)))
    ap, cmds, info, changes = plan
    token = store.add_svc_pending(ap, cmds, {**info, "changes": changes})
    note = t("svc.note_" + info["op"]) if info["op"] in ("adb_suspend", "adb_list", "ban_list", "svc") else ""
    if info["op"] == "svc" and (store.svc.get(ap) or {}).get("services") and \
            svcmod.valid_service(info["name"], store.svc[ap]["services"]).get("protected"):
        note = t("svc.note_protected")
    warns = []
    if info["op"] == "adb_cron_set":
        note = t("adb.cron_note")
        if not info.get("crond", True):
            warns.append(t("adb.w_crond"))
        if info.get("foreign"):
            warns.append(t("adb.w_cron_foreign", n=info["foreign"]))
    return render(request, "_svc_preview.html", ap=ap, cmds=cmds, changes=changes, token=token, note=note, warns=warns)


@app.post("/services/apply", response_class=HTMLResponse)
async def services_apply(request: Request, token: str = Form(...)):
    require_htmx(request)
    t = request.state.t
    title = t("preview.apply_title")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    entry = store.svc_pending.pop(token, None)
    if not entry or time.time() - entry[0] > 600:
        return result(request, title, actions.Result(False, t("msg.preview_expired")))
    _, ap, cmds, info = entry
    summary = "; ".join(info.get("changes") or [])
    wg_keys: dict | None = None
    log.info("%s: %s na %s", who(request), summary, ap)
    if store.opts.get("demo"):
        await asyncio.sleep(0.5)
        if info.get("op") == "wan_dns":
            store.dhcp_demo_wan = list(info["servers"])
        elif info.get("op") == "fw_toggle":
            store.fw_demo[info["id"]] = info["enable"]
            if info["id"] in store.fw_demo_blocks:
                store.fw_demo_blocks[info["id"]]["enabled"] = info["enable"]
        elif info.get("op") == "block_add":
            store.fw_demo_blocks[info["id"]] = {"label": info["label"], "macs": info["macs"], "enabled": info["enabled"],
                                                "lines": info["lines"]}
        elif info.get("op") == "block_del":
            store.fw_demo_blocks.pop(info["id"], None)
        elif info.get("op") in ("fwd_add", "fwd_edit"):
            store.fw_demo_fwd[info["id"]] = {**info["data"], "enabled": info["enabled"]}
        elif info.get("op") == "matrix":
            store.fw_demo_zops += zonemod.demo_ops(cmds)
        elif str(info.get("op", "")).startswith("rule_"):
            store.demo_rule_cmds += cmds
        elif info.get("uci") == "apnet":
            for n, c in info["per_ap"].items():
                store.demo_ap_cmds.setdefault(n, []).extend(c)
        elif info.get("uci") == "net":
            store.demo_net_cmds += cmds
            for c in cmds:  # dhcp do demo modelu
                m = re.match(r"^uci set dhcp\.(\w+)(?:\.(\w+))?='?([^']*)'?$", c)
                if m and not m.group(2):
                    store.dhcp_demo[m.group(1)] = {"_type": m.group(3)}
                elif m:
                    store.dhcp_demo.setdefault(m.group(1), {"_type": "dhcp"})[m.group(2)] = m.group(3)
                m = re.match(r"^uci delete dhcp\.(\w+)$", c)
                if m:
                    store.dhcp_demo.pop(m.group(1), None)
        elif info.get("op") == "fwd_del":
            store.fw_demo_fwd[info["id"]] = None
            store.fw_demo.pop(info["id"], None)
        elif info.get("uci") == "dhcp":
            dhcpmod.demo_apply(store.dhcp_demo, info)
        elif info.get("uci") == "wg":
            if info.get("op") == "wg_add":
                k = wgmod.demo_keys()
                wg_keys = k if info["data"]["mode"] == "qr" else {"priv": None, "psk": k["psk"], "pub": info["data"]["pubkey"]}
            wgmod.demo_apply(store.wg_demo, info, wg_keys)
        elif info.get("uci") == "wgnet":
            wgmod.demo_apply(store.wg_demo, info, None)
            store.demo_rule_cmds += info["fw_cmds"]
        elif info.get("uci") == "proxy":
            pxmod.demo_apply(store.px_demo, info)
            store.px_demo_md5 = hashlib.md5(info["conf"].encode()).hexdigest()
            for x in info.get("dns_demo") or []:
                dhcpmod.demo_apply(store.dhcp_demo, x)
        else:
            store.demo_svc_apply(ap, info)
        r = actions.Result(True, f"{ap}: OK (demo)")
    elif info.get("uci") == "dhcp":
        r = await dhcp_apply(ap, cmds, summary, t, info.get("script"), base=(info.get("base") or {}).get(ap))
    elif info.get("uci") == "proxy":
        r = await proxy_apply(ap, cmds, summary, t, info["script"], base=(info.get("base") or {}).get(ap))
    elif info.get("uci") == "wg":
        r = await proxy_apply(ap, cmds, summary, t, info["script"], base=(info.get("base") or {}).get(ap))
        r.output, wg_keys = wgmod.take_secret(r.output)    # klice jen jednou do odpovedi, nikam jinam
    elif info.get("uci") == "wgnet":
        r = await safe_apply(ap, ["network", "firewall"], cmds, info["reload"], summary, t,
                             check=fwmod.CHECK if info["fw_cmds"] else None, base=(info.get("base") or {}).get(ap))
    elif info.get("uci") == "apnet":
        outs, ok = [], True
        names = list(info["per_ap"])
        for idx, n in enumerate(names):     # kazde AP zvlast, kazde se svou pojistkou; po chybe dal ne
            ri = await safe_apply(n, ["network"], info["per_ap"][n], ["/etc/init.d/network reload"], summary, t,
                                  base=(info.get("base") or {}).get(n))
            outs.append(f"{n}: " + ("OK" if ri.ok else t("ap.failed")) + ("\n" + ri.output if ri.output else ""))
            if not ri.ok:
                ok = False
                if names[idx + 1:]:
                    outs.append(t("ap.stopped", aps=", ".join(names[idx + 1:])))
                break
        r = actions.Result(ok, "\n".join(outs))
    elif info.get("uci") == "net":
        r = await safe_apply(ap, ["network", "dhcp", "firewall"], cmds, netwiz.reload_cmds(bool(info.get("dhcp"))),
                             summary, t, check=fwmod.CHECK, base=(info.get("base") or {}).get(ap))
    elif info.get("uci") == "firewall":
        cron = bool(info.get("cron"))
        r = await safe_apply(ap, ["firewall"], cmds, blockmod.reload_cmds(cron), summary, t, check=fwmod.CHECK,
                             files=[blockmod.CRONTAB] if cron else None, base=(info.get("base") or {}).get(ap))
    else:
        lock = store.ap_lock(ap)
        if lock.locked():
            return result(request, title, actions.Result(False, t("msg.busy")))
        async with lock:
            r = await actions.run(store.cfg(ap), store.key, " && ".join(cmds) + " && echo OK", timeout=90, t=t,
                                  summary=f"{summary} ({ap})")
    if info.get("uci") in ("net", "apnet"):
        await store.load_vlans(force=True)
        await store.load_fw(force=True)
        await store.load_dhcp(force=True)
        resp = result(request, title, r)
        if r.ok:
            resp.headers["HX-Refresh"] = "true"
        return resp
    if info.get("uci") == "firewall":
        await store.load_fw(force=True)
        resp = result(request, title, r)
        if r.ok:
            resp.headers["HX-Refresh"] = "true"
        return resp
    if info.get("uci") == "wgnet":
        await asyncio.gather(store.load_wg(force=True), store.load_fw(force=True))
        resp = result(request, title, r)
        if r.ok:
            resp.headers["HX-Refresh"] = "true"
        return resp
    if info.get("uci") == "wg":
        await store.load_wg(force=True)
        if r.ok and info.get("op") == "wg_add" and wg_keys:
            d = info["data"]
            conf = wgmod.client_conf(info["model"], d, wg_keys, t("wg.priv_placeholder"))
            return render(request, "_wg_result.html", r=r, d=d, conf=conf, qr=wgmod.qr_svg(conf) if wg_keys.get("priv") else "",
                          fname=re.sub(r"[^A-Za-z0-9_-]", "_", d["name"]) + ".conf")
        resp = result(request, title, r)
        if r.ok:
            resp.headers["HX-Refresh"] = "true"
        return resp
    if info.get("uci") == "proxy":
        await store.load_px(force=True)
        if info.get("dns"):
            await store.load_dhcp(force=True)
        store.px_test = None
        resp = result(request, title, r)
        if r.ok:
            resp.headers["HX-Refresh"] = "true"
        return resp
    if info.get("uci") == "dhcp":
        await store.load_dhcp(force=True)
        if r.ok and not store.opts.get("demo"):
            async def repoll():  # jmena a rezervace i na ostatnich strankach
                await asyncio.sleep(3)
                await store.poll()
            asyncio.create_task(repoll())
        resp = result(request, title, r)
        if r.ok:
            resp.headers["HX-Refresh"] = "true"
        return resp
    await store.load_services(only=ap, force=True)
    resp = result(request, title, r)
    if r.ok:
        resp.headers["HX-Refresh"] = "true"
    return resp


@app.post("/services/search", response_class=HTMLResponse)
async def services_search(request: Request, ap: str = Form(""), kind: str = Form(""), value: str = Form("")):
    """Proc je domena / IP blokovana – jen cteni, smi i uzivatel s pristupem jen pro cteni."""
    require_htmx(request)
    t = request.state.t
    if ap not in store.svc and any(d.name == ap for d in store.svc_devices()):
        await store.load_services(only=ap)
    sv = store.svc.get(ap) or {}
    data = sv.get(kind) if kind in ("adblock", "banip") else None
    if not data:
        return result(request, t("svc.search"), actions.Result(False, t("msg.bad_request")))
    v = svcmod.norm_domain(value) if kind == "adblock" else svcmod.norm_ip(value)
    if not v or (kind == "banip" and "/" in v):
        return result(request, t("svc.search"), actions.Result(False, t("adb.err_domain" if kind == "adblock" else "ban.err_ip")))
    title = t("svc.search_title", v=v)
    if store.opts.get("demo"):
        return result(request, title, actions.Result(True, svcmod.demo_search(kind, v, data)))
    r = await actions.run(store.cfg(ap), store.key, svcmod.search_cmd(kind, v, data.get("searchcmd", "search")),
                          timeout=60, t=t, audit=False)
    return result(request, title, r)


@app.get("/vlans", response_class=HTMLResponse)
async def vlans_page(request: Request):
    fresh = store.vl and time.time() - store.vl["ts"] < SVC_FRESH
    return render(request, "vlans.html", page="vlans", ready=bool(fresh and store.fw and store.dhcp), autorefresh=False,
                  vl=store.vl if fresh else None, **(_nw_ctx() if fresh else {}))


@app.get("/vlans/body", response_class=HTMLResponse)
async def vlans_body(request: Request, force: int = 0):
    await store.load_vlans(max_age=SVC_FRESH, force=bool(force))
    if request.state.user["role"] == "full" and _vl_router(store.vl):
        await store.load_fw(max_age=SVC_FRESH, force=bool(force))
        await store.load_dhcp(max_age=SVC_FRESH, force=bool(force))
    return render(request, "_vlans_body.html", vl=store.vl, **_nw_ctx())


def _vl_router(vl: dict | None) -> dict | None:
    return next((d for d in (vl or {}).get("devs", []) if d["router"] and not d["error"] and d.get("raw")), None)


def _nw_ctx() -> dict:
    """Kontext formulare nove site: zpusoby VLAN, navrh VID a podsite, zony."""
    rd = _vl_router(store.vl)
    fw = store.fw or {}
    if not rd or not fw.get("zones"):
        return {"nw": None}
    vid = netwiz.free_vid(rd["raw"])
    return {"nw": {"trunks": netwiz.trunks(rd["raw"]), "vid": vid, "cidr": netwiz.suggest_subnet(rd["raw"], vid),
                   "zones": [z["name"] for z in fw["zones"]], "wan_zone": fw.get("wan_zone") or "",
                   "fw4": fw.get("fwver") == "fw4", "dsa_off": not rd["raw"]["dsa"] and not rd["raw"]["sw_dev"]
                   and not rd["raw"]["plain_up"] and not rd["raw"]["phys"],
                   "deletable": [n for n in rd["raw"]["ifaces"] if not netwiz.check_del(rd["raw"], fw, n, fwdmod.mgmt(fw)["ip"])],
                   "router": rd["name"], "router_keys": [k for k in rd["rows"] if isinstance(k, int)],
                   "ap_del": {d["name"]: [n for n in d["raw"]["ifaces"] if not netwiz.ap_del_check(d["raw"], d, n, _host_of(d["name"]))]
                              for d in store.vl["devs"] if not d["router"] and not d["error"] and d.get("raw")},
                   "ap_ok": [d["name"] for d in store.vl["devs"] if not d["router"] and not d["error"] and d.get("raw")]}}


def _host_of(name: str) -> str:
    try:
        return store.ap(name).host.split(":")[0]
    except HTTPException:
        return ""


def _sw_port_for(dev: str) -> tuple[str, dict] | None:
    """Port spravovaneho switche, na kterem je zarizeni (podle prehledu VLAN)."""
    for sv in (store.vl or {}).get("sws") or []:
        pid = next((p for p, d in sv.get("map", {}).items() if d == dev), None)
        sw = next((x for x in store.switches if x.name == sv["name"]), None)
        if pid and sw:
            port = next((p for p in sw.ports if p["id"] == pid), None)
            if port:
                return sv["name"], port
    return None


@app.post("/vlans/preview", response_class=HTMLResponse)
async def vlans_preview(request: Request):
    require_htmx(request)
    t = request.state.t
    title = t("preview.title")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    form = await request.form()
    op = str(form.get("op") or "")
    await store.load_vlans(max_age=SVC_FRESH)
    await store.load_fw(max_age=SVC_FRESH)
    await store.load_dhcp(max_age=SVC_FRESH)
    rd = _vl_router(store.vl)
    fw = store.fw or {}
    if not rd or not fw.get("zones"):
        return result(request, title, actions.Result(False, t("nw.err_unreadable")))
    raw = rd["raw"]
    dhcp_uci = (store.dhcp or {}).get("uci") or {}
    mg = fwdmod.mgmt(fw)
    if op == "net_add":
        data_in = {k: str(form.get(k) or "") for k in ("name", "vid", "trunk", "cidr", "zone_mode", "zone_name",
                                                       "zone_existing", "start", "limit")}
        data_in["ports"] = [str(x) for x in form.getlist("ports")]
        data_in["inet"] = form.get("inet") == "1"
        data_in["dhcp"] = form.get("dhcp") == "1"
        errs, warns_k, d = netwiz.check_add(raw, fw, dhcp_uci, data_in, mg["zone"])
        if errs:
            return result(request, title, actions.Result(False, "\n".join(t(k, **a) for k, a in errs)))
        cmds = netwiz.add_cmds(raw, d)
        changes = [t("nw.do_add", name=d["name"], vid=d["vid"], cidr=d["cidr"], trunk=d["trunk"]["label"],
                     ports=", ".join(d["ports"]) or d["trunk"]["label"])]
        if d["dhcp"]:
            changes.append(t("nw.do_dhcp", start=d["start"], limit=d["limit"]))
        if d["zone_mode"] == "new":
            changes.append(t("nw.do_zone_new" if d["inet"] else "nw.do_zone_new_noinet", zone=d["zone_name"], wan=d["wan_zone"]))
        elif d["zone_mode"] == "existing":
            changes.append(t("nw.do_zone_add", zone=d["zone_existing"]))
        warns = [t(k, **a) for k, a in warns_k] + [t("nw.w_next", vid=d["vid"])]
        aps = [x["name"] for x in store.vl["devs"] if not x["router"] and d["vid"] in x["rows"]]
        if aps:
            warns.append(t("nw.w_ap_has", vid=d["vid"], aps=", ".join(aps)))
        info = {"op": "net_add", "uci": "net", "dhcp": d["dhcp"], "changes": changes}
        note = t("nw.note")
        crits = []
    elif op == "ap_add":
        try:
            vid = int(form.get("vid") or 0)
        except ValueError:
            vid = 0
        names = [x for x in str(form.get("aps") or "").split(",") if x]
        devs = {d["name"]: d for d in store.vl["devs"]}
        if not names or not 2 <= vid <= 4094 or any(n not in devs or devs[n]["router"] or devs[n]["error"] for n in names):
            return result(request, title, actions.Result(False, t("msg.bad_request")))
        if vid not in rd["rows"]:
            return result(request, title, actions.Result(False, t("ap.err_router", vid=vid)))
        rname = next((i["name"] for i in rd["rows"][vid]["ifaces"]), f"vlan{vid}")
        per_ap, changes, warns, errs = {}, [], [], []
        for n in names:
            d = devs[n]
            e, cmds_ap, nm, how = netwiz.ap_add_plan(d["raw"], d, vid, rname)
            if e:
                errs += [t(k, **a) for k, a in e]
                continue
            per_ap[n] = cmds_ap
            changes.append(t("ap.do_add", ap=n, vid=vid, name=nm, how=how["label"] + (f" ({', '.join(how['ports'])})" if how["ports"] else "")))
            sp = _sw_port_for(n)
            if sp and vid not in (sp[1].get("vlans_t") or []):
                warns.append(t("ap.w_switch", sw=sp[0], port=sp[1].get("name") or sp[1]["num"], ap=n, vid=vid))
            elif not sp and not store.switches:
                warns.append(t("ap.w_switch_generic", ap=n, vid=vid))
        if errs:
            return result(request, title, actions.Result(False, "\n".join(errs)))
        warns.append(t("ap.w_reload"))
        warns.append(t("ap.w_next"))
        cmds = [c for n in per_ap for c in [f"# {n}", *per_ap[n]]]
        token = store.add_svc_pending("*", cmds, {"op": "ap_add", "uci": "apnet", "per_ap": per_ap, "changes": changes})
        shown = [*cmds, "uci commit network", "/etc/init.d/network reload", t("safe.shown")]
        return render(request, "_svc_preview.html", ap=", ".join(per_ap), cmds=shown, changes=changes, token=token,
                      note=t("ap.note"), warns=warns, crits=[], danger=True)
    elif op == "ap_del":
        n = str(form.get("ap") or "")
        name = str(form.get("name") or "")
        d = next((x for x in store.vl["devs"] if x["name"] == n and not x["router"] and not x["error"]), None)
        if not d:
            return result(request, title, actions.Result(False, t("msg.bad_request")))
        errs = netwiz.ap_del_check(d["raw"], d, name, _host_of(n))
        if errs:
            return result(request, title, actions.Result(False, "\n".join(t(k, **a) for k, a in errs)))
        cmds_ap, what = netwiz.del_plan(d["raw"], {}, {}, name)
        changes = [t("ap.do_del", ap=n, name=name), t("nw.do_del_what", what=", ".join(what))]
        token = store.add_svc_pending("*", [f"# {n}", *cmds_ap], {"op": "ap_del", "uci": "apnet", "per_ap": {n: cmds_ap},
                                                                 "changes": changes})
        shown = [f"# {n}", *cmds_ap, "uci commit network", "/etc/init.d/network reload", t("safe.shown")]
        return render(request, "_svc_preview.html", ap=n, cmds=shown, changes=changes, token=token, note=t("ap.note"),
                      warns=[t("ap.w_reload")], crits=[], danger=True)
    elif op == "net_del":
        name = str(form.get("name") or "")
        errs = netwiz.check_del(raw, fw, name, mg["ip"])
        if errs:
            return result(request, title, actions.Result(False, "\n".join(t(k, **a) for k, a in errs)))
        cmds, what = netwiz.del_plan(raw, fw, dhcp_uci, name)
        changes = [t("nw.do_del", name=name), t("nw.do_del_what", what=", ".join(what))]
        key = next((k for k, rw in rd["rows"].items() if any(i["name"] == name for i in rw["ifaces"])), None)
        crits, warns = [], []
        aps = [f"{x['name']} ({', '.join(g['ssid'] for g in x['rows'][key]['ssid_groups']) or '–'})"
               for x in store.vl["devs"] if not x["router"] and key is not None and key in x["rows"]]
        if aps:
            crits.append(t("nw.c_del_aps", aps="; ".join(aps)))
        hosts = [h["name"] or h["ip"] for h in (store.dhcp or {}).get("hosts", []) if h.get("ip") and
                 "/" in raw["ifaces"][name].get("ip", "") and
                 ipaddress.ip_address(h["ip"]) in ipaddress.ip_interface(raw["ifaces"][name]["ip"]).network]
        if hosts:
            warns.append(t("nw.w_del_hosts", n=len(hosts), names=", ".join(hosts[:6])))
        warns.append(t("nw.w_del_clients", name=name))
        info = {"op": "net_del", "uci": "net", "dhcp": True, "changes": changes}
        note = t("nw.note")
    else:
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    token = store.add_svc_pending(rd["name"], cmds, info)
    shown = [*cmds, "uci commit network", "uci commit dhcp", "uci commit firewall", fwmod.CHECK,
             *netwiz.reload_cmds(info["dhcp"]), t("safe.shown")]
    return render(request, "_svc_preview.html", ap=rd["name"], cmds=shown, changes=changes, token=token, note=note,
                  warns=warns, crits=crits, danger=True)


@app.get("/stats", response_class=HTMLResponse)
async def stats_page(request: Request):
    refresh, _ = refresh_interval(request)
    return render(request, "stats.html", page="stats", s=store.stats_view(),
                  refresh=max(5, store.stats_interval) if refresh else 0)


@app.get("/api/stats")
async def api_stats():
    v = store.stats_view()
    for i in v["ifaces"]:
        i.pop("spark", None)
    for p in v["ports"]:
        p.pop("spark", None)
    v.pop("temp_spark", None)
    v["pings"] = {k: [{"name": p.name, "host": p.host, "ms": p.last, "ok": p.ok, "loss_1h": round(p.loss(), 2),
                       "avg_1h": p.avg()} for p in lst] for k, lst in v["pings"].items()}
    v["wifi"] = [{k: c.get(k) for k in ("mac", "hostname", "ip", "ap", "ssid", "down", "up")} for c in v["wifi"]]
    return v


@app.get("/setup", response_class=HTMLResponse)
async def setup_page(request: Request):
    return render(request, "setup.html", page="setup", role_issues=role_entry_issues(),
                  gate_script=collector.GATE_SCRIPT, gate_opts=collector.GATE_OPTS)


@app.post("/refresh")
async def refresh(request: Request, back: str = "/"):
    # jen cteni (obnovi data), povoleno i roli read
    await store.poll()
    base = request.headers.get("X-Ingress-Path", "").rstrip("/")
    if not back.startswith("/") or back.startswith("//"):
        back = "/"
    return RedirectResponse(f"{base}{back}", status_code=303)


@app.get("/api/state")
async def api_state():
    return {
        "last_poll": store.last_poll,
        "aps": [{k: v for k, v in asdict(a).items() if k != "clients"} | {"client_count": a.client_count}
                for a in store.aps],
        "router": {k: v for k, v in asdict(store.router).items() if k not in ("clients", "radios", "ssids", "wifi_ifaces")}
                  if store.router else None,
        "clients": store.all_clients(),
        "leases": store.lease_list(),
    }


# ---------------------------------------------------------------- akce

def require_htmx(request: Request):
    """Akce jen z UI (htmx posila hlavicku, cizi formular ji nastavit nemuze -> CSRF)."""
    if request.headers.get("HX-Request") != "true":
        raise HTTPException(400, request.state.t("msg.ui_only"))


def result(request: Request, title: str, r: actions.Result):
    return render(request, "_result.html", title=title, ok=r.ok, output=r.output)


async def ap_action(request: Request, name: str, title: str, fn, demo_text: str):  # noqa: C901
    require_htmx(request)
    t = request.state.t
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    ap = store.ap(name)
    busy = armed_left(name)
    if busy:   # restart / upgrade by zrusil odpocet pojistky (/tmp) a nepotvrzena zmena by zustala
        return result(request, title, actions.Result(False, t("safe.busy", s=busy)))
    lock = store.ap_lock(name)
    if lock.locked():
        return result(request, title, actions.Result(False, t("msg.busy")))
    async with lock:
        log.info("%s: %s %s", who(request), title, name)
        if store.opts.get("demo"):
            await asyncio.sleep(1)
            return result(request, title, actions.Result(True, demo_text))
        r = await fn(store.cfg(name), store.key, ap, t)
    log.info("%s: %s %s -> %s", who(request), title, name, "OK" if r.ok else "error")
    return result(request, title, r)


@app.post("/ap/{name}/reboot", response_class=HTMLResponse)
async def ap_reboot(request: Request, name: str):
    t = request.state.t

    async def fn(cfg, key, ap, t):
        r = await actions.reboot(cfg, key, t)
        if r.ok:
            ap.online, ap.error = False, t("ap.rebooting")
        return r
    return await ap_action(request, name, t("ap.reboot"), fn, t("msg.reboot_sent") + " (demo)")


@app.post("/ap/{name}/pkg-update", response_class=HTMLResponse)
async def ap_pkg_update(request: Request, name: str):
    t = request.state.t

    async def fn(cfg, key, ap, t):
        r = await actions.pkg_update(cfg, key, ap.pkg or "apk", t)
        if r.ok:  # vysledek rucni kontroly = i prehled aktualizaci
            store.updates[ap.name] = {"ts": time.time(), "pkgs": maint.parse_upgradable(r.output), "error": "",
                                      "release": ap.release}
            store.save_updates()
        return r
    return await ap_action(request, name, t("ap.check_updates"), fn,
                           t("msg.upgradable_header") + "\nhostapd-utils-2025.08.26~1 < 2025.08.26~2\n"
                           "libubox20251010-2025.10.10~1 < 2025.10.10~2")


@app.post("/ap/{name}/pkg-upgrade", response_class=HTMLResponse)
async def ap_pkg_upgrade(request: Request, name: str):
    """Upgrade balicku: vse (tlacitko v akcich), nebo jen vybrane z prehledu aktualizaci (pole `pkg`)."""
    t = request.state.t
    form = await request.form()
    wanted = [str(x) for x in form.getlist("pkg")]
    only: list[str] | None = None
    dev = store.ap(name)
    if maint.overlay_low(dev) and form.get("force") != "1":   # nevejde se, rozbije verze (napr. hostapd-common vs wpad)
        require_htmx(request)
        return result(request, t("ap.upgrade"), actions.Result(False, t("upd.err_low_space", size=fmt_bytes(dev.overlay_avail))))
    if wanted or form.get("selected") == "1":
        ap = store.ap(name)
        only = maint.select_pkgs(wanted, store.fresh_updates(ap).get("pkgs") or [])
        if not only:
            require_htmx(request)
            return result(request, t("upd.upgrade_selected"), actions.Result(False, t("upd.err_none")))

    async def fn(cfg, key, ap, t):
        r = await actions.pkg_upgrade(cfg, key, ap.pkg or "apk", t, only)
        if not r.ok:
            hints = maint.explain_upgrade_error(r.output, t)
            if hints:
                r.output = r.output.rstrip() + "\n\n" + "\n".join("→ " + h for h in hints)
        asyncio.create_task(store.poll())  # overlay se zmenil

        async def recheck():
            await asyncio.sleep(5)
            await store.check_one(ap)
        asyncio.create_task(recheck())
        return r
    if only:
        demo = "\n".join(f"({i}/{len(only)}) Upgrading {n}" for i, n in enumerate(only, 1)) + f"\nOK: {len(only)} packages (demo)"
        return await ap_action(request, name, t("upd.upgrade_selected") + ": " + ", ".join(only), fn, demo)
    return await ap_action(request, name, t("ap.upgrade"), fn,
                           "(1/2) Upgrading hostapd-utils\n(2/2) Upgrading libubox20251010\nOK: 2 packages (demo)")


@app.post("/ap/{name}/backup", response_class=HTMLResponse)
async def ap_backup(request: Request, name: str):
    require_htmx(request)
    t = request.state.t
    title = t("backup.now")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    ap = store.ap(name)
    if store.opts.get("demo"):
        await asyncio.sleep(1)
        return result(request, title, actions.Result(True, t("backup.done", file=f"{maint.safe_name(name)}-demo.tar.gz") + " (demo)"))
    log.info("%s: zaloha %s", who(request), name)
    ok, msg = await store.backup_one(ap)
    if msg == "busy":
        return result(request, title, actions.Result(False, t("msg.busy")))
    return result(request, title, actions.Result(ok, t("backup.done", file=msg) if ok else msg))


@app.get("/backup/{name}/{file}")
async def backup_download(request: Request, name: str, file: str):
    """Stazeni zalohy – obsahuje hesla Wi-Fi a klice, proto jen plny pristup."""
    require_full(request)
    store.ap(name)  # 404 pro nezname zarizeni
    if not maint.FILE_RE.match(file):
        raise HTTPException(404)
    path = maint.backup_dir(BACKUPS, name) / file
    if not path.is_file():
        raise HTTPException(404)
    log.info("%s: stazena zaloha %s", who(request), file)
    return FileResponse(path, media_type="application/gzip", filename=file)


@app.post("/hostkey/accept", response_class=HTMLResponse)
async def hostkey_accept(request: Request, hostport: str = Form("")):
    """Prijmout novy klic SSH zarizeni (po sysupgrade -n / reinstalaci). Jen plny pristup."""
    require_htmx(request)
    t = request.state.t
    if request.state.user["role"] != "full":
        return result(request, t("hk.accept"), actions.Result(False, t("msg.no_permission")))
    name = store.hostkey_changes().get(hostport, {}).get("name", hostport)
    ok = hostkeys.STORE is not None and hostkeys.STORE.accept(hostport)
    log.warning("%s: novy klic SSH %s (%s) %s", who(request), name, hostport, "prijat" if ok else "- nic k prijeti")
    if ok:
        asyncio.create_task(store.poll())
    return result(request, t("hk.accept"), actions.Result(ok, t("hk.accepted", dev=name) if ok else t("msg.bad_request")))


@app.post("/devname/save", response_class=HTMLResponse)
async def devname_save(request: Request, mac: str = Form(""), name: str = Form(""), note: str = Form("")):
    """Pojmenovat zarizeni / oznacit jako zname (jen v aplikaci, na zarizenich se nic nemeni). Jen plny pristup."""
    require_htmx(request)
    t = request.state.t
    title = t("dn.title")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    m = devnamesmod.norm_mac(mac)
    if not m:
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    e = store.devnames.set(m, name, note, who(request))
    store.info = store.build_info()
    log.info("%s: jmeno zarizeni %s = %r", who(request), m, e["name"])
    return result(request, title, actions.Result(True, t("dn.saved", who=e["name"] or m) if e["name"] else t("dn.saved_known", who=m)))


@app.post("/devname/forget", response_class=HTMLResponse)
async def devname_forget(request: Request, mac: str = Form("")):
    """Smazat jmeno z aplikace – zarizeni zase podle names / HA / DHCP (a muze byt nezname). Jen plny pristup."""
    require_htmx(request)
    t = request.state.t
    title = t("dn.forget")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    m = devnamesmod.norm_mac(mac)
    ok = bool(m) and store.devnames.forget(m)
    if ok:
        store.info = store.build_info()
        log.info("%s: jmeno zarizeni %s smazano", who(request), m)
    return result(request, title, actions.Result(ok, t("dn.forgotten", who=m) if ok else t("msg.bad_request")))


@app.post("/clients/kick", response_class=HTMLResponse)
async def client_kick(request: Request, ap: str = Form(...), ifname: str = Form(...), mac: str = Form(...),
                      ban: int = Form(0)):
    """Odpojit klienta z Wi-Fi; s blokaci na vsech AP, ktere vysilaji stejne SSID (jinak by se pripojil jinde)."""
    require_htmx(request)
    t = request.state.t
    mac = mac.strip().lower()
    title = t("kick.title", who=(store.info.get(mac) or {}).get("hostname") or mac)
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    dev = store.ap(ap)
    ssid = next((x["ssid"] for x in dev.ssids if x["ifname"] == ifname), None)
    if ssid is None or ban not in actions.BAN_CHOICES or not actions.MAC_RE.match(mac):
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    targets: dict[str, list[str]] = {ap: [ifname]}
    if ban:
        for a in store.aps:
            if a.online:
                for x in a.ssids:
                    if x["ssid"] == ssid and x["ifname"] not in targets.get(a.name, []):
                        targets.setdefault(a.name, []).append(x["ifname"])
    log.info("%s: odpojit %s z %s (ban %s s) na %s", who(request), mac, ssid, ban, targets)
    if store.opts.get("demo"):
        await asyncio.sleep(1)
        return result(request, title, actions.Result(True, "\n".join(f"{a} {i}: OK (demo)" for a, l in targets.items() for i in l)))
    res = await asyncio.gather(*(actions.kick(store.cfg(a), store.key, l, mac, ban, t) for a, l in targets.items()))
    ok = res[0].ok  # hlavni je AP, kde klient byl
    if ok:
        dev.clients = [c for c in dev.clients if c["mac"] != mac]

        async def repoll():
            await asyncio.sleep(5)
            await store.poll()
        asyncio.create_task(repoll())
    out = "\n".join(r.output for r in res)
    if ok and ban:
        store.ban_meta[mac] = {"until": time.time() + ban, "ssid": ssid}
        for a in store.aps:  # hned ukazat v seznamu blokaci (dalsi nacteni ho potvrdi)
            for i in targets.get(a.name, []):
                if not any(b["mac"] == mac and b["ifname"] == i for b in a.bans):
                    a.bans.append({"mac": mac, "ifname": i, "ssid": ssid})
        out += "\n\n" + t("kick.ban_note")
    return result(request, title, actions.Result(ok, out))


@app.post("/clients/unban", response_class=HTMLResponse)
async def client_unban(request: Request, mac: str = Form(...), ssid: str = Form(...)):
    """Zrusit blokaci: del_client s ban_time 0 na vsech AP, ktere vysilaji dane SSID."""
    require_htmx(request)
    t = request.state.t
    mac = mac.strip().lower()
    title = t("unban.title", who=(store.info.get(mac) or {}).get("hostname") or mac)
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    if not actions.MAC_RE.match(mac):
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    targets = {a.name: [x["ifname"] for x in a.ssids if x["ssid"] == ssid] for a in store.aps if a.online}
    targets = {k: v for k, v in targets.items() if v}
    if not targets:
        return result(request, title, actions.Result(False, t("msg.bad_request")))
    log.info("%s: zrusit blokaci %s na %s", who(request), mac, targets)
    store.ban_meta.pop(mac, None)
    for a in store.aps:
        a.bans = [b for b in a.bans if not (b["mac"] == mac and b["ssid"] == ssid)]
    if store.opts.get("demo"):
        await asyncio.sleep(1)
        return result(request, title, actions.Result(True, "\n".join(f"{a} {i}: OK (demo)" for a, l in targets.items() for i in l)))
    res = await asyncio.gather(*(actions.kick(store.cfg(a), store.key, l, mac, 0, t) for a, l in targets.items()))
    return result(request, title, actions.Result(all(r.ok for r in res), "\n".join(r.output for r in res)))


# ---------------------------------------------------------------- SSID

def _net_options(t) -> list[dict]:
    """Site pro SSID podle VLAN (jmena na AP se lisi: HOST / host): [{value, label, aps: {AP: rozhrani}}]."""
    vl = store.vl or {}
    out = []
    for r in vl.get("rows", []):
        aps = {}
        for d, c in zip(vl.get("devs", []), r["cells"]):
            if d["router"] or d["error"] or not c or not c["ifaces"]:
                continue
            aps[d["name"]] = c["ifaces"][0]["name"]
        if not aps:
            continue
        names = sorted({n for n in aps.values()}, key=str.lower)
        head = t("vl.native") if r["key"] == "native" else f"VLAN {r['key']}"
        out.append({"value": f"vlan:{r['key']}", "label": f"{head} ({' / '.join(names)})", "aps": aps})
    return out


def _resolve_net(value: str, ap: APState, opts: list[dict]) -> str | None:
    """Hodnota z formulare -> jmeno rozhrani na AP (None = AP tuto sit / VLAN nema)."""
    if value.startswith("vlan:"):
        o = next((x for x in opts if x["value"] == value), None)
        return (o or {}).get("aps", {}).get(ap.name)
    nets = {i["name"] for i in ap.interfaces if not i.get("wan")}
    return value if (not nets or value in nets) else None


@app.get("/ssids", response_class=HTMLResponse)
async def ssids_page(request: Request, net: str = ""):
    await store.load_vlans(max_age=SVC_FRESH)
    opts = _net_options(request.state.t)
    nets = sorted({i["name"] for a in store.aps for i in a.interfaces if not i.get("wan") and i.get("name") != "loopback"},
                  key=lambda n: (n != "lan", n))
    radios = [{"ap": a.name, "radio": r["name"], "band": r.get("band", ""), "up": r.get("up"),
               "has": (not net or not opts) or a.name in next((o["aps"] for o in opts if o["value"] == net), {})}
              for a in store.aps if a.online for r in a.radios]
    return render(request, "ssids.html", page="ssids", groups=store.ssid_groups(), autorefresh=False,
                  new_nets=nets or ["lan"], net_opts=opts, net_sel=net, new_radios=radios, encryptions=actions.ENCRYPTIONS)


def _tri(v: str) -> bool | None:
    return {"1": True, "0": False}.get(v)


@app.post("/ssids/preview", response_class=HTMLResponse)
async def ssids_preview(request: Request, ssid: str = Form(...), new_ssid: str = Form(""),
                        new_key: str = Form(""), hidden: str = Form(""), disabled: str = Form(""), network: str = Form("")):
    require_htmx(request)
    t = request.state.t
    title = t("preview.title")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    form = await request.form()
    targets = form.getlist("target")  # "ap|section"
    group = next((g for g in store.ssid_groups() if g["ssid"] == ssid), None)
    if not group:
        return result(request, title, actions.Result(False, t("msg.ssid_not_found")))
    known = {(i["ap"], i["section"]): i for i in group["items"]}
    plan: dict[str, list[actions.SsidChange]] = {}
    rows = []
    if network.startswith("vlan:"):
        await store.load_vlans(max_age=SVC_FRESH)
    opts = _net_options(t) if network else []
    net_label = next((o["label"] for o in opts if o["value"] == network), network)
    for target in targets:
        ap_name, _, section = target.partition("|")
        item = known.get((ap_name, section))
        if not item:
            continue
        ifname = None
        if network:
            ifname = _resolve_net(network, store.ap(ap_name), opts)
            if not ifname:
                return result(request, title, actions.Result(False, t("ssid.err_vlan_missing", ap=ap_name, net=net_label)))
            if ifname == item["network"]:
                ifname = None
        ch = actions.SsidChange(
            network=ifname,
            section=section,
            ssid=new_ssid if new_ssid and new_ssid != item["ssid"] else None,
            key=new_key or None,
            hidden=_tri(hidden) if _tri(hidden) is not None and _tri(hidden) != item["hidden"] else None,
            disabled=_tri(disabled) if _tri(disabled) is not None and _tri(disabled) != item["disabled"] else None,
        )
        err = actions.validate(ch, t)
        if err:
            return result(request, title, actions.Result(False, err))
        cmds = actions.uci_commands(ch)
        if cmds:
            plan.setdefault(ap_name, []).append(ch)
            rows.append({"ap": ap_name, "item": item, "ch": ch, "cmds": [actions.mask(c) for c in cmds]})
    if not rows:
        return result(request, title, actions.Result(False, t("msg.no_change")))
    # cekajici zmena na serveru, heslo se do stranky nevraci
    now = time.time()
    store.pending = {k: v for k, v in store.pending.items() if now - v[0] < 600}
    token = secrets.token_urlsafe(16)
    store.pending[token] = (now, plan)
    return render(request, "_ssid_preview.html", rows=rows, token=token, net_label=net_label)


@app.post("/ssids/apply", response_class=HTMLResponse)
async def ssids_apply(request: Request, token: str = Form(...)):
    require_htmx(request)
    t = request.state.t
    title = t("preview.apply_title")
    if request.state.user["role"] != "full":
        return result(request, title, actions.Result(False, t("msg.no_permission")))
    entry = store.pending.pop(token, None)
    if not entry or time.time() - entry[0] > 600:
        return result(request, title, actions.Result(False, t("msg.preview_expired")))
    plan = entry[1]
    log.info("%s: SSID change on %s", who(request), ", ".join(plan))
    if store.opts.get("demo"):
        await asyncio.sleep(1)
        for ap, chs in plan.items():
            store.demo_ap_cmds.setdefault(ap, []).extend(c for ch in chs for c in actions.uci_commands(ch))
        store.vl = None
        return result(request, title, actions.Result(True, "\n".join(f"{ap}: OK (demo)" for ap in plan)))

    async def one(ap_name, changes):
        async with store.ap_lock(ap_name):
            r = await actions.apply_ssid(store.cfg(ap_name), store.key, changes, t)
        return f"== {ap_name} ==\n{r.output}", r.ok

    res = await asyncio.gather(*(one(a, c) for a, c in plan.items()))

    async def repoll():
        await asyncio.sleep(8)  # wifi reload chvili trva
        await store.poll()
    asyncio.create_task(repoll())
    return result(request, title, actions.Result(all(ok for _, ok in res), "\n\n".join(o for o, _ in res)))
