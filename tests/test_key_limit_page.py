"""Nastaveni -> Omezeni klice aplikace: prikazy z formulare vyzkousene tak, jak se zkopiruji (instalace, 2x, zruseni)."""
import html
import re
import subprocess

from conftest import hdr


def blocks(client):
    r = client.get("/setup", headers=hdr(htmx=False))
    seg = r.text[r.text.index("kl-") if "kl-" in r.text else r.text.index("owadmin-gate.sh") - 3000:]
    return [html.unescape(x) for x in re.findall(r"<pre>(.*?)</pre>", seg, re.S)]


def test_suggested_ips_include_both_interfaces(client):
    r = client.get("/setup", headers=hdr(htmx=False))
    assert "192.168.1.10 192.168.20.10" in r.text          # demo: HA chodi do dvou siti ze dvou adres


def test_install_twice_and_undo(client, tmp_path):
    pres = [p for p in blocks(client) if "owadmin" in p and "logread" not in p]
    install = next(p for p in pres if "cat >" in p)
    undo = next(p for p in pres if p.startswith("sed -i 's#^command="))
    d = tmp_path / "etc" / "dropbear"
    d.mkdir(parents=True)
    (tmp_path / "etc" / "sysupgrade.conf").write_text("## keep\n")
    pub = re.search(r"sed -i 's#\^(ssh-ed25519 \S+)#", install).group(1)
    orig = "ssh-rsa AAAAB3vlastniklic user@pc\n" + pub + " ha-openwrt-admin\n"
    (d / "authorized_keys").write_text(orig)
    fix = lambda c: c.replace("/etc/", f"{tmp_path}/etc/")  # noqa: E731
    assert subprocess.run(["sh", "-c", fix(install)]).returncode == 0
    ak = (d / "authorized_keys").read_text()
    assert ak.splitlines()[0] == "ssh-rsa AAAAB3vlastniklic user@pc"           # vlastni klic beze zmeny
    assert re.match(r'command="[^"]*/etc/dropbear/owadmin-gate\.sh",no-port-forwarding,no-agent-forwarding,'
                    r'no-X11-forwarding,no-pty ssh-ed25519 ', ak.splitlines()[1])
    assert "from=" not in ak                                                  # dropbear from= nezna
    assert (d / "owadmin-allow").read_text().split() == ["192.168.1.10", "192.168.20.10"]
    subprocess.run(["sh", "-c", fix(install)])
    assert (d / "authorized_keys").read_text() == ak                          # podruhe nic nezmeni
    assert (tmp_path / "etc" / "sysupgrade.conf").read_text().count("dropbear/") == 1
    subprocess.run(["sh", "-c", fix(undo)])
    assert (d / "authorized_keys").read_text() == orig
