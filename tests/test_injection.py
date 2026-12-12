"""Fuzz: zadna hodnota z formulare se nesmi dostat do prikazu pro OpenWrt mimo jednoduche uvozovky.

Projde vsechny formulare a tlacitka s hx-post na strankach v demu, do kazdeho pole vlozi utocne hodnoty
a pro kazdy vznikly nahled zkontroluje vygenerovane prikazy: kazdy vyskyt znacky musi lezet uvnitr '...'
(tam ji shell nevyhodnoti). Nic se nespousti.
"""
import html
import json
import re
from html.parser import HTMLParser

import pytest

from conftest import hdr, main

MARK = "QXINJQ"
PAYLOADS = [f"a$(touch {MARK})", f"a`touch {MARK}`", f"a';touch {MARK};'", f'a";touch {MARK};"', f"a\ntouch {MARK}",
            f"a|touch {MARK}", f"a touch {MARK}"]
EVIL = f"touch {MARK}"   # prezije-li tohle mimo '...', shell by prikaz spustil (ocistene jmeno typu "atouchQXINJQ" nevadi)
PAGES = ["/clients", "/ssids", "/radios?plan=1", "/vlans/body", "/ap/Router/firewall/body", "/ap/Router/dhcp/body",
         "/ap/Router/dns/body", "/ap/Router/proxy/body", "/ap/Router/wg/body", "/ap/Router/services/body", "/ap/AP-Living/services/body"]
SKIP = ("/reboot", "/pkg-", "/backup", "/kick", "/unban", "/lookup", "/scan", "/search", "/apply", "/hostkey")


class Forms(HTMLParser):
    """Formulare a prvky s hx-post: (url, {pole: hodnota}) vcetne hx-vals a poli z nadrazeneho formulare."""

    def __init__(self):
        super().__init__()
        self.out, self.stack, self.select, self.textarea = [], [], None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form":
            self.stack.append({"url": a.get("hx-post"), "vals": self._vals(a), "fields": {}, "selects": {}})
        f = self.stack[-1] if self.stack else None
        if tag == "input" and f is not None and a.get("name"):
            typ = a.get("type", "text")
            if typ in ("checkbox", "radio") and "checked" not in a:
                return
            if typ in ("submit", "button"):
                return
            f["fields"].setdefault(a["name"], a.get("value", "on" if typ == "checkbox" else ""))
        elif tag == "select" and f is not None:
            self.select = a.get("name")
        elif tag == "option" and f is not None and self.select:
            if "selected" in a or self.select not in f["selects"]:
                f["selects"][self.select] = a.get("value", "")
        elif tag == "textarea" and f is not None:
            self.textarea = a.get("name")
        if tag != "form" and a.get("hx-post"):
            base = dict(f["fields"]) if f else {}
            self.out.append((a["hx-post"], {**base, **self._vals(a)}))

    def handle_endtag(self, tag):
        if tag == "select":
            self.select = None
        elif tag == "textarea":
            self.textarea = None
        elif tag == "form" and self.stack:
            f = self.stack.pop()
            if f["url"]:
                self.out.append((f["url"], {**f["fields"], **f["selects"], **f["vals"]}))

    def handle_data(self, data):
        if self.textarea and self.stack:
            self.stack[-1]["fields"].setdefault(self.textarea, data)

    @staticmethod
    def _vals(a):
        try:
            return json.loads(html.unescape(a.get("hx-vals") or "{}"))
        except ValueError:
            return {}


def quote_state(cmd: str, pos: int) -> str:
    """Stav shellu na pozici: 'single' / 'double' / 'none'."""
    st, i = "none", 0
    while i < pos:
        ch = cmd[i]
        if st == "single":
            if ch == "'":
                st = "none"
        elif ch == "\\":
            i += 1
        elif st == "double":
            if ch == '"':
                st = "none"
        elif ch == "'":
            st = "single"
        elif ch == '"':
            st = "double"
        i += 1
    return st


def unsafe(cmd: str) -> list[int]:
    return [m.start() for m in re.finditer(re.escape(EVIL), cmd) if quote_state(cmd, m.start()) != "single"
            or quote_state(cmd, m.end()) != "single"]


def strings(obj):
    from app import actions
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from strings(v)
    elif isinstance(obj, (list, tuple, set)):
        for v in obj:
            yield from strings(v)
    elif isinstance(obj, actions.SsidChange):
        yield from actions.uci_commands(obj)


def pending_snapshot():
    """Jen to, co se posle na zarizeni: prikazy (+ skript DHCP, prikazy po AP), ne popisky nahledu."""
    s = main.store
    svc = {("svc", k): [v[2], v[3].get("script"), v[3].get("per_ap"), v[3].get("files")] for k, v in s.svc_pending.items()}
    return {**svc, **{("cmd", k): v[2] for k, v in s.pending_cmds.items()},
            **{("ssid", k): v[1] for k, v in s.pending.items()}}


def forms(client):
    out = []
    for p in PAGES:
        r = client.get(p, headers=hdr(htmx=False))
        f = Forms()
        f.feed(r.text)
        out += [(u, d) for u, d in f.out if u and not any(x in u for x in SKIP)]
    seen, uniq = set(), []
    for u, d in out:
        k = (u, json.dumps(d, sort_keys=True))
        if k not in seen:
            seen.add(k)
            uniq.append((u, d))
    return uniq


def test_forms_found(client):
    f = forms(client)
    assert len(f) > 60, f"malo formularu ({len(f)}) – zmenila se struktura stranek?"


def test_no_unquoted_form_values_in_commands(client):
    problems, accepted, baseline_ok = [], 0, 0
    for url, data in forms(client):
        before = pending_snapshot()
        client.post(url, data=data, headers=hdr())
        baseline_ok += len(pending_snapshot()) > len(before)
        for field in data:
            if field in ("op",):
                continue
            for p in PAYLOADS:
                before = set(pending_snapshot())
                d = dict(data)
                d[field] = str(d[field]) + p
                client.post(url, data=d, headers=hdr())
                new = {k: v for k, v in pending_snapshot().items() if k not in before}
                for k, v in new.items():
                    for s in strings(v):
                        if MARK in s:
                            accepted += 1
                            if unsafe(s):
                                problems.append(f"{url} {data.get('op', '')} pole={field} hodnota={p!r}: {s[:200]!r}")
    assert baseline_ok > 25, f"jen {baseline_ok} formularu vytvorilo nahled – fuzz by nic netestoval"
    assert not problems, "\n".join(problems[:20])
    print(f"nahledu bez upravy: {baseline_ok}, hodnot se znackou v prikazech: {accepted}")


@pytest.mark.parametrize("cmd,ok", [("uci set a='touch QXINJQ'", True), ("uci set a=touch QXINJQ", False),
                                    ("echo \"$(touch QXINJQ)\"", False), ("echo 'a'\"'\"';touch QXINJQ;'\"'\"''", True),
                                    ("echo 'a' touch QXINJQ", False), ("uci set a=atouchQXINJQ", True)])
def test_quote_state_helper(cmd, ok):
    assert (not unsafe(cmd)) == ok
