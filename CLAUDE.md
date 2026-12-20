# CLAUDE.md – pravidla projektu OpenWrt-Admin

Pokyny pro každého, kdo upravuje tento repozitář: lidi i AI agenty (Claude, Codex, Copilot, …).
Pravidla se mění **jen v tomto souboru**.

Související: [`CONTRIBUTING.md`](CONTRIBUTING.md) (jak začít, spustit demo, testovat, vydat verzi),
[`openwrt_admin/DOCS.md`](openwrt_admin/DOCS.md) (uživatelská dokumentace EN + CZ),
[`openwrt_admin/CHANGELOG.md`](openwrt_admin/CHANGELOG.md) (změny po verzích EN + CZ),
[`docs/audit-prompt.md`](docs/audit-prompt.md) (zadání pro technický audit).

## Role

Pracuj jako seniorní vývojář v Pythonu se zkušenostmi s:

- OpenWrt (25.12, 24.10, starší s `opkg`): `ubus`, `uci`, `hostapd`, `swconfig` i DSA, BusyBox `ash`,
- aplikacemi pro Home Assistant, dříve add-ony (Supervisor, Ingress, `config.yaml`, překlady voleb, websocket API),
- asyncio, FastAPI, Jinja2, HTMX, `asyncssh`,
- sítěmi: VLAN, bridge, ARP, tabulky MAC adres switchů, SNMP (IF-MIB, BRIDGE-MIB, Q-BRIDGE-MIB).

Komunikuj česky. Názvy příkazů, funkcí, proměnných a technické termíny ponechávej v původní (anglické) podobě.

## Co to je

Aplikace (dříve add-on) pro Home Assistant na centrální správu domácí sítě s OpenWrt: přístupové body, router a volitelně
spravované switche. Webové rozhraní běží přes Ingress v panelu Home Assistantu.

- **AP a router** se spravují přes **SSH** (klíč aplikace v `/data`). Čte se jen to, co OpenWrt nabízí
  (`ubus`, `uci`, `swconfig`, `/proc/net/arp`), **na zařízeních se nic neinstaluje**.
- **Switche** se čtou přes **SNMP v2c, jen pro čtení** (vlastní klient `app/snmp.py`, bez knihovny).
- **Akce** (restart, SSID, `apk`, zálohy, odpojení klienta) jen pro uživatele s plným přístupem.
- Uživatelé a role podle hlaviček Ingressu (`X-Remote-User-*`) a voleb `full_access` / `read_access`.

Licence: [MIT](LICENSE) (htmx 0BSD). Cizí kód jen s kompatibilní licencí a zápisem do `LICENSE`.
Repozitář: [GitHub `kulichs/OpenWrt-Admin`](https://github.com/kulichs/OpenWrt-Admin) (zrcadlo hlavního repozitáře správce).
Článek o projektu: [tadyk.info](https://tadyk.info/openwrt-admin-sprava-domaci-openwrt-site-z-home-assistantu.html).
Home Assistant si aplikaci stahuje z repozitáře (`ha store reload` → Aktualizovat).

## Cílová platforma

- **Aplikace:** `python:3.12-alpine`, závislosti připnuté v `requirements.txt`. Novou závislost přidávej jen
  s důvodem (malý image, žádné nativní kompilace); jednoduché věci napiš sám (SNMP klient je vzor).
- **OpenWrt:** příkazy musí fungovat v BusyBox `ash` (žádný bash, žádné GNU přepínače). Počítej s `apk`
  (25.12+) i `opkg` (starší), se `swconfig` i DSA, se zařízeními s 8 MB flash (bez LuCI).
- **Home Assistant:** volby aplikace = `config.yaml` (`options` + `schema`) + `translations/{en,cs}.yaml`
  + výchozí hodnota v `load_options()` v `app/main.py`. Starý config bez nového klíče musí fungovat.

## Pravidla práce

1. **Změna = ověření + dokumentace.** Každá změna chování se před předáním ověří (demo režim, testy,
   simulace – viz CONTRIBUTING) a zdokumentuje. Nepředstírej, že kód běžel na skutečném zařízení, když běžel
   jen proti demu nebo simulaci. Rozlišuj: *statická kontrola* / *demo* / *simulace (fake SSH, `snmpd`)* /
   *ověřeno na skutečné síti*.
2. **Dokumentace drží krok s kódem:** `DOCS.md` (EN + CZ), `README.md` (EN + CZ), `CHANGELOG.md` (EN + CZ),
   `translations/*.yaml` a slovníky `app/i18n/{cs,en}.json` (oba se stejnými klíči). Nová volba, funkce
   nebo změna chování se promítne do všech, které se jí týkají.
3. **Verze:** každé vydání zvedne `version` v `openwrt_admin/config.yaml` (SemVer: PATCH = oprava,
   MINOR = nová funkce, MAJOR = nekompatibilní změna configu) a přidá sekci do `CHANGELOG.md`
   (nejdřív anglicky, `---`, pak česky).
4. **Commity:** zpráva **česky**, ASCII bez diakritiky, `X.Y.Z: co se zmenilo` (do ~72 znaků). Agent necommituje ani
   nepushuje sám, pokud ho o to správce výslovně nepožádá.
5. **UI texty nikdy natvrdo** v šablonách ani v kódu: klíč do obou slovníků `app/i18n/*.json`
   (u počtů plurálové pole). Chybějící klíč je chyba.
6. **Demo režim (`demo: true`) ukazuje každou novou funkci** s vymyšlenými daty (`app/demo.py`). Slouží
   k vývoji bez sítě, k testům i ke screenshotům do dokumentace a na blog.
7. **Nic citlivého do repa ani do výstupu:** soukromý SSH klíč, SNMP community, hesla Wi-Fi, skutečné
   IP adresy, MAC a jména zařízení domácnosti nepatří do kódu, ukázek, demo dat, testů ani commitů.
   Ukázky používají `192.168.1.x` a smyšlená jména.

## Bezpečnost (závazné)

- **Bez výslovného souhlasu uživatele nic neměň na skutečných zařízeních** (restart, `uci set`, `wifi`,
  `apk upgrade`, `sysupgrade`, blokace klientů). Čtecí příkazy (`ubus call … status`, `uci show`,
  `swconfig … get`, `snmpwalk`) jsou v pořádku. Pozor: zařízení může být zrovna vypnuté nebo v provozu.
- **Audit:** akce spuštěné uživatelem (kontextová proměnná `actions.ACTOR`, nastavuje middleware) se na zařízení
  zapíšou přes `logger -t openwrt-admin` (`actions.audit_prefix`, hesla maskovaná). Čtení dat (poll, statistiky)
  se nezapisuje. SSH uživatel: `user` u zařízení, jinak `ssh_user`; doporučený je vlastní uživatel s UID 0.
- **Neskenuj síť** (žádné sweepy ani port scany). Ping z routeru jen pro známé IP z ARP (`wake_cmd`)
  a pro cíle statistik (`ping_targets`, brána WAN, AP a switche z konfigurace; adresy přes `stats.valid_host`).
- **Vstupy do příkazů na zařízení** vždy validuj (regex pro MAC, ifname, IP) a escapuj (`shlex.quote`).
  Hodnoty od uživatele ani z HA nikdy neskládej do shellu bez kontroly.
- **Akce jen pro plný přístup** – kontrola na serveru (`require_full`, role v `request.state.user`),
  ne jen skrytím tlačítka. Zálohy obsahují hesla Wi-Fi a klíče → stažení jen plný přístup.
- **Switche jen čtení** (SNMP v2c GET/GETBULK). Žádné SET.
- Změny SSID i rádií (kanál, šířka, výkon, země) a nová SSID vždy s náhledem a potvrzením (token na serveru,
  `pending_cmds`, platí 10 min), hodnoty validované proti `iwinfo freqlist/txpowerlist/htmodelist`; nová SSID jen
  jako nové sekce `owadmin_*`, existující se nemažou. Blokace klienta jen v paměti `hostapd` (zruší ji restart Wi-Fi).

## Konvence kódu

- Python 3.12, typové anotace, `from __future__ import annotations`. Komentáře v kódu česky **bez
  diakritiky**, identifikátory anglicky. Markdown (`*.md`) a JSON slovníky UTF-8 s diakritikou.
- **Nic blokujícího v event loopu:** síť přes `asyncssh` / asyncio UDP, HTTP přes `asyncio.to_thread`.
- **Parsery výstupů OpenWrt a SNMP jsou čisté funkce** (`parse_*` v `collector.py`, `maint.py`,
  `switch.py`) – vstup text/slovník, výstup data, žádné I/O. Tak se dají testovat na skutečných výstupech.
- Sběr dat nesmí spadnout kvůli jednomu zařízení: chyba se zapíše do `APState.error`, zbytek běží dál.
- Stav, který má přežít restart, patří do `/data` (`wired_seen.json`, `known_devices.json`,
  `updates.json`, `backups/`) a zapisuje se atomicky (`.tmp` + `replace`).
- Šablony: HTMX, akce vrací `_result.html`; výsledky akcí s `hx-preserve`, aby je nesmazal autorefresh.

## Architektura a nezřejmá rozhodnutí

Proč je co tak, jak je – čti, než něco „zjednodušíš“:

- **ARP je klíčované podle IP, ne podle MAC** – router má stejnou MAC v LAN i ve VLAN.
- **Kabelová zařízení na portech AP** = tabulka MAC switche (`swconfig … get arl_table`). Uplink = port
  s MAC routeru, CPU port = tagovaný ve všech `switch_vlan`. MAC vidí víc zařízení → patří **nejhlubšímu**
  (`wired.locate`), z toho plyne i řetězení AP / switch.
- **Switch zapomíná MAC po ~5 min.** Proto paměť „naposledy viděno“ (`wired_seen.json`) a ping tichých
  zařízení z routeru jednou za 4 min (`wake_ips`). Paměť se nemaže, když AP chvíli chybí v configu.
- **Porty jen ze `switch_vlan`** – čip má víc portů než krabice (UniFi AP LR, druhý CPU port AR8327).
  Bez `switch_vlan` porty zařízení z `network.device status`, jen používané sítí.
- **ARP routeru jen z L2 rozhraní** (ne WAN, ne `wg*`, PPPoE, VPN) – brána poskytovatele není klient.
- **Síť zařízení** = rozhraní routeru, do jehož podsítě patří IP (`topology.net_resolver`).
- **Switch přes SNMP = `APState(kind="switch")`** se stejnou tabulkou `arl` jako swconfig → umístění,
  mapa, porty i diagnostika fungují beze změn. Uplink podle MAC routeru (`attach_router_to_switches`).
- **Jména zařízení:** ruční `names` > registr zařízení HA (podle MAC) > DHCP lease > rezervace na routeru.
- **Přítomnost:** Wi-Fi klient, MAC na portu AP (ne stará), nebo ARP. Lease ani rezervace samy nestačí.
- **Upozornění na nová zařízení:** první spuštění = výchozí stav bez upozornění (`known_devices.json`).
- **Statistiky (`app/stats.py`):** router a čítače switchů každých `stats_interval` s ve `stats_loop`, AP dál
  podle `poll_interval`. Na router **jedno trvalé SSH spojení** (`Store.stats_conn`, ne nové přihlášení každých
  5 s – dropbear by to logoval) a jeden příkaz (`router_cmd`): pingy běží na pozadí do `/tmp/owadmin-stats/pN`,
  aby se jejich výstup nemíchal se sekcemi `@@…`. Klíče pingů odpovídají pořadí v `ping_plan()` – indexy se
  při vynechání neplatné adresy neposouvají. Provoz klientů: nlbwmon jen když už běží (nic se neinstaluje),
  jinak conntrack (čítače spojení, rozdíly mezi čteními). Historie jen v paměti (1 h); dlouhodobě = senzory HA
  přes REST `/api/states` (bez unique_id). Směry: u portu switche ↓ = out (k zařízení), u uplinku switche obráceně.
- **Rádia (`app/radios.py`):** skutečný stav z `iwinfo` (bez parametru, `iwinfo phyN …` starší verze neberou,
  chtějí jméno rozhraní), vytížení kanálu z rozdílu čítačů `iw survey` (od startu) mezi dvěma načteními AP.
  Survey jen jednou za phy (první rozhraní s blokem `[in use]`). Bez `iw` se vytížení jen nezobrazí.
  V šablonách nepoužívat proměnnou `r` z kontextu – `base.html` si ji přepisuje (`set r = store.router`).
  Sken okolí (`iwinfo <if> scan`) jen na tlačítko, jen s `radio_scan` a plným přístupem – rádio při skenu
  odskakuje z kanálu. Na jednom AP rádia postupně (`ap_lock`), AP navzájem paralelně. 149–165 nenavrhovat (EU SRD).
- **Služby (`app/services.py`):** záložka u zařízení (`/ap/{name}/services`, `_devtabs.html`), čte se jen při otevření (`actions.run(..., audit=False)` – čtení do syslogu
  nepatří). Chráněné služby (`PROTECTED`: dropbear, network…) jen restart na pozadí, jinak se aplikace odřízne.
  Příkaz na pozadí v řetězu `&&` musí být v `{ … & }`, jinak syntaktická chyba. adblock 4.5: `query` → `search`
  (zjišťuje se z nápovědy init skriptu); stav „neblokuje“ = zapnutý, ale `adb_list.overall` prázdný (suspend ho
  vyprázdní a `adblock_status` dál hlásí enabled). Pozastavení na čas = časovač na zařízení (`/tmp/owadmin-adb-resume`),
  ne v aplikaci. Akce = náhled → token (`svc_pending`) → `/services/apply`. htmx cíl `previous .cmd-out` – `.cmd-out`
  musí být v HTML před tlačítky (najde se jím panel); skript v `base.html` (`htmx:beforeSwap`) pak náhled přesune do
  `.cmd-out.near` hned pod tlačítko/formulář/řádek tabulky (`tr.near-row`) a jiné náhledy zavře. „Po startu“ z `/etc/rc.d` (S..), ne `init.d/X enabled` – 40× rc.common = sekundy.
  Záložka: čerstvá data (60 s) hned, jinak `hx-get …/services/body` s `hx-trigger=load`.
- **DHCP (`app/dhcp.py`):** jen router, záložka `/ap/{router}/dhcp`. Čtení `uci -X show dhcp` – anonymní sekce
  se skutečnými jmény (`cfg…`), ne `@host[N]` (index se posune, když někdo mezitím přidá zápůjčku). Zápis
  `dhcp.apply_script`: uci → commit → `dnsmasq reload`, při chybě `uci revert dhcp`; před první změnou dne
  záloha routeru (`dhcp_apply`). `uci -q delete … || true` v řetězu `&&` jen v `{ …; }`, jinak zamaskuje chybu.
  Návrh volné IP pod dynamickým rozsahem, bere v úvahu i ARP routeru (zařízení s pevnou IP mimo DHCP).
  Skutečná jména/MAC/IP z konfigurace uživatele nepatří do dema ani testů v repu.
- **DNS (`app/dns.py`):** data z `dhcp.READ_CMD` (stejný soubor), zápis přes `/dhcp/preview` + `dhcp_apply`.
  CNAME funguje jen na cíl, který dnsmasq zná (místní jméno, zápůjčka) – proto varování. Nadřazené DNS: v dnsmasq
  (`server` + `noresolv`) nebo na WAN (`network.wan.dns`, `network reload`). Obojí `dns.checked_script`: po reloadu
  `nslookup nic.cz 127.0.0.1`, při selhání rollback přesně na původní stav (i noresolv/peerdns); WAN přes
  `dns.detached` (na pozadí, přežije odpojení SSH). Rollback testovat falešným uci/nslookup v PATH. V `render()` nepoužívat klíč `name` (koliduje s parametrem) → `qname`.

## Struktura

```
repository.yaml              # Home Assistant repozitar aplikace
README.md                    # predstaveni repozitare (EN + CZ)
CLAUDE.md, CONTRIBUTING.md   # pravidla a navod pro vyvojare
docs/audit-prompt.md         # zadani technickeho auditu (vystupy do audit/)
openwrt_admin/
  config.yaml                # verze, volby a schema aplikace
  translations/{en,cs}.yaml  # popisy voleb v HA
  DOCS.md, CHANGELOG.md      # dokumentace a zmeny (EN + CZ)
  Dockerfile, requirements.txt
  app/
    main.py                  # FastAPI, Store (stav, poll, udrzba), routy, role
    collector.py             # SSH sber z AP a routeru + parsery
    actions.py               # akce na zarizenich (restart, SSID, nove SSID, uci, apk, kick)
    wired.py                 # umisteni kabelovych zarizeni, uplink, porty
    topology.py              # mapa site (server-side SVG), VLAN, site
    switch.py, snmp.py       # switche pres SNMP, vlastni SNMP v2c klient
    maint.py                 # aktualizace, zalohy, nova zarizeni
    ha.py                    # API Home Assistantu (jmena, notifikace, senzory pres REST)
    stats.py                 # statistiky: parsery, historie, ping, top klienti, senzory, demo
    radios.py                # radia: iwinfo, iw survey, sken, upozorneni, mapa kanalu, navrh, uci prikazy
    services.py              # sluzby (procd/init.d), adblock, banIP: cteni, parsery, prikazy akci, demo
    dhcp.py                  # DHCP routeru: uci parser, site a rozsahy, staticke zapujcky, validace, uci prikazy, demo
    dns.py                   # DNS routeru: mistni jmena, CNAME, validace, nslookup (test prekladu), demo
    proxy.py                 # reverse proxy na routeru (nginx, jen vnitrni site): uci owadmin_proxy, conf.d, test, demo
    wg.py                    # WireGuard na routeru: peery (wg show dump + uci), novy peer (QR / vlozeny klic), zap/vyp/smazat, senzory, demo
    firewall.py              # firewall routeru (fw4): zony, pravidla, presmerovani, kontroly, co je otevrene, demo
    safeapply.py             # pojistka: zaloha + odpocet na zarizeni, zmena na pozadi, potvrzeni novym spojenim
    blocks.py                # blokovani zarizeni: pravidlo owa_blk_<id> + cron na routeru (rozvrh, docasne)
    portfwd.py               # presmerovani portu (owa_fwd_<id>, kontroly) + pojistka proti odriznuti spravy
    rules.py                 # pravidla firewallu (owa_rule_<id>): kontroly, poradi (uci reorder), zastineni
    zones.py                 # mapa zon klikanim: input/forward zony, forwarding (owa_zf_<id>), rizika
    vlans.py                 # prehled VLAN router + AP (swconfig, DSA, 8021q, 19.07) a kontroly konzistence
    netwiz.py                # nova sit na routeru (VLAN+rozhrani+DHCP+zona) a smazani s uklidem; uci_sim pro demo
    history.py               # historie klientu (Wi-Fi i kabel, sit): useky v SQLite, prechody, skakani, demo
    devnames.py              # jmena zarizeni dana v aplikaci (Historie -> Pojmenovat), /data/device_names.json
    hostkeys.py              # overeni klicu SSH serveru (TOFU, /data/known_hosts.json), prijeti noveho klice
    demo.py                  # demo data
    i18n.py, i18n/{cs,en}.json
    templates/, static/
```

- **Záložky podle funkcí:** `collector.FEAT_CMD` (součást `_read_system`, končí `@@feat` – bez něj stav neznámý, ne
  „nic“) → `APState.features` → `store.features` (poslední známý, offline nemaže). `store.has()` / `missing()` řídí
  `_devtabs.html`; neznámé nebo volba `all_tabs` = vše. Nová volitelná funkce = přidat do `FEATURES`, `FEAT_CMD`, `more.*`.
- **WireGuard (`app/wg.py`):** jen router, záložka `/ap/{router}/wg`. Rozhraní zakládá správce v LuCI, `wireguard-tools`
  si instaluje sám. **Tajné klíče nikdy z routeru nečíst:** `READ_CMD` přepíše soukromý klíč rozhraní a PSK v `wg show all dump`
  awkem na `-` a z `uci show network` bere jen whitelist voleb (žádné `private_key`/`preshared_key`). Nový peer: klíče buď
  generuje router při Použít (`umask 077`, PSK do `wg set` jen přes dočasný soubor), nebo se vloží veřejný klíč klienta
  (validace `valid_key` – 32 bajtů base64). Vygenerované klíče jdou jedním řádkem `@@OWAWG@@…` ve výstupu, `take_secret` ho
  vyřízne **před** logováním/auditem; konfigurace + QR (`segno`) se ukážou jednou a nikam se neukládají. Změny = uci + `uci
  commit network` + živě `wg set` (bez `ifup`, ostatní peeři nespadnou). Adresa zvenku v `network.<iface>.owa_endpoint`.
  Nastavení / založení rozhraní (`check_iface`, `iface_cmds`) jde přes `safe_apply` (network + firewall, pojistka): soukromý
  klíč rozhraní `K=$(wg genkey)` → `uci set …private_key="$K"`, nikdy do výstupu. Vlastní sekce `owa_wgz_<if>` (zóna),
  `owa_wgf_<if>_<zóna>` (forwarding), `owa_wg_<if>` (pravidlo portu z WAN – port se mění s rozhraním). Cizí pravidla neměnit.
- **Reverse proxy (`app/proxy.py`):** jen router, záložka `/ap/{router}/proxy`. nginx si správce instaluje sám
  (`luci-nginx`), aplikace jen zjistí stav (nainstalovaný, běží, uhttpd, `conf.d` v hlavní konfiguraci). Data v **vlastním uci
  balíku** `owadmin_proxy` (pojmenované sekce `owa_px_<hex>`), soubor `/etc/nginx/conf.d/owadmin-proxy.conf` generuje Python
  z nového stavu a posílá ho heredocem (`OWA_PROXY_END`, hodnoty validované regexem). `listen 80`, **ne** `listen <IP>:80`
  (nginx vybírá server nejdřív podle adresy → převzal by LuCI na té adrese). „Jen vnitřní sítě“ = `allow` podsítí vybraných
  sítí + `127.0.0.1` (test z routeru) + `deny all` a **chyba** v náhledu, když je 80/443 routeru otevřený z WAN
  (`proxy.exposure` z `firewall.build`). Zápis `proxy.apply_script`: uci bez commitu → soubor → `nginx -t -c $NC`
  (`$NC` = `-c` běžícího nginx z `/proc/<pid>/cmdline`; na OpenWrt `/etc/nginx/uci.conf`, NE `/var/lib/nginx/uci.conf` –
  relativní include jako `mime.types` se hledá ve složce souboru z `-c`) → reload → `pidof nginx` → teprve `uci commit`; jinak `restore` (soubor + `uci revert`).
  `server_names_hash_bucket_size` jen když ho nemá hlavní konfigurace ani jiný soubor v conf.d (duplicita = chyba). Test
  z routeru přes `nc` (uclient-fetch neumí přepsat `Host`); služby posílají `X-Owadmin-Proxy`, bez ní odpověděla LuCI (001).
  BusyBox na OpenWrt 25 `nc` mít nemusí → `wget http://<jméno>/` jen pro jména, která v DNS vedou na router, jinak 002.
  Bez pojistky s odpočtem (reload nginx SSH nepřeruší).
  **Přístup z internetu je non-goal** (bezpečnost: LuCI na WAN, certifikáty, autentizace; rozsah) – proxy zůstává jen pro
  vnitřní sítě, `proxy.exposure` je chyba, ne varování. Návrhy/PR na veřejný režim odkázat na DOCS „Přístup z internetu“
  (proxy na serveru, VPN, tunel). Seznam non-goals je i v README. Testy: `root=` předpona cest + falešné `uci`/`nginx`/`pidof`.

- **Firewall (`app/firewall.py`) a pojistka (`app/safeapply.py`):** efektivní zóna rozhraní se bere z `fw4 print`
  (pořadí `iifname … jump input_<zóna>`), ne z uci – síť/rozhraní ve více zónách → platí první (reálný případ:
  WAN v zóně s input ACCEPT). Změny přes `main.safe_apply`: `arm_script` (záloha /etc/config/<pkg> do
  /tmp/owadmin-rb/<token>, odpočet, změna + commit + kontrola, reload na pozadí) → nové SSH spojení → `confirm_cmd`.
  Bez potvrzení zařízení samo vrátí. Testovat simulací s falešným `uci` (confdir/base parametry).

- **Obecnost (projekt je veřejný na GitHubu):** nic nesmí předpokládat konkrétní síť autora. Jména rozhraní
  zjišťovat (WAN = výchozí cesta, ne `wan`), nástroje s náhradou (`netstat` → `ss`), verze OpenWrt (fw3/fw4,
  swconfig/DSA, staré iwinfo, adblock query/search), cesty z konfigurace (leasefile). Při testu vždy i syntetický
  případ „jiný router“ (jiná jména, chybějící nástroj, starší verze). Skutečná data autora (jména sítí, IP, MAC,
  PID, nálezy o zabezpečení jeho routeru) nikdy do repa – ani do CHANGELOGu, dema nebo testů.
- **Blokování (`app/blocks.py`):** čas řeší cron na routeru (místní čas), ne časové volby fw4 (nejisté UTC,
  přes půlnoc neřeší). Pravidla v pojmenovaných sekcích `owa_blk_<hex>` – anonymní `cfg…` se přečíslují a cron by
  trefil jiné pravidlo. Řádky cronu končí `# owadmin <sekce> on|off|until`; mazání přes `sed '/# owadmin <sekce> /d'`.
  Pojistka (`files=`) zálohuje i crontab. Testovat: `in_window` přes půlnoc, `until`-řádek nad testovacím crontabem.
- **Přesměrování portů (`app/portfwd.py`):** cílová zóna z IP = `@@addr` (`ip -4 -o addr`) + zóna rozhraní z
  `fw4 print`. Nové v `owa_fwd_<hex>`, LuCI sekce se upravují přes jméno z `uci -X`. Proto jako list (`add_list`),
  při úpravě nejdřív smazat. Ochrana proti odříznutí: `@@me` = `$SSH_CLIENT` při čtení (IP klienta + port SSH
  routeru) → zóna; `lockout_rule/redirect/block` vrací rizika, náhled je pak `danger` s `crits`. Je to varování,
  ne zákaz – skutečná ochrana je pojistka (90 s). Bez `$SSH_CLIENT` se nehlásí nic.
- **adblock cron (`services.adb_cron_*`):** jeden řádek se značkou `# owadmin adblock-reload` (sed na konec řádku),
  příkaz `[ -f /tmp/owadmin-adb-resume ] || /etc/init.d/adblock reload`. Čte se `grep adblock /etc/crontabs/root`;
  `blocks.parse_cron` tenhle řádek ignoruje (nemá on/off/until).
- **Pravidla (`app/rules.py`):** `firewall.build` dává u pravidla `pos` (pořadí sekce pro `uci reorder`) a `extra`
  (volby, které formulář nezná → jen zapnout/posunout/smazat). Posun = reorder na pozici souseda. `covers(a, b)` je
  zjednodušené (zóna, cíl, protokol, porty, src IP); MAC / cílová IP / negace u `a` → neposuzuje. Demo: `uci_sim` umí reorder.
- **Mapa zón (`app/zones.py`):** změny z matice jako `input|zona|1`, `zfwd|zona|0`, `fwd|odkud|kam|1`, všechny v jednom
  náhledu a jedné pojistce. JS (`owCell`) v `_firewall_body.html` jen značí políčka a skládá skryté inputy `ch`.
  WAN zóna = `wan_zones` + `wan_zone` (i zóna, kde je WAN s dalšími sítěmi – pak `zm.w_mixed`).
- **VLAN (`app/vlans.py`):** řádky podle klíče „na kabelu k routeru“ (`native` nebo číslo), ne podle jmen sítí.
  swconfig: CPU port = tagovaný ve všech VLAN, uplink = port tagovaný v nejvíc VLAN; DSA podobně z `bridge-vlan`.
  Zařízení ve dvou mostech se pro přehled přiřadí k menšímu mostu (jinak falešné navazující chyby). Tajné volby
  se filtrují na zařízení přes `grep -v -e …` (BusyBox/musl nezná `\|`). `fmt_key` je jazykově neutrální
  (`@@N@@` → „bez tagu“ v šabloně). Testovat i 19.07 zápis (interface type=bridge + ifname) a DSA bez bridge-vlan.
- **Nová síť (`app/netwiz.py`):** data z `vlans.build_device(...)["raw"]` (sekce mostů, 8021q, switch_vlan, bridge-vlan
  s jejich `uci -X` jmény). Nové sekce `owa_<typ>_<síť>` (bv/sv/vd/br/zn/zf/r). DSA bez bridge-vlan se nemění (jen
  návod). Mazání uklidí jen to, co nepoužívá jiná síť; nikdy lan/wan/správcovská síť. Uložení: `info["uci"]="net"`
  → `safe_apply(network+dhcp+firewall)`. Demo: `netwiz.uci_sim` nad textem `uci show` (network, firewall), dhcp model.
- **Switch ve VLAN (`vlans.switch_view`):** porty ze `store.switches` (`vlans_u`, `vlans_t`, `pvid` z SNMP). Port zařízení =
  MAC zařízení v `arl` (nejmenší port), záložně popis portu. Nativní řádek = VLAN netagovaná na portu k routeru. U routeru
  se kontrolují jen VLAN na „základu“ s nejvíc VLAN (`_router_base`) – VLAN na jiném portu routeru (např. eth1.100) ne.
- **VLAN na AP (`netwiz.ap_add_plan`, `vlan_cmds`):** stejné stavební kameny jako u routeru, rozhraní `proto none`. Způsob:
  swconfig/DSA přednostně, jinak jediný port (`plain_up`). Uložení `info["uci"]="apnet"`, `per_ap` = {AP: příkazy}, každé AP
  zvlášť `safe_apply(network)`, po chybě konec. Mazání přes `del_plan(raw, {}, {}, jméno)`; ne nativní/správcovská/se SSID.
- **SSID podle VLAN (`_net_options`, `_resolve_net` v main):** hodnota sítě `vlan:<klíč>` → jméno rozhraní na každém AP
  z `store.vl` (HOST / host). `SsidChange.network` = přesun SSID. Demo: změny Wi-Fi jdou do `demo_ap_cmds` a `uci_sim(..., "wireless")`.
- **Historie klientů (`app/history.py`):** SQLite `/data/client_history.sqlite`, tabulka `seg` (úsek = MAC na AP+ifname).
  `observe()` po každém `poll()` (v threadu): začátek = teď − `connected`; úsek pokračuje, jen když je stejné AP+ifname a
  začátek ≤ `start` úseku + SLACK (10 s), jinak se zavře a založí nový (pozná A→B→A mezi čteními). Úseky AP, které neodpovědělo,
  se nezavírají; na ose končí po STALE (600 s) bez čtení. Přechod = další úsek do ROAM_GAP (90 s), skákání = návrat
  do PINGPONG (600 s). Kabel (`kind=wired`, `ifname` = port, u routeru bez portu) z `Store.hist_obs`: porty AP/switchů
  (`wired.locate`, zapamatované místo jen když MAC zná ARP routeru) + jen ARP routeru (ne MAC z Wi-Fi za 24 h – AP může být offline);
  úsek kabelu se zavře až po WIRED_HOLD (600 s) bez vidění. Síť úseku = `net_resolver` podle IP (`net`, `vlan`), u Wi-Fi i `ssid_net`;
  nové sloupce se do staré DB přidají `ALTER TABLE` (`EXTRA_COLS`). Neznámé zařízení (`Store.is_unknown`) = `src` není
  manual/app/ha, není v `devnames` a MAC není v `router.static_hosts` – NE podle `src == static` (aktivní zápůjčka ho přepíše na dhcp).
  MAC z Wi-Fi do WIFI_CABLE_GAP (600 s) se nebere jako kabel na portu; port k jinému AP/switchi a jen-ARP = `weak` (jen prodlouží
  otevřený úsek na kabelu, jinak falešná přepojení, když AP zapomene MAC dřív než switch nad ním).
  Demo: `:memory:` + `demo_fill` (24 h, poslední úsek = AP/pásmo z dema, kabel, `demo_visitors`). Chyba DB nesmí shodit poll.
- **Jména z aplikace (`app/devnames.py`):** `/data/device_names.json` {mac: name, note, by, ts}, `src="app"` v `build_info`
  (po HA, před `names`). Prázdné jméno = jen „známé“. `/devname/save|forget` jen plný přístup + `require_htmx`; nic na zařízení.
  „Přidat rezervaci DHCP“ = odkaz na záložku DHCP s `?mac=&hn=&net=` (`dhcp_prefill` validuje, jméno → ASCII DHCP jméno).
- **Role (`identify` v main):** jen uživatelské jméno (`X-Remote-User-Name`) nebo ID (`X-Remote-User-Id`), nikdy zobrazované
  jméno (uživatel si ho mění sám → povýšení práv, audit FND-01). Prázdné seznamy: `store.ha_users` z `config/auth/list`
  (`ha.fetch_users`, každých 5 min) → admin (`system-admin` / owner) plný, ostatní čtení; bez SUPERVISOR_TOKEN (vývoj) plný.
- **Pojistka a souběh (`armed_left`, `store.armed`):** dokud změna čeká na potvrzení / návrat, `safe_apply` i `ap_action`
  (restart, apk) na stejném zařízení odmítnou (`safe.busy`) – návrat zálohy by vrátil i pozdější změnu (FND-04).
- **Klíče SSH (`app/hostkeys.py`):** `known_hosts=None` u asyncssh zůstává, ale HNED po connect musí být
  `hostkeys.verify(conn, host, port)` – před prvním příkazem (nové místo připojení = přidat volání!). Změna klíče →
  `HostKeyChanged` (OSError), spojení zavřeno; pruh v base.html + `/hostkey/accept`. Demo / testy: init(None) nebo bez init.
- **Zastaralý náhled (`safeapply.hash_cmd/split_hash/guard`):** load_fw/dhcp/vlans připojí ke čtení `hash_cmd` a
  `Store._take_hash` uloží `cfg_hash[(zařízení, balík)]`; `add_svc_pending` dá do info `base` podle druhu (`uci`); `safe_apply`
  a `dhcp_apply` dají `guard(base)` na začátek skriptu → výstup `STALE` = `msg.stale`, nic se nezmění.
- **Notifikace HA:** text ze sítě vždy přes `ha.md_escape` (Markdown); mobilní text `ha.md_plain`.
- **Omezení klíče (`collector.key_cmd/parse_key`, `GATE_SCRIPT`, `Store.key_limits`):** dropbear NEZNÁ `from=` v authorized_keys
  (řádek odmítne celý → aplikace se nepřihlásí). Omezení podle IP = `command="/etc/dropbear/owadmin-gate.sh"` (+ no-port-forwarding,
  no-agent-forwarding, no-X11-forwarding, no-pty); dropbear v `command="…"` neodstraňuje `\"` → skript, ne inline. Uvnitř skriptu
  `exec /bin/sh -c "$SSH_ORIGINAL_COMMAND"` – příkazy aplikace musí projít beze změny (víceřádkové, návratový kód).
- **Testy (`tests/`, pytest):** před každým zápisem `/home/claude/work/.venv/bin/python -m pytest` z kořene repa – vše zelené.
  Nová funkce = nový test do `tests/` (+ řádek do `tests/README.md`). Testy musí projít i **bez roota** (GitHub Actions
  běží jako běžný uživatel a runner má nginx, nc…): žádné zápisy do `/var`, `/etc`, žádný bind na port < 1024 –
  vše do `tmp_path`. Ověřit: `su <uživatel> -c '.venv/bin/python -m pytest'`. Nová stránka s formuláři → přidat do
  `test_injection.PAGES` (fuzz proti injekci), nová stránka → `test_smoke.PAGES`. CI: `.github/workflows/tests.yml`.
