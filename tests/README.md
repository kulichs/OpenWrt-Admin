# Testy

Spuštění (z kořene repozitáře):

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

Testy běží nad **demo režimem** a nic nespouští na routeru ani AP. Skripty pro OpenWrt se zkoušejí v `sh` s falešným `uci`, SSH proti falešnému serveru na `127.0.0.1`.

| Soubor | Co hlídá |
|---|---|
| `test_smoke.py` | všechny stránky česky i anglicky (200, bez chyby šablony) |
| `test_roles.py` | role (jen uživatelské jméno / ID, admini HA při prázdných seznamech), CSRF, Ingress, stažení zálohy |
| `test_injection.py` | fuzz všech formulářů: hodnota z formuláře se do příkazu dostane jen v `'…'` |
| `test_shell.py` | kontrola zastaralého náhledu (`STALE`), skript omezení klíče propustí příkazy aplikace beze změny |
| `test_key_limit_page.py` | příkazy z Nastavení → Omezení klíče: instalace, opakování, zrušení |
| `test_hostkeys.py` | změněný klíč SSH zařízení → žádný příkaz neodejde; přijetí jen s plným přístupem |
| `test_history.py` | historie klientů: úseky, přechody, skákání, AP offline, restart; kabel (port, výdrž, přepojení), síť (LAN/VLAN), migrace DB, sběr pro historii (`hist_obs`), filtr neznámých zařízení; Wi-Fi telefon na portu switche, port k jinému AP (`weak`), síť jednou |
| `test_devnames.py` | jména zařízení z aplikace: úložiště, pořadí jmen (names > aplikace > HA), neznámé s rezervací, role, CSRF, předvyplnění rezervace DHCP |
| `test_proxy.py` | reverse proxy: model, validace, kontrola firewallu, soubor pro nginx (se skutečným `nginx -t`, je-li nainstalovaný), skript zápisu v shellu s falešným `uci`/`nginx`/`pidof` (úspěch, návrat), UI v demu |
| `test_wg.py` | WireGuard: čtení bez tajných klíčů (awk/grep z čtecího příkazu), model z dema, validace nového peeru (jméno, vložený klíč, duplicity, adresa zvenku), skripty v shellu s falešným `wg`/`uci` (klíče z routeru i vložený klíč, PSK jen přes dočasný soubor, soukromý klíč nikam nejde), konfigurace klienta, senzory, UI v demu; nastavení a založení rozhraní (validace, příkazy, selhání `wg genkey` v shellu, vlastní pravidlo portu, UI) |
| `test_features.py` | záložky podle toho, co router má: parsování sondy (`@@feat`), skryté/viditelné Proxy a WireGuard, + Další jen pro plný přístup, offline drží poslední stav, volba `all_tabs`, Zkontrolovat znovu |
| `test_adblock.py` | adblock: důvod, proč neblokuje (BusyBox `sort` místo GNU, chyba z logu), parsování `logread`, filtr logu v shellu, demo a stránka Služeb |
| `test_misc.py` | Markdown v upozorněních, druhá změna během pojistky |
| `test_updates.py` | zastaralý přehled aktualizací po sysupgrade / restartu, starý `updates.json`, nová verze OpenWrt, demo |
| `test_consistency.py` | překlady cs/en, volby `config.yaml` × schéma × překlady × DOCS, verze v CHANGELOGu |

Nová funkce = nový test. Formulář s `hx-post` na stránkách v `test_injection.PAGES` se fuzzuje automaticky.

**CI:** `.github/workflows/tests.yml` (GitHub i Gitea Actions). Na vlastní Gitee, kde kontejner úlohy nezná jméno
serveru Gitey (`Could not resolve host` v `actions/checkout`), nastav v repu proměnnou **`HOSTS_ENTRY`**
(Nastavení → Akce → Proměnné), např. `192.168.1.10 gitea.doma` – workflow ji před checkoutem zapíše do `/etc/hosts`.
Python 3.12 dodává **uv** (`astral-sh/setup-uv`, `--managed-python`), ne `actions/setup-python`: jeho sestavení
nevyžadují novější instrukční sadu CPU (`CPU ISA level is lower than required` na starším stroji s runnerem).

