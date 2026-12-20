# Changelog

Each version in English, then Czech. / Každá verze anglicky, pak česky.

## 0.40.0
- **Name a device from the history:** **Name… / Save as known** (full access only) at every unknown device and in the device detail – name and an optional note, an empty name just marks the device as known. Stored only in the app (`/data/device_names.json`, with who and when), nothing changes on the devices. The name is used everywhere in the app (tag *app*); order: `names` > name in the app > Home Assistant > DHCP > reservation. **Forget name** in the detail and in Settings (list of devices named in the app).
- **Add DHCP reservation** from the history: opens the router's DHCP tab with the MAC, name and network filled in (saved with the usual preview).
- Fix: a device with a DHCP reservation was listed as unknown while it had an active lease.
- Fix: a phone that dropped off Wi-Fi for a moment was recorded as a cable on the switch port leading to its AP (a MAC seen on Wi-Fi in the last 10 minutes is no longer recorded as a cable on a port).
- Fix: a wired device behind an AP jumped to the switch port above that AP (or to the router) when the AP forgot its MAC first – such a sighting now only extends the session on the deeper port, no false "moved" events.
- Fix: the same network shown twice in the Network column (Wi-Fi and cable in the same network).
- Verified: tests (name store, name order, unknown with reservation + lease, roles, CSRF, DHCP prefill, the three history fixes on synthetic data) and the demo. Not yet tried on a real network.
---
- **Pojmenování zařízení z historie:** **Pojmenovat… / Uložit jako známé** (jen plný přístup) u každého neznámého zařízení a v detailu zařízení – jméno a nepovinná poznámka, prázdné jméno zařízení jen označí jako známé. Ukládá se jen v aplikaci (`/data/device_names.json`, i kdo a kdy), na zařízeních se nic nemění. Jméno se použije všude v aplikaci (štítek *aplikace*); pořadí: `names` > jméno z aplikace > Home Assistant > DHCP > rezervace. **Zapomenout jméno** v detailu a v Nastavení (seznam pojmenovaných v aplikaci).
- **Přidat rezervaci DHCP** z historie: otevře záložku DHCP routeru s předvyplněnou MAC, jménem a sítí (ukládá se s obvyklým náhledem).
- Oprava: zařízení s rezervací DHCP se ukazovalo jako neznámé, když mělo aktivní zápůjčku.
- Oprava: telefon, který na chvíli spadl z Wi-Fi, se zapsal jako kabel na portu switche vedoucím k jeho AP (MAC viděná na Wi-Fi za posledních 10 minut se už jako kabel na portu nezapisuje).
- Oprava: kabelové zařízení za AP přeskakovalo na port switche nad tím AP (nebo k routeru), když AP zapomnělo jeho MAC dřív – takové vidění teď jen prodlouží úsek na hlubším portu, žádná falešná přepojení.
- Oprava: stejná síť dvakrát ve sloupci Síť (Wi-Fi a kabel ve stejné síti).
- Ověřeno: testy (úložiště jmen, pořadí jmen, neznámé s rezervací + zápůjčkou, role, CSRF, předvyplnění DHCP, tři opravy historie na syntetických datech) a demo. Na skutečné síti zatím nevyzkoušeno.

## 0.39.2
- **Updates after sysupgrade:** the update overview no longer shows packages from a check made before the device was flashed or restarted. The result now stores the firmware it was taken on; when the firmware (version or revision) changes, or the device has booted since the check (now − uptime), the result is dropped and a new check runs right away. An older `updates.json` without the firmware field still works (only the restart rule applies). The dashboard tile and package selection use the same rule. A new OpenWrt release is still compared with the firmware installed now, so the installed version is not offered. `updates.json` is written atomically.
- Verified: tests (firmware change, restart, old format, offline device, a check right after boot, the newer-release rule, dropping and re-checking in the Store, demo). Not yet tried on a real device.
---
- **Aktualizace po sysupgrade:** přehled aktualizací už neukazuje balíčky z kontroly před flashnutím nebo restartem zařízení. Výsledek si teď pamatuje firmware, na kterém vznikl; když se firmware (verze nebo revize) změní, nebo zařízení od kontroly znovu naběhlo (teď − uptime), výsledek se zahodí a hned se spustí nová kontrola. Starší `updates.json` bez údaje o firmwaru funguje dál (platí jen pravidlo restartu). Dlaždice na přehledu i výběr balíčků používají stejné pravidlo. Nová verze OpenWrt se dál porovnává s právě nainstalovaným firmwarem, takže se nenabízí verze, která už na zařízení je. `updates.json` se zapisuje atomicky.
- Ověřeno: testy (změna firmwaru, restart, starý formát, zařízení offline, kontrola hned po startu, pravidlo nové verze, zahození a nová kontrola ve Store, demo). Na skutečném zařízení zatím nevyzkoušeno.

## 0.39.1
- **adblock – why it is not blocking:** the Services tab shows the recent adblock messages from `logread` (errors highlighted, expanded when something is wrong) and the last error. It recognises a known cause: `/usr/bin/sort` is BusyBox instead of GNU sort (`coreutils-sort`), usually after a busybox upgrade. adblock 4.5 then fails to prepare every list (`preparation of '…' failed, rc: 2`) and the blocklist stays empty even though downloads work. The panel shows the fix command for the router. Read only, nothing is changed on the device.
- Verified: tests (log parsing, the cause with and without GNU sort, the log filter run in a shell, the demo and the page). The cause was traced from logs of a real router. The new display was checked in tests and the demo only, not yet on a real router.
---
- **adblock – proč neblokuje:** záložka Služby ukáže poslední zprávy adblocku z `logread` (chyby zvýrazněné, při problému rozbalené) a poslední chybu. Pozná známou příčinu: `/usr/bin/sort` je BusyBox místo GNU sort (`coreutils-sort`), obvykle po aktualizaci busyboxu. adblock 4.5 pak nezpracuje žádný seznam (`preparation of '…' failed, rc: 2`) a blokovací seznam zůstane prázdný, i když stahování funguje. Panel ukáže příkaz k opravě na routeru. Jen čtení, na zařízení se nic nemění.
- Ověřeno: testy (parsování logu, příčina s GNU sortem i bez něj, filtr logu spuštěný v shellu, demo a stránka). Příčina dohledána z logů skutečného routeru. Nové zobrazení ověřené jen testy a v demu, na skutečném routeru zatím ne.

## 0.39.0
- **History of unknown devices:** the History page has **All / Wi-Fi / Wired / Unknown**. Unknown = no name from the administrator (not in `names`, not in the Home Assistant device registry, no DHCP reservation on the router). For each: first seen, connected now / last seen, where it connected (AP + SSID, or AP / switch + port) and the network.
- **Wired devices in the history:** AP / switch + port from the MAC tables (as on the map), a device only in the router's ARP table = router, port unknown. A cable session ends after 10 minutes without being seen (a switch forgets quiet MACs). New event **moved** (other port / AP, Wi-Fi ↔ cable); cable is not counted as roaming.
- **Network in the history:** every session stores the router interface by IP and its VLAN (and the SSID's network on the AP); new **Network** column, shown in events and tooltips, searchable. The existing database gets the new columns automatically.
- **+ More:** a note that the install commands are for newer OpenWrt with `apk` (25.12 and later).
- "history" link at every device on the router page. Demo: wired devices and a few unknown visits (guest Wi-Fi, switch port, DMZ).
- Verified: tests (wired sessions incl. hold and move, network filled in later, migration of an old database, collecting from Wi-Fi / switch port / router ARP, the Unknown filter in the demo) and the demo. Not yet tried on a real network.
---
- **Historie neznámých zařízení:** stránka Historie má **Vše / Wi-Fi / Kabel / Neznámá**. Neznámé = bez jména od správce (není v `names`, v registru zařízení Home Assistantu ani nemá rezervaci DHCP na routeru). U každého: kdy se poprvé objevilo, připojeno teď / naposledy, kde se připojilo (AP + SSID, nebo AP / switch + port) a síť.
- **Kabelová zařízení v historii:** AP / switch + port z tabulek MAC adres (jako na mapě), zařízení jen v ARP routeru = router, port neznámý. Úsek na kabelu končí po 10 minutách bez vidění (switch tiché MAC zapomíná). Nová událost **přepojení** (jiný port / AP, Wi-Fi ↔ kabel); kabel se nepočítá jako přechod.
- **Síť v historii:** každý úsek si pamatuje rozhraní routeru podle IP a jeho VLAN (a síť SSID na AP); nový sloupec **Síť**, i v událostech a popiscích, dá se podle ní hledat. Stávající databáze dostane nové sloupce sama.
- **+ Další:** poznámka, že příkazy k instalaci jsou pro novější OpenWrt s `apk` (25.12 a novější).
- Odkaz „historie“ u každého zařízení na stránce routeru. Demo: kabelová zařízení a pár neznámých návštěv (Wi-Fi pro hosty, port switche, DMZ).
- Ověřeno: testy (úseky na kabelu vč. výdrže a přepojení, síť doplněná později, migrace staré databáze, sběr z Wi-Fi / portu switche / ARP routeru, filtr Neznámá v demu) a demo. Na skutečné síti zatím nevyzkoušeno.

## 0.38.0
- **Tabs by what the router has:** Proxy and WireGuard are shown only when the router has nginx / the proxy configuration, or WireGuard (netifd support, `wg` or an interface). A few quick commands with every device read (`collector.FEAT_CMD`); offline keeps the last known state, unknown shows everything, a direct link to a hidden tab still works. WireGuard HA sensors are not read when WireGuard is missing.
- **New tab + More** (full access, only when something is missing): WireGuard, reverse proxy, adblock and banIP with what they do, the install commands and **Check again**. The app still installs nothing.
- New option `all_tabs` (default off) – all tabs always.
- Verified: tests (probe parsing, tabs for different states, roles, offline, option, Check again). Tests: `test_hostkeys` no longer depends on the test order.
---
- **Záložky podle toho, co router má:** Proxy a WireGuard se ukážou, jen když je na routeru nginx / konfigurace proxy, nebo WireGuard (podpora v netifd, `wg` nebo rozhraní). Pár rychlých příkazů při každém čtení zařízení (`collector.FEAT_CMD`); offline platí poslední známý stav, neznámý stav ukáže vše, přímý odkaz na skrytou záložku funguje dál. Senzory WireGuardu se bez WireGuardu nečtou.
- **Nová záložka + Další** (plný přístup, jen když něco chybí): WireGuard, reverse proxy, adblock a banIP s popisem, příkazy k instalaci a **Zkontrolovat znovu**. Aplikace dál nic neinstaluje.
- Nová volba `all_tabs` (výchozí vypnuto) – vždy všechny záložky.
- Ověřeno: testy (parsování sondy, záložky pro různé stavy, role, offline, volba, Zkontrolovat znovu). Testy: `test_hostkeys` už nezávisí na pořadí testů.

## 0.37.1
- **Wi-Fi client counts per band as HA sensors:** `sensor.openwrt_admin_<ap>_<ssid>_<band>_clients` (`2_4ghz`, `5ghz`, `6ghz`; attribute `band`) next to the existing `…_<ap>_<ssid>_clients`, which still adds both bands up (breakdown in its `bands` attribute). A band whose radio is off stops being updated.
---
- **Počty Wi-Fi klientů po pásmech jako senzory v HA:** `sensor.openwrt_admin_<ap>_<ssid>_<pásmo>_clients` (`2_4ghz`, `5ghz`, `6ghz`; atribut `band`) vedle stávajícího `…_<ap>_<ssid>_clients`, který dál sčítá obě pásma (rozpad v atributu `bands`). Pásmo s vypnutým rádiem se přestane aktualizovat.

## 0.37.0
- **WireGuard – interface settings** (full access only): router address in the VPN, UDP port and the address from outside; an interface without a firewall zone can be put into the *lan* zone or an own *vpn* zone; a closed port can be opened with a rule. A port change also updates the app's own WAN rule; a rule or forward created elsewhere is reported with its name to be changed by hand. Warnings for peers outside a new network and for the short reconnect (`ifup`).
- **WireGuard – create an interface** when there is none (or another one): name, address (first free `10.x.0.1/24` suggested), port, firewall *lan* zone or own *vpn* zone (input to the router, forwarding to lan and internet), optional WAN rule for the port. The router's private key is generated on the router (`wg genkey` into a shell variable) and never leaves it.
- Both are saved with the **safeguard** (backup, countdown, confirmation over a new connection, otherwise the router reverts) and `fw4 check`. Without WireGuard on the router the tab shows the install command (`apk add luci-proto-wireguard`) – the app installs nothing.
- Verified: tests (validation, commands, key generation failure in a shell, own rule port update, UI in the demo incl. roles and the injection fuzz). Not yet tried on a real router.
---
- **WireGuard – nastavení rozhraní** (jen plný přístup): adresa routeru ve VPN, UDP port a adresa zvenku; rozhraní bez zóny firewallu jde dát do zóny *lan* nebo vlastní zóny *vpn*; zavřený port jde otevřít pravidlem. Změna portu upraví i vlastní pravidlo aplikace z WAN; pravidlo nebo přesměrování založené jinde se ohlásí jménem k ruční úpravě. Upozornění na peery mimo novou síť a na krátké odpojení (`ifup`).
- **WireGuard – založení rozhraní**, když žádné není (nebo další): jméno, adresa (navrhne první volnou `10.x.0.1/24`), port, firewall zóna *lan* nebo vlastní zóna *vpn* (vstup na router, přesměrování do lan a internetu), volitelně pravidlo pro port z WAN. Soukromý klíč routeru vygeneruje router (`wg genkey` do proměnné shellu) a nikdy ho neopustí.
- Obojí se ukládá s **pojistkou** (záloha, odpočet, potvrzení novým spojením, jinak se router vrátí) a `fw4 check`. Bez WireGuardu na routeru záložka ukáže příkaz k instalaci (`apk add luci-proto-wireguard`) – aplikace nic neinstaluje.
- Ověřeno: testy (validace, příkazy, selhání generování klíče v shellu, úprava portu ve vlastním pravidle, UI v demu vč. rolí a fuzzu injekce). Na skutečném routeru zatím nevyzkoušeno.

## 0.36.3
- **Fix – WireGuard:** the QR code of a new peer was cut off on the right and at the bottom and could not be scanned (the SVG had a fixed size without a viewBox and CSS made it smaller). Now it scales as a whole, up to 320 px (narrower on a phone), with the standard 4-module quiet zone.
---
- **Oprava – WireGuard:** QR kód nového peeru byl vpravo a dole oříznutý a nešel načíst (SVG mělo pevnou velikost bez viewBox a CSS ho zmenšilo). Teď se zmenší celý, max. 320 px (na telefonu méně), s okrajem 4 moduly podle normy.

## 0.36.2
- **Fix – WireGuard:** peers created in LuCI (anonymous uci sections) were not shown at all ("No peers yet" despite connected peers). The read used `uci show`, which names anonymous sections `@wireguard_wg0[0]`; now `uci -X show` (real ids like `cfg0a1b2c`, stable also for enable/disable/delete). Allowed IPs without a mask (`192.168.9.10`) work too. Found on a real router.
---
- **Oprava – WireGuard:** peeři založení v LuCI (anonymní sekce uci) se vůbec neukázali („Zatím žádný peer“, i když byli připojení). Čtení používalo `uci show`, které anonymní sekce pojmenuje `@wireguard_wg0[0]`; teď `uci -X show` (skutečná jména jako `cfg0a1b2c`, stabilní i pro zapnutí/vypnutí/smazání). Funguje i allowed IPs bez masky (`192.168.9.10`). Nalezeno na skutečném routeru.

## 0.36.1
- **Fix – WireGuard:** the WAN port check knew only *traffic rules*; a port forward (DNAT) from the WAN to the WireGuard port was reported as "not allowed". Now it shows where the port is forwarded (the target must be an address of the router). Found on a real router.
---
- **Oprava – WireGuard:** kontrola portu z WAN znala jen *pravidla provozu*; přesměrování portu (DNAT) z WAN na port WireGuardu hlásila jako „nepovoleno“. Teď ukáže, kam je port přesměrovaný (cíl musí být adresa routeru). Nalezeno na skutečném routeru.

## 0.36.0
- **WireGuard on the router** (new tab *WireGuard* next to *Proxy*): per interface the peers with state (connected = handshake within 3 minutes), latest handshake, from where and traffic; router public key, port and a check that the port is open from the WAN.
- **New peer** with two options: **generate on the router** – keys are made by `wg genkey` on the router on Apply, the client configuration and a **QR code** are shown **only once** and stored nowhere (download as `.conf`); or **paste the client's public key** – the router never sees the client's private key. Always with a preshared key (PSK). IP assigned automatically, tunnel *home networks only* (WireGuard network + internal networks) or *all traffic*, optional DNS via the router; the address from outside is remembered with the interface.
- **Enable / disable / delete a peer.** Changes go to uci (`uci commit network`) and are applied live with `wg set` – no interface restart, other peers stay connected.
- **HA sensors** (with `ha_sensors: true`): `sensor.openwrt_admin_wg_<iface>_connected` and `binary_sensor.openwrt_admin_wg_<iface>_<peer>` (connectivity, attributes endpoint, latest handshake, traffic).
- Security: the read command removes the interface private key and PSKs already on the router (`wg show all dump` filtered by awk, `uci show` only whitelisted options); generated keys travel in one line of the script output that the app cuts out before logging. New dependency `segno` (QR code, pure Python).
- Verified: tests (read filter, validation incl. pasted key, scripts in a shell with fake `wg`/`uci`, configuration, sensors, UI in the demo). Not yet tried on a real router.
---
- **WireGuard na routeru** (nová záložka *WireGuard* vedle *Proxy*): po rozhraních peeři se stavem (připojený = handshake do 3 minut), posledním handshakem, odkud a přenosem; veřejný klíč routeru, port a kontrola, že je port otevřený z WAN.
- **Nový peer** se dvěma možnostmi: **vygenerovat na routeru** – klíče vytvoří `wg genkey` na routeru až při Použít, konfigurace klienta a **QR kód** se ukážou **jen jednou** a nikam se neuloží (stažení jako `.conf`); nebo **vložit veřejný klíč klienta** – soukromý klíč klienta router vůbec nevidí. Vždy se sdíleným klíčem (PSK). IP se přidělí sama, tunel *jen domácí sítě* (síť WireGuardu + vnitřní sítě) nebo *veškerý provoz*, volitelně DNS přes router; adresa zvenku se zapamatuje u rozhraní.
- **Zapnout / vypnout / smazat peer.** Změny jdou do uci (`uci commit network`) a hned naživo přes `wg set` – bez restartu rozhraní, ostatní peeři nevypadnou.
- **Senzory v HA** (s `ha_sensors: true`): `sensor.openwrt_admin_wg_<iface>_connected` a `binary_sensor.openwrt_admin_wg_<iface>_<peer>` (connectivity, atributy odkud, poslední handshake, přenos).
- Bezpečnost: čtecí příkaz odstraní soukromý klíč rozhraní a PSK už na routeru (`wg show all dump` přes awk, `uci show` jen povolené volby); vygenerované klíče jdou jedním řádkem výstupu skriptu, který aplikace vyřízne dřív, než se cokoli zaloguje. Nová závislost `segno` (QR kód, čistý Python).
- Ověřeno: testy (filtr čtení, validace vč. vloženého klíče, skripty v shellu s falešným `wg`/`uci`, konfigurace, senzory, UI v demu). Na skutečném routeru zatím nevyzkoušeno.

## 0.35.2
- **Fix – Firewall:** below the rule list an old note from before 0.30 still said that adding and editing rules and blocking devices "come in later versions". Removed (the hint above the list already explains the rule order).
---
- **Oprava – Firewall:** pod seznamem pravidel zůstala stará poznámka z doby před 0.30, že přidávání a úpravy pravidel a blokování zařízení „přijdou v dalších verzích“. Odstraněna (pořadí pravidel vysvětluje už nápověda nad ní).

## 0.35.1
- **Docs:** reverse proxy – new section *Access from the internet*: why the router proxy stays internal (LuCI on the WAN, certificates, authentication, every mistake exposes the router) and the recommended ways (proxy on a server with a port forward and Let's Encrypt, WireGuard / Tailscale / Cloudflare Tunnel, split DNS for both). README: list of non-goals (no proxy to the internet, nothing installed on devices, switches read-only, no firmware upgrades). No code change.
---
- **Dokumentace:** reverse proxy – nová sekce *Přístup z internetu*: proč proxy na routeru zůstává interní (LuCI na WAN, certifikáty, autentizace, každá chyba vystaví router) a doporučené cesty (proxy na serveru s přesměrováním portu a Let's Encrypt, WireGuard / Tailscale / Cloudflare Tunnel, split DNS pro obojí). README: seznam toho, co aplikace nedělá (proxy do internetu, instalace na zařízení, zápis do switchů, upgrade firmwaru). Kód beze změny.

## 0.35.0
- **Wi-Fi client counts as HA sensors** (with `ha_sensors: true`): `sensor.openwrt_admin_<ap>_clients` (per AP, attribute `ssids`), `sensor.openwrt_admin_<ap>_<ssid>_clients` (per AP and SSID, both bands added up, attribute `bands`) and `sensor.openwrt_admin_ssid_<ssid>_clients` (per SSID across all APs, attribute `aps`). Same data as the SSID list on the device cards (hostapd), so scripts publishing client counts over MQTT from the APs are no longer needed. An offline AP reports `unavailable`.
- Verified: unit test of the counts (two bands, two APs, offline AP), all tests. Not yet sent to a real HA.
---
- **Počty Wi-Fi klientů jako senzory v HA** (s `ha_sensors: true`): `sensor.openwrt_admin_<ap>_clients` (na AP, atribut `ssids`), `sensor.openwrt_admin_<ap>_<ssid>_clients` (na AP a SSID, obě pásma sečtená, atribut `bands`) a `sensor.openwrt_admin_ssid_<ssid>_clients` (na SSID přes všechna AP, atribut `aps`). Stejná data jako seznam SSID na kartách zařízení (hostapd), takže skripty na AP, které posílaly počty klientů přes MQTT, už nejsou potřeba. AP offline hlásí `unavailable`.
- Ověřeno: test počtů (dvě pásma, dvě AP, AP offline), všechny testy. Do skutečného HA zatím neposláno.

## 0.34.1
- **Package upgrades blocked on devices with under 1 MiB free on the overlay** (8 MB flash APs): a new package is stored in full next to the ROM version, does not fit and leaves packages at mismatched versions. Both "Upgrade packages" and "Upgrade selected" are refused with an explanation (use a new image); the update list offers **Try anyway** for one small package.
- **Hints for upgrade errors:** out of space, and `unable to select packages … breaks:` (version mismatch, e.g. `hostapd-common` r9 vs `wpad-basic-mbedtls` r7 – names taken from the output) get a plain-language explanation and what to do.
- Found on a real AP (UniFi, 228 kB free). Verified: hint parser on the real error output, blocking and "Try anyway" in the demo.
---
- **Upgrade balíčků zablokovaný na zařízeních s méně než 1 MiB volného na overlay** (AP s 8 MB flash): nový balíček se uloží celý vedle verze v ROM, nevejde se a nechá balíčky v různých verzích. „Upgrade balíčků“ i „Aktualizovat vybrané“ se odmítnou s vysvětlením (nový image); seznam aktualizací nabídne **Přesto zkusit** pro jeden malý balíček.
- **Nápověda k chybám upgradu:** došlé místo a `unable to select packages … breaks:` (nesoulad verzí, např. `hostapd-common` r9 vs `wpad-basic-mbedtls` r7 – jména z výstupu) dostanou srozumitelné vysvětlení a co dělat.
- Nalezeno na skutečném AP (UniFi, 228 kB volno). Ověřeno: parser nápovědy na skutečném výstupu chyby, blokace a „Přesto zkusit“ v demu.

## 0.34.0
- **Upgrade only selected packages:** the update list on the device page has checkboxes and **Upgrade selected** (`apk upgrade <packages>` / `opkg upgrade <packages>`, needed dependencies come along). Packages tied to the kernel or base system (`kmod-…`, `kernel`, `base-files`, `busybox`, `procd`, `netifd`…) are marked and unticked by default. Only names from the last check are accepted (validated on the server, quoted); upgrading everything from the device actions is unchanged. Audit entry in the device syslog lists the packages.
- Verified: selection and command tests (unknown / malicious names dropped), demo UI, roles. `apk upgrade <packages>` upgrades only the listed packages plus needed dependencies (apk-upgrade(8)); not yet run on a device.
---
- **Upgrade jen vybraných balíčků:** seznam aktualizací na stránce zařízení má zaškrtávátka a **Aktualizovat vybrané** (`apk upgrade <balíčky>` / `opkg upgrade <balíčky>`, potřebné závislosti jdou s nimi). Balíčky svázané s jádrem nebo základem systému (`kmod-…`, `kernel`, `base-files`, `busybox`, `procd`, `netifd`…) jsou označené a ve výchozím stavu nezaškrtnuté. Přijmou se jen jména z poslední kontroly (ověření na serveru, uvozovky); upgrade všeho z akcí zařízení beze změny. Záznam v syslogu zařízení vyjmenuje balíčky.
- Ověřeno: testy výběru a příkazu (neznámá / útočná jména se zahodí), demo, role. `apk upgrade <balíčky>` aktualizuje jen vyjmenované balíčky a potřebné závislosti (apk-upgrade(8)); na zařízení zatím neběželo.

## 0.33.7
- **Fix – Proxy:** "Regenerate" was offered forever. The section marker of the file fingerprint (`@@confmd5`) contained a digit, which the parser did not accept – the fingerprint was glued to the configuration path ("/etc/nginx/uci.conf@@confmd5…") and the file always looked missing. Marker renamed, the parser accepts digits; regression test with the real read output.
---
- **Oprava – Proxy:** „Přegenerovat“ se nabízelo pořád. Značka sekce s otiskem souboru (`@@confmd5`) obsahovala číslici, kterou parser nebral – otisk se přilepil k cestě konfigurace („/etc/nginx/uci.conf@@confmd5…“) a soubor vypadal pořád jako chybějící. Značka přejmenovaná, parser čísla bere; regresní test se skutečným výstupem čtení.

## 0.33.6
- **Proxy – outdated nginx file:** the file on the router is only rewritten on a change, so after an app update it could still be from an older version (e.g. without the `X-Owadmin-Proxy` header the test relies on, added in 0.33.2). The app now compares the file on the router (md5, without the bucket line) with what it would generate now; on a difference the State panel shows a warning with **Regenerate** (preview → Apply, no uci change, the usual `nginx -t` / reload / rollback).
- Verified: the router-side fingerprint equals the generated one (shell), demo (outdated → Regenerate → OK). On the router: `nc` with the open input answers 200 (confirmed by the user).
---
- **Proxy – zastaralý soubor pro nginx:** soubor na routeru se přepisuje jen při změně, takže po aktualizaci aplikace mohl zůstat ze starší verze (např. bez hlavičky `X-Owadmin-Proxy`, na kterou spoléhá test, přidané v 0.33.2). Aplikace teď porovná soubor na routeru (md5, bez řádku s bucketem) s tím, co by vygenerovala teď; při rozdílu ukáže v panelu Stav upozornění s tlačítkem **Přegenerovat** (náhled → Použít, beze změny uci, obvyklé `nginx -t` / reload / návrat).
- Ověřeno: otisk na routeru = otisk vygenerovaného souboru (shell), demo (zastaralý → Přegenerovat → OK). Na routeru: `nc` s otevřeným vstupem odpovídá 200 (ověřil uživatel).

## 0.33.5
- **Fix – Proxy test via `nc`:** BusyBox `nc` exits as soon as its input ends, before nginx answers, so the test got nothing even though `nc` was present. The input is now kept open for a moment (`{ printf …; sleep 3; } | nc -w 5 …`), and all names are tested in parallel (a few seconds in total).
- Verified with a real nginx (parallel run: name not in nginx → 001, proxied name → answer from behind the proxy). On the router: `nc` is present and `wget http://<name>/` goes through the proxy (reported by the user).
---
- **Oprava – test proxy přes `nc`:** BusyBox `nc` skončí hned, jak mu dojde vstup, dřív než nginx odpoví – test proto nedostal nic, i když `nc` na routeru je. Vstup se teď chvíli drží otevřený (`{ printf …; sleep 3; } | nc -w 5 …`) a všechna jména se testují paralelně (celkem pár sekund).
- Ověřeno se skutečným nginx (paralelně: jméno mimo nginx → 001, proxované jméno → odpověď ze služby za proxy). Na routeru: `nc` je a `wget http://<jméno>/` jde přes proxy (ověřil uživatel).

## 0.33.4
- **Fix – Proxy test:** on OpenWrt 25 every name showed "no response" although the proxy worked in a browser. BusyBox there may come without `nc`, and `wget` (uclient-fetch) cannot override the `Host` header. Without `nc` the router now asks for `http://<name>/` itself – only when the name points to the router in DNS, so the request goes through nginx just like from a browser (`HTTP error <code>` is read from uclient-fetch). When the name points elsewhere and there is no `nc`, the test says it cannot test instead of a false "no response".
- Verified: shell test with a fake `wget` and no `nc` (200 / 502 / no response / cannot test), the `nc` path unchanged. Reported from a real router (browser OK, test failing); the fix itself not yet run there.
---
- **Oprava – test proxy:** na OpenWrt 25 hlásila všechna jména „neodpovídá“, i když proxy v prohlížeči fungovala. BusyBox tam nemusí mít `nc` a `wget` (uclient-fetch) neumí přepsat hlavičku `Host`. Bez `nc` se teď router ptá na `http://<jméno>/` sám – jen když jméno v DNS vede na router, takže dotaz jde přes nginx stejně jako z prohlížeče (z uclient-fetch se čte `HTTP error <kód>`). Když jméno vede jinam a `nc` není, test řekne, že nejde otestovat, místo falešného „neodpovídá“.
- Ověřeno: test v shellu s falešným `wget` a bez `nc` (200 / 502 / neodpovídá / nejde otestovat), cesta přes `nc` beze změny. Nahlášeno ze skutečného routeru (prohlížeč OK, test ne); samotná oprava tam zatím neběžela.

## 0.33.3
- **Proxy – DNS names:** the DNS column showed ✔ whenever the router knew the name, even when the name pointed straight to the server (e.g. NPM there) and the browser bypassed the proxy. Now: ✔ only when the name points to the router; **→ <IP>** in red when it points elsewhere, with a **DNS → router** button; **DHCP** when the name comes from a lease/reservation (cannot be redirected); **?** with **Add DNS** when missing.
- **"DNS name" when adding a service** now also redirects an existing record pointing elsewhere (further records with the same name are deleted, otherwise dnsmasq would return both addresses). The preview says clearly where the name pointed and that the old target is no longer reachable directly under it. Without the checkbox DNS is not touched.
- Verified: unit tests of the DNS state and plan, demo (add with redirect, without DNS, the button, delete), all tests. Not yet run on the router.
---
- **Proxy – DNS jména:** sloupec DNS ukazoval ✔, kdykoli router jméno znal, i když vedlo přímo na server (třeba na NPM) a prohlížeč proxy obešel. Teď: ✔ jen když jméno vede na router; červeně **→ <IP>**, když vede jinam, s tlačítkem **DNS → router**; **DHCP**, když jméno pochází ze zápůjčky/rezervace (přesměrovat nejde); **?** s **Přidat DNS**, když chybí.
- **„DNS jméno“ při přidání služby** teď přesměruje i existující záznam, který vede jinam (další záznamy se stejným jménem se smažou, jinak by dnsmasq vracel obě adresy). Náhled jasně řekne, kam jméno vedlo a že původní cíl pod ním přestane být dostupný přímo. Bez zaškrtnutí se DNS nemění.
- Ověřeno: testy stavu a plánu DNS, demo (přidání s přesměrováním, bez DNS, tlačítko, smazání), všechny testy. Na routeru zatím neběželo.

## 0.33.2
- **Fix – Proxy:** `could not build server_names_hash, you should increase server_names_hash_bucket_size: 32` with longer names (e.g. `media.server.lan`) – on some routers nginx uses 32-byte buckets. The generated file now sets `server_names_hash_bucket_size` 64 (128 for names over 45 characters), but only when the main configuration or another `conf.d` file does not set it already (that would be "directive is duplicate").
- **Fix – Proxy test:** OpenWrt's `wget` (uclient-fetch) cannot send its own `Host` header, so every name showed "no response". The test now sends the request with BusyBox `nc` to 127.0.0.1:80 (`wget` only as a fallback). Every proxied service adds the header `X-Owadmin-Proxy`, so an answer from LuCI (name not loaded in nginx) is reported as such instead of a false "responds".
- Verified with a real nginx: the whole apply script in a sandbox (long name passes, directive set in the main configuration → not added, a failed test restores the previous file), the test via `nc` without `wget` (200 / 502 / not in nginx). Not yet run on the router itself.
---
- **Oprava – Proxy:** `could not build server_names_hash, you should increase server_names_hash_bucket_size: 32` u delších jmen (např. `media.server.lan`) – na některých routerech má nginx buckety 32 B. Generovaný soubor teď nastaví `server_names_hash_bucket_size` 64 (u jmen nad 45 znaků 128), ale jen když ho nenastavuje hlavní konfigurace ani jiný soubor v `conf.d` (to by bylo „directive is duplicate“).
- **Oprava – test proxy:** `wget` na OpenWrt (uclient-fetch) neumí poslat vlastní hlavičku `Host`, takže všechna jména hlásila „neodpovídá“. Test teď posílá požadavek přes BusyBox `nc` na 127.0.0.1:80 (`wget` jen záložně). Každá proxovaná služba přidává hlavičku `X-Owadmin-Proxy`, takže odpověď LuCI (jméno se v nginx nenačetlo) se ohlásí jako taková místo falešného „odpovídá“.
- Ověřeno se skutečným nginx: celý skript zápisu v sandboxu (dlouhé jméno projde, direktiva v hlavní konfiguraci → nepřidá se, selhaný test vrátí předchozí soubor), test přes `nc` bez `wget` (200 / 502 / není v nginx). Na samotném routeru zatím neběželo.

## 0.33.1
- **Fix – Proxy:** saving failed on OpenWrt with `open() "/var/lib/nginx/mime.types" failed … uci.conf test failed`. nginx resolves relative includes against the directory of the file given with `-c`; the check used `-c /var/lib/nginx/uci.conf`, but OpenWrt starts nginx with `/etc/nginx/uci.conf` (a link to that file). The check now uses exactly the `-c` of the running nginx (from `/proc/<pid>/cmdline`), falling back to `/etc/nginx/uci.conf` / `nginx.conf`.
- Verified: the error reproduced with a real nginx (`-c` through `/var/lib/nginx` fails, through the `/etc/nginx` link passes), detection of `-c` from a running nginx, shell test of the apply script. Reported on a real router; the fix itself not yet run there.
---
- **Oprava – Proxy:** uložení na OpenWrt selhalo s `open() "/var/lib/nginx/mime.types" failed … uci.conf test failed`. nginx hledá relativní include ve složce souboru zadaného přes `-c`; kontrola používala `-c /var/lib/nginx/uci.conf`, ale OpenWrt spouští nginx přes `/etc/nginx/uci.conf` (odkaz na ten soubor). Kontrola teď bere přesně `-c` běžícího nginx (z `/proc/<pid>/cmdline`), záložně `/etc/nginx/uci.conf` / `nginx.conf`.
- Ověřeno: chyba zopakovaná se skutečným nginx (`-c` přes `/var/lib/nginx` selže, přes odkaz v `/etc/nginx` projde), zjištění `-c` z běžícího nginx, test skriptu v shellu. Nahlášeno ze skutečného routeru; samotná oprava tam zatím neběžela.

## 0.33.0
- **Reverse proxy on the router (new Proxy tab, internal networks only):** names instead of ports for services in the LAN (`http://jellyfin.docker.lan` → `192.168.1.10:8096`) via nginx on the router. Per service: name, target IP and port, WebSocket, **networks it is reachable from** (nginx `allow` for their subnets + `127.0.0.1`, `deny all`), optional **DNS name** in dnsmasq pointing to the router (deleted together with the service). Edit, enable/disable, delete, **test from the router** (responds / no response / 502 = service down; read only).
- **Internal only is enforced:** if router port 80/443 is open or allowed from the internet (or the WAN zone accepts input), adding or enabling a service is refused. nginx listens on `80` like LuCI, not `<IP>:80` (that would take over LuCI on that address).
- **Nothing is installed by the app:** the tab checks that nginx is installed and running, that uhttpd is not, and that the main configuration includes `conf.d`; otherwise it shows the steps (`apk add luci-nginx`, disable uhttpd).
- **Saving with rollback:** services in `/etc/config/owadmin_proxy`, generated `/etc/nginx/conf.d/owadmin-proxy.conf` (added to `/etc/sysupgrade.conf`). uci change → new file → `nginx -t` → reload → nginx running → only then `uci commit`; otherwise the original file and uci are restored. Stale-preview check, backup before the first change of the day, syslog entry.
- Verified: generated configuration with a real nginx 1.26 (`nginx -t`; running nginx: default server still answers, name → backend 200, dead backend 502, source outside the allowed subnets 403); the apply script in a shell with fake `uci` / `nginx` / `pidof` (success, `nginx -t` fails, nginx dies after reload, first run without a file); validation, firewall check, demo, roles, injection fuzz of the new forms. **Not yet run on a real OpenWrt router** (nginx with UCI, `uclient-fetch` for the test).
---
- **Reverse proxy na routeru (nová záložka Proxy, jen vnitřní sítě):** jména místo portů pro služby v LAN (`http://jellyfin.docker.lan` → `192.168.1.10:8096`) přes nginx na routeru. U každé služby: jméno, cílová IP a port, WebSocket, **sítě, ze kterých je dostupná** (nginx `allow` pro jejich podsítě + `127.0.0.1`, `deny all`), volitelně **DNS jméno** v dnsmasq s adresou routeru (smaže se se službou). Úprava, zapnutí/vypnutí, smazání, **test z routeru** (odpovídá / neodpovídá / 502 = služba neběží; jen čtení).
- **„Jen vnitřní sítě“ se hlídá:** když je port 80/443 routeru z internetu otevřený nebo povolený (nebo zóna WAN přijímá vstup), přidání ani zapnutí služby aplikace nedovolí. nginx poslouchá na `80` jako LuCI, ne na `<IP>:80` (to by na té adrese převzalo LuCI).
- **Aplikace nic neinstaluje:** záložka zkontroluje, že nginx je nainstalovaný a běží, uhttpd neběží a hlavní konfigurace načítá `conf.d`; jinak ukáže postup (`apk add luci-nginx`, vypnout uhttpd).
- **Uložení s návratem:** služby v `/etc/config/owadmin_proxy`, generovaný `/etc/nginx/conf.d/owadmin-proxy.conf` (přidá se do `/etc/sysupgrade.conf`). Změna uci → nový soubor → `nginx -t` → reload → nginx běží → teprve `uci commit`; jinak se vrátí původní soubor i uci. Kontrola zastaralého náhledu, záloha před první změnou dne, záznam do syslogu.
- Ověřeno: vygenerovaná konfigurace se skutečným nginx 1.26 (`nginx -t`; běžící nginx: výchozí server dál odpovídá, jméno → služba 200, mrtvá služba 502, zdroj mimo povolené podsítě 403); skript zápisu v shellu s falešným `uci` / `nginx` / `pidof` (úspěch, selhání `nginx -t`, nginx po reloadu spadne, první spuštění bez souboru); validace, kontrola firewallu, demo, role, fuzz nových formulářů proti injekci. **Zatím neběželo na skutečném routeru s OpenWrt** (nginx s UCI, `uclient-fetch` u testu).

## 0.32.4
- **Fix – client history:** a client that disconnected and reconnected within ~45 s of the previous read was kept as one session (the start of the connection was compared with the last read instead of the start of the session). Now a reconnect is recognised even within a few seconds. Found by the new tests.
- **Automated tests in the repository** (`tests/`, pytest, ~30 s, `requirements-dev.txt`): all pages in cs/en, roles / CSRF / Ingress / backup download, **fuzzing of every form against command injection** (a value may reach an OpenWrt command only inside `'…'`; 109 forms, checked that it catches a broken quote), stale-preview check and the key-limit script in a shell with a fake `uci`, the Settings key-limit commands as copied, SSH host key change (no command reaches the server), client history, safety net, Markdown, i18n / config / docs consistency. Everything runs on the demo, nothing touches devices.
- **CI:** `.github/workflows/tests.yml` runs the tests after every push (GitHub; Gitea Actions when enabled with a runner).
---
- **Oprava – historie klientů:** klient, který se odpojil a znovu připojil do ~45 s od předchozího čtení, zůstal jako jeden úsek (začátek připojení se porovnával s posledním čtením místo se začátkem úseku). Teď se nové připojení pozná i do pár sekund. Našly to nové testy.
- **Automatické testy v repozitáři** (`tests/`, pytest, ~30 s, `requirements-dev.txt`): všechny stránky cs/en, role / CSRF / Ingress / stažení zálohy, **fuzz všech formulářů proti injekci příkazů** (hodnota se do příkazu pro OpenWrt smí dostat jen v `'…'`; 109 formulářů, ověřeno, že rozbitou uvozovku chytí), kontrola zastaralého náhledu a skript omezení klíče v shellu s falešným `uci`, příkazy z Nastavení → Omezení klíče tak, jak se zkopírují, změna klíče SSH zařízení (na server nedojde žádný příkaz), historie klientů, pojistka, Markdown, konzistence překladů / konfigurace / dokumentace. Vše běží nad demem, na zařízení nesahá.
- **CI:** `.github/workflows/tests.yml` spustí testy po každém pushi (GitHub; Gitea Actions, pokud jsou zapnuté a mají runner).

## 0.32.3
- **Fix of a wrong tip in 0.32.2:** the DOCS suggested `from="<HA IP>"` in front of the app key in `authorized_keys`. **OpenWrt's dropbear does not support `from=`** and rejects the whole line – the app would no longer log in. If you added it, remove it: `sed -i 's#^from="[^"]*" ##' /etc/dropbear/authorized_keys`.
- **Settings → Limit the app key by IP:** for every device the address the app connects from (`$SSH_CLIENT`, can be several – HA reaches networks from different interfaces), whether the key is limited, a suggested list of allowed addresses and the commands to run on each device: a small script `/etc/dropbear/owadmin-gate.sh` via `command="…"` lets the key in only from the listed addresses (others are logged and refused), plus `no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty`; `/etc/dropbear/` goes to `/etc/sysupgrade.conf`. Undo command included.
- Verified against the dropbear source (supported key options, `command=` parsing without unescaping, `SSH_ORIGINAL_COMMAND`); the script passes every app command unchanged (firewall / DHCP / VLAN reads, safety-net script, exit codes) and refuses others without running them; the suggested commands tested as copied (install, second run changes nothing, undo restores the line).
---
- **Oprava chybného tipu z 0.32.2:** DOCS radily dát před klíč aplikace v `authorized_keys` `from="<IP HA>"`. **Dropbear v OpenWrt `from=` nezná** a odmítne celý řádek – aplikace by se už nepřihlásila. Kdo to tam dal, ať to odstraní: `sed -i 's#^from="[^"]*" ##' /etc/dropbear/authorized_keys`.
- **Nastavení → Omezení klíče aplikace podle IP:** u každého zařízení adresa, ze které se aplikace připojuje (`$SSH_CLIENT`, může jich být víc – HA chodí do sítí z různých rozhraní), jestli je klíč omezený, návrh povolených adres a příkazy pro každé zařízení: malý skript `/etc/dropbear/owadmin-gate.sh` přes `command="…"` pustí klíč jen z povolených adres (ostatní zapíše do logu a odmítne), k tomu `no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty`; `/etc/dropbear/` se přidá do `/etc/sysupgrade.conf`. Včetně příkazu pro zrušení.
- Ověřeno proti zdrojáku dropbearu (podporované volby klíče, `command=` bez odstraňování escapů, `SSH_ORIGINAL_COMMAND`); skript propustí všechny příkazy aplikace beze změny (čtení firewallu / DHCP / VLAN, skript pojistky, návratové kódy) a ostatní odmítne bez spuštění; navržené příkazy vyzkoušené tak, jak se zkopírují (instalace, druhé spuštění nic nezmění, zrušení vrátí řádek).

## 0.32.2
- **Security – SSH host key check:** the fingerprint of each device's SSH key is stored on the first connection (`/data/known_hosts.json`). A changed key means the connection is refused before any command is sent, and a red banner shows the old and new fingerprint with **Accept new key** (full access; expected after reinstall / `sysupgrade -n`). Before, the app connected to anything answering on the device address.
- **Stale preview:** **Apply** first checks on the device that the configuration is still the one the preview was built from (firewall, DHCP, networks, VLANs on APs); if LuCI or someone else changed it meanwhile, nothing is saved and the app asks for a new preview. The fingerprint is read together with the data, no extra connection.
- New-device notifications: device names and places are escaped for Markdown (a name cannot turn into a link or formatting).
- DOCS: tip to limit the app key with `from="<HA IP>"` in `authorized_keys`.
- Verified: fake SSH server with a changed key (no command reaches it, refusal survives a restart, accept), banner and roles, the configuration check in a shell with a fake `uci` (unchanged → saved, changed → STALE and nothing written), parsers unaffected, Markdown escaping.
---
- **Bezpečnost – kontrola klíče SSH zařízení:** otisk klíče SSH každého zařízení se uloží při prvním spojení (`/data/known_hosts.json`). Změněný klíč = spojení se odmítne dřív, než se pošle jakýkoli příkaz, a červený pruh ukáže starý a nový otisk s tlačítkem **Přijmout nový klíč** (plný přístup; po reinstalaci / `sysupgrade -n` je to v pořádku). Dřív se aplikace připojila k čemukoli, co na adrese zařízení odpovědělo.
- **Zastaralý náhled:** **Použít** nejdřív na zařízení ověří, že konfigurace je pořád ta, ze které náhled vznikl (firewall, DHCP, sítě, VLAN na AP); když ji mezitím změnilo LuCI nebo někdo jiný, nic se neuloží a aplikace požádá o nový náhled. Otisk se čte spolu s daty, žádné spojení navíc.
- Upozornění na nová zařízení: jména a místa jsou ošetřená pro Markdown (jméno se nemůže změnit v odkaz ani formátování).
- DOCS: tip omezit klíč aplikace přes `from="<IP HA>"` v `authorized_keys`.
- Ověřeno: falešný SSH server se změněným klíčem (nedostane žádný příkaz, odmítnutí přežije restart, přijetí), pruh a role, kontrola konfigurace v shellu s falešným `uci` (beze změny → uloženo, změna → STALE a nic nezapsáno), parsery beze změny, escapování Markdownu.

## 0.32.1
- **Security – roles only by username:** `full_access` / `read_access` are matched against the HA **username** (or user ID), no longer the display name. Every HA user can change their own display name in the profile, so a read-only user could rename themselves to an admin's display name and get full access. **If you have display names in the lists, replace them with usernames** – the Settings page lists entries that match no HA username and suggests the right one; the "Access denied" page says why.
- **Empty role lists:** full access only for **HA administrators**, other users read-only (before: everyone had full access). The app reads the HA user list (`config/auth/list`) every 5 minutes; if it cannot, non-listed users are read-only.
- **Safety net:** while a change on a device waits for confirmation (up to 90 s), another change, reboot or package upgrade on the same device is refused with the remaining time – a rollback of the first change would otherwise also undo the second one.
- Verified: display-name trick refused, username / user ID / case-insensitive, admin vs. non-admin with empty lists, unavailable user list, Settings warnings, second change during an armed safety net (simulated).
---
- **Bezpečnost – role jen podle uživatelského jména:** `full_access` / `read_access` se porovnávají s **uživatelským jménem** HA (nebo ID uživatele), už ne se zobrazovaným jménem. Zobrazované jméno si v profilu mění každý uživatel sám, takže uživatel jen pro čtení se mohl přejmenovat na zobrazované jméno správce a dostat plný přístup. **Kdo má v seznamech zobrazovaná jména, ať je nahradí uživatelskými** – stránka Nastavení vypíše položky, které neodpovídají žádnému uživatelskému jménu v HA, a navrhne správné; stránka „Přístup odepřen“ řekne proč.
- **Prázdné seznamy rolí:** plný přístup jen **administrátoři HA**, ostatní jen čtení (dřív měl plný přístup každý). Aplikace čte seznam uživatelů HA (`config/auth/list`) každých 5 minut; když nejde načíst, mají neuvedení uživatelé jen čtení.
- **Pojistka:** dokud změna na zařízení čeká na potvrzení (až 90 s), další změna, restart nebo upgrade balíčků na stejném zařízení se odmítne se zbývajícím časem – návrat první změny by jinak vrátil i tu druhou.
- Ověřeno: trik se zobrazovaným jménem odmítnut, uživatelské jméno / ID / velikost písmen, admin a neadmin při prázdných seznamech, nedostupný seznam uživatelů, varování v Nastavení, druhá změna při běžící pojistce (simulace).

## 0.32.0
- **Client history and roaming** (new page History): which AP and band each Wi-Fi client was on, as a timeline per device (colour = AP, taller bar = 5/6 GHz), for 24 h / 7 days / 30 days. Counts of AP roams and **ping-pong** (A → B → A within 10 minutes), share of time per AP, worst signal; a device's detail lists events (connected, AP roam with the signal before/after, band change, disconnected). "history" link at every client in the client tables.
- Stored as sessions in `/data/client_history.sqlite`; the start comes from the client's connected time, so it is exact even with a 30 s read interval. Clients of an AP that could not be read are not ended. New option `client_history_days` (default 30, 0 = off); older records are removed once a day.
- Verified: session tracking (stay, roam, return, AP offline, disconnect, reconnect), persistence across restart, demo with synthetic roaming. Not yet on the real network.
---
- **Historie klientů a roaming** (nová stránka Historie): na kterém AP a pásmu byl každý Wi-Fi klient, jako časová osa po zařízeních (barva = AP, vyšší pruh = 5/6 GHz), za 24 h / 7 dní / 30 dní. Počet přechodů mezi AP a **skákání** (A → B → A do 10 minut), podíl času na AP, nejhorší signál; detail zařízení vypíše události (připojení, přechod AP se signálem před/po, změna pásma, odpojení). Odkaz „historie“ u každého klienta v tabulkách klientů.
- Ukládá se po úsecích do `/data/client_history.sqlite`; začátek se bere z doby připojení klienta, takže je přesný i při čtení jednou za 30 s. Klienti AP, které se nepodařilo přečíst, se neukončují. Nová volba `client_history_days` (výchozí 30, 0 = vypnuto); starší záznamy se jednou denně mažou.
- Ověřeno: sledování úseků (zůstává, přechod, návrat, AP offline, odpojení, nové připojení), uchování přes restart, demo s vymyšleným roamingem. Na skutečné síti zatím ne.

## 0.31.0
- adblock: **scheduled list refresh** on the Services tab – time and days, one tagged line in the router's crontab (`# owadmin adblock-reload`), skipped while adblock is paused from the app; other adblock cron lines (LuCI timer, manual) are shown as set elsewhere. The services read now includes the adblock crontab lines and whether crond runs.
- Verified: crontab commands in a real shell (replace, delete, block lines untouched), parsing of own / foreign / complex lines, demo schedule → cancel. Not yet on the real network.
---
- adblock: **plánované obnovení seznamů** na záložce Služby – čas a dny, jeden označený řádek v crontabu routeru (`# owadmin adblock-reload`), při pozastavení z aplikace se přeskočí; jiné řádky cronu s adblockem (LuCI timer, ručně) se ukážou jako nastavené jinde. Čtení služeb nově bere i řádky crontabu s adblockem a jestli běží crond.
- Ověřeno: příkazy pro crontab ve skutečném shellu (nahrazení, smazání, řádky blokací nedotčené), čtení vlastních / cizích / složitých řádků, demo naplánovat → zrušit. Na skutečné síti zatím ne.

## 0.30.0
- **Firewall rules**: new rule (from zone / IPs / MACs, to router / zone / IPs, protocol, ports, allow / reject / drop), edit, delete and **order** (new rule at the end, at the start or before a chosen rule; ↑ ↓ to move existing ones). Rules with options the form does not know can be toggled, moved and deleted only.
- Checks: opening the router or a zone to the internet and cutting the app's SSH in red; a rule without effect, a rule shadowed by an earlier one with the opposite action, a rule that shadows a later exception, deleting a default OpenWrt rule.
- Verified: "IoT without internet except one device" in both orders (shadowing detected, correct order clean), move, edit, delete, lockout and WAN checks, `uci reorder` semantics in the demo simulator. Not yet on the real network.
---
- **Pravidla firewallu**: nové pravidlo (odkud zóna / IP / MAC, kam router / zóna / IP, protokol, porty, povolit / odmítnout / zahodit), úprava, smazání a **pořadí** (nové na konec, na začátek nebo před zvolené pravidlo; existující ↑ ↓). Pravidla s volbami, které formulář nezná, jde jen zapnout, posunout a smazat.
- Kontroly: otevření routeru nebo zóny z internetu a přerušení SSH aplikace červeně; pravidlo bez účinku, pravidlo zastíněné dřívějším s opačnou akcí, pravidlo, které zastíní pozdější výjimku, smazání výchozího pravidla OpenWrt.
- Ověřeno: „IoT bez internetu kromě jednoho zařízení“ v obou pořadích (zastínění odhaleno, správné pořadí bez varování), posun, úprava, smazání, kontroly odříznutí a WAN, chování `uci reorder` v demo simulátoru. Na skutečné síti zatím ne.

## 0.29.1
- Firewall tab: the intro text no longer says that only turning rules on and off is possible (blocking, port forwards and the zone map have been there since 0.22–0.24).
---
- Záložka Firewall: úvodní text už netvrdí, že jde jen zapínat a vypínat pravidla (blokování, přesměrování portů a mapa zón jsou tam od 0.22–0.24).

## 0.29.0
- **SSID by VLAN**: the network of a new SSID is chosen by VLAN, each AP uses its own network name (HOST / host); radios of APs without that network are disabled, the preview refuses them.
- **Move an SSID to another network** (SSID page, Network: unchanged / VLAN …), with a warning that clients reconnect into the new network.
- VLAN page: **📶 add SSID** at AP networks without an SSID, opens the SSID form with the VLAN preselected. Completes the chain switch → router → APs → Wi-Fi.
- Verified: demo chain VLAN on an AP → new SSID in it → moving an existing SSID (different network names per AP), regression tests. Not yet on the real network.
---
- **SSID podle VLAN**: síť nového SSID se vybírá podle VLAN, každé AP použije své jméno sítě (HOST / host); rádia AP bez té sítě nejdou vybrat, náhled je odmítne.
- **Přesun SSID do jiné sítě** (stránka SSID, Síť: beze změny / VLAN …), s upozorněním, že se klienti připojí už do nové sítě.
- Stránka VLAN: **📶 přidat SSID** u sítí na AP bez SSID, otevře formulář SSID s předvybranou VLAN. Tím je hotový řetězec switch → router → AP → Wi-Fi.
- Ověřeno: demo řetězec VLAN na AP → nové SSID v ní → přesun existujícího SSID (různá jména sítí na AP), regresní testy. Na skutečné síti zatím ne.

## 0.28.0
- **VLAN on the APs** from the VLAN page: + add (one AP) or + to all APs (row). The app creates the VLAN by the AP's method (swconfig switch_vlan, DSA bridge-vlan, or an 8021q device), a bridge and a network without an address (`proto none`), named after the router's network. Each AP separately with the safety net, stops after the first failure.
- Remove a VLAN network from an AP (✕) with its bridge and VLAN – not the native or management network, not with an SSID connected.
- Preview warnings: the switch port to the AP does not carry the VLAN yet, the AP's network reloads, no SSID yet.
- Verified: commands on swconfig, 8021q and DSA APs (including layouts like real APs with existing VLANs and name clashes), demo add to all APs → remove. Not yet on the real network.
---
- **VLAN na AP** ze stránky VLAN: + přidat (jedno AP) nebo + na všechna AP (řádek). Aplikace založí VLAN podle způsobu AP (swconfig switch_vlan, DSA bridge-vlan, nebo zařízení 8021q), most a síť bez adresy (`proto none`) se jménem podle routeru. Každé AP zvlášť s pojistkou, po první chybě se končí.
- Odebrání sítě VLAN z AP (✕) i s mostem a VLAN – ne nativní a správcovská síť, ne s připojeným SSID.
- Upozornění v náhledu: port switche k AP VLAN ještě nemá, síť AP se znovu načte, zatím bez SSID.
- Ověřeno: příkazy na AP se swconfigem, 8021q i DSA (i rozložení jako u skutečných AP se stávajícími VLAN a kolizí jmen), demo přidat na všechna AP → odebrat. Na skutečné síti zatím ne.

## 0.27.0
- VLAN page: **managed switch column** (SNMP, Q-BRIDGE-MIB) – per VLAN the switch ports tagged (T) / untagged (U) with the device on each port, the native VLAN, free ports only as a count. PVID (`dot1qPvid`) is now read too.
- Switch checks: the port to an AP or the router missing a VLAN the device uses, untagged instead of tagged, a different native VLAN; a VLAN not on the port to the router; several untagged VLANs on a port; PVID different from the untagged VLAN; extra VLANs (warning); device port not found. Ports are matched by the device MAC in the switch table or by the port description.
- Verified: switch layouts like a real 24-port switch (all consistent; and with deliberate errors: missing VLAN, untagged instead of tagged, wrong PVID), demo cs + en (one deliberate missing VLAN on the demo switch). Not yet on the real network.
---
- Stránka VLAN: **sloupec spravovaného switche** (SNMP, Q-BRIDGE-MIB) – u každé VLAN porty switche tagovaně (T) / netagovaně (U) se zařízením na portu, nativní VLAN, volné porty jen jako počet. Nově se čte i PVID (`dot1qPvid`).
- Kontroly switche: port k AP nebo routeru nemá VLAN, kterou zařízení používá, má ji netagovaně místo tagovaně, jinou nativní VLAN; VLAN chybí na portu k routeru; víc netagovaných VLAN na portu; PVID jiné než netagovaná VLAN; VLAN navíc (upozornění); port zařízení nenalezen. Porty se párují podle MAC zařízení v tabulce switche nebo podle popisu portu.
- Ověřeno: rozložení jako u skutečného 24portového switche (vše sedí; a s úmyslnými chybami: chybějící VLAN, netagovaně místo tagovaně, špatné PVID), demo cs + en (na demo switchi jedna úmyslně chybějící VLAN). Na skutečné síti zatím ne.

## 0.26.0
- **New network on the router** (VLAN page, full access): name, VLAN ID and subnet suggestions, VLAN method by the router (DSA bridge-vlan, swconfig switch_vlan, or an 8021q device on a port), DHCP range, firewall zone (new isolated zone with optional internet and DHCP/DNS rules, an existing zone, or none). One preview, saved at once with the safety net (network + dhcp + firewall, fw4 check).
- **Delete a network** (✕ in the router column): cleans up its bridge, VLAN device, switch/bridge VLAN, DHCP section and a zone used only by it (with forwardings and rules). Not for lan, wan, the management network or non-IP interfaces; red warning when APs still use the VLAN.
- Verified: commands for DSA, swconfig and an 8021q router, error checks (name, VLAN, overlap, range, zone), cleanup on delete, demo create → delete. Not yet on the real network.
---
- **Nová síť na routeru** (stránka VLAN, plný přístup): návrh VLAN ID a podsítě, způsob VLAN podle routeru (DSA bridge-vlan, swconfig switch_vlan, nebo zařízení 8021q na portu), rozsah DHCP, zóna firewallu (nová izolovaná s volitelným internetem a pravidly pro DHCP/DNS, existující, nebo žádná). Jeden náhled, uloží se najednou s pojistkou (network + dhcp + firewall, fw4 check).
- **Smazání sítě** (✕ ve sloupci routeru): uklidí most, VLAN zařízení, VLAN na switchi/mostu, sekci DHCP a zónu, kterou používala jen ona (i s průchody a pravidly). Ne u lan, wan, správcovské sítě a rozhraní bez IP; červené upozornění, když VLAN ještě používají AP.
- Ověřeno: příkazy pro router s DSA, swconfigem i 8021q, kontroly (název, VLAN, překryv, rozsah, zóna), úklid při mazání, demo založit → smazat. Na skutečné síti zatím ne.

## 0.25.0
- New **VLAN** page: networks and SSIDs of the router and all APs in one table (read-only), rows by how traffic goes over the cable to the router (VLAN number or untagged), so differently named networks on different devices line up. Each cell shows the network and its address, SSIDs with bands, ports and the bridge.
  - Understands swconfig (switch_vlan), DSA (bridge-vlan), VLAN on a port without a switch (eth1.N) and the old 19.07 style.
  - Checks: a VLAN device in two bridges, a VLAN missing on the device's switch, SSID → missing network, the same SSID in different networks or VLANs, a VLAN used by an AP but missing on the router; warnings for an AP address in a non-management network, several default gateways, a bare CPU port in a bridge, an address outside the router's subnet.
  - Keys and passwords are filtered out on the device (POSIX `grep -v -e`), they never reach the app.
- Verified: parsing of swconfig, DSA, 8021q and 19.07 configurations (including real-world-like layouts with a shared native VLAN and an AP with an IP in a guest network), secret filtering, demo cs + en. Not yet on the real network.
---
- Nová stránka **VLAN**: sítě a SSID routeru a všech AP v jedné tabulce (jen čtení), řádky podle toho, jak jde provoz po kabelu k routeru (číslo VLAN nebo bez tagu), takže se srovnají i různě pojmenované sítě na různých zařízeních. V buňce je síť a její adresa, SSID s pásmy, porty a most.
  - Rozumí swconfigu (switch_vlan), DSA (bridge-vlan), VLAN na portu bez switche (eth1.N) i starému zápisu 19.07.
  - Kontroly: VLAN zařízení ve dvou mostech, VLAN chybí na switchi zařízení, SSID → neexistující síť, stejné SSID v různých sítích nebo VLAN, VLAN použitá na AP, ale chybí na routeru; upozornění na adresu AP v nesprávcovské síti, víc výchozích bran, holý CPU port v mostu, adresu mimo síť routeru.
  - Klíče a hesla se odfiltrují už na zařízení (POSIX `grep -v -e`), do aplikace nedorazí.
- Ověřeno: zpracování konfigurací swconfig, DSA, 8021q a 19.07 (i rozložení podobná skutečným – sdílená nativní VLAN, AP s adresou v hostovské síti), filtrování tajných údajů, demo cs + en. Na skutečné síti zatím ne.

## 0.24.0
- **Zone map editable by clicking** (Firewall tab, full access): a click switches a cell, changed cells are dashed and can be undone, "Preview changes" saves all of them at once with the safety net. Router column = zone input ACCEPT/REJECT, diagonal = forward inside the zone, other cells = `forwarding` sections (new ones named `owa_zf_<id>`, a disabled one is turned on, removing deletes the enabled ones).
  - Red preview: opening the router, a zone or the zone itself to traffic from the internet; closing input from the zone the app connects from without a rule for its SSH port.
  - Warnings: a whole zone gets access to another, a zone loses internet access, closing input without DHCP/DNS rules, rule exceptions that still apply, a zone mixing WAN and other networks, a zone without an interface.
- Verified: change parsing and commands, risks on the demo and a synthetic router with WAN in a shared zone, demo cs + en (select, undo, preview, apply). Not yet on the real network.
---
- **Mapa zón jde upravovat klikáním** (záložka Firewall, plný přístup): kliknutí políčko přepne, změněná jsou čárkovaná a jde je vrátit, „Náhled změn“ uloží všechny najednou s pojistkou. Sloupec router = input zóny ACCEPT/REJECT, úhlopříčka = forward uvnitř zóny, ostatní políčka = sekce `forwarding` (nové pojmenované `owa_zf_<id>`, vypnutá se zapne, odebrání smaže zapnuté).
  - Červený náhled: otevření routeru, zóny nebo zóny samotné provozu z internetu; zavření vstupu ze zóny, odkud se připojuje aplikace, bez pravidla pro její port SSH.
  - Upozornění: celá zóna dostane přístup do jiné, zóna přijde o internet, zavření vstupu bez pravidel pro DHCP/DNS, výjimky z pravidel, které platí dál, zóna s WAN i dalšími sítěmi, zóna bez rozhraní.
- Ověřeno: zpracování změn a příkazy, rizika na demu a na syntetickém routeru s WAN ve sdílené zóně, demo cs + en (označit, vrátit, náhled, použít). Na skutečné síti zatím ne.

## 0.23.0
- **Port forwards** on the Firewall tab: new, edit, delete (also forwards created in LuCI). Protocol, port or range from the internet, destination IP (suggestions from DHCP), inside port, optional "Only from" (IP or CIDR). The destination zone is found from the IP; new forwards are stored in a named section `firewall.owa_fwd_<id>`.
  - Errors: invalid port/IP, IP outside the router's networks or on WAN, ranges of different size, the port already forwarded elsewhere.
  - Warnings: the router itself listens on the port, often attacked ports without "Only from", a large range, an IP without a static lease, the router's own address.
- **Protection against cutting off management**: the app reads where it connects from (`$SSH_CLIENT`) and shows a red preview when a change would most likely cut its SSH (turning off an ACCEPT rule for the SSH port, turning on a blocking rule, a forward on the SSH port, blocking the Home Assistant machine). The safety net still reverts the router after 90 s if the app cannot confirm.
- The firewall read also takes the router's IPv4 addresses (`ip -4 addr`).
- Verified: checks and commands (add, edit, delete, duplicates, ranges), lockout detection on synthetic routers (LAN input REJECT with an SSH rule, SSH on another port from another zone, an old router without `$SSH_CLIENT`), demo cs + en. Not yet on the real network.
---
- **Přesměrování portů** na záložce Firewall: nové, úprava, smazání (i přesměrování vytvořená v LuCI). Protokol, port nebo rozsah z internetu, cílová IP (nabídka z DHCP), port uvnitř, volitelně „Jen z adresy“ (IP nebo CIDR). Cílová zóna se určí podle IP; nová přesměrování se ukládají do pojmenované sekce `firewall.owa_fwd_<id>`.
  - Chyby: neplatný port/IP, IP mimo sítě routeru nebo ve WAN, různě velké rozsahy, port už přesměrovaný jinam.
  - Upozornění: na portu poslouchá router, často napadané porty bez „Jen z adresy“, velký rozsah, IP bez statické zápůjčky, adresa samotného routeru.
- **Ochrana proti odříznutí správy**: aplikace si přečte, odkud se připojuje (`$SSH_CLIENT`), a když by změna nejspíš přerušila její SSH (vypnutí pravidla ACCEPT pro port SSH, zapnutí blokujícího pravidla, přesměrování portu SSH, blokace počítače s Home Assistantem), ukáže náhled červeně. Pojistka router dál po 90 s vrátí, když aplikace změnu nepotvrdí.
- Čtení firewallu bere i IPv4 adresy routeru (`ip -4 addr`).
- Ověřeno: kontroly a příkazy (nové, úprava, smazání, duplicity, rozsahy), detekce odříznutí na syntetických routerech (LAN input REJECT s pravidlem pro SSH, SSH na jiném portu z jiné zóny, starý router bez `$SSH_CLIENT`), demo cs + en. Na skutečné síti zatím ne.

## 0.22.1
- The change preview opens directly below the button, form or table row it was requested from (services, DHCP, DNS, firewall, radios, SSIDs), not at the top of the panel. Opening another preview closes the previous one; the page scrolls to it if needed.
---
- Náhled změn se otevře hned pod tlačítkem, formulářem nebo řádkem tabulky, odkud byl vyžádán (služby, DHCP, DNS, firewall, rádia, SSID), ne nahoře v panelu. Otevření dalšího náhledu ten předchozí zavře; stránka k němu případně odroluje.

## 0.22.0
- **Blocking devices** from the internet (Firewall tab → Blocked devices, or "⛔ internet" next to a client in the client tables):
  - **now for** 15 min – 24 h, **until** a date and time, **schedule** (from–to, days of the week; across midnight the next morning) or **permanently**; one or more MACs, a label.
  - Firewall rule in a named section `firewall.owa_blk_<id>` (`src='*'`, `dest=<WAN zone>`, `src_mac`, REJECT). Time is handled by **cron on the router** in its local time – a schedule turns the rule on and off, a temporary block deletes itself (rule and cron line) at the given minute; it keeps working while Home Assistant is off and after a router reboot. fw4's own time options are not used (UTC vs local time is unclear and ranges across midnight are not handled).
  - List of blocks with the router time, mode, remaining time, state now; "Unblock" deletes the rule and its cron lines. Other blocking rules (by MAC/IP, not created by the app) are listed too and can be turned on/off; a port-limited rule says so.
  - Warnings: the device is already blocked, a random (private) MAC, a temporary block whose end passed while the router was off.
  - Saved with the safety net, which now backs up and restores the crontab too.
- Verified: schedule and window logic incl. midnight, cron lines executed against a test crontab (a temporary block removes only its own line), safety net with crontab (existing / missing, confirmed / not confirmed), demo cs + en (client link, temporary, schedule, unblock), real router rules rendered. Not yet on the real network.
---
- **Blokování zařízení** do internetu (záložka Firewall → Blokovaná zařízení, nebo „⛔ internet“ u klienta v tabulkách klientů):
  - **teď na** 15 min – 24 h, **do** data a času, **rozvrh** (od–do, dny v týdnu; přes půlnoc ráno dalšího dne) nebo **trvale**; jedna i více MAC, popis.
  - Pravidlo firewallu v pojmenované sekci `firewall.owa_blk_<id>` (`src='*'`, `dest=<zóna WAN>`, `src_mac`, REJECT). Čas hlídá **cron na routeru** v jeho místním čase – rozvrh pravidlo zapíná a vypíná, dočasná blokace se v danou minutu sama smaže (pravidlo i řádek cronu); funguje i když je Home Assistant vypnutý a po restartu routeru. Časové volby fw4 se nepoužívají (není jisté UTC vs. místní čas a rozsahy přes půlnoc fw4 neřeší).
  - Seznam blokací s časem routeru, režimem, zbývajícím časem a stavem teď; „Odblokovat“ smaže pravidlo i jeho řádky cronu. Ostatní blokovací pravidla (podle MAC/IP, nevytvořená aplikací) jsou v seznamu taky a jde je zapnout/vypnout; pravidlo jen na některé porty to uvádí.
  - Upozornění: zařízení už je blokované, náhodná (soukromá) MAC, dočasná blokace, jejíž konec proběhl při vypnutém routeru.
  - Ukládá se s pojistkou, která teď zálohuje a vrací i crontab.
- Ověřeno: logika rozvrhu a okna vč. přes půlnoc, řádky cronu spuštěné nad testovacím crontabem (dočasná blokace smaže jen svůj řádek), pojistka s crontabem (existuje / neexistuje, potvrzeno / nepotvrzeno), demo cs + en (odkaz od klienta, dočasná, rozvrh, odblokování), vykreslení skutečných pravidel routeru. Na skutečné síti zatím ne.

## 0.21.1
- Firewall works on other routers too: the WAN interface is found by the default route (`ip route`), so it may be called anything (`wan`, `wwan`, `pppoe-wan`…); fallback by name and by the masquerading zone. Listening services from `netstat` or `ss`. On fw3 (OpenWrt 21.02 and older) the tab shows a limited read-only overview with an explanation and does not offer changes.
- DHCP: the lease file is taken from the dnsmasq configuration (`leasefile`), default `/tmp/dhcp.leases`.
- Demo data no longer contain process IDs copied from a real router.
---
- Firewall funguje i na jiných routerech: rozhraní WAN se hledá podle výchozí cesty (`ip route`), takže se může jmenovat jakkoli (`wan`, `wwan`, `pppoe-wan`…); záložně podle jména a podle zóny s maškarádou. Poslouchající služby z `netstat` nebo `ss`. Na fw3 (OpenWrt 21.02 a starší) ukáže záložka omezený přehled jen pro čtení s vysvětlením a změny nenabízí.
- DHCP: soubor se zápůjčkami se bere z konfigurace dnsmasq (`leasefile`), výchozí `/tmp/dhcp.leases`.
- Demo data už neobsahují čísla procesů zkopírovaná ze skutečného routeru.

## 0.21.0
- New **Firewall** tab on the router page (Overview | Services | DHCP | DNS | Firewall), fw4:
  - **Checks**: the WAN interface in a zone with input ACCEPT (lists the router services reachable from the internet), WAN zone with forward ACCEPT, a network or interface in several zones (only the first one applies – taken from the real order in `fw4 print`), WAN without masquerading, old fw3 includes that fw4 ignores.
  - **Open from the internet**: port forwards, ACCEPT rules from WAN and router services (`netstat`) with their state – open, allowed by a rule, blocked by a rule, port forwarded elsewhere, closed by the zone policy.
  - **Zone map**: matrix "who may go where" (input to the router and forwarding between zones) with the number of rule exceptions.
  - Lists of **port forwards** and **rules** (zones, ports, IP/MAC, time conditions, block tag), custom files in `/etc/nftables.d/`.
  - Existing rules and port forwards can be **turned on and off**.
- New **safety net for saving** (as in LuCI): the device backs up the affected configuration, starts a countdown, applies the change in the background (survives a dropped SSH session) and runs a check (`fw4 check`; on failure the backup is restored immediately). The app reconnects over a new SSH connection and confirms; without confirmation the device restores the backup and reloads after 90 s. Used for the firewall now, later for interfaces and VLANs.
- Verified: parser on a real router configuration (all checks fired correctly: zones, open services, networks in several zones, blocking rules), safety net simulated (confirmed / not confirmed / failed command), demo cs + en, read-only user. Not yet on the real network.
---
- Nová záložka **Firewall** na stránce routeru (Přehled | Služby | DHCP | DNS | Firewall), fw4:
  - **Kontroly**: rozhraní WAN v zóně se vstupem ACCEPT (vypíše služby routeru dostupné z internetu), zóna WAN s průchodem ACCEPT, síť nebo rozhraní ve více zónách (platí jen první – podle skutečného pořadí z `fw4 print`), WAN bez maškarády, staré include z fw3, které fw4 ignoruje.
  - **Co je otevřené z internetu**: přesměrování portů, pravidla ACCEPT z WAN a služby routeru (`netstat`) se stavem – otevřená, povolená pravidlem, blokovaná pravidlem, port přesměrovaný jinam, zavřená politikou zóny.
  - **Mapa zón**: matice „kdo kam smí“ (vstup na router a průchod mezi zónami) s počtem výjimek z pravidel.
  - Seznam **přesměrování portů** a **pravidel** (zóny, porty, IP/MAC, časové podmínky, štítek blokace), vlastní soubory v `/etc/nftables.d/`.
  - Existující pravidla a přesměrování jde **zapnout a vypnout**.
- Nová **pojistka při ukládání** (jako v LuCI): zařízení si zazálohuje dotčenou konfiguraci, spustí odpočet, změnu provede na pozadí (přežije odpojení SSH) a zkontroluje (`fw4 check`; při chybě hned vrátí zálohu). Aplikace se znovu připojí novým SSH spojením a potvrdí; bez potvrzení zařízení po 90 s vrátí zálohu a znovu načte. Teď pro firewall, později pro rozhraní a VLAN.
- Ověřeno: parser na skutečné konfiguraci routeru (všechny kontroly zafungovaly: zóny, otevřené služby, sítě ve více zónách, blokovací pravidla), pojistka nasimulovaná (potvrzeno / nepotvrzeno / chyba v příkazu), demo cs + en, uživatel jen pro čtení. Na skutečné síti zatím ne.

## 0.20.1
- DNS tab – **upstream servers** can now be changed in two ways:
  - **In dnsmasq (recommended)**: `server` list with `noresolv=1`, takes precedence over the WAN servers, changed with a dnsmasq reload only (no internet outage); empty = back to the WAN servers. Presets CZ.NIC ODVR, Cloudflare, Quad9, Google. **Forwarded domains** (`server=/domain/ip`) can be added and removed.
  - **On the WAN interface** (`network.wan.dns`, `peerdns=0` for DHCP/PPPoE) – in a red section with a warning: a network reload, the internet may drop for a few seconds. The script runs in the background on the router so that a dropped SSH session cannot interrupt it.
  - Before saving the router asks every new server (`nslookup nic.cz <server>`); non-answering servers are flagged, and if none answers the change is refused. After saving the router resolves `nic.cz` through itself; if that fails it **restores the previous settings** (servers, `noresolv`, `peerdns`) on its own.
- Verified: script syntax, the success and rollback path simulated with fake uci/nslookup, demo cs + en (presets, dnsmasq, forwards, WAN, back to WAN, non-answering server, read-only user). Not yet on the real network.
---
- Záložka DNS – **nadřazené servery** jde nově měnit dvěma způsoby:
  - **V dnsmasq (doporučeno)**: seznam `server` s `noresolv=1`, má přednost před servery z WAN, mění se jen reloadem dnsmasq (bez výpadku internetu); prázdné = zpět na servery z WAN. Předvolby CZ.NIC ODVR, Cloudflare, Quad9, Google. **Přesměrované domény** (`server=/doména/ip`) jde přidat a smazat.
  - **Na rozhraní WAN** (`network.wan.dns`, u DHCP/PPPoE `peerdns=0`) – v červené sekci s upozorněním: reload sítě, internet může na pár sekund vypadnout. Skript běží na routeru na pozadí, aby ho nepřerušilo případné odpojení SSH.
  - Před uložením se router zeptá každého nového serveru (`nslookup nic.cz <server>`); neodpovídající označí, a když neodpoví žádný, změnu nepovolí. Po uložení router přeloží `nic.cz` přes sebe; když to nejde, sám **vrátí původní nastavení** (servery, `noresolv`, `peerdns`).
- Ověřeno: syntaxe skriptů, cesta úspěchu i návratu nasimulovaná s falešným uci/nslookup, demo cs + en (předvolby, dnsmasq, přesměrování, WAN, zpět na WAN, neodpovídající server, uživatel jen pro čtení). Na skutečné síti zatím ne.

## 0.20.0
- New **DNS** tab on the router page (Overview | Services | DHCP | DNS), dnsmasq:
  - **Lookup test**: asks dnsmasq on the router (`nslookup <name> 127.0.0.1`) like clients do – shows the address, the alias chain (alias → target → IP), "blocked" for 0.0.0.0 (adblock) or NXDOMAIN; raw output on click. Read-only, allowed for read-only users.
  - **Local names** (`dhcp.@domain`, "Hostnames" in LuCI): add, edit, delete, search. Bare names, own domains (`server.home`) and public domains pointed to an internal address are all allowed. Checks: valid name and IPv4/IPv6, the same name+IP twice, a name that is already an alias; warnings for a second address of the same name and an address outside the router networks.
  - **Aliases** (`dhcp.@cname`): add, edit, delete; warning (and "?" in the list) when dnsmasq does not know the target – an alias only works to a local name or a lease.
  - **DNS settings** read-only: upstream servers (`resolv.conf.auto`, `server`), forwarded domains (`server=/…/`), local domain, names from static leases, rebind protection. Changing upstream DNS restarts WAN, so it stays in LuCI.
  - Changes go the same way as DHCP: preview → Apply → `uci commit dhcp` + `dnsmasq reload`, `uci revert` on error, backup before the first change of the day, syslog entry with the HA user.
- Verified: parser and checks on a real router configuration (14 local names, duplicate detection), lookup parser on real BusyBox output, shell syntax, demo cs + en (lookup incl. alias and adblock, add/edit/delete, read-only user). Not yet on the real network.
---
- Nová záložka **DNS** na stránce routeru (Přehled | Služby | DHCP | DNS), dnsmasq:
  - **Test překladu**: zeptá se dnsmasq na routeru (`nslookup <jméno> 127.0.0.1`) stejně jako klienti – ukáže adresu, řetěz aliasu (alias → cíl → IP), „blokováno“ u 0.0.0.0 (adblock) nebo NXDOMAIN; po kliknutí celý výstup. Jen čtení, smí i uživatel jen pro čtení.
  - **Místní jména** (`dhcp.@domain`, v LuCI „Hostnames“): přidat, upravit, smazat, hledat. Jména bez domény, vlastní domény (`server.home`) i veřejné domény přesměrované na vnitřní adresu. Kontroly: platné jméno a IPv4/IPv6, stejné jméno+IP dvakrát, jméno, které už je alias; varování u druhé adresy stejného jména a u adresy mimo sítě routeru.
  - **Aliasy** (`dhcp.@cname`): přidat, upravit, smazat; varování (a „?“ v seznamu), když dnsmasq cíl nezná – alias funguje jen na místní jméno nebo zápůjčku.
  - **Nastavení DNS** jen pro čtení: nadřazené servery (`resolv.conf.auto`, `server`), přesměrované domény (`server=/…/`), místní doména, jména ze statických zápůjček, ochrana proti rebind. Změna nadřazeného DNS restartuje WAN, proto zůstává v LuCI.
  - Změny jdou stejně jako u DHCP: náhled → Použít → `uci commit dhcp` + `dnsmasq reload`, při chybě `uci revert`, záloha před první změnou dne, záznam do syslogu se jménem uživatele HA.
- Ověřeno: parser a kontroly na skutečné konfiguraci routeru (14 místních jmen, odhalení duplicity), parser překladu na skutečném výstupu BusyBox, syntaxe v shellu, demo cs + en (překlad vč. aliasu a adblocku, přidání/úprava/smazání, uživatel jen pro čtení). Na skutečné síti zatím ne.

## 0.19.1
- DHCP tab: only `dhcp.apk-new` is shown as a warning; other unmerged `*.apk-new` files (luci, uhttpd, adblock…) are in one collapsed line with an explanation (harmless – apk keeps your configuration) and the commands to compare and delete them.
---
- Záložka DHCP: jako upozornění se ukazuje jen `dhcp.apk-new`; ostatní nesloučené `*.apk-new` (luci, uhttpd, adblock…) jsou v jednom sbaleném řádku s vysvětlením (neškodné – apk tvoji konfiguraci nepřepíše) a příkazy na porovnání a smazání.

## 0.19.0
- New **DHCP** tab on the router page (Overview | Services | DHCP), dnsmasq:
  - **Networks and ranges**: subnet, router address, dynamic range, lease time and usage (static leases inside the range, dynamic leases, free addresses); edit start / count / lease time, turn DHCP on/off, enable DHCP in a network without it. Warning when 5 or fewer addresses are free.
  - **Static leases** (`dhcp.@host`): add, edit, delete, search; online state; tag when the IP is inside the dynamic range. A new IP is suggested as the first free address below the range (not reserved, leased, in ARP or used by a local name). Checks: name, MAC, IP in a router network, not the network/broadcast/router address, IP and MAC not used by another reservation; warnings for an IP leased to another device, inside the range, used by a local name or in a network without DHCP.
  - **Current leases** with **Make static** (fills in name, MAC and IP).
  - Every change: preview of the `uci` commands → Apply → `uci commit dhcp` + `dnsmasq reload`, `uci revert` on error; a configuration backup of the router before the first change of the day; written to the router syslog with the HA user.
  - Warning about unmerged `/etc/config/*.apk-new` (`*-opkg`) files from package upgrades.
- Anonymous sections are read with `uci -X` (real names like `cfg0a1b2c`), so an edit always hits the right lease. IPv6 (odhcpd) is not changed.
- Verified: parser on a real router configuration (5 networks, 39 static leases, 14 local names, `.apk-new`), shell syntax of all commands, demo cs + en (preview, apply, edit, delete, range change, read-only user). Not yet on the real network.
---
- Nová záložka **DHCP** na stránce routeru (Přehled | Služby | DHCP), dnsmasq:
  - **Sítě a rozsahy**: podsíť, adresa routeru, dynamický rozsah, doba zápůjčky a obsazenost (statické zápůjčky v rozsahu, dynamické, volné); úprava začátku / počtu / doby, zapnutí a vypnutí DHCP, zapnutí DHCP v síti bez něj. Upozornění, když zbývá 5 a méně volných adres.
  - **Statické zápůjčky** (`dhcp.@host`): přidat, upravit, smazat, hledat; stav online; štítek, když je IP uvnitř dynamického rozsahu. Nová IP se navrhne jako první volná pod rozsahem (mimo rezervace, zápůjčky, ARP a místní jména). Kontroly: jméno, MAC, IP v síti routeru, ne adresa sítě/broadcast/routeru, IP a MAC nemá jiná rezervace; varování, když IP má zapůjčené jiné zařízení, je v rozsahu, u místního jména nebo v síti bez DHCP.
  - **Aktuální zápůjčky** s tlačítkem **Udělat statickou** (doplní jméno, MAC a IP).
  - Každá změna: náhled příkazů `uci` → Použít → `uci commit dhcp` + `dnsmasq reload`, při chybě `uci revert`; před první změnou dne záloha konfigurace routeru; zápis do syslogu routeru se jménem uživatele HA.
  - Upozornění na nesloučené soubory `/etc/config/*.apk-new` (`*-opkg`) po aktualizaci balíčků.
- Anonymní sekce se čtou přes `uci -X` (skutečná jména jako `cfg0a1b2c`), takže úprava vždy trefí správnou zápůjčku. IPv6 (odhcpd) se nemění.
- Ověřeno: parser na skutečné konfiguraci routeru (5 sítí, 39 statických zápůjček, 14 místních jmen, `.apk-new`), syntaxe všech příkazů v shellu, demo cs + en (náhled, použití, úprava, smazání, změna rozsahu, uživatel jen pro čtení). Na skutečné síti zatím ne.

## 0.18.2
- Faster **Services** tab: "starts on boot" is read from `/etc/rc.d` instead of running `/etc/init.d/<x> enabled` for each of ~40 scripts (took seconds on the router); the adblock search command is detected from the init script without running it.
- The tab opens immediately and the data is loaded into it ("Loading…"); within 60 s of the last read (and after every action) it is shown straight from memory.
---
- Rychlejší záložka **Služby**: „spouští se po startu“ se čte z `/etc/rc.d` místo spouštění `/etc/init.d/<x> enabled` u každého z ~40 skriptů (na routeru to trvalo sekundy); příkaz hledání v adblocku se pozná z init skriptu bez jeho spuštění.
- Záložka se otevře hned a data se do ní dotáhnou („Načítám…“); do 60 s od posledního načtení (a po každé akci) se ukáže rovnou z paměti.

## 0.18.1
- Services moved from a separate page to a **Services tab on each device** (router and AP page: Overview | Services) – every action applies only to that device. The old `/services` address redirects to the router.
---
- Služby se přesunuly ze samostatné stránky na **záložku Služby u každého zařízení** (stránka routeru a AP: Přehled | Služby) – každá akce platí jen pro to zařízení. Stará adresa `/services` přesměruje na router.

## 0.18.0
- New **Services** page (since 0.18.1 a tab on each device): services on the router and every AP (`ubus call service list` + `/etc/init.d/* enabled`) – running / finished / stopped / failed, start on boot; full access: start, stop, restart, enable, disable with a command preview. `dropbear`, `network`, `rpcd`, `log`… can only be restarted (in the background) so the app never locks itself out. Status is read only when the page opens (nothing in the device log).
- **adblock** (when installed): state (blocking / not blocking / paused / disabled), blocked domains, lists, last run. Detects "enabled but the blocklist is empty" (paused elsewhere or lists not downloaded after boot). **Pause** for 15 min / 1 h / 4 h (resumed by a timer on the router itself, survives a Home Assistant restart) or until resumed, **Resume**, **Reload lists**, **Why is it blocked?** (`adblock search`, older `query`), **Unblock / Block domain** (`adblock.allowlist` / `adblock.blocklist`, then reload), lists with removal.
- **banIP** (when installed): state, **Why is it blocked?** (`banip search`), **Unblock / Block IP or network** (`banip.allowlist` / `banip.blocklist`, reload only when banIP is enabled), lists with removal; a disabled or failed banIP is shown as such.
- Every action goes through preview → Apply and is written to the device syslog with the HA user (`logread -e openwrt-admin`). Search is read-only and allowed for read-only users too.
- Verified: parsers on real adblock 4.5.9 / banIP 1.9.2 output (empty list, disabled banIP), shell syntax of all commands, list add/remove on files, demo cs + en (preview, apply, search). Not yet on the real network.
---
- Nová stránka **Služby** (od 0.18.1 záložka u každého zařízení): služby na routeru a každém AP (`ubus call service list` + `/etc/init.d/* enabled`) – běží / dokončeno / zastaveno / selhalo, spouštění po startu; plný přístup: spustit, zastavit, restart, zapnout/vypnout po startu s náhledem příkazu. `dropbear`, `network`, `rpcd`, `log`… jdou jen restartovat (na pozadí), aby se aplikace sama neodřízla. Stav se čte jen při otevření stránky (nic do logu zařízení).
- **adblock** (když je nainstalovaný): stav (blokuje / neblokuje / pozastaveno / vypnuto), počet blokovaných domén, seznamy, poslední běh. Pozná „zapnutý, ale blokovací seznam je prázdný“ (pozastaveno odjinud nebo se po startu nestáhly seznamy). **Pozastavit** na 15 min / 1 h / 4 h (obnoví časovač přímo na routeru, přežije restart Home Assistantu) nebo do obnovení, **Obnovit blokování**, **Znovu načíst seznamy**, **Proč je blokovaná?** (`adblock search`, starší `query`), **Odblokovat / Zablokovat doménu** (`adblock.allowlist` / `adblock.blocklist`, pak reload), seznamy s odebráním.
- **banIP** (když je nainstalovaný): stav, **Proč je blokovaná?** (`banip search`), **Odblokovat / Zablokovat IP nebo síť** (`banip.allowlist` / `banip.blocklist`, reload jen když je banIP zapnutý), seznamy s odebráním; vypnutý nebo neběžící banIP je tak i označený.
- Každá akce jde přes náhled → Použít a zapíše se do syslogu zařízení se jménem uživatele HA (`logread -e openwrt-admin`). Hledání je jen čtení, smí i uživatel s přístupem jen pro čtení.
- Ověřeno: parsery na skutečném výstupu adblock 4.5.9 / banIP 1.9.2 (prázdný seznam, vypnutý banIP), syntaxe všech příkazů v shellu, přidání/odebrání v seznamech na souborech, demo cs + en (náhled, použití, hledání). Na skutečné síti zatím ne.

## 0.17.10
- **Dedicated SSH user:** documentation and Settings page show how to create a user (e.g. `owadmin`) with root rights (UID 0, no password, nothing installed) instead of logging in as `root`; new per-device option `user` in `aps` (overrides `ssh_user`).
- **Who did what:** every action started from the app (reboot, SSID, new SSID, radios, `apk`, backup, scan, client disconnect/block) is written to the device syslog with the tag `openwrt-admin` and the Home Assistant user name (`logread -e openwrt-admin`); passwords are masked.
- Wording: Home Assistant renamed add-ons to **apps** (2026.2) – documentation, UI and option descriptions now say "app" (technical names like `/addons`, slug and `ha store` stay).
---
- **Vlastní SSH uživatel:** dokumentace a stránka Nastavení ukazují, jak vytvořit uživatele (např. `owadmin`) s právy root (UID 0, bez hesla, nic se neinstaluje) místo přihlašování jako `root`; nová volba `user` u každého zařízení v `aps` (přebije `ssh_user`).
- **Kdo co dělal:** každá akce spuštěná z aplikace (restart, SSID, nové SSID, rádia, `apk`, záloha, sken, odpojení/blokace klienta) se zapíše do syslogu zařízení s tagem `openwrt-admin` a jménem uživatele Home Assistantu (`logread -e openwrt-admin`); hesla jsou skrytá.
- Názvosloví: Home Assistant přejmenoval add-ony na **aplikace** (2026.2) – dokumentace, UI a popisy voleb teď říkají „aplikace“ (technické názvy jako `/addons`, slug a `ha store` zůstávají).

## 0.17.9
- **Edit radios** on the Radios page (full access): channel, width, transmit power for each radio and the country for all, with options from `iwinfo freqlist`/`txpowerlist`/`htmodelist` (DFS marked; old iwinfo without htmodelist: widths by the radio family). Preview of the `uci` commands per AP → **Apply** (`uci commit wireless && wifi reload`, `uci revert` on error).
- **Propose settings**: pre-fills the form with a channel plan for all APs (own APs on different channels, away from neighbours from the last scan, optionally DFS), the widest sensible width and power balance (5 GHz max, 2.4 GHz 3 dB lower) – each change with a reason.
- **Add a new SSID** on the SSID page: name, password, WPA2 / WPA2+WPA3 / WPA3, network, hidden, on selected radios of any APs (new `wifi-iface` sections `owadmin_<ssid>_<radio>`), with a preview; the password is never shown or logged.
- The APs now also report allowed channels, transmit powers and widths (`iwinfo freqlist/txpowerlist/htmodelist`, once per radio).
- Verified: parsers on real `iwinfo` output (AR9580: freqlist with flags, txpowerlist, empty htmodelist), the shell command with simulated sysfs/iwinfo/iw, preview/apply and validation in the demo (cs + en). Not yet on the real network.
---
- **Upravit rádia** na stránce Rádia (plný přístup): kanál, šířka, vysílací výkon každého rádia a země pro všechna, s možnostmi z `iwinfo freqlist`/`txpowerlist`/`htmodelist` (DFS označené; starý iwinfo bez htmodelist: šířky podle rodiny rádia). Náhled příkazů `uci` pro každé AP → **Použít** (`uci commit wireless && wifi reload`, při chybě `uci revert`).
- **Navrhnout nastavení**: předvyplní formulář návrhem kanálů pro všechna AP (vlastní AP na různých kanálech, mimo sousedy z posledního skenu, volitelně DFS), nejširší rozumnou šířkou a vyvážením výkonu (5 GHz max., 2,4 GHz o 3 dB méně) – u každé změny důvod.
- **Přidat nové SSID** na stránce SSID: název, heslo, WPA2 / WPA2+WPA3 / WPA3, síť, skrytí, na vybraných rádiích libovolných AP (nové sekce `wifi-iface` `owadmin_<ssid>_<rádio>`), s náhledem; heslo se nikde nezobrazuje ani neloguje.
- AP nově hlásí i povolené kanály, výkony a šířky (`iwinfo freqlist/txpowerlist/htmodelist`, jednou za rádio).
- Ověřeno: parsery na skutečném výstupu `iwinfo` (AR9580: freqlist s příznaky, txpowerlist, prázdný htmodelist), příkaz pro shell se simulovaným sysfs/iwinfo/iw, náhled/použití a validace v demu (cs + en). Na skutečné síti zatím ne.

## 0.17.1
- Optional **neighbour scan** on the Radios page (option `radio_scan`, off by default, full access): **Scan** per radio or for all radios (`iwinfo <if> scan`). Shows neighbouring networks (SSID, BSSID, channel, width, signal, encryption; own APs marked by BSSID/SSID), channel occupancy bars in the channel map, warnings about strong foreign networks on your channel and a less busy channel suggestion (2.4 GHz 1/6/11, 5 GHz 36–48 without DFS).
- Radios read also their BSSIDs from `iwinfo` (recognising own APs in scans).
- Verified: parser on a real scan from an AP (2.4 + 5 GHz, HT40 above/below, VHT80), demo cs + en. Not yet on the real network.
---
- Volitelný **sken okolí** na stránce Rádia (volba `radio_scan`, výchozí vypnuto, plný přístup): **Skenovat** u každého rádia nebo pro všechna (`iwinfo <if> scan`). Ukáže okolní sítě (SSID, BSSID, kanál, šířka, signál, šifrování; vlastní AP označené podle BSSID/SSID), sloupce obsazenosti kanálů v mapě kanálů, upozornění na silné cizí sítě na tvém kanálu a návrh méně obsazeného kanálu (2,4 GHz 1/6/11, 5 GHz 36–48 bez DFS).
- Rádia čtou z `iwinfo` i svoje BSSID (poznání vlastních AP ve skenu).
- Ověřeno: parser na skutečném skenu z AP (2,4 + 5 GHz, HT40 above/below, VHT80), demo cs + en. Na skutečné síti zatím ne.

## 0.17.0
- New **Radios** page: all radios of all APs in one table with the real channel (also with `auto`), width, transmit power, noise and chip from `iwinfo`, and **channel utilisation** (now, average, chart of the last hour) from `iw survey`.
- Warnings and tips: own APs on the same/overlapping channel, 2.4 GHz outside 1/6/11 or 40 MHz wide, 5 GHz only 20 MHz, channel `auto`, DFS, busy channel, high noise, 2.4 GHz stronger than 5 GHz, different/missing country.
- Channel map per band (occupied channels with width, 1/6/11 and DFS highlighted).
- AP page: real channel, width, power and channel utilisation in the radio table. HA sensors: channel utilisation per radio.
- Verified: parsers on real `iwinfo` and `iw survey` output (AR9340/AR9580), the shell command against a simulated sysfs, demo cs + en. Not yet on the real network.
---
- Nová stránka **Rádia**: všechna rádia všech AP v jedné tabulce se skutečným kanálem (i u `auto`), šířkou, vysílacím výkonem, šumem a čipem z `iwinfo` a **vytížením kanálu** (teď, průměr, graf za hodinu) z `iw survey`.
- Upozornění a tipy: vlastní AP na stejném/překrývajícím se kanálu, 2,4 GHz mimo 1/6/11 nebo 40 MHz, 5 GHz jen 20 MHz, kanál `auto`, DFS, vytížený kanál, vysoký šum, 2,4 GHz silnější než 5 GHz, různá/chybějící země.
- Mapa kanálů pro každé pásmo (zabrané kanály i se šířkou, zvýrazněné 1/6/11 a DFS).
- Stránka AP: skutečný kanál, šířka, výkon a vytížení kanálu v tabulce rádií. Senzory HA: vytížení kanálu každého rádia.
- Ověřeno: parsery na skutečném výstupu `iwinfo` a `iw survey` (AR9340/AR9580), příkaz pro shell proti simulovanému sysfs, demo cs + en. Na skutečné síti zatím ne.

## 0.16.0
- New option `new_device_hours` (default 24, 0 = off): how long a device has the "new" tag; shown on the Settings page.
- Fix: charts and the ping history were black after updating – the browser (Ingress) kept the old `style.css` in its cache. Static files now have a version in their URL, and the charts carry their colours also directly in the SVG.
- Statistics: several interfaces on one device (e.g. `wan` + `wan6` on `eth0`) are shown as one row (the active one).
---
- Nová volba `new_device_hours` (výchozí 24, 0 = vypnuto): jak dlouho má zařízení štítek „nové“; vidět i na stránce Nastavení.
- Oprava: grafy a historie pingu byly po aktualizaci černé – prohlížeč (Ingress) držel v cache staré `style.css`. Statické soubory mají v adrese verzi a grafy mají barvy i přímo v SVG.
- Statistiky: víc rozhraní na jednom zařízení (např. `wan` + `wan6` na `eth0`) je jeden řádek (to zapnuté).

## 0.15.0
- New **Statistics** page: router interface speeds (WAN, LAN, every VLAN) with packets/s, peak and a chart of the last hour, router CPU temperature and load, ping to internet targets (`ping_targets`), the ISP gateway, APs and switches with loss and history, top internet users (`top_clients`) and the busiest switch ports. History of the last hour in memory.
- Top internet users from **nlbwmon** when it runs on the router (nothing is installed), otherwise from **conntrack** (`traffic_source`: auto / nlbwmon / conntrack / off).
- Router and switch counters are read every `stats_interval` seconds (default 5) over one open SSH connection; switch port traffic over SNMP (`ifHCInOctets`/`ifHCOutOctets`) – also shows traffic inside the network, e.g. laptop ↔ server.
- Map: current traffic (`↓`/`↑`) on the lines to APs, switches and the internet and on wired devices on switch ports; over half of the port speed red and thick. Switch page: *Traffic* column; router page: RX/TX now; client tables: *Now ↓/↑*; overview: *Internet* and *WAN* tiles.
- Optional sensors in Home Assistant (`ha_sensors`, `ha_sensors_interval`): speeds, packets, ping, internet connectivity, CPU temperature, top clients and switch ports as `sensor.openwrt_admin_*` / `binary_sensor.openwrt_admin_*` (REST API, for history and InfluxDB/Grafana).
- New `/api/stats` (JSON). Demo mode shows all of it with an hour of made-up history; demo Wi-Fi clients have stable MACs.
- Map legend: the port speed sample (`1G 100M`) was stretched over the whole width.
- Verified: unit tests of the parsers, the whole router command in a real shell over a fake SSH server, demo in cs + en. Not yet on the real network.
---
- Nová stránka **Statistiky**: rychlosti rozhraní routeru (WAN, LAN, každá VLAN) s pakety/s, špičkou a grafem za poslední hodinu, teplota CPU a zátěž routeru, ping na cíle v internetu (`ping_targets`), bránu poskytovatele, AP a switche se ztrátou a historií, kdo nejvíc vytěžuje internet (`top_clients`) a nejvytíženější porty switche. Historie poslední hodiny v paměti.
- Kdo vytěžuje internet: z **nlbwmon**, když na routeru běží (nic se neinstaluje), jinak z **conntracku** (`traffic_source`: auto / nlbwmon / conntrack / off).
- Router a čítače switchů se čtou každých `stats_interval` sekund (výchozí 5) přes jedno trvalé SSH spojení; provoz na portech switche přes SNMP (`ifHCInOctets`/`ifHCOutOctets`) – je vidět i provoz uvnitř sítě, např. notebook ↔ server.
- Mapa: aktuální provoz (`↓`/`↑`) na čarách k AP, switchům a do internetu a u kabelových zařízení na portech switche; nad polovinou rychlosti portu červeně a silně. Stránka switche: sloupec *Provoz*; stránka routeru: RX/TX teď; tabulky klientů: *Teď ↓/↑*; přehled: dlaždice *Internet* a *WAN*.
- Volitelné senzory v Home Assistantu (`ha_sensors`, `ha_sensors_interval`): rychlosti, pakety, ping, dostupnost internetu, teplota CPU, top klienti a porty switche jako `sensor.openwrt_admin_*` / `binary_sensor.openwrt_admin_*` (REST API, pro historii a InfluxDB/Grafanu).
- Nové `/api/stats` (JSON). Demo ukazuje všechno s hodinou vymyšlené historie; Wi-Fi klienti v demu mají stálé MAC.
- Legenda mapy: ukázka rychlosti portu (`1G 100M`) byla roztažená přes celou šířku.
- Ověřeno: testy parserů, celý příkaz pro router ve skutečném shellu přes simulovaný SSH server, demo cs + en. Na skutečné síti zatím ne.

## 0.14.2
- Map: every AP or switch plugged into another device (e.g. into the switch) has its own line from it instead of one shared vertical line; lower devices are further left so the lines do not cross.
- Demo: both APs are plugged directly into the switch.
---
- Mapa: každé AP nebo switch zapojené do jiného zařízení (např. do switche) má z něj vlastní čáru místo jedné společné svislé; níže položená zařízení jsou víc vlevo, takže se čáry nekříží.
- Demo: obě AP jsou zapojená přímo do switche.

## 0.14.1
- Map: the group of wired devices under a switch is called "LAN" like under APs (was "Ports").
---
- Mapa: skupina kabelových zařízení pod switchem se jmenuje „LAN“ jako u AP (místo „Porty“).

## 0.14.0
- Managed switches over SNMP (optional `switches`: name, host, community, port): read-only SNMP v2c with standard MIBs (IF-MIB, BRIDGE-MIB, Q-BRIDGE-MIB) – works with Netgear, TP-Link, Cisco SG, Zyxel, HP… No extra library, the SNMP client is built in.
- The switch appears on the map between the router and the APs: uplink by the router's MAC, APs and wired devices placed on its ports with port speed, devices coloured by network. Own page with ports (speed, VLANs untagged/tagged, devices) and MAC table diagnostics; card on the overview and a tab.
- Big switches: the port table lists only connected ports (all ports stay as boxes).
---
- Spravované switche přes SNMP (volitelné `switches`: name, host, community, port): jen čtení přes SNMP v2c se standardními MIB (IF-MIB, BRIDGE-MIB, Q-BRIDGE-MIB) – funguje s Netgear, TP-Link, Cisco SG, Zyxel, HP… Bez další knihovny, SNMP klient je vestavěný.
- Switch je na mapě mezi routerem a AP: uplink podle MAC routeru, AP a kabelová zařízení na jeho portech s rychlostí portu, zařízení obarvená podle sítě. Vlastní stránka s porty (rychlost, VLANy netagované/tagované, zařízení) a diagnostikou tabulky MAC; karta na přehledu a záložka.
- Velké switche: tabulka portů ukazuje jen připojené porty (všechny zůstávají jako políčka).

## 0.13.1
- Ports: only switch ports used in `switch_vlan` are shown – the switch chip often has more ports than the device (UniFi AP LR: 5 chip ports, 1 jack; AR8327: port 6 is a second CPU port). Without `switch_vlan` the switch is unused and the device's own ports are shown (e.g. `eth0`), only those used by the network.
- Map: 1 Gb/s speeds are green.
---
- Porty: zobrazují se jen porty switche použité ve `switch_vlan` – čip switche má často víc portů, než je na krabici (UniFi AP LR: 5 portů čipu, 1 zásuvka; AR8327: port 6 je druhý CPU port). Bez `switch_vlan` se switch nepoužívá a ukážou se porty zařízení (např. `eth0`), jen ty, které síť používá.
- Mapa: rychlost 1 Gb/s je zeleně.

## 0.13.0
- Port speeds: AP and router pages have a new **Ports** panel – every physical port with its state, negotiated speed (1 Gb/s, 100 Mb/s…) and duplex, role (uplink, CPU, LAN, WAN) and the devices on it. Source: `swconfig dev <switch> show` (switch ports) or `ubus call network.device status` (DSA ports, separate network cards).
- Map: the line to each AP shows the speed of its uplink port (e.g. "1G", "100M"), wired devices on AP ports show their port speed. Below 1 Gb/s is orange (often a bad or 4-wire cable).
---
- Rychlost portů: stránka AP i routeru má nový panel **Porty** – každý fyzický port se stavem, vyjednanou rychlostí (1 Gb/s, 100 Mb/s…) a duplexem, rolí (uplink, CPU, LAN, WAN) a zařízeními na něm. Zdroj: `swconfig dev <switch> show` (porty switche) nebo `ubus call network.device status` (porty DSA, samostatné síťové karty).
- Mapa: u čáry ke každému AP je rychlost jeho uplink portu (např. „1G“, „100M“), kabelová zařízení na portech AP mají rychlost svého portu. Pod 1 Gb/s oranžově (často vadný nebo 4žilový kabel).

## 0.12.1
- Blocked Wi-Fi clients are listed (Clients page and AP page, from hostapd `list_bans`) with the remaining time and an **Unblock** button (full access).
- Dark mode: drop-down lists (e.g. Disconnect…) were white.
---
- Zablokovaní Wi-Fi klienti jsou vidět (stránka Klienti a stránka AP, z hostapd `list_bans`) se zbývajícím časem a tlačítkem **Zrušit blokaci** (plný přístup).
- Tmavý režim: rozbalovací seznamy (např. Odpojit…) byly bílé.

## 0.12.0
- New devices: when a device the add-on has never seen joins the network (Wi-Fi, AP port or router ARP), a notification is sent to Home Assistant, optionally also to a `notify.*` service (e.g. the mobile app). The first start takes all present devices as known. New devices have a "new" tag for 24 hours. Options `notify_new_devices`, `notify_service`, `notify_random_mac`.
- Updates overview: every `update_check_hours` (default 12) each device is checked for packages to update; the overview shows the count (tile + cards), the device page lists the packages. A newer OpenWrt release is detected from downloads.openwrt.org.
- Configuration backups: **Back up now** on AP/router pages and an automatic backup every `backup_interval_days` (default 7) via `sysupgrade -b`, stored in `/data/backups` (part of HA backups), the last `backup_keep` (10) kept. Download only with full access (contains Wi-Fi passwords).
- Wi-Fi clients can be disconnected or blocked for 10 min / 1 h / 24 h (on all APs with the same SSID) from the client tables – full access only.
- Settings page: status of notifications, update checks and backups.
---
- Nová zařízení: když se v síti objeví zařízení, které add-on ještě neviděl (Wi-Fi, port AP nebo ARP routeru), pošle upozornění do Home Assistantu, volitelně i do služby `notify.*` (např. mobilní aplikace). První spuštění bere všechna přítomná zařízení jako známá. Nová zařízení mají 24 hodin štítek „nové“. Volby `notify_new_devices`, `notify_service`, `notify_random_mac`.
- Přehled aktualizací: každých `update_check_hours` (výchozí 12) se na každém zařízení zjistí balíčky k aktualizaci; přehled ukazuje počet (dlaždice + karty), stránka zařízení je vypíše. Novější verze OpenWrt se zjišťuje z downloads.openwrt.org.
- Zálohy konfigurace: **Zálohovat teď** na stránce AP/routeru a automatická záloha každých `backup_interval_days` (výchozí 7) přes `sysupgrade -b`, ukládá se do `/data/backups` (součást záloh HA), drží se posledních `backup_keep` (10). Stáhnout jen s plným přístupem (obsahuje hesla Wi-Fi).
- Wi-Fi klienty lze z tabulek klientů odpojit nebo zablokovat na 10 min / 1 h / 24 h (na všech AP se stejným SSID) – jen plný přístup.
- Stránka Nastavení: stav upozornění, kontroly aktualizací a záloh.

## 0.11.0
- Map: wired devices at the router (not on Wi-Fi or AP ports) are split by network – one branch per LAN/VLAN (e.g. "VLAN 100 · dmz") in its color, matched by the router interface whose subnet contains the device IP. Empty networks are hidden.
- Router page: new "Network" column in the device list and the number of active devices per interface.
- The router's ARP entries on WAN and tunnel/VPN interfaces (e.g. the ISP gateway, `wg0`) are no longer treated as clients; WireGuard and other tunnels are left out of the map networks.
- AP page: collapsible "Switch diagnostics" – ports with MAC addresses, which port is the uplink and the CPU, whether the AP sees the router, and the "last seen" memory for this AP.
- Quiet wired devices: the switch forgets a MAC after about 5 minutes without traffic, so a rarely talking device (e.g. a Cisco phone) jumped to the router. The router now pings wired devices with an unknown place once every 4 minutes, so the AP switch learns them again.
- The "last seen" memory is no longer erased when an AP is briefly missing from the configuration (e.g. while being renamed).
---
- Mapa: kabelová zařízení u routeru (mimo Wi-Fi a porty AP) jsou rozdělená podle sítě – každá LAN/VLAN má vlastní větev ve své barvě (např. „VLAN 100 · dmz“), podle rozhraní routeru, do jehož podsítě patří IP zařízení. Prázdné sítě se nezobrazují.
- Stránka routeru: nový sloupec „Síť“ v seznamu zařízení a počet aktivních zařízení u každého rozhraní.
- Záznamy ARP routeru na WAN a tunelových/VPN rozhraních (např. brána poskytovatele, `wg0`) už se neberou jako klienti; WireGuard a jiné tunely nejsou mezi sítěmi na mapě.
- Stránka AP: sbalitelná „Diagnostika switche“ – porty s MAC adresami, který port je uplink a CPU, jestli AP vidí router, a paměť „naposledy viděno“ pro tento AP.
- Tichá kabelová zařízení: switch MAC adresu po zhruba 5 minutách bez provozu zapomene, takže zařízení, které se ozývá jen občas (např. telefon Cisco), přeskakovalo k routeru. Router teď kabelová zařízení s neznámým místem jednou za 4 minuty pingne a switch AP se je znovu naučí.
- Paměť „naposledy viděno“ se už nemaže, když AP na chvíli zmizí z konfigurace (např. při přejmenování).

## 0.10.1
- Fix: since 0.10.0 static DHCP reservations made switched-off devices and Wi-Fi devices that were currently away show up under "LAN / other" on the map. Presence is now decided only by Wi-Fi, switch ports and ARP tables; reservations are used just for names. The router page shows inactive devices in a collapsed "Inactive" section.
---
- Oprava: od 0.10.0 se kvůli statickým rezervacím DHCP ukazovala v „LAN / ostatní“ na mapě i vypnutá zařízení a Wi-Fi zařízení, která zrovna nebyla připojená. O přítomnosti teď rozhoduje jen Wi-Fi, porty switche a ARP tabulky; rezervace slouží jen pro jména. Stránka routeru má neaktivní zařízení ve sbalené sekci „Neaktivní“.

## 0.10.0
- Device names from more sources: `names` in the configuration (manual) → Home Assistant device registry by MAC (ESPHome, Shelly…; `homeassistant_api: true`, option `ha_names`) → DHCP lease → static DHCP reservation on the router. Names show a small tag with their source.
- IPs for devices with a static address from the ARP tables of the router and APs; the router page lists all devices the router knows, marked "static IP".
- Settings page: overview of name sources. New dependency `websockets`.
---
- Jména zařízení z více zdrojů: `names` v konfiguraci (ručně) → registr zařízení Home Assistantu podle MAC (ESPHome, Shelly…; `homeassistant_api: true`, volba `ha_names`) → DHCP → statická rezervace DHCP na routeru. U jména je štítek se zdrojem.
- IP i pro zařízení s pevnou adresou z ARP tabulek routeru a AP; stránka routeru ukazuje všechna zařízení, která router zná, s označením „pevná IP“.
- Stránka Nastavení: přehled zdrojů jmen. Nová závislost `websockets`.

## 0.9.2
- Map: the "Wired" group under APs and the router's "Wired / other" node are now called "LAN" and "LAN / other".
- Last known place of wired devices: when a device disappears from the switch MAC table (e.g. TV switched off), it stays at its AP and port, greyed out with "last seen …", while it has a DHCP lease (otherwise 24 h). Stored in `/data/wired_seen.json`.
---
- Mapa: skupina „Kabel“ pod AP a uzel „Kabel / ostatní“ u routeru se jmenují „LAN“ a „LAN / ostatní“.
- Poslední známé místo kabelových zařízení: když zařízení zmizí z tabulky MAC adres switche (např. vypnutá televize), zůstane u svého AP a portu šedě s „naposledy viděno …“, dokud má DHCP záznam (jinak 24 h). Ukládá se do `/data/wired_seen.json`.

## 0.9.1
- Fix: wired devices on AP ports were not found when the router had the same MAC on several IPs (LAN + VLAN interfaces) – the ARP table is now keyed by IP.
---
- Oprava: kabelová zařízení na portech AP se nenašla, když měl router stejnou MAC na více IP (LAN + VLAN rozhraní) – ARP tabulka se teď ukládá podle IP.

## 0.9.0
- Map: wired devices on AP ports (APs that also work as switches) are shown under that AP in a "Wired" group with the port number; an AP connected through another AP is drawn under it. Source: switch MAC table (`swconfig … get arl_table`), uplink = port with the router's MAC, CPU port = tagged in all `switch_vlan`s.
- Router page: for each DHCP lease shows the AP and port it is wired to.
- Lines to Wi-Fi clients are dotted, wired ones solid.
---
- Mapa: kabelová zařízení na portech AP (AP fungují i jako switch) se ukážou pod tím AP ve skupině „Kabel“ s číslem portu; AP zapojený přes jiný AP se nakreslí pod ním. Zdroj: tabulka MAC adres switche (`swconfig … get arl_table`), uplink = port s MAC routeru, CPU port = tagovaný ve všech `switch_vlan`.
- Stránka routeru: u DHCP klientů je vidět, ke kterému AP a portu jsou připojení kabelem.
- Čáry ke klientům na Wi-Fi jsou tečkované, kabelové plné.

## 0.8.0
- Map: clients as their own nodes (name/MAC + signal, wired devices with IP, tooltip with IP/MAC/band), SSIDs without clients hidden by default (toggle), clients can be switched off.
- Map can be zoomed (mouse wheel around the cursor, + / − / Fit) and panned by dragging; position is kept across automatic refresh.
---
- Mapa: klienti jako samostatné uzly (jméno/MAC + signál, zařízení na kabelu s IP, po najetí IP/MAC/pásmo), SSID bez klientů jsou ve výchozím stavu skrytá (přepínač), klienty jde vypnout.
- Mapu jde přibližovat (kolečko myši kolem kurzoru, + / − / Vše) a posouvat tažením; pozice zůstane i po automatickém obnovení.

## 0.7.2
- Fix: on APs, VLAN interfaces with their own gateway (e.g. `proto dhcp`, or static with `gateway`) were treated as WAN and missing from the map. On APs only interfaces named `wan*` are WAN now.
---
- Oprava: na AP se VLAN rozhraní s vlastní bránou (např. `proto dhcp` nebo statická s `gateway`) brala jako WAN a na mapě chyběla. Na AP je teď WAN jen rozhraní pojmenované `wan*`.

## 0.7.1
- Only defined devices: each device in the list has `type: ap` (default) or `type: router`. `dhcp_router`/`router_name` are deprecated; if `dhcp_router` points to a device from the list, that device becomes the router (no more duplicate router on the map).
- Map: VLAN detection also from `uci show network` (older OpenWrt, `ifname='eth0.30'`), management interface (device IP / `lan`) always untagged LAN, fallback by router interface name. Router shows its VLAN chips; chips no longer overlap the IP.
---
- Jen definovaná zařízení: každé zařízení v seznamu má `type: ap` (výchozí) nebo `type: router`. `dhcp_router`/`router_name` jsou zastaralé; když `dhcp_router` míří na zařízení ze seznamu, stane se routerem to zařízení (na mapě už není router dvakrát).
- Mapa: VLAN se zjišťuje i z `uci show network` (starší OpenWrt, `ifname='eth0.30'`), management rozhraní (IP zařízení / `lan`) je vždy netagovaná LAN, záložně podle názvu rozhraní na routeru. Router má štítky svých VLAN; štítky už nepřekrývají IP.

## 0.7.0
- New **Map** page: network tree Internet → router → APs → SSIDs (+ wired clients). Lines distinguish WAN, untagged LAN, trunk with VLANs (VLAN chips in AP nodes) and Wi-Fi; colours per network (LAN / VLAN ID), legend with interface names. Offline devices shown dashed red. Nodes link to their pages.
- APs now also read `network.interface dump` and `network.device status`; VLAN IDs detected from device names and bridge members (swconfig and DSA).
---
- Nová stránka **Mapa**: strom sítě Internet → router → AP → SSID (+ klienti na kabelu). Spojnice rozlišují WAN, netagovanou LAN, trunk s VLANy (štítky VLAN v uzlu AP) a Wi-Fi; barvy podle sítě (LAN / VLAN ID), legenda s názvy rozhraní. Offline zařízení červeně přerušovaně. Uzly jsou odkazy na své stránky.
- AP nově čtou i `network.interface dump` a `network.device status`; VLAN ID se zjišťuje z názvů zařízení a členů bridge (swconfig i DSA).

## 0.6.0
- The router is a device of its own: tab, overview card and page with system info, interfaces (WAN/LAN/VLANs from `network.interface dump`) and all DHCP leases including wired devices (Wi-Fi clients show their AP/SSID). Reboot and package updates work on the router too. One SSH connection per poll.
- New option `router_name` (default Router).
---
- Router je samostatné zařízení: záložka, karta na přehledu a stránka s informacemi o systému, rozhraními (WAN/LAN/VLANy z `network.interface dump`) a všemi DHCP klienty včetně zařízení na kabelu (u Wi-Fi klientů AP/SSID). Restart a aktualizace balíčků fungují i na routeru. Jedno SSH spojení na jeden sběr dat.
- Nová volba `router_name` (výchozí Router).

## 0.5.0
- Web UI translated: English and Czech, texts in dictionaries `app/i18n/<lang>.json` (a new language = a new file). Language: per-browser choice on the Settings page → `language` option → Home Assistant user's language → browser → English.
- Overview: "AP online" became "devices online" and includes the DHCP router; router status on the Settings page.
- Add-on icon and logo (`icon.png`, `logo.png`).
- Band shown as "2.4 GHz" in English.
---
- Webové rozhraní přeložené: angličtina a čeština, texty ve slovnících `app/i18n/<jazyk>.json` (nový jazyk = nový soubor). Jazyk: volba v prohlížeči na stránce Nastavení → volba `language` → jazyk uživatele Home Assistantu → prohlížeč → angličtina.
- Přehled: z „AP online“ je „zařízení online“ a počítá se i DHCP router; stav routeru na stránce Nastavení.
- Ikona a logo add-onu (`icon.png`, `logo.png`).

## 0.4.0
- Page refresh interval is configurable: `refresh_interval` in the add-on configuration (0 = off) and per browser on the Settings page.
- Default configuration and demo data use example devices (AP-Living, AP-Office, 192.168.1.x) instead of real ones.
- Documentation in English and Czech (DOCS.md, README.md, CHANGELOG.md); configuration options translated (`translations/en.yaml`, `cs.yaml`).
---
- Interval obnovování stránky jde nastavit: `refresh_interval` v konfiguraci add-onu (0 = vypnuto) a pro každý prohlížeč na stránce Nastavení.
- Výchozí konfigurace a demo data používají ukázková zařízení (AP-Living, AP-Office, 192.168.1.x) místo skutečných.
- Dokumentace anglicky a česky (DOCS.md, README.md, CHANGELOG.md), volby konfigurace přeložené (`translations/en.yaml`, `cs.yaml`).

## 0.3.0
- Users and permissions based on the Home Assistant user (Ingress headers): `full_access`, `read_access`, everyone else gets "Access denied". With no roles configured everyone has full access. Without a username from Ingress: read-only. Enforced on the server; actions are logged with the user name. `panel_admin: false`.
- Fix: radio band for APs with the older `hwmode` (11g/11a) is shown as 2.4/5 GHz.
---
- Oprávnění podle uživatele Home Assistantu (hlavičky Ingressu): `full_access`, `read_access`, ostatní „Přístup odepřen“. Bez nastavených rolí má plný přístup každý. Bez jména uživatele z Ingressu jen čtení. Kontrola na serveru, akce se logují se jménem uživatele. `panel_admin: false`.
- Oprava: pásmo rádia u AP se starším `hwmode` (11g/11a) se zobrazuje jako 2,4/5 GHz.

## 0.2.1
- Fix: 0.2.0 did not start, missing dependency `python-multipart`.
---
- Oprava: 0.2.0 nenastartoval, chyběla závislost `python-multipart`.

## 0.2.0
- A tab for each AP in the top bar (online/offline, client count).
- AP page: **Reboot**, **Check for updates**, **Upgrade packages** (`apk`, or `opkg` on older APs); warning when the overlay is almost full.
- New **SSID** page: change name, password, hidden and on/off on several APs at once, with a preview of the `uci` commands; the password is never shown. SSIDs are read from `uci show wireless`, so disabled ones are visible too.
- Actions only from the add-on UI (CSRF protection), one action per AP at a time.
---
- Karta pro každý AP v horní liště (online/offline, počet klientů).
- Stránka AP: **Restart**, **Zkontrolovat aktualizace**, **Upgrade balíčků** (`apk`, na starších AP `opkg`), varování při plném overlay.
- Nová stránka **SSID**: změna názvu, hesla, skrytí a zapnutí na více AP najednou s náhledem příkazů `uci`, heslo se nezobrazuje. SSID se čtou z `uci show wireless`, takže jsou vidět i vypnutá.
- Akce jen z rozhraní add-onu (ochrana proti CSRF), na jednom AP jen jedna akce naráz.

## 0.1.3
- Client band (2.4/5/6 GHz) and negotiated standard (Wi-Fi 4/5/6/7, 802.11a/b/g); filter by band.
---
- U klientů pásmo (2,4/5/6 GHz) a vyjednaný standard (Wi-Fi 4/5/6/7, 802.11a/b/g), filtr podle pásma.

## 0.1.2
- Renamed to OpenWrt-Admin (slug `openwrt_admin`).
---
- Přejmenováno na OpenWrt-Admin (slug `openwrt_admin`).

## 0.1.1
- Dark mode following the Home Assistant theme, otherwise the system setting.
---
- Tmavý režim podle motivu Home Assistantu, jinak podle systému.

## 0.1.0
- First, read-only version: AP overview, radios, SSIDs, clients, AP details, JSON API, client names/IPs from the router's DHCP, SSH key generated by the add-on, Ingress panel, demo mode.
---
- První verze, jen čtení: přehled AP, rádia, SSID, klienti, detail AP, JSON API, jména a IP klientů z DHCP na routeru, SSH klíč generovaný add-onem, panel přes Ingress, demo režim.
