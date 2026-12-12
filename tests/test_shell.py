"""Skripty pro OpenWrt spoustene v shellu s falesnym `uci`: kontrola zastaraleho nahledu (FND-05), omezeni klice."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import asyncssh
import pytest

from app import collector, dhcp, firewall, safeapply, vlans
from app.radios import RADIO_CMD

FAKE_UCI = """#!/bin/sh
[ "$1" = "-q" ] && shift
case "$1" in
  show) cat "$CONF/$2" 2>/dev/null ;;
  *) echo "$*" >> "$LOG" ;;
esac
"""


@pytest.fixture
def box(tmp_path):
    (tmp_path / "bin").mkdir()
    (tmp_path / "conf").mkdir()
    u = tmp_path / "bin" / "uci"
    u.write_text(FAKE_UCI)
    u.chmod(0o755)
    (tmp_path / "conf" / "firewall").write_text("firewall.cfg01=rule\nfirewall.cfg01.name='A'\n")
    env = {**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "CONF": str(tmp_path / "conf"),
           "LOG": str(tmp_path / "log")}

    def sh(cmd, **extra):
        return subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, env={**env, **extra}, timeout=30)
    sh.dir = tmp_path
    return sh


def test_hash_read_and_guard(box):
    out = box("echo @@rules; echo r1; echo @@end\n" + safeapply.hash_cmd(["firewall"])).stdout
    body, h = safeapply.split_hash(out)
    assert body.endswith("@@end") and safeapply.HEX32.match(h["firewall"])
    tok, rb = "abcdef123456", str(box.dir / "rb")
    script = safeapply.arm_script(tok, ["firewall"], ["uci set firewall.cfg01.enabled=0"], ["true"], 3,
                                  confdir=str(box.dir / "conf"), base=rb, cfg_base=h)
    r = box(script)
    assert f"ARMED {tok}" in r.stdout and "firewall.cfg01.enabled=0" in (box.dir / "log").read_text()
    (box.dir / "log").write_text("")
    with open(box.dir / "conf" / "firewall", "a") as f:
        f.write("firewall.cfg02=rule\n")                  # LuCI mezitim zmenilo konfiguraci
    r = box(script.replace(tok, "bbbbbb123456"))
    assert r.stdout.strip() == "STALE" and r.returncode == 1
    assert (box.dir / "log").read_text() == "" and not (box.dir / "rb" / "bbbbbb123456").exists()


def test_guard_rejects_bad_input():
    assert safeapply.guard({}) == "" and safeapply.guard(None) == ""
    with pytest.raises(AssertionError):
        safeapply.guard({"firewall; reboot": "a" * 32})
    with pytest.raises(AssertionError):
        safeapply.guard({"firewall": "$(reboot)"})


def test_parsers_ignore_hash_suffix():
    for k, v in vlans.DEMO.items():
        a = vlans.build_device(k, v, k == "router")
        body, _ = safeapply.split_hash(v + "\n@@cfghash\nnetwork " + "a" * 32 + "\n")
        b = vlans.build_device(k, body, k == "router")
        a.pop("ts", None), b.pop("ts", None)
        assert repr(a) == repr(b)


CMDS = {"fw": firewall.READ_CMD, "dhcp": dhcp.READ_CMD, "vlans": vlans.READ_CMD, "radio": RADIO_CMD,
        "quote": "echo 'a  b' \"$HOME\" *; printf 'x\\ny\\n'", "exit": "echo out; exit 3"}


@pytest.fixture
def gate(tmp_path):
    g = tmp_path / "gate.sh"
    g.write_text(collector.GATE_SCRIPT.replace(collector.GATE_ALLOW, str(tmp_path / "allow")))
    g.chmod(0o755)
    (tmp_path / "allow").write_text("192.168.1.10 10.0.0.5\n")
    return g


@pytest.mark.parametrize("name", list(CMDS))
def test_gate_passes_app_commands_unchanged(gate, name):
    c, e = CMDS[name], {**os.environ, "SSH_CLIENT": "192.168.1.10 5555 22"}
    d = subprocess.run(["sh", "-c", c], capture_output=True, text=True, env=e)
    g = subprocess.run(["sh", "-c", str(gate)], capture_output=True, text=True, env={**e, "SSH_ORIGINAL_COMMAND": c})
    # cas (date +%s za @@now) se mezi obema behy muze posunout o sekundu – neporovnavat
    same = lambda out: re.sub(r"(@@now\n)[^\n]*", r"\1T", out)  # noqa: E731
    assert (same(d.stdout), d.returncode) == (same(g.stdout), g.returncode)


def test_gate_refuses_other_ip(gate, tmp_path):
    e = {**os.environ, "SSH_ORIGINAL_COMMAND": f"touch {tmp_path / 'PWNED'}"}
    for ip in ("192.168.1.99", "192.168.1.1", "10.0.0.50"):
        r = subprocess.run(["sh", "-c", str(gate)], capture_output=True, text=True, env={**e, "SSH_CLIENT": f"{ip} 1 22"})
        assert r.returncode == 1 and not (tmp_path / "PWNED").exists()
    r = subprocess.run(["sh", "-c", str(gate)], capture_output=True, text=True,
                       env={**e, "SSH_CLIENT": "10.0.0.5 1 22", "SSH_ORIGINAL_COMMAND": "echo ok"})
    assert r.stdout.strip() == "ok"


def test_key_status_read(tmp_path):
    k = asyncssh.generate_private_key("ssh-ed25519")
    b64, pub = collector.key_b64(k), k.export_public_key().decode().strip()
    other = asyncssh.generate_private_key("ssh-ed25519").export_public_key().decode().strip()
    cmd = collector.key_cmd(b64).replace("/etc/dropbear/", f"{tmp_path}/")

    def read(ak, allow=None, script=False):
        (tmp_path / "authorized_keys").write_text(ak)
        (tmp_path / "owadmin-allow").unlink(missing_ok=True)
        if allow:
            (tmp_path / "owadmin-allow").write_text(allow)
        g = tmp_path / "owadmin-gate.sh"
        g.unlink(missing_ok=True)
        if script:
            g.write_text("#!/bin/sh\n")
            g.chmod(0o755)
        out = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True,
                             env={**os.environ, "SSH_CLIENT": "192.168.1.10 4444 22"}).stdout
        st = collector.APState("x", "h")
        collector.parse_key(out, st)
        return st
    st = read(f"{other}\n{pub}\n")
    assert st.ssh_from == "192.168.1.10" and st.key_found and st.key_opts == "" and not st.gate_script
    assert not read(f"{other}\n").key_found
    st = read(f"{collector.GATE_OPTS} {pub}\n", "192.168.1.10 10.0.0.5\n", True)
    assert collector.GATE in st.key_opts and st.gate_allow == ["192.168.1.10", "10.0.0.5"] and st.gate_script
