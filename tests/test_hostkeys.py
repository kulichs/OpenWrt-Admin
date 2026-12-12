"""Overovani klicu SSH serveru (TOFU): pri zmene klice nesmi na server odejit zadny prikaz (FND-03)."""
import asyncio
import json
import socket

import asyncssh

from app import actions, hostkeys
from app.collector import APConfig


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Srv(asyncssh.SSHServer):
    def begin_auth(self, u):
        return True

    def public_key_auth_supported(self):
        return True

    def validate_public_key(self, u, k):
        return True


def test_tofu(tmp_path):
    got = []

    async def handle(proc):
        got.append(proc.command)
        proc.stdout.write("ran\n")
        proc.exit(0)

    async def run():
        port, kh = free_port(), tmp_path / "kh.json"
        hp = f"127.0.0.1:{port}"
        A, B = asyncssh.generate_private_key("ssh-ed25519"), asyncssh.generate_private_key("ssh-ed25519")
        key, cfg = asyncssh.generate_private_key("ssh-ed25519"), APConfig("AP", "127.0.0.1", port, "root")
        hostkeys.init(kh)
        try:
            s = await asyncssh.create_server(Srv, "127.0.0.1", port, server_host_keys=[A], process_factory=handle)
            assert (await actions.run(cfg, key, "echo 1")).ok
            assert json.loads(kh.read_text())[hp]["fp"] == A.get_fingerprint("sha256")
            assert (await actions.run(cfg, key, "echo 2")).ok
            s.close()
            await s.wait_closed()
            s = await asyncssh.create_server(Srv, "127.0.0.1", port, server_host_keys=[B], process_factory=handle)
            got.clear()
            r = await actions.run(cfg, key, "uci set wireless.x.key='TAJNE'")
            assert not r.ok and got == []                    # nic neodeslo
            assert hp in hostkeys.STORE.changed
            hostkeys.init(kh)                                # restart aplikace: porad odmitnuto
            assert not (await actions.run(cfg, key, "echo 3")).ok and got == []
            assert hostkeys.STORE.accept(hp)
            assert (await actions.run(cfg, key, "echo 4")).ok and got == ["echo 4"]
            hostkeys.init(kh)
            assert (await actions.run(cfg, key, "echo 5")).ok
            s.close()
        finally:
            hostkeys.STORE = None
    asyncio.run(run())


def test_banner_and_accept_roles(client):
    from conftest import hdr, main
    if hostkeys.STORE is None:      # predchozi test ho vynuloval; aplikace uz bezi (klient z jineho testu) – demo = bez souboru
        hostkeys.init(None)
    st = hostkeys.STORE
    st.known["192.168.1.2:22"] = {"fp": "SHA256:old", "type": "ssh-ed25519"}
    st.check("192.168.1.2:22", "ssh-ed25519", "SHA256:new")
    try:
        r = client.get("/", headers=hdr(htmx=False))
        assert "banner-bad" in r.text and "hostkey/accept" in r.text and "AP-Living" in r.text
        r = client.get("/", headers=hdr("reader", htmx=False))
        assert "banner-bad" in r.text and "hostkey/accept" not in r.text
        client.post("/hostkey/accept", data={"hostport": "192.168.1.2:22"}, headers=hdr("reader"))
        assert st.changed
        client.post("/hostkey/accept", data={"hostport": "192.168.1.2:22"}, headers=hdr())
        assert not st.changed and st.known["192.168.1.2:22"]["fp"] == "SHA256:new"
    finally:
        st.changed.clear()
        st.known.pop("192.168.1.2:22", None)
