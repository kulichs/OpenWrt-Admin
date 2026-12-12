"""Reverse proxy na routeru (app/proxy.py): model, validace, soubor pro nginx, skript zapisu s navratem, UI v demu.

Skript se spousti v `sh` s falesnym uci / nginx / pidof a cestami v docasne slozce (root=...). Kdyz je v systemu
skutecny nginx, vygenerovany soubor projde i `nginx -t` (jinak se ten test preskoci).
"""
import ipaddress
import os
import shutil
import subprocess

import pytest

from app import proxy
from conftest import hdr, main, text

NETS = {"lan": {"net": ipaddress.ip_network("192.168.1.0/24"), "ip": ipaddress.ip_address("192.168.1.1")},
        "iot": {"net": ipaddress.ip_network("192.168.10.0/24"), "ip": ipaddress.ip_address("192.168.10.1")}}


def T(key, **kw):
    return key + (" " + " ".join(f"{k}={v}" for k, v in sorted(kw.items())) if kw else "")


def site(i, name, port=8096, enabled=True, nets=("lan",), ws=False):
    return {"id": f"owa_px_{i:08x}", "name": name, "ip": "192.168.1.10", "port": port, "ws": ws, "enabled": enabled,
            "nets": list(nets), "valid": True}


def model(**over):
    m = proxy.build(proxy.demo_text(proxy.DEMO_UCI))
    m.update(over)
    return m


def test_build_demo():
    m = model()
    assert m["installed"] and m["running"] and m["confd"] is True and not m["error"]
    assert [s["name"] for s in m["sites"]] == ["jellyfin.docker.lan", "ha.docker.lan", "portainer.docker.lan"]
    assert set(m["nets"]) == {"lan", "guest", "iot", "dmz"}          # bez wan, jen privatni site


def test_build_nc_from_running_nginx():
    out = ("@@nginx\nnginx version: nginx/1.26.3\n@@pids\nnginx\n@@main\n/etc/nginx/uci.conf 1\n/etc/nginx/nginx.conf 0\n"
           "@@nc\n/etc/nginx/uci.conf\n@@uci\n@@net\n@@end\n")
    m = proxy.build(out)
    assert m["main"] == "/etc/nginx/uci.conf" and m["confd"] is True
    assert "/proc/$p/cmdline" in proxy.READ_CMD and "@NC@" not in proxy.READ_CMD


def test_build_without_nginx_and_bad_sections():
    out = ("@@nginx\n@@pids\nuhttpd\n@@main\n@@uci\nowadmin_proxy.cfg01=site\nowadmin_proxy.cfg01.name='x.lan'\n"
           "owadmin_proxy.owa_px_00000001=site\nowadmin_proxy.owa_px_00000001.name='bad name'\n@@net\n@@end\n")
    m = proxy.build(out)
    assert not m["installed"] and m["uhttpd"] and m["confd"] is None
    assert [s["valid"] for s in m["sites"]] == [False]                 # anonymni sekce cfg01 se ignoruje
    assert proxy.precheck(m, T) == ["px.err_no_nginx"]
    m = proxy.build(out.replace("@@nginx\n", "@@nginx\nnginx version: nginx/1.26.3\n")
                    .replace("@@main\n", "@@main\n/etc/nginx/nginx.conf 0\n").replace("uhttpd", "nginx"))
    assert m["running"] and m["confd"] is False and proxy.precheck(m, T)[0].startswith("px.err_no_confd")


def test_render_conf():
    sites = [site(1, "a.docker.lan", nets=["lan", "iot", "gone"], ws=True), site(2, "b.docker.lan", enabled=False)]
    c = proxy.render_conf(sites, NETS)
    assert c == proxy.render_conf(sites, NETS)                         # deterministicky
    assert "server_name a.docker.lan;" in c and "b.docker.lan" not in c
    assert "listen 80;" in c and "192.168.1.1:80" not in c            # ne listen <IP>:80 (prebil by LuCI)
    blk = c.split("server_name a.docker.lan;")[1]
    assert blk.index("allow 192.168.1.0/24;") < blk.index("allow 192.168.10.0/24;") < blk.index("allow 127.0.0.1;") \
        < blk.index("deny all;")
    assert "Upgrade $http_upgrade" in blk and "$owa_connection_upgrade" in blk
    assert "add_header X-Owadmin-Proxy 1 always;" in blk                # test pozna proxy od LuCI


def test_check_site():
    m = model()
    ok = lambda **kw: proxy.check_site(m, kw.get("name", "nodered.docker.lan"), kw.get("ip", "192.168.1.10"),  # noqa: E731
                                       kw.get("port", "1880"), kw.get("nets", ["lan"]), kw.get("sid"), T, kw.get("exp", []))
    errs, warns, d = ok()
    assert not errs and d == {"name": "nodered.docker.lan", "ip": "192.168.1.10", "port": 1880, "nets": ["lan"]}
    assert ok(name="Jellyfin.Docker.LAN")[0] == ["px.err_dup name=jellyfin.docker.lan"]   # na malych pismenech
    assert ok(name="jellyfin.docker.lan", sid="owa_px_0a1b2c3d")[0] == []               # uprava sebe sama
    assert ok(name="a b")[0] == ["px.err_name"] and ok(ip="10.0.0")[0] == ["px.err_ip"]
    assert ok(port="70000")[0] == ["px.err_port"] and ok(nets=[])[0] == ["px.err_nets"]
    assert ok(nets=["wan"])[0] == ["px.err_net_unknown"]
    assert ok(ip="192.168.1.1", port="80")[0] == ["px.err_loop"]
    assert ok(exp=["exposed"])[0] == ["exposed"]
    assert "px.warn_ip_net ip=10.9.9.9" in ok(ip="10.9.9.9")[1]
    m["running"] = False
    assert ok()[0] == ["px.err_not_running"]


def test_exposure():
    svc = lambda state: {"zones": [{}], "warns": [], "services": [{"proto": "tcp", "port": 80, "state": state, "rule": ""}]}  # noqa: E731
    assert proxy.exposure(svc("closed"), T) == [] and proxy.exposure(svc("dnat"), T) == []
    assert proxy.exposure(svc("open"), T)[0].startswith("px.err_exposed")
    assert proxy.exposure(svc("allowed"), T)[0].startswith("px.err_exposed")
    fw = {"zones": [{}], "services": [], "warns": [{"key": "fw.w_wan_input"}], "wan_zone": "host"}
    assert proxy.exposure(fw, T) == ["px.err_wan_input zone=host"]
    assert proxy.exposure(None, T) == []


def test_test_cmd_shell(tmp_path):
    """Test z routeru: nc s hlavickou Host; bez hlavicky X-Owadmin-Proxy = odpovedel jiny server (001)."""
    b = tmp_path / "bin"
    b.mkdir()
    (b / "nc").write_text('#!/bin/sh\nreq=$(cat)\ncase "$req" in\n'
                         '  *"Host: a.lan"*) printf "HTTP/1.1 200 OK\\r\\nX-Owadmin-Proxy: 1\\r\\n\\r\\nHTTP/1.1 999 body\\n" ;;\n'
                         '  *"Host: b.lan"*) printf "HTTP/1.1 502 Bad Gateway\\r\\nx-owadmin-proxy: 1\\r\\n\\r\\n" ;;\n'
                         '  *"Host: c.lan"*) printf "HTTP/1.1 200 OK\\r\\nServer: luci\\r\\n\\r\\n" ;;\nesac\n')
    (b / "wget").write_text("#!/bin/sh\nexit 4\n")
    for f in ("nc", "wget"):
        (b / f).chmod(0o755)
    sites = [{"name": n, "enabled": True, "valid": True} for n in ("a.lan", "b.lan", "c.lan", "d.lan")]
    r = subprocess.run(["sh", "-c", proxy.test_cmd(sites)], capture_output=True, text=True, timeout=30,
                       env={**os.environ, "PATH": f"{b}:{os.environ['PATH']}"})
    assert proxy.parse_test(r.stdout) == {"a.lan": "200", "b.lan": "502", "c.lan": "001", "d.lan": "002"}


def test_parse_test():
    assert proxy.parse_test("a.lan 200\nb.lan 000\nnoise\nc d 1\n") == {"a.lan": "200", "b.lan": "000"}
    assert proxy.code_ok("302") and proxy.code_ok("401") and not proxy.code_ok("502")


# ---------------------------------------------------------------- skript v shellu

FAKE_UCI = '#!/bin/sh\n[ "$1" = "-q" ] && shift\necho "$*" >> "$LOG"\n[ "$1" = add ] && echo cfg0new\nexit 0\n'
FAKE_NGINX = '#!/bin/sh\necho "nginx $*" >> "$LOG"\n[ "$1" = -t ] && { [ "$NGX_T" = 1 ] && exit 0; echo "nginx: [emerg] bad"; exit 1; }\nexit 0\n'
FAKE_PIDOF = '#!/bin/sh\n[ "$PIDOF_OK" = 1 ]\n'
MSGS = {"ok": "PX_OK", "reverted": "PX_REVERTED", "test_failed": "PX_TEST_FAILED", "not_running": "PX_NOT_RUNNING"}


@pytest.fixture
def box(tmp_path):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for name, body in (("uci", FAKE_UCI), ("nginx", FAKE_NGINX), ("pidof", FAKE_PIDOF)):
        (bin_ / name).write_text(body)
        (bin_ / name).chmod(0o755)
    root = tmp_path / "root"
    for d in ("etc/config", "etc/init.d", "etc/nginx/conf.d", "var/lib/nginx", "tmp"):
        (root / d).mkdir(parents=True)
    for svc in ("nginx", "dnsmasq"):
        (root / "etc/init.d" / svc).write_text(f'#!/bin/sh\necho "{svc} $1" >> "$LOG"\n')
        (root / "etc/init.d" / svc).chmod(0o755)
    (root / "var/lib/nginx/uci.conf").write_text("http { include conf.d/*.conf; }\n")
    (root / "etc/nginx/uci.conf").symlink_to(root / "var/lib/nginx/uci.conf")   # jako na OpenWrt
    conf = root / proxy.CONF.lstrip("/")
    conf.write_text("# OLD\n")
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "LOG": str(tmp_path / "log")}

    def run(script, **extra):
        (tmp_path / "log").write_text("")
        r = subprocess.run(["sh", "-c", script], capture_output=True, text=True, env={**env, **extra}, timeout=30)
        return r, (tmp_path / "log").read_text()
    run.root, run.conf = root, conf
    return run


def script(box, dns=False):
    s = [site(1, "a.docker.lan")]
    cmds = proxy.site_cmds(s[0]["id"], {"name": "a.docker.lan", "ip": "192.168.1.10", "port": 8096, "nets": ["lan"]}, False)
    dns_cmds = ['s=$(uci add dhcp domain)', 'uci set "dhcp.$s.name"=a.docker.lan'] if dns else []
    return proxy.apply_script(cmds, proxy.render_conf(s, NETS), dns_cmds, MSGS, root=str(box.root))


def test_script_ok(box):
    r, log = box(script(box, dns=True), NGX_T="1", PIDOF_OK="1")
    assert r.returncode == 0 and "PX_OK" in r.stdout, r.stdout + r.stderr
    assert "server_name a.docker.lan;" in box.conf.read_text()
    assert box.conf.read_text().startswith("server_names_hash_bucket_size 64;")   # hlavni konfigurace ho nema
    assert log.index("set owadmin_proxy.owa_px_00000001=site") < log.index("nginx reload") \
        < log.index("commit owadmin_proxy") < log.index("commit dhcp") < log.index("dnsmasq reload")
    assert "revert" not in log and not (box.root / "tmp/owadmin-proxy.bak").exists()
    # -c pres /etc/nginx (relativni include jako mime.types nginx hleda ve slozce souboru z -c), ne /var/lib/nginx
    assert f"nginx -t -c {box.root}/etc/nginx/uci.conf" in log
    assert proxy.CONF in (box.root / "etc/sysupgrade.conf").read_text()
    r, _ = box(script(box), NGX_T="1", PIDOF_OK="1")                  # podruhe radek do sysupgrade.conf nepribude
    assert (box.root / "etc/sysupgrade.conf").read_text().count(proxy.CONF) == 1


def test_script_bucket_already_set(box):
    (box.root / "var/lib/nginx/uci.conf").write_text("http { gzip on; server_names_hash_bucket_size 128;\n include conf.d/*.conf; }\n")
    r, _ = box(script(box), NGX_T="1", PIDOF_OK="1")
    assert r.returncode == 0 and "server_names_hash_bucket_size" not in box.conf.read_text()   # jinak "is duplicate"
    (box.root / "var/lib/nginx/uci.conf").write_text("http { # server_names_hash_bucket_size 128;\n }\n")
    box(script(box), NGX_T="1", PIDOF_OK="1")
    assert box.conf.read_text().startswith("server_names_hash_bucket_size")      # zakomentovane se nepocita


def test_bucket_size():
    assert proxy.bucket_size(proxy.render_conf([site(1, "media.server.lan")], NETS)) == 64
    assert proxy.bucket_size(proxy.render_conf([site(1, "a" * 40 + ".server.lan")], NETS)) == 128


def test_script_nginx_test_fails(box):
    r, log = box(script(box, dns=True), NGX_T="0", PIDOF_OK="1")
    assert r.returncode == 1 and "PX_TEST_FAILED" in r.stdout and "emerg" in r.stdout
    assert box.conf.read_text() == "# OLD\n"                           # puvodni soubor zpet
    assert "revert owadmin_proxy" in log and "revert dhcp" in log and "commit" not in log and "nginx reload" not in log


def test_script_nginx_dies(box):
    r, log = box(script(box), NGX_T="1", PIDOF_OK="0")
    assert r.returncode == 1 and "PX_NOT_RUNNING" in r.stdout
    assert box.conf.read_text() == "# OLD\n" and "revert owadmin_proxy" in log and "commit" not in log
    assert "nginx restart" in log


def test_script_first_time(box):
    box.conf.unlink()
    r, _ = box(script(box), NGX_T="0", PIDOF_OK="1")
    assert r.returncode == 1 and not box.conf.exists()                 # zadny soubor predtim -> zadny po navratu
    assert (box.root / "etc/config" / proxy.PKG).exists()


@pytest.mark.skipif(not shutil.which("nginx"), reason="nginx neni nainstalovany")
def test_conf_real_nginx(tmp_path):
    (tmp_path / "conf.d").mkdir()
    import socket
    with socket.socket() as so:            # nginx -t zkousi i bind – bez roota ne na 80, proto volny vysoky port
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    conf = proxy.render_conf([site(1, "a.docker.lan", ws=True, nets=["lan", "iot"]), site(2, "b.docker.lan")], NETS)
    assert "    listen 80;" in conf
    (tmp_path / "conf.d" / "owadmin-proxy.conf").write_text(conf.replace("listen 80;", f"listen 127.0.0.1:{port};"))
    t = tmp_path   # vse do docasne slozky – CI (GitHub) bezi bez roota a do /var/log/nginx ani /var/lib/nginx nesmi
    (tmp_path / "nginx.conf").write_text(
        f"pid {t}/nginx.pid; error_log {t}/error.log; events {{}}\n"
        f"http {{ access_log off; client_body_temp_path {t}/cb; proxy_temp_path {t}/pt; fastcgi_temp_path {t}/ft;\n"
        f"  uwsgi_temp_path {t}/ut; scgi_temp_path {t}/st;\n"
        f"  server {{ listen 127.0.0.1:{port} default_server; return 200; }} include conf.d/*.conf; }}\n")
    r = subprocess.run(["nginx", "-t", "-p", str(tmp_path), "-c", str(tmp_path / "nginx.conf")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr


# ---------------------------------------------------------------- UI v demu

def preview(client, user="admin", **data):
    return client.post("/proxy/preview", headers=hdr(user), data=data)


def test_ui_add_apply_delete(client):
    r = preview(client, op="px_add", name="nodered.docker.lan", ip="192.168.1.10", port="1880", ws="1",
                net=["lan", "iot"], dns="1")
    body = text(r.text)
    assert "allow 192.168.10.0/24;" in r.text and "nodered.docker.lan → 192.168.1.1" in body
    tok = r.text.split('name="token" value="')[1].split('"')[0]
    entry = main.store.svc_pending[tok]
    assert entry[3]["uci"] == "proxy" and "nginx -t" in entry[3]["script"]
    r = client.post("/services/apply", headers=hdr(), data={"token": tok})
    assert "OK (demo)" in r.text
    r = client.get("/ap/Router/proxy/body", headers=hdr(htmx=False))
    assert "nodered.docker.lan" in r.text
    sid = next(s["id"] for s in main.store.px["sites"] if s["name"] == "nodered.docker.lan")
    r = preview(client, op="px_del", id=sid)
    assert "uci delete owadmin_proxy." + sid in r.text and "uci delete dhcp." in r.text   # i DNS jmeno na router
    tok = r.text.split('name="token" value="')[1].split('"')[0]
    client.post("/services/apply", headers=hdr(), data={"token": tok})
    assert all(s["name"] != "nodered.docker.lan" for s in main.store.px["sites"])


def test_ui_errors_and_roles(client):
    assert "Neplatné jméno" in text(preview(client, op="px_add", name="a b", ip="192.168.1.10", port="80", net="lan").text)
    assert "nemáš oprávnění" in text(preview(client, user="reader", op="px_add").text)
    assert "px_add" not in client.get("/ap/Router/proxy/body", headers=hdr("reader", htmx=False)).text
    r = client.post("/proxy/test", headers=hdr("reader"))                # test je jen cteni
    assert r.status_code == 200 and "jellyfin.docker.lan" in r.text
    assert "token" not in preview(client, op="px_toggle", id="owa_px_0a1b2c3d", enable="1").text   # uz zapnuto


def test_ui_blocks_when_exposed(client, monkeypatch):
    preview(client, op="px_toggle", id="owa_px_0a1b2c3d", enable="0")  # nacte firewall
    monkeypatch.setitem(main.store.fw, "warns", [{"key": "fw.w_wan_input", "level": "crit", "args": {}}])
    monkeypatch.setitem(main.store.fw, "services", [])
    r = preview(client, op="px_add", name="x.docker.lan", ip="192.168.1.10", port="81", net="lan")
    assert "internetu" in text(r.text) and "token" not in r.text
    r = preview(client, op="px_toggle", id="owa_px_2c3d4e5f", enable="1")   # zapnout taky ne
    assert "token" not in r.text
    r = preview(client, op="px_toggle", id="owa_px_0a1b2c3d", enable="0")   # vypnout ano
    assert "token" in r.text


# ---------------------------------------------------------------- DNS jmeno sluzby -> router

DM = {"dnsmasq": {"domain": "lan"}, "hosts": [{"name": "printer", "ip": "192.168.1.20", "dns": True}], "leases": [],
      "cnames": [], "domains": [{"id": "cfg01", "name": "media.lan", "ip": "192.168.1.5"},
                                {"id": "cfg02", "name": "media.lan", "ip": "192.168.1.6"},
                                {"id": "cfg03", "name": "ok.lan", "ip": "192.168.1.1"}]}
RIPS = {"192.168.1.1", "192.168.10.1"}


def test_dns_state():
    st = lambda n: proxy.dns_state(DM, n, RIPS)  # noqa: E731
    assert st("ok.lan") == {"state": "router", "ips": ["192.168.1.1"]}
    assert st("media.lan") == {"state": "other", "ips": ["192.168.1.5", "192.168.1.6"]}
    assert st("printer")["state"] == "lease" and st("new.lan")["state"] == "missing"
    assert proxy.dns_state({}, "x.lan", RIPS)["state"] == "unknown"


def test_dns_plan():
    cmds, demo, ch = proxy.dns_plan(DM, "media.lan", "192.168.1.1", RIPS)
    assert cmds == ["uci set dhcp.cfg01.ip=192.168.1.1", "uci delete dhcp.cfg02"]   # prepsat, druhy zaznam smazat
    assert [c[0] for c in ch] == ["px.do_dns_move", "px.do_dns_del"]
    assert proxy.dns_plan(DM, "ok.lan", "192.168.1.1", RIPS) == ([], [], [])        # uz vede na router
    cmds, _, ch = proxy.dns_plan(DM, "new.lan", "192.168.1.1", RIPS)
    assert cmds[0] == "s=$(uci add dhcp domain)" and ch[0][0] == "px.do_dns"


def test_ui_dns_redirect(client):
    """Jmeno uz v DNS vede jinam (demo: nas.home -> 192.168.1.10): nahled ho presmeruje na router a jasne varuje."""
    r = preview(client, op="px_add", name="nas.home", ip="192.168.1.10", port="5000", net="lan", dns="1")
    body = text(r.text)
    assert "nas.home 192.168.1.10 → 192.168.1.1" in body and "mimo proxy" in body and "uci set dhcp." in r.text
    r = preview(client, op="px_add", name="nas.home", ip="192.168.1.10", port="5000", net="lan")   # bez DNS
    assert "uci set dhcp." not in r.text
    tok = r.text.split('name="token" value="')[1].split('"')[0]
    client.post("/services/apply", headers=hdr(), data={"token": tok})
    sid = next(s["id"] for s in main.store.px["sites"] if s["name"] == "nas.home")
    page = client.get("/ap/Router/proxy/body", headers=hdr(htmx=False)).text
    assert "→ 192.168.1.10" in page and '"op": "px_dns"' in page
    r = preview(client, op="px_dns", id=sid)
    tok = r.text.split('name="token" value="')[1].split('"')[0]
    client.post("/services/apply", headers=hdr(), data={"token": tok})
    main.store.dhcp = None
    page = client.get("/ap/Router/proxy/body", headers=hdr(htmx=False)).text
    assert "→ 192.168.1.10" not in page
    client.post("/services/apply", headers=hdr(), data={"token": preview(client, op="px_del", id=sid).text
                                                         .split('name="token" value="')[1].split('"')[0]})


def test_test_cmd_without_nc(tmp_path):
    """BusyBox bez nc (OpenWrt 25): wget (uclient-fetch) na http://<jmeno>/, jen kdyz jmeno vede na router."""
    b = tmp_path / "bin"
    b.mkdir()
    for tool in ("awk", "grep", "head", "printf", "echo", "cat"):
        p = shutil.which(tool)
        if p:
            (b / tool).symlink_to(p)
    (b / "wget").write_text('#!/bin/sh\ncase "$*" in\n  *http://a.lan/*) exit 0 ;;\n'
                            '  *http://b.lan/*) echo "HTTP error 502" >&2; exit 8 ;;\n  *) echo "Connection refused" >&2; exit 4 ;;\nesac\n')
    (b / "wget").chmod(0o755)
    sites = [{"name": n, "enabled": True, "valid": True} for n in ("a.lan", "b.lan", "c.lan", "d.lan")]
    cmd = proxy.test_cmd(sites, {"a.lan", "b.lan", "c.lan"})
    r = subprocess.run([shutil.which("sh"), "-c", cmd], capture_output=True, text=True, timeout=30,
                       env={"PATH": str(b)})
    assert proxy.parse_test(r.stdout) == {"a.lan": "200", "b.lan": "502", "c.lan": "000", "d.lan": "002"}, r.stderr


def test_conf_md5_matches_router_file(box):
    """Otisk souboru tak, jak ho cte READ_CMD na routeru (bez radku s bucketem), = otisk render_conf."""
    import hashlib
    box(script(box), NGX_T="1", PIDOF_OK="1")
    r = subprocess.run(["sh", "-c", f"grep -v '^server_names_hash_bucket_size' {box.conf} | md5sum | cut -c1-32"],
                       capture_output=True, text=True)
    conf = proxy.render_conf([site(1, "a.docker.lan")], NETS)
    assert r.stdout.strip() == hashlib.md5(conf.encode()).hexdigest()
    m = {"installed": True, "sites": [site(1, "a.docker.lan")], "nets": NETS, "conf_md5": r.stdout.strip()}
    assert not proxy.conf_stale(m)
    assert proxy.conf_stale({**m, "conf_md5": "0" * 32}) and proxy.conf_stale({**m, "conf_md5": ""})
    assert not proxy.conf_stale({**m, "sites": [], "conf_md5": ""})      # zadna sluzba, zadny soubor = v poradku


def test_ui_regen(client):
    client.get("/ap/Router/proxy/body", headers=hdr(htmx=False))
    main.store.px_demo_md5 = "0" * 32                                   # "starsi verze" souboru
    main.store.px = None
    page = client.get("/ap/Router/proxy/body", headers=hdr(htmx=False)).text
    assert '"op": "px_regen"' in page
    r = preview(client, op="px_regen")
    assert "server_name jellyfin.docker.lan;" in r.text
    client.post("/services/apply", headers=hdr(), data={"token": r.text.split('name="token" value="')[1].split('"')[0]})
    assert '"op": "px_regen"' not in client.get("/ap/Router/proxy/body", headers=hdr(htmx=False)).text


def test_build_parses_conf_fingerprint():
    """Regrese 0.33.6: znacka sekce s cislici se neprecetla a otisk se prilepil k ceste konfigurace."""
    import hashlib
    conf = proxy.render_conf([], NETS)
    md5 = hashlib.md5(conf.encode()).hexdigest()
    out = proxy.demo_text({}, md5)
    m = proxy.build(out)
    assert m["main"] == "/etc/nginx/uci.conf" and m["conf_md5"] == md5 and not proxy.conf_stale(m)
    assert "@@confsum" in proxy.READ_CMD
