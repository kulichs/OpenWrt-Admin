"""adblock: duvod, proc neblokuje (BusyBox sort misto GNU, chyby z logu), log ve Sluzbach, demo."""
import re
import subprocess

from app import services

LOG = """Sat Dec 19 11:19:00 2026 cron.err crond[3719]:  line [ -f /tmp/owadmin-adb-resume ] || /etc/init.d/adblock reload
Sat Dec 19 11:37:47 2026 user.info adblock-4.5.11-r2[2460]: adblock instance started ::: action: reload, priority: 0, pid: 2460
Sat Dec  9 11:37:48 2026 user.info adblock-4.5.11-r2[2460]: preparation of 'yoyo' failed, rc: 2
Sat Dec 19 11:37:49 2026 user.info adblock-4.5.11-r2[2460]: no merge input, only header written to /tmp/dnsmasq.d/adb_list.overall
Sat Dec 19 11:38:04 2026 user.info adblock-4.5.11-r2[2460]: blocklist with overall 0 blocked domains loaded successfully (Demo)
Sat Dec 19 11:39:00 2026 user.notice adblock[99]: blocklist with overall 10 blocked domains loaded successfully"""


def _sec(sort="busybox", alt=True, blocked=0, log=LOG):
    meta = ["enabled 1", f"list /tmp/dnsmasq.d/adb_list.overall {blocked * 20} {blocked}", "now 1000", f"sort {sort}"]
    if alt:
        meta.append("sortalt /usr/libexec/sort-coreutils")
    return {"adblock": f"  + adblock_status  : enabled\n  + blocked_domains : {blocked}\n"
                       "  + last_run        : mode: reload, date / time: 2026-12-19 11:38:04, duration: 0m 17s",
            "adb_meta": "\n".join(meta), "adb_log": log}


def test_parse_log():
    log = services.parse_adb_log(LOG)
    assert len(log) == 5                                   # radek cronu neni adblock
    assert log[1] == {"time": "Dec 9 11:37:48", "msg": "preparation of 'yoyo' failed, rc: 2", "bad": True}
    assert [x["bad"] for x in log] == [False, True, True, True, False]   # "overall 10" neni chyba


def test_reason_sort():
    a = services.parse_adblock(_sec())
    assert a["state"] == "empty" and a["reason"] == "sort" and a["sort_alt"] == "/usr/libexec/sort-coreutils"
    assert a["last_run"] == "2026-12-19 11:38:04"
    # GNU sort, ale chyba v logu -> ukazat posledni chybu
    assert services.parse_adblock(_sec(sort="gnu"))["reason"] == "log"
    # prazdne, bez chyby v logu a bez GNU sortu (stary adblock) -> nevime
    assert services.parse_adblock(_sec(alt=False, log=""))["reason"] == ""
    # vse v poradku -> zadny duvod
    ok = services.parse_adblock(_sec(sort="gnu", blocked=500, log=LOG.splitlines()[1]))
    assert ok["state"] == "ok" and ok["reason"] == ""


def test_svc_cmd_log_filter():
    """grep z SVC_CMD v shellu: bere jen radky adblocku (s verzi i bez), ne cron."""
    m = re.search(r"logread 2>/dev/null \| (grep -E '[^']+')", services.SVC_CMD)
    out = subprocess.run(["sh", "-c", m.group(1)], input=LOG, capture_output=True, text=True).stdout
    assert len(out.splitlines()) == 5 and "crond" not in out


def test_demo_and_page(client):
    a = services.parse_adblock(services.split_sections(services.demo_text("Router", True, {"adb_sort_broken": True})))
    assert a["state"] == "empty" and a["reason"] == "sort" and any(x["bad"] for x in a["log"])
    a = services.parse_adblock(services.split_sections(services.demo_text("Router", True)))
    assert a["state"] == "ok" and a["reason"] == "" and a["log"]
    r = client.get("/ap/Router/services/body")
    assert r.status_code == 200 and "logread" in r.text


def test_page_shows_sort_reason(client):
    from conftest import main
    st = main.store
    old = st.svc_demo.get("Router")
    st.svc_demo["Router"] = {**(old or {}), "adb_sort_broken": True}
    st.svc.pop("Router", None)
    try:
        r = client.get("/ap/Router/services/body")
        assert r.status_code == 200
        assert "ln -sf /usr/libexec/sort-coreutils /usr/bin/sort" in r.text and "preparation of" in r.text
    finally:
        if old is None:
            st.svc_demo.pop("Router", None)
        else:
            st.svc_demo["Router"] = old
        st.svc.pop("Router", None)
