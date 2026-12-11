# Home Assistant apps

**[English](#english) · [Česky](#česky)**

## English

Apps for Home Assistant OS (called *add-ons* before HA 2026.2).

| App | Description |
|---|---|
| [OpenWrt-Admin](openwrt_admin/) | Manage OpenWrt access points and Wi-Fi clients over SSH (`ubus`/`uci`): overview, clients, client history and roaming between APs, SSIDs, radios and channels (utilisation, neighbour scan, warnings, channel plan, editing channel/width/power), adding SSIDs, router, network map with VLANs, wired devices on AP ports and managed switches (SNMP), network statistics (interface speeds, ping, top internet users, switch port traffic, optional HA sensors), services on the devices with adblock (pause, why blocked, allow/block domains) and banIP (why blocked, allow/block IPs), DHCP and DNS on the router (ranges, static leases, local names, aliases, lookup test), a reverse proxy on the router for internal networks only (nginx, names instead of ports for LAN services), a firewall overview with security checks (what is open from the internet, zone map editable by clicking), firewall rules with ordering, port forwards with checks, a VLAN overview across the router, managed switch and APs with consistency checks, creating and deleting networks on the router (VLAN, address, DHCP, zone) adding VLANs to the APs and SSIDs to VLAN networks, blocking devices from the internet (now for an hour, until a time, schedule, permanently), new-device notifications, update overview, configuration backups, disconnecting clients, reboot, permissions per Home Assistant user. UI in English and Czech. |

**Install:** Home Assistant → **Settings → Apps (Add-ons) → store → ⋮ → Repositories** → add the URL of this repository (or `ha store add <URL>` in the HA terminal). Not via *Marketplace → Add from link*, that one is GitHub/HACS only.

Full documentation: [openwrt_admin/DOCS.md](openwrt_admin/DOCS.md) (also shown in HA on the app's **Documentation** tab).

About the project, with screenshots (blog, in Czech): [OpenWrt-Admin – správa domácí OpenWrt sítě z Home Assistantu](https://tadyk.info/openwrt-admin-sprava-domaci-openwrt-site-z-home-assistantu.html).

Developers: [CONTRIBUTING.md](CONTRIBUTING.md) (Czech) and project rules in [CLAUDE.md](CLAUDE.md). Tests: `pip install -r requirements-dev.txt && python -m pytest` (demo only, nothing touches devices; see [tests/README.md](tests/README.md)), run after every push by `.github/workflows/tests.yml`.

**License:** [MIT](LICENSE) – free to use, modify and share, keep the copyright notice. Bundled htmx is 0BSD.

**New release:** bump `version` in `openwrt_admin/config.yaml`, add a `CHANGELOG.md` entry, `git push`. Home Assistant offers the update by itself.

## Česky

Aplikace pro Home Assistant OS (do HA 2026.2 se jim říkalo *add-ony*).

| App | Popis |
|---|---|
| [OpenWrt-Admin](openwrt_admin/) | Správa OpenWrt AP a Wi-Fi klientů přes SSH (`ubus`/`uci`): přehled, klienti, historie klientů a přechody mezi AP, SSID, rádia a kanály (vytížení, sken okolí, upozornění, návrh kanálů, úprava kanálu/šířky/výkonu), přidávání SSID, router, mapa sítě s VLANy, kabelovými zařízeními na portech AP a spravovanými switchi (SNMP), statistiky sítě (rychlosti rozhraní, ping, kdo vytěžuje internet, provoz na portech switche, volitelně senzory do HA), služby na zařízeních s adblockem (pozastavení, proč je blokováno, povolení/blokace domén) a banIP (proč je blokováno, povolení/blokace IP), DHCP a DNS na routeru (rozsahy, statické zápůjčky, místní jména, aliasy, test překladu), reverse proxy na routeru jen pro vnitřní sítě (nginx, jména místo portů pro služby v LAN), přehled firewallu s bezpečnostními kontrolami (co je otevřené z internetu, mapa zón upravitelná klikáním), pravidla firewallu s pořadím, přesměrování portů s kontrolami, přehled VLAN napříč routerem, spravovaným switchem a AP s kontrolou konzistence, zakládání a mazání sítí na routeru (VLAN, adresa, DHCP, zóna) přidávání VLAN na AP a SSID do sítí VLAN, blokování zařízení do internetu (teď na hodinu, do času, rozvrh, trvale), upozornění na nová zařízení, přehled aktualizací, zálohy konfigurace, odpojení klientů, restart, oprávnění podle uživatelů Home Assistantu. Rozhraní česky a anglicky. |

**Instalace:** Home Assistant → **Nastavení → Aplikace (Doplňky) → obchod → ⋮ → Repozitáře** → přidat URL tohoto repozitáře (nebo `ha store add <URL>` v terminálu HA). Ne přes *Marketplace → Přidat z odkazu*, ten bere jen GitHub/HACS.

Celá dokumentace: [openwrt_admin/DOCS.md](openwrt_admin/DOCS.md) (v HA i na kartě **Dokumentace** u aplikace).

O projektu se screenshoty na blogu: [OpenWrt-Admin – správa domácí OpenWrt sítě z Home Assistantu](https://tadyk.info/openwrt-admin-sprava-domaci-openwrt-site-z-home-assistantu.html).

Pro vývojáře: [CONTRIBUTING.md](CONTRIBUTING.md) a pravidla projektu v [CLAUDE.md](CLAUDE.md). Testy: `pip install -r requirements-dev.txt && python -m pytest` (jen demo, na zařízení nesahají; viz [tests/README.md](tests/README.md)), po každém pushi je spustí `.github/workflows/tests.yml`.

**Licence:** [MIT](LICENSE) – volně k použití, úpravám i šíření, stačí zachovat uvedení autora. Přibalené htmx má licenci 0BSD.

**Nová verze:** zvednout `version` v `openwrt_admin/config.yaml`, doplnit `CHANGELOG.md`, `git push`. HA nabídne aktualizaci sám.
