"""Jmena zarizeni dana v aplikaci (tlacitko Pojmenovat v historii): /data/device_names.json.

{mac: {"name": jmeno nebo "", "note": poznamka, "by": kdo, "ts": kdy}}. Zaznam bez jmena = zarizeni je jen oznacene
jako zname (prestane se hlasit mezi neznamymi). Na zarizenich se nic nemeni. Poradi jmen v build_info:
volba names > jmeno z aplikace > registr HA > DHCP > rezervace.
"""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path

log = logging.getLogger("openwrt_admin")

MAC_RE = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")
NAME_MAX = 64
NOTE_MAX = 200


def norm_mac(mac: str) -> str:
    """aa-bb-… / AA:BB:… -> aa:bb:…; neplatna -> ""."""
    m = (mac or "").strip().lower().replace("-", ":")
    return m if MAC_RE.match(m) else ""


def clean(text: str, limit: int) -> str:
    """Jeden radek bez ridicich znaku, oriznuty na limit (do sablon jde pres autoescape)."""
    s = re.sub(r"[\x00-\x1f\x7f]+", " ", text or "")
    return re.sub(r"\s+", " ", s).strip()[:limit]


class DeviceNames:
    def __init__(self, path: Path | None):
        self.path = path
        self.data: dict[str, dict] = {}
        if path is not None:
            try:
                raw = json.loads(path.read_text())
                self.data = {m: v for m, v in raw.items() if norm_mac(m) == m and isinstance(v, dict)}
            except (OSError, ValueError, AttributeError):
                pass

    def get(self, mac: str) -> dict | None:
        return self.data.get(mac)

    def names(self) -> dict[str, str]:
        """MAC -> jmeno (jen zaznamy se jmenem)."""
        return {m: v["name"] for m, v in self.data.items() if v.get("name")}

    def set(self, mac: str, name: str, note: str, by: str, now: float | None = None) -> dict:
        mac = norm_mac(mac)
        if not mac:
            raise ValueError("mac")
        e = {"name": clean(name, NAME_MAX), "note": clean(note, NOTE_MAX), "by": clean(by, NAME_MAX),
             "ts": now or time.time()}
        self.data[mac] = e
        self.save()
        return e

    def forget(self, mac: str) -> bool:
        ok = self.data.pop(norm_mac(mac), None) is not None
        if ok:
            self.save()
        return ok

    def rows(self) -> list[dict]:
        return sorted(({"mac": m, **v} for m, v in self.data.items()),
                      key=lambda r: ((r.get("name") or "~").lower(), r["mac"]))

    def save(self) -> None:
        if self.path is None:          # demo / testy: jen v pameti
            return
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False))
            tmp.replace(self.path)
        except OSError as e:
            log.warning("Nelze ulozit %s: %s", self.path, e)
