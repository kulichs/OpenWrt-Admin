# OpenWrt-Admin

**[English](#english) · [Česky](#česky)**

---

## English

A Home Assistant app (apps were called *add-ons* before HA 2026.2) to manage OpenWrt access points: AP status (uptime, load, RAM, free overlay space), radios, SSIDs and all connected Wi-Fi clients with names and IPs from the router's DHCP. Reboot APs, update packages and change SSIDs on several APs at once. Nothing is installed on the APs, everything goes over SSH (`ubus`, `uci`).

The web UI is available in English and Czech (see [Languages](#languages)).

Blog post about the app with screenshots (in Czech): [OpenWrt-Admin – správa domácí OpenWrt sítě z Home Assistantu](https://tadyk.info/openwrt-admin-sprava-domaci-openwrt-site-z-home-assistantu.html).

### Installation

**From a Git repository (recommended, Home Assistant offers updates by itself)**

1. **Settings → Apps (Add-ons) → store → ⋮ → Repositories**, add the repository URL, e.g. `https://git.example.com/you/OpenWrt-Admin`.
   - Or in the HA terminal: `ha store add <URL>` (gives a more precise error message).
   - Private repository: `https://user:TOKEN@git.example.com/you/OpenWrt-Admin` (read-only token).
   - Do **not** use *Settings → Marketplace → Add from link*: since HA 2026.11 it only accepts public GitHub/HACS repositories and cannot install apps ("Unable to load GitHub repository").
2. **⋮ → Check for updates**, install **OpenWrt-Admin** (the image is built on your device, a few minutes).
3. Set up the **Configuration** tab (below), **Start**, enable **Show in sidebar**.

**As a local app:** copy the `openwrt_admin` folder to `/addons/` (Samba share or SSH), then **⋮ → Check for updates**, it appears under **Local apps**. Updates: copy again and **Rebuild**.

### Configuration

```yaml
ssh_user: root
poll_interval: 30            # s, 10–600: how often data is collected from the APs
refresh_interval: 30         # s, 0 = off: how often open pages reload (each browser can override it)
language: auto               # auto | en | cs – web UI language (auto = HA user's language)
demo: false                  # true = made-up data, no SSH
full_access:                 # HA usernames with full access (reboot, packages, SSIDs)
  - alice
read_access:                 # HA usernames with read-only access
  - bob
ha_names: true               # device names from Home Assistant (by MAC), e.g. ESPHome
names:                       # own names by MAC, highest priority
  - mac: aa:bb:cc:dd:ee:ff
    name: Boiler-relay
notify_new_devices: true     # notification in HA when a never-seen device joins the network
notify_service: ""           # optional, e.g. notify.mobile_app_phone (also to your phone)
notify_random_mac: true      # false = no notifications for random (private) MACs of phones
new_device_hours: 24         # h, 0 = off: how long a device has the "new" tag
client_history_days: 30      # days, 0 = off: client history (Wi-Fi and wired), roaming, unknown devices (History page)
radio_scan: false            # true = Scan button on the Radios page (neighbouring networks)
all_tabs: false              # true = Proxy and WireGuard tabs even when not installed on the router
update_check_hours: 12       # h, 0 = off: check packages to update and new OpenWrt releases
backup_interval_days: 7      # days, 0 = off: automatic configuration backup of every device
backup_keep: 10              # backups kept per device
aps:                         # all managed devices – the app uses only these
  - name: Router
    host: 192.168.1.1
    type: router             # one router: interfaces, DHCP leases, client names/IPs
  - name: AP-Living
    host: 192.168.1.2
    type: ap                 # default
  - name: AP-Office
    host: 192.168.1.3
    port: 22                 # optional
switches:                    # optional: managed switches read over SNMP (read-only)
  - name: Switch-Core
    host: 192.168.1.5
    community: public        # SNMP v2c read community (default public)
stats: true                  # Statistics page (speeds, ping, top internet users, switch port traffic)
stats_interval: 5            # s, 2–60: how often the router and switch counters are read
ping_targets:                # internet addresses pinged by the router (IP or hostname)
  - name: Cloudflare
    host: 1.1.1.1
  - name: NIC.CZ
    host: nic.cz
ping_devices: true           # also ping the ISP gateway, APs and switches
traffic_source: auto         # auto | nlbwmon | conntrack | off – who uses the internet most
top_clients: 10              # 3–50
ha_sensors: false            # true = statistics as sensor.openwrt_admin_* entities in HA
ha_sensors_interval: 30      # s, 10–600
```

`dhcp_router` and `router_name` from versions up to 0.7.0 still work but are deprecated: if `dhcp_router` is set and no device has `type: router`, the device with the same IP becomes the router (so it is never shown twice); otherwise a router is created from `dhcp_router`. Recommended: remove `dhcp_router` and set `type: router` on the router.

### SSH key

On first start the app generates an `ed25519` key (stored in `/data`, included in HA backups). The public key is shown in the app on the **Settings** page. Add it to every AP and to the router:

```sh
echo 'ssh-ed25519 AAAA… ha-openwrt-admin' >> /etc/dropbear/authorized_keys
chmod 600 /etc/dropbear/authorized_keys
```

`/etc/dropbear/authorized_keys` survives a normal `sysupgrade`; after `sysupgrade -n` add it again or put it in a first-boot script (uci-defaults).

> The key gives root rights on the devices and the app can reboot APs and change their configuration. Anyone with access to the app's `/data` (HA backups) has root on your APs. **Encrypt your HA backups.**

#### Recommended: a dedicated user instead of `root`

So that the device logs show what the app did and what you did yourself, let the app log in as its own user, e.g. `owadmin`, with root rights (UID 0). Nothing is installed; on every AP and the router:

```sh
grep -q '^owadmin:' /etc/passwd || echo 'owadmin:x:0:0:OpenWrt-Admin:/root:/bin/ash' >> /etc/passwd
grep -q '^owadmin:' /etc/shadow || echo 'owadmin:*:0:0:99999:7:::' >> /etc/shadow
```

Then set `ssh_user: owadmin` in the app configuration (or `user: owadmin` for a single device in `aps`). The Settings page shows the commands with your user name.

- The user has no password (`*`), it can only log in with the key.
- OpenWrt's dropbear reads the keys of **every UID 0 user** from `/etc/dropbear/authorized_keys`, so the app key stays there (a `~/.ssh` would be ignored). The same key would therefore still work for `root` too – the benefit is the clear trace in the log, not a technical restriction. A user without root rights would need `sudo` installed on every device and would run every command through it, which this app deliberately avoids.
- `/etc/passwd` and `/etc/shadow` survive a normal `sysupgrade`; after `sysupgrade -n` add the lines again (first-boot script).

#### Who did what (device syslog)

Every action started from the app (reboot, SSID changes, new SSID, radio settings, `apk`, backup, scan, client disconnect/block) is also written to the device syslog, with the tag `openwrt-admin` and the name of the Home Assistant user who started it; passwords are replaced with `********`. Regular data reading (every few seconds) is not logged. On the device:

```sh
logread -e openwrt-admin     # what was done and by which HA user
logread -e dropbear          # logins (with a dedicated user you see "owadmin" instead of "root")
```

#### Device key check (known hosts)

On the first connection the app stores the fingerprint of each device's SSH key in `/data/known_hosts.json` (trust on first use). If the key changes later, the app **refuses the connection before sending any command** (no Wi-Fi password or configuration leaves) and shows a red banner on every page with the old and new fingerprint. After a reinstall or `sysupgrade -n` this is expected: check the fingerprint on the device (`dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key`, line *Fingerprint*) and click **Accept new key** (full access only). Otherwise someone on the network may be impersonating the device.

#### Limit the app key by IP

The app key has root on every device; if it leaked (e.g. from an HA backup) it would work from any computer on the network. **Settings → Limit the app key by IP** shows, for every device, the address the app connects from (`$SSH_CLIENT` on the device – Home Assistant may reach different networks from different interfaces, so there can be several) and whether the key is limited, and gives the commands to run on each device.

OpenWrt's dropbear does **not** support `from="…"` in `authorized_keys` – a line with it is rejected as a whole and the app could no longer log in. The limit is therefore a small script `/etc/dropbear/owadmin-gate.sh` used via `command="…"`: it runs the original command only when the client address is listed in `/etc/dropbear/owadmin-allow`, otherwise it logs `app key used from … - refused` (`logread -e openwrt-admin`) and exits. The key line also gets `no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty` (the app needs none of it). `/etc/dropbear/` is added to `/etc/sysupgrade.conf` so it survives an upgrade. Your own key and password are not affected. Home Assistant needs a fixed IP; the Settings page also shows the command to undo the limit.

### What it can do

| Action | Where | Command on the AP |
|---|---|---|
| Reboot | AP or router page | `reboot` |
| Check for updates | AP page | `apk update && apk list --upgradable` (older APs: `opkg`) |
| Upgrade packages | AP page | `apk upgrade` (older APs: `opkg upgrade …`) |
| SSID name, password, hidden, on/off | SSID page | `uci set wireless.<section>.… && uci commit wireless && wifi reload` |
| New SSID on selected radios | SSID page → Add a new SSID | `uci set wireless.owadmin_<ssid>_<radio>=wifi-iface` + device, mode, ssid, network, encryption, key → commit, `wifi reload` |
| Channel, width, power, country of radios | Radios page → Edit radios | `uci set wireless.<radio>.channel/htmode/txpower/country` → commit, `wifi reload` |
| Back up configuration | AP or router page | `sysupgrade -b /tmp/…` (archive transferred over SSH, then deleted on the device) |
| Disconnect / block a Wi-Fi client | client tables (AP page, Clients) | `ubus call hostapd.<if> del_client '{"addr":…,"deauth":true,"ban_time":…}'` |
| Start / stop / restart / enable / disable a service | device page → Services | `/etc/init.d/<service> …` (`dropbear`, `network`, `rpcd`, `log`: restart only, in the background) |
| Pause / resume adblock, reload lists | router page → Services → adblock | `/etc/init.d/adblock suspend` / `resume` / `reload`; timed pause: timer on the device (`/tmp/owadmin-adb-resume`) |
| Unblock / block a domain (adblock) | router page → Services → adblock | line in `/etc/adblock/adblock.allowlist` / `adblock.blocklist`, then `adblock reload` |
| Unblock / block an IP or network (banIP) | router page → Services → banIP | line in `/etc/banip/banip.allowlist` / `banip.blocklist`, then `banip reload` (only when enabled) |
| Static DHCP lease: add / edit / delete | router page → DHCP | `uci add dhcp host` / `uci set dhcp.<cfg…>.name/mac/ip/dns` / `uci delete dhcp.<cfg…>` → `uci commit dhcp`, `dnsmasq reload` (`uci revert` on error) |
| DHCP range, lease time, on/off | router page → DHCP | `uci set dhcp.<net>.start/limit/leasetime/ignore` → commit, `dnsmasq reload` |
| Local name / alias: add / edit / delete | router page → DNS | `uci add dhcp domain` / `uci add dhcp cname`, `uci set …`, `uci delete …` → `uci commit dhcp`, `dnsmasq reload` |
| Upstream DNS / forwarded domain in dnsmasq | router page → DNS | `uci add_list dhcp.<cfg…>.server=…`, `noresolv=1` → commit, `dnsmasq reload`, check `nslookup nic.cz 127.0.0.1`, rollback on failure |
| Upstream DNS on WAN | router page → DNS (red section) | `uci add_list network.wan.dns=…` (`peerdns=0`) → commit, `network reload` in the background, check, rollback on failure |
| Reverse proxy service: add / edit / on-off / delete | router page → Proxy | `uci set owadmin_proxy.owa_px_<id>.…` → new `/etc/nginx/conf.d/owadmin-proxy.conf`, `nginx -t`, `nginx reload`, then `uci commit` (restore on error) |
| Turn a firewall rule / port forward on or off | router page → Firewall | `uci set firewall.<cfg…>.enabled=0` / delete → commit, `fw4 check`, `firewall reload` – with the safety net (rollback after 90 s without confirmation) |
| Block a device (now for / until / schedule / permanently), unblock | router page → Firewall → Blocked devices, "⛔ internet" at a client | `uci set firewall.owa_blk_<id>=rule …` (src_mac, REJECT to WAN), cron lines in `/etc/crontabs/root`, `cron restart`, `firewall reload` – with the safety net |

- **Adding an SSID:** name, password (8–63 characters), encryption WPA2 (`psk2`), WPA2/WPA3 (`sae-mixed`) or WPA3 (`sae`; both SAE variants also set `ieee80211w`), network (interface on the AP, e.g. `lan` or a VLAN network) and hidden; tick the radios (AP + band). The network must exist on each selected AP and the same SSID must not already be on that radio. WPA3 needs wpad with SAE (wpad-basic-mbedtls and newer).
- Editing SSIDs changes **existing** SSIDs (`wifi-iface` sections). Tick the APs/radios (bands) the change applies to. A preview of the `uci` commands is shown first; the change is written only after confirming. The password is never shown.
- Reboot and upgrade ask for confirmation.
- **Upgrading packages** is generally discouraged on OpenWrt: new versions go to the overlay and small APs (8 MB flash) may run out of space. For bigger changes build a new image and `sysupgrade`.

### Managed switches (SNMP)

Managed switches (Netgear GS7xxT, TP-Link, Cisco SG, Zyxel, HP…) can be added under `switches`. They are read over **SNMP v2c, read-only** – nothing is changed on the switch and nothing is installed. Standard MIBs are used, so any switch with SNMP works:

| Data | MIB / OID |
|---|---|
| model, firmware, uptime | SNMPv2-MIB `system` |
| ports: state, speed, duplex, name, description | IF-MIB `ifOperStatus`, `ifHighSpeed`, `ifName`, `ifAlias`; EtherLike-MIB |
| MAC addresses on ports (per VLAN) | Q-BRIDGE-MIB `dot1qTpFdbPort` (fallback BRIDGE-MIB `dot1dTpFdbPort`) |
| VLANs on ports (untagged / tagged) | Q-BRIDGE-MIB `dot1qVlanStaticEgressPorts`, `…UntaggedPorts` |

- **Map:** the switch is a node of its own. Its uplink is the port where the router's MAC is seen; APs plugged into it are drawn under it, each with its own line (with the port speed), wired devices on its ports are shown in a **LAN** group, coloured by their network (LAN, IoT, DMZ…). Devices behind an AP stay under that AP (the deepest device that sees a MAC locally wins).
- **Switch page:** system info, the **Ports** panel (all ports as boxes; the table lists connected ports with speed, VLANs `U:`/`T:` and devices) and the switch diagnostics (MAC table by port).
- **Setting up SNMP on the switch** (Netgear GS724Tv4: System → SNMP → SNMP V1/V2 → Community Configuration): Management Station IP = Home Assistant address (or the LAN, e.g. `192.168.1.0` / `255.255.255.0`), Community String = your community, Access Mode **Read Only**, Status **Enable**, then **Add** (not Apply).
- Test from any Linux machine: `snmpwalk -v2c -c <community> <switch> 1.3.6.1.2.1.17.7.1.2.2.1.2`.
- LLDP is not needed – the MAC table is enough.

### Ports and link speed

AP and router pages have a **Ports** panel: every physical port with its state, negotiated speed and duplex, its role and the devices plugged into it (from the switch MAC table).

- **swconfig** devices (switch chips such as Atheros/Qualcomm AR8xxx, MediaTek): ports of the switch from `swconfig dev <switch> show` (`link: port:N link:up speed:1000baseT full-duplex`). The CPU port is the AP itself, the uplink is the port towards the router. Only ports used in `switch_vlan` are shown (the chip often has more ports than the device has jacks); without `switch_vlan` the switch is unused and the device ports below are shown.
- **DSA** devices and devices without a switch (e.g. UniFi AP with one `eth0`, a router with two network cards): physical devices (`lan1`, `wan`, `eth0`…) from `ubus call network.device status` (`speed: "1000F"`). Only devices the network uses (bridge members, interface devices, `wan*`) are shown. Without a switch the only connected port counts as the uplink.
- Colours: green 1 Gb/s and more, orange 100 Mb/s, red 10 Mb/s, dashed = disconnected; half-duplex is flagged. **100 Mb/s instead of 1 Gb/s** usually means a damaged or 4-wire cable, or a device that cannot do more.
- On the **map** the line to each AP is labelled with the speed of its uplink port, and wired devices on AP ports show their port speed (green 1 Gb/s, orange below).

### Radios and channels

The **Radios** page lists every radio of every AP in one table and checks the settings:

| Column | Source |
|---|---|
| channel (and frequency), width, transmit power, noise, chip | `iwinfo` – the real values; with channel `auto` the channel the radio actually uses, power after hardware limits |
| configured channel and power | `uci`/`network.wireless status` (shown next to the real value when they differ) |
| channel utilisation now, average and chart of the last hour | `iw dev <if> survey dump` – `channel busy time` / `channel active time` between two AP readings (every `poll_interval`) |

- **Warnings and tips:** two of your APs on the same or overlapping channel, 2.4 GHz outside channels 1/6/11, 40 MHz on 2.4 GHz, 5 GHz only 20 MHz wide, channel `auto`, DFS channel (52–144), channel busy over 50 %, high noise, 2.4 GHz transmitting stronger than 5 GHz on the same AP (phones then stick to 2.4 GHz), different or missing country.
- **Channel map** for each band: which channels every AP occupies with its width; channels 1/6/11 and DFS channels are highlighted.
- The AP page shows the real channel, width, power and channel utilisation in its radio table.
- With `ha_sensors` each radio also gets `sensor.openwrt_admin_<ap>_<radio>_channel_utilization` (%).
- **Neighbour scan** (option `radio_scan`, off by default, full access only): **Scan** button for each radio or for all of them. It runs `iwinfo <if> scan`; the radio hops between channels for a few seconds, so connected clients may notice a short drop. Results stay in memory until the app restarts:
  - a list of neighbouring networks per radio (SSID, BSSID, channel, width incl. secondary channel, signal, encryption); your own APs are recognised by BSSID (from `iwinfo`) or SSID and marked,
  - channel occupancy bars under the channel map (number of foreign networks per channel, height by signal strength),
  - warnings: strong foreign networks (≥ −70 dBm) on your channel and a less busy channel suggestion (2.4 GHz: 1/6/11; 5 GHz: blocks within 36–48 for your width – DFS and 149–165, which the EU allows only at low power, are not suggested).
- **Edit radios** (full access): one form for all radios – channel (allowed channels from `iwinfo freqlist`, DFS marked, `auto`), width (from `iwinfo htmodelist`; older iwinfo returns nothing, then by the radio family: an 802.11n radio never gets VHT80), power (`iwinfo txpowerlist` or `auto`) and the country for all radios. Only values that differ from the current settings are changed. **Preview changes** shows the `uci` commands per AP, **Apply** writes them (`uci commit wireless && wifi reload`, on error `uci revert wireless`). Clients disconnect for a few seconds; a DFS channel stays silent for about a minute.
- **Propose settings** pre-fills the form: your APs on different channels (radios with the most clients choose first), away from channels busy with neighbours according to the last scan (2.4 GHz 1/6/11, 5 GHz 36–48; with *allow DFS channels* also 52–144), width 20 MHz on 2.4 GHz and as wide as the radio can (max. 80 MHz) on 5 GHz, power: 5 GHz the highest allowed, 2.4 GHz 3 dB lower. Every change has a reason. Nothing is written until you preview and apply. Without a scan the proposal only separates your own APs.

### Services, adblock and banIP

The **Services** tab on each device page (router and AP: Overview | Services) lists the services of that device (`ubus call service list`, start on boot from the `S..` links in `/etc/rc.d`): running, finished (one-shot scripts such as adblock with exit code 0), stopped, failed (exit code ≠ 0 while enabled on boot), no process (init scripts without a procd service, e.g. `firewall`), and whether it starts on boot. Scripts that only set something up at boot (`boot`, `sysctl`, `led`…) are hidden. The status is read when the tab opens (kept for 60 s, re-read after every action) – read only, nothing is written to the device log.

With full access: start, stop, restart, start on boot / don't start. Every action shows the command first and runs after **Apply**. `dropbear`, `network`, `rpcd`, `log`, `ubus`, `system` can only be restarted, and the restart runs in the background after 2 s – without them the app could not reach the device.

**adblock** (if `/etc/init.d/adblock` exists): state, blocked domains, lists, last run and DNS backend.
- **Not blocking** = adblock is enabled but the blocklist (`adb_list.overall`) is empty – typically paused from LuCI/CLI and forgotten, or the lists were not downloaded after the router booted. Use **Resume blocking** or **Reload lists**.
- When it is not blocking, the panel shows **why**: the recent adblock messages from `logread` (errors highlighted), and a known cause – **`/usr/bin/sort` is BusyBox instead of GNU sort** (`coreutils-sort`). adblock 4.5 calls `sort` with GNU options; BusyBox rejects them and every list fails with `preparation of '…' failed, rc: 2` (downloading works). This typically happens after a busybox upgrade overwrites the link. Fix on the router: `ln -sf /usr/libexec/sort-coreutils /usr/bin/sort` (or `apk add coreutils-sort` when it is missing), then **Reload lists**. The app reads only; it does not change this itself.
- **Pause** for 15 min, 1 h, 4 h or until resumed. A timed pause is resumed by a timer on the router (a background `sleep` checking `/tmp/owadmin-adb-resume`), so it works even if Home Assistant restarts meanwhile; a router reboot cancels the pause (adblock starts normally). The page shows when blocking resumes and warns if the time has passed and adblock is still paused.
- **Why is it blocked?** runs `/etc/init.d/adblock search <domain>` (`query` on older versions – detected automatically): the active list and the backups of the individual lists (which list contains the domain). Allowed for read-only users too.
- **Unblock (allow) / Block** adds the domain to `/etc/adblock/adblock.allowlist` / `adblock.blocklist` (and removes it from the other list), then `adblock reload` (tens of seconds). The allowlist matches exactly – `ads.example.com` does not allow `x.ads.example.com`. The lists below can be edited with ✕.
- **List refresh** – schedule a regular reload of the lists (time + days, default 04:30 daily). It is one line in the router's crontab tagged `# owadmin adblock-reload` (a new schedule replaces it, ✕ removes it); it runs `/etc/init.d/adblock reload` only when adblock is not paused from the app, and works without Home Assistant. Other crontab lines with adblock (LuCI timer, by hand) are shown as *set elsewhere*. The app enables and starts cron if needed.

**banIP** (if `/etc/init.d/banip` exists): state (disabled / running / not running), set elements, lists. **Why is it blocked?** runs `/etc/init.d/banip search <IP>` and shows the set (e.g. `blocklistv4`, `cinsscorev4`). **Unblock / Block** works with `/etc/banip/banip.allowlist` / `banip.blocklist` (IPv4/IPv6 address or CIDR network); the sets are reloaded only when banIP is enabled. banIP itself (feeds, countries, interfaces) is configured in LuCI.

### DHCP (router)

The **DHCP** tab on the router page (Overview | Services | DHCP) works with dnsmasq on the router (`/etc/config/dhcp`):

- **Networks and ranges** – for every network with DHCP: subnet, router address, dynamic range (network address + `start` … + `start` + `limit` − 1, as in LuCI), lease time and usage: static leases inside the range, dynamic leases, free addresses. With full access: edit start, count, lease time, turn DHCP on/off. Networks with a static address and no DHCP section are listed as "No DHCP" with an option to enable it. A warning appears when 5 or fewer addresses are free.
- **Static leases** (`dhcp.@host`) – name, MAC, IP, network, "name in DNS" (`dns=1`), online state; search. Add / edit / delete. The suggested IP for a new lease is the first free address **below** the dynamic range (not used by another reservation, lease, ARP entry or local name), so the range stays free for other devices.
  - Errors stop the change: invalid name (letters, digits, hyphen), MAC or IP, IP outside the router networks, network/broadcast/router address, IP or MAC already in another reservation.
  - Warnings are shown in the preview: the IP is currently leased to another device, lies inside the dynamic range, is used by a local name, or the network has no DHCP.
- **Current leases** (`/tmp/dhcp.leases`) with the remaining time; **Make static** fills the add form with the name, MAC and current IP.

Every change: preview of the `uci` commands → **Apply** → `uci commit dhcp` and `/etc/init.d/dnsmasq reload` (DNS and DHCP keep running); on error `uci revert dhcp`. Before the first change of the day the app makes a configuration backup of the router (as the Backup button does). Anonymous sections are read with `uci -X` (names like `cfg0a1b2c`), so an edit targets the right lease even if another one was added in the meantime. A new static IP applies once the device renews its lease. IPv6 (odhcpd) is not changed.

The tab also warns about an unmerged `/etc/config/dhcp.apk-new` (or `dhcp-opkg`) – the default configuration left after a package upgrade; compare it with `diff -u` and delete it. Other such files (luci, uhttpd…) are listed in one collapsed line – they are harmless, apk never overwrites your modified configuration.

### DNS (router)

The **DNS** tab on the router page (Overview | Services | DHCP | DNS) works with the same dnsmasq configuration (`/etc/config/dhcp`):

- **Lookup test** – runs `nslookup <name> 127.0.0.1` on the router, i.e. asks dnsmasq exactly like clients do. It shows the address(es), the alias chain (alias → target → IP), **blocked** when the answer is `0.0.0.0` (adblock) and **NXDOMAIN** when the name does not exist; the raw output is in a collapsible line. Read only, available to read-only users.
- **Local names** (`dhcp.@domain`, "Hostnames" in LuCI) – name → IPv4/IPv6 address; add, edit, delete, search. A bare name (`grafana`) also resolves as `grafana.<local domain>`; a name in your own domain (`server.home`) or a public domain pointed to an internal address at home (split DNS, e.g. your web server in the DMZ) works too. Errors: invalid name or address, the same name with the same address twice, a name that is already an alias. Warnings: the name already has another address (it will have two), the address is outside the router networks.
- **Aliases** (`dhcp.@cname`) – alias → target name; add, edit, delete. dnsmasq answers an alias only when it knows the target itself (local name, static or current lease) – otherwise the preview warns and the list shows "?".
- **Upstream servers** – the panel shows which servers are used now (from WAN via `resolv.conf.auto`, or from dnsmasq when `noresolv` is set). Two ways to change them:
  - **Servers in dnsmasq (recommended)** – the dnsmasq `server` list with `noresolv=1`; it takes precedence over the WAN servers and changes with a dnsmasq reload only, without an internet outage. An empty field goes back to the WAN servers. Presets: CZ.NIC ODVR, Cloudflare, Quad9, Google. **Forwarded domains** (`server=/domain/ip`, e.g. a company domain behind a VPN) are added and removed here too.
  - **Servers on the WAN interface** (red section) – `network.wan.dns` (and `peerdns=0` for DHCP/PPPoE WAN); a network reload, so the internet may drop for a few seconds. The script runs in the background on the router, so a dropped SSH session cannot interrupt it halfway. While dnsmasq has its own servers, the WAN servers are not used (the preview warns).
  - Safety: before saving, the router asks each new server (`nslookup nic.cz <server>`) – non-answering servers are flagged, and if none answers the change is refused. After saving, the router resolves `nic.cz` through itself (several attempts); if that fails, it restores the previous settings (servers, `noresolv`, `peerdns`) on its own. Servers with their own port (`127.0.0.1#5053`, a local DoH/DoT proxy) are not tested in advance.
- **DNS settings** (read only) – local domain, how many static leases put their name into DNS (`dns=1`), rebind protection and its exceptions.

Changes work exactly like DHCP: preview → **Apply** → `uci commit dhcp` + `/etc/init.d/dnsmasq reload`, `uci revert dhcp` on error, a configuration backup before the first change of the day, a syslog entry with the HA user. Clients may cache an old answer for a while; the lookup test shows the router's answer immediately.

### Reverse proxy (router, internal networks only)

The **Proxy** tab on the router page (Overview | Services | DHCP | DNS | Proxy | Firewall) turns names into services in your LAN without typing a port: `http://jellyfin.docker.lan` → `192.168.1.10:8096`. It runs **nginx on the router** and is meant **only for internal networks** – there are no certificates and nothing is published to the internet.

**Preparing the router (once, by hand).** The app never installs anything on devices. nginx has to replace uhttpd, because only one server can listen on port 80; LuCI then runs through nginx at the same address and OpenWrt-Admin is not affected (it talks to the router over SSH):

```sh
apk update
apk add luci-nginx          # or luci-ssl-nginx for LuCI over HTTPS (self-signed)
/etc/init.d/uhttpd disable; /etc/init.d/uhttpd stop
/etc/init.d/nginx enable;  /etc/init.d/nginx restart
```

The tab shows whether nginx is installed and running, whether uhttpd still runs, and whether the main nginx configuration includes `conf.d/*.conf` (it does on OpenWrt with UCI, the default).

**Services:** name, target IP and port, WebSocket on/off (Home Assistant, Portainer, Node-RED…), **access from networks** (tick e.g. `lan` and `host`; IoT can stay out) and optionally **DNS name** – makes the name point to the router's address in the first selected network (adds it, or redirects an existing record that points elsewhere, e.g. to NPM on a server; the preview says so). The DNS column shows ✔ only when the name points to the router, **→ IP** with a **DNS → router** button when it bypasses the proxy. Edit, enable/disable, delete (also deletes the DNS name if it points to the router). **Test from the router** asks the router itself for every name (in parallel, a few seconds): via BusyBox `nc` to `127.0.0.1:80` with a `Host` header, or – without `nc` – via `wget http://<name>/` when the name points to the router in DNS. Results: responds / no response / nginx runs but the service does not (502) / **not in nginx** (LuCI answered – proxied services send the header `X-Owadmin-Proxy`) / cannot test. Read only, available to read-only users.

**Outdated file:** the nginx file is rewritten only on a change. The State panel compares the file on the router with what the app would generate now (fingerprint) – after an app update or a hand edit it shows a warning with **Regenerate** (preview → Apply, no uci change).

**Internal only, how:**
- every service has `allow <subnet>` for the selected networks (+ `127.0.0.1` for the test) and `deny all` – everyone else gets 403;
- nginx listens on `80` like LuCI, not on `<LAN IP>:80` – a server bound to a specific address would take over that address and `http://<router>/` would show a proxied service instead of LuCI;
- the app checks the firewall: if port 80/443 of the router is open or allowed from the internet (or the WAN zone accepts input), adding or enabling a service is **refused** until it is fixed on the Firewall tab.

**Saving:** if the main nginx configuration does not set `server_names_hash_bucket_size`, the generated file sets it (64, or 128 for long names). The services live in `/etc/config/owadmin_proxy` (sections `owa_px_<id>`), the app generates `/etc/nginx/conf.d/owadmin-proxy.conf` (do not edit by hand – it is rewritten). Preview → **Apply**: uci changes (not committed yet) → new file → `nginx -t` → `nginx reload` → if nginx runs, `uci commit` (and `dnsmasq reload` for a DNS name). If the test fails or nginx stops, the original file and uci are restored. The file is added to `/etc/sysupgrade.conf`. A configuration backup before the first change of the day, a syslog entry with the HA user.

**Home Assistant behind the proxy** needs `http: use_x_forwarded_for: true` and `trusted_proxies: [<router IP>]` in `configuration.yaml`, otherwise it answers 400.

#### Access from the internet (not supported on purpose)

The router proxy stays internal. Publishing services from the router would need a public DNS name (DDNS), certificates (Let's Encrypt, HTTP-01 or DNS-01), HTTPS-only server blocks, a firewall rule opening 80/443, **LuCI separated from the WAN** (otherwise the router login page is the default site on the internet), authentication in front of the services and rate limiting – and every mistake exposes the router itself. That is out of scope; the app instead refuses to save a service while router port 80/443 is reachable from the internet.

Recommended ways:
- **A proxy on a server** – Nginx Proxy Manager, Caddy or Traefik with a port forward of 80/443 from the router and automatic Let's Encrypt certificates. The router stays closed.
- **No open ports** – WireGuard on OpenWrt (the internal names such as `jellyfin.docker.lan` then work from outside too), Tailscale, or Cloudflare Tunnel.
- **Both together** – public names on the server proxy, internal names on the router proxy, and split DNS on the **DNS** tab so that the public name resolves to the internal address at home.

### WireGuard (router)
Tab *WireGuard* on the router. Needs an existing WireGuard interface (`proto wireguard`, created in LuCI) and `wireguard-tools` on the router – the app installs nothing.

- **Overview:** per interface address, port, router public key, connected peers; per peer IP, state (*connected* = handshake within 3 minutes, *not connected*, *disabled*), latest handshake, endpoint and traffic. A warning when the UDP port is not allowed from the WAN.
- **New peer** – two options:
  - *Generate on the router (QR)* – on Apply the router runs `wg genkey`/`wg pubkey`/`wg genpsk`; the client configuration and its QR code are shown **once** (scan with the WireGuard app or download the `.conf`). The private key is not stored by the router or the app; closing the window loses it (just create a new peer).
  - *Paste the client's public key* – for a client that makes its own keys (desktop app, another router). The result shows the configuration with a placeholder for the client's private key and the PSK.
  - IP = first free address in the interface network; tunnel *home networks only* (WireGuard network + router internal networks) or *all traffic* (`0.0.0.0/0, ::/0`); *DNS via the router* adds the router's WireGuard IP as DNS. *Address from outside* (public IP or DDNS name) is saved with the interface (`owa_endpoint`) for the next peers.
- **Enable / disable / delete:** uci + `uci commit network`, applied at once with `wg set` – no `ifup`, other peers stay connected.
- **Interface settings** (full access): address, port, address from outside; firewall zone (*lan* or own *vpn*) when the interface has none; open the port from the WAN. Changing the address or port restarts the interface (`ifup`). The app's own WAN rule (`owa_wg_<iface>`) follows a port change; a rule or forward created elsewhere must be changed by hand (the preview names it).
- **New interface:** name, address (a free `10.x.0.1/24` is suggested), port, zone *lan* (VPN clients like LAN devices) or own zone *vpn* (input to the router, forwarding to lan and internet), optional WAN rule. The router generates its private key itself. Interface changes are saved with the safeguard (revert if the app cannot reconnect).
- **Not installed:** the tab shows `apk update && apk add luci-proto-wireguard` (pulls `wireguard-tools` and `kmod-wireguard`).
- **HA sensors** (`ha_sensors: true`): `sensor.openwrt_admin_wg_<iface>_connected`, `binary_sensor.openwrt_admin_wg_<iface>_<peer>`.
- **Secrets:** the interface private key and PSKs are removed already on the router when reading; they are never shown, logged or stored by the app.

### Firewall (router)

The **Firewall** tab on the router page reads fw4 (on fw3 – OpenWrt 21.02 and older – it shows a limited read-only overview): `uci show firewall`, the real zone order per interface from `fw4 print` (which zone gets traffic from an interface first) the listening services from `netstat` (or `ss`) and the WAN interface from the default route (`ip route`), so it works whatever the WAN interface is called.

- **Checks** at the top: the WAN interface in a zone with input ACCEPT (the router is reachable from the internet except for what a rule blocks – the open services are listed), the WAN zone with forward ACCEPT, a network or an interface in several zones (only the first one applies, the rules of the others do not), WAN without masquerading, old fw3 includes (`/etc/firewall.user`) that fw4 ignores.
- **Open from the internet** – port forwards (`redirect` from WAN), ACCEPT rules from WAN and services on the router with their state: open (nothing blocks them), allowed by a rule, blocked by a rule, port forwarded elsewhere (DNAT goes first), closed by the zone policy. The full list of listening services is in a collapsible section.
- **Zone map** – rows = from, columns = to; the "router" column is input to the router itself (zone input policy), the other columns are forwardings between zones, the diagonal is the forward policy inside the zone. "+ N rules" = exceptions for specific ports or addresses.
  - With full access the map can be **edited by clicking**: a click switches a cell (changed cells are dashed, "Undo" returns them) and "Preview changes" saves all of them at once with the safety net. The router column sets the zone's input to ACCEPT/REJECT, the diagonal its forward policy, the other cells add a `forwarding` section (named `owa_zf_<id>`; a disabled one for the same pair is just turned on) or delete the enabled ones. Rules keep precedence; a forwarding is one-way (replies always pass).
  - Red in the preview: opening the router, another zone or the zone itself to traffic from the internet, and closing input from the zone the app connects from when no rule allows its SSH port. Warnings: a whole zone gets access to another one, a zone loses internet access, closing input without rules for DHCP/DNS, rule exceptions that still apply, a zone mixing WAN and other networks (the change applies to all of them), a zone with no interface.
- **Port forwards** and **rules** in configuration order (first match wins) – zones, protocol, ports, source IP/MAC, time conditions; rules that drop traffic of specific devices are tagged "block". Custom files in `/etc/nftables.d/` are only listed.

With full access, existing rules and port forwards can be **turned on and off** (turning on a port forward warns that it opens a port).

**Port forwards** (full access) – **new**, **edit** and **delete** (✕) in the Port forwards panel; port forwards created in LuCI can be edited too.
- Name, protocol (TCP, UDP, TCP+UDP), port from the internet (one port or a range `5000-5010`), destination IP (suggestions from DHCP leases and static leases), inside port (empty = the same; a range must have the same size) and optionally **Only from** – one IP or network (CIDR) allowed to use the forward.
- The source zone is the WAN zone, the destination zone is found from the IP (`ip -4 addr` + the interface zone from `fw4 print`). New forwards get a named section `firewall.owa_fwd_<id>` (`target=DNAT`).
- Errors stop the preview: invalid port or IP, IP not in any of the router's networks or on WAN, ranges of different size, the same port already forwarded elsewhere (only the first forward would work).
- Warnings: a service the router itself listens on that port (it will no longer be reachable from the internet), often attacked ports (SSH, RDP, SMB, databases, MQTT…) without "Only from", a large range, an IP that is not a static DHCP lease (it may change), the router's own address.
- Saved with the safety net.

**Firewall rules** (full access) – **+ New rule** under the rules table, and **↑ ↓**, **Edit** and **✕** at each rule (also rules created in LuCI).
- A rule: name, action (allow / reject / drop), from zone (or any) optionally only from IPs / networks / MACs, to the router, a zone or anywhere, optionally only to IPs / networks, protocol (all, TCP, UDP, TCP+UDP, ICMP) and ports (single, ranges, several). IPs can be negated with `!`. The IP family is set automatically.
- **Order matters** – in fw4 the first matching rule wins. A new rule goes at the end, at the start, or **before a chosen rule**; existing rules move with ↑ ↓ (`uci reorder`). Example: *IoT without internet except one device* = "allow 10.10.20.5 → wan" placed **before** "reject 10.10.20.0/24 → wan".
- Checks: invalid input; **red** for allowing access from the internet to the router (with often attacked ports listed) or into a whole zone, and for rules that would most likely cut the app's SSH; warnings for a rule that changes nothing (the zone already allows / denies it), a rule **shadowed** by an earlier one with the opposite action (it would never apply), a rule that would **shadow** a later exception, and deleting a default OpenWrt rule.
- Rules with options the form does not know (time, ICMP types, limits…) can only be turned on/off, moved and deleted – edit them in LuCI. New rules get a named section `owa_rule_<id>`. Saved with the safety net.

**Protection against cutting off management.** When reading the firewall, the app also notes where it connects from (`$SSH_CLIENT`: its IP and the router's SSH port) and the zone of that IP. A preview is shown in red when the change would most likely cut its SSH: turning off or deleting an ACCEPT rule that allows the SSH port from that zone (when the zone's input policy does not allow it anyway), turning on a REJECT/DROP rule that blocks it, a port forward from that zone on the SSH port, or blocking the MAC of the machine the app runs on (it loses internet access only). It is a warning, not a ban – the change can still be saved, and if it does cut the app off, the safety net returns the router to the previous state after 90 s.

**Blocked devices** (top of the tab; also "⛔ internet" next to a client in the client tables, which opens the form with the device filled in) – blocks internet access by MAC; the device keeps working on the home network:
- **now for** 15 min – 24 h, **until** a date and time (router time), **schedule** (from–to and days; when "to" is earlier than "from", the block ends the next morning), or **permanently**. One or more MACs, an optional label.
- The app creates a firewall rule in a named section `firewall.owa_blk_<id>` (`src='*'`, `dest=<WAN zone>`, `src_mac`, `target=REJECT`) and, for timed blocks, cron lines in `/etc/crontabs/root` ending in `# owadmin <section> on|off|until`. Cron runs in the router's local time: a schedule turns the rule on and off, a temporary block deletes the rule and its own cron line at the given minute. This works while Home Assistant is off and after a router reboot (a temporary block whose end passed while the router was off is shown as "should have ended" – remove it by hand). fw4's own time options are not used because it is not certain whether they use UTC or local time and they do not handle ranges across midnight.
- The list shows the router time, every block with its mode, the remaining time and whether it is active now. **Unblock** deletes the rule and its cron lines. Blocking rules not created by the app (DROP/REJECT with a MAC or IP) are listed as custom rules and can be turned on and off; a rule limited to certain ports says so.
- Warnings in the preview: the device is already blocked, the MAC looks random (private) – phones may change it, a schedule starting now or later.
- Saved with the safety net; it backs up and restores `/etc/crontabs/root` together with the firewall configuration, and `cron` is enabled and restarted when needed.

**Safety net when saving.** Firewall changes (and later network and VLAN changes) are saved like LuCI's "apply with rollback": the device backs up the affected configuration to `/tmp/owadmin-rb/<token>/`, starts a 90 s countdown, applies the change in the background (so a dropped SSH session cannot interrupt it) and runs `fw4 check` – if the check fails, the backup is restored immediately. The app then opens a new SSH connection and confirms. If it cannot reconnect (the change cut it off), the device restores the backup and reloads after 90 s on its own and logs `rollback … not confirmed`. Before the first change of the day the configuration is backed up as with DHCP. While a change waits for confirmation, another change, a reboot or a package upgrade of the same device is refused with the remaining time (a rollback would otherwise undo it too). If the configuration on the device changed between the preview and **Apply** (LuCI, another tab or user), nothing is saved and the app asks for a new preview – the preview remembers a fingerprint of the configuration it was built from (`uci show <package> | md5sum`, read together with the data).

### VLANs and networks

The **VLAN** page (top bar) reads the networks and SSIDs of the router and all APs at once and shows them in one table – read-only, nothing changes on the devices. Keys and passwords are filtered out on the device already (`grep -v`), they never reach the app.

- **Rows** follow how traffic goes over the cable to the router (the uplink): a VLAN number or "untagged". Network names often differ between devices (`HOST` / `host`), so rows are matched by VLAN, not by name.
- **Each cell**: the network (address, or `none` = the AP only bridges it), 📶 SSIDs with bands (struck through = disabled), 🔌 ports where the VLAN is available (e.g. an access port), the bridge. The column header shows how the device writes VLANs and which port is its uplink.
- Supported ways of writing VLANs: **swconfig** (older hardware with a switch: `switch_vlan`, `eth0.<vid>`; the CPU port is the one tagged in all VLANs, the uplink the port tagged in the most VLANs), **DSA** (`bridge-vlan`, `br-lan.<vid>`), **VLAN on a port without a switch** (`eth1.<vid>`, `8021q` device or just the name in the bridge ports) and the old **19.07** style (interface `type=bridge` + `ifname`).
- **Checks** – errors: the same VLAN device in two bridges (only one applies, the networks may get joined), a VLAN used but missing on the device's switch, an SSID pointing to a network that does not exist, the same SSID in different networks on one AP or in different VLANs on different APs (roaming lands a client in another network), a VLAN used by an AP but missing on the router. Warnings: the AP has an address in another network than the management one (it is reachable from there – use proto `none`), a default gateway on several networks, a bare CPU port next to its VLANs in a bridge, an SSID in a network that leads nowhere, an AP address outside the router's subnet of that VLAN.
- **Managed switch** (when configured in `switches`): its own column read over SNMP (Q-BRIDGE-MIB – VLAN members, untagged ports, PVID). Each VLAN cell lists the ports with **T** (tagged) / **U** (untagged), with the device on the port; free disconnected ports only as a count. The native row shows which switch VLAN it is (the one untagged on the port to the router). The ports to the router and APs are found by the device's MAC in the switch table, or by a port description containing the device name.
- Switch checks: the port to an AP or the router is missing a VLAN the device uses, has it untagged although the device expects it tagged, or has a different untagged (native) VLAN than the router; a VLAN on switch ports but not on the port to the router; several untagged VLANs on one port; PVID different from the untagged VLAN; a VLAN the device does not use (warning only); a device whose port could not be found. Without a switch the page explains what the switch has to carry. The switch is only read – nothing is written to it.

**New network on the router** (full access, router with fw4) – a form on the VLAN page creates a whole network in one step: name, VLAN ID (a free one is suggested), where the VLAN goes, router address with mask (a free subnet is suggested), DHCP range and a firewall zone. One preview shows all `uci` commands for network, dhcp and firewall, saved at once with the safety net.
- The VLAN method follows the router: **DSA** with bridge-vlan → a new `bridge-vlan` section (tagged on the chosen ports, usually the uplink), interface on `<bridge>.<VLAN>`; **swconfig** → a new `switch_vlan` (CPU port + chosen ports tagged) and a bridge `br-<network>`; **VLAN on a port without a switch** → an `8021q` device `<port>.<VLAN>` and a bridge `br-<network>`. DSA without VLAN filtering is not changed (turning it on would change the whole LAN) – the page explains how to turn it on in LuCI.
- Zone: **new** (isolated – internet optionally, no other networks, to the router only DHCP and DNS via rules `Allow-<zone>-DHCP/DNS`), an **existing** one, or none. New sections are named `owa_bv_/owa_sv_/owa_vd_/owa_br_/owa_zn_/owa_zf_/owa_r_<network>`.
- Errors: name or VLAN already used, overlapping subnet, DHCP range outside the network, zone name taken. Warnings: a public range, no internet, a trusted existing zone, the VLAN still has to be added to the switch and APs (and which APs already have it).
- **Delete a network** (✕ in the router column): removes the interface and cleans up only what this network alone used – its bridge, VLAN device, `switch_vlan` / `bridge-vlan`, DHCP section, and the zone with its forwardings and rules (or just removes the network from a shared zone). Not offered for lan, wan, the network the app connects through or non-IP interfaces (e.g. WireGuard). Red warning when APs still use the VLAN.

**VLAN on the APs** (full access) – a VLAN the router has can be added to APs right from the table: **+ add** in the AP's cell, or **+ to all APs** at the row. On the AP the app creates the VLAN the way the AP writes VLANs (swconfig: a new `switch_vlan` with the CPU port and the uplink tagged; DSA: `bridge-vlan` with the uplink tagged; a port without a switch: an `8021q` device `<port>.<VLAN>`), a bridge `br-<network>` and the network **without an address** (`proto none` – the AP only bridges it, DHCP and the gateway come from the router). The network gets the router's name for that VLAN (with a suffix if the AP already uses it).
- Each AP is saved separately with the safety net; if one fails, the next ones are not changed. The AP's network reloads – clients on it disconnect for a few seconds.
- The preview warns when the managed switch port to the AP does not carry the VLAN yet (the app does not write to the switch) and that the network has no SSID yet – connecting an SSID is the next step.
- **✕** at an AP network removes it with its bridge and VLAN – not for the native network, the management network, or a network with an SSID connected.

**SSID in a VLAN network** – on the SSID page the network for a new SSID is chosen **by VLAN** (e.g. "VLAN 30 (HOST / host)"); each AP uses its own name for that network, and radios of an AP without it cannot be selected. An existing SSID can be **moved to another network** (Network: unchanged / VLAN …) – the preview shows the new network per AP and warns that clients reconnect into it. From the VLAN page, an AP network without an SSID has a **📶 add SSID** link that opens the form with the VLAN preselected. So a new network goes switch (by hand, checked) → router (New network) → APs (+ add) → Wi-Fi (add SSID).

### Statistics

The **Statistics** page (option `stats`, on by default) shows what the network is doing right now and in the last hour:

| Panel | Source |
|---|---|
| WAN download/upload, interfaces (WAN, LAN, every VLAN, tunnels): RX/TX, packets/s, peak, chart of the last hour | router `/proc/net/dev` |
| router CPU temperature and load | `/sys/class/thermal/thermal_zone*/temp`, `/proc/loadavg` |
| ping: internet targets (`ping_targets`), ISP gateway, APs and switches – last/average response, loss, history strip | `ping -c 1 -W 1` on the router; the router itself = SSH response time from the app |
| who uses the internet most (top `top_clients`) | **nlbwmon** (`nlbw -c json -g mac,ip`) when it runs on the router, otherwise **conntrack** (`/proc/net/nf_conntrack`) |
| current traffic of Wi-Fi clients | difference of hostapd `bytes` between two AP readings |
| busiest switch ports – also traffic between devices inside the network (e.g. laptop ↔ server) that does not pass the router | SNMP IF-MIB `ifHCInOctets`/`ifHCOutOctets` (fallback 32-bit `ifInOctets`/`ifOutOctets`) |

- The router and the switches are read every `stats_interval` seconds (default 5) over **one open SSH connection** (no new login every time, nothing in the router log). APs are still read every `poll_interval`.
- Nothing is installed on the devices. `nlbwmon` is used only if it is already installed; `traffic_source` can force `nlbwmon`, `conntrack` or switch it `off`.
  - **nlbwmon** refreshes its data every `refresh_interval` (default 30 s), so the speed is an average over ~90 s. It also gives the total for the current accounting period.
  - **conntrack** needs `net.netfilter.nf_conntrack_acct=1` (OpenWrt default; check with `cat /proc/sys/net/netfilter/nf_conntrack_acct`). Only IPv4 traffic between LAN/VLANs and the internet is counted, including port forwards. With **flow offloading** packets bypass conntrack and part of the traffic is missing.
- Ping targets must be an IP address or a hostname; nothing else is pinged (no scanning).
- The history (1 hour) is kept only in memory and is lost when the app restarts. For long-term history turn on `ha_sensors`.
- **Map:** lines to APs and switches show the current traffic on their link (`↓` towards the device / `↑` from it) from the switch port counters, the line from the internet shows WAN traffic, wired devices on switch ports show their port traffic. Over half of the port speed is red and thick.
- The **switch page** has a *Traffic* column in the port table, the **router page** shows RX/TX now for every interface, the **Clients** tables have a *Now ↓/↑* column and the overview has *Internet* and *WAN* tiles.

#### Sensors in Home Assistant

With `ha_sensors: true` the app writes the statistics every `ha_sensors_interval` seconds to Home Assistant through its REST API (`homeassistant_api`, no MQTT needed):

| Entity | State |
|---|---|
| `sensor.openwrt_admin_<router>_<interface>_rx` / `_tx` | Mbit/s (`device_class: data_rate`) |
| `sensor.openwrt_admin_<router>_<interface>_packets` | packets/s |
| `sensor.openwrt_admin_<router>_cpu_temperature`, `…_load` | °C, load |
| `sensor.openwrt_admin_ping_<name>` / `binary_sensor.openwrt_admin_ping_<name>` | response in ms (attribute `loss_1h`) / connectivity on/off |
| `binary_sensor.openwrt_admin_internet` | on when at least one internet target answers |
| `sensor.openwrt_admin_top_clients` | number of active clients; attribute `clients` = list (name, IP, MAC, download, upload in Mbit/s) |
| `sensor.openwrt_admin_<switch>_port<N>_down` / `_up` | Mbit/s, connected ports only |
| `sensor.openwrt_admin_<ap>_<radio>_channel_utilization` | % (attributes channel, htmode, txpower, noise) |
| `sensor.openwrt_admin_<ap>_clients` | Wi-Fi clients on the AP (attribute `ssids` = count per SSID); `unavailable` when the AP is offline |
| `sensor.openwrt_admin_<ap>_<ssid>_clients` | clients of the SSID on the AP, both bands added up (attributes `network`, `bands` = per band) |
| `sensor.openwrt_admin_<ap>_<ssid>_<band>_clients` | clients of the SSID on the AP in one band – `2_4ghz`, `5ghz`, `6ghz` (attributes `band`, `network`) |
| `sensor.openwrt_admin_ssid_<ssid>_clients` | clients of the SSID on all APs (attribute `aps` = per AP) |

The entities are created on the first write. They have no `unique_id`, so they cannot be renamed in the UI, and after an HA restart they appear again with the next update. The client counts replace scripts on the APs that published them over MQTT – nothing has to run on the AP. They have `state_class: measurement`, so HA keeps long-term statistics and they can go to InfluxDB and be shown in **Grafana**. The Settings page shows how many entities are sent and the last error.

### New devices on the network

When a device (MAC address) the app has never seen appears on the network – on Wi-Fi, on an AP port or in the router's ARP table – a notification is sent to Home Assistant (the bell, `persistent_notification`). It shows the name (if known), MAC, IP, network/VLAN and where the device is (AP + SSID, AP port, router). With `notify_service` (e.g. `notify.mobile_app_phone`) it also goes to that service.

- On the **first start** all devices currently on the network are taken as known – no flood of notifications. The list is in `/data/known_devices.json` (delete the file to start over).
- Devices seen for the first time in the last `new_device_hours` hours (default 24, 0 = off) have a **new** tag in the client tables and on the router page.
- Phones use a **random (private) MAC** per Wi-Fi network; such addresses are marked in the notification. `notify_random_mac: false` skips them.
- APs and the router themselves are never reported.

### Client history, roaming and unknown devices

The **History** page shows where devices were connected – over Wi-Fi and by cable: one row per device, a timeline coloured by AP / switch / router (Wi-Fi: taller bar = 5/6 GHz, shorter = 2.4 GHz; cable = dashed bar; hover for SSID or port, network, time and signal range). Period 24 h, 7 days or 30 days; **All / Wi-Fi / Wired / Unknown**; filter by name / IP / MAC / network, by AP, or only clients that roamed.

- **Network** column: the router interface the device's IP belongs to (`lan · LAN`, `guest · VLAN 30`), the same as on the map. Until the IP is known, at least the network of the SSID on the AP (`guest (network on AP)`).
- **Wired devices:** from the MAC tables of the AP / switch ports (the same as the map, `wired.locate`) – AP or switch + port; a device that is only in the router's ARP table (plugged into the router or an unmanaged switch) = router, port unknown. A switch forgets a quiet MAC after a few minutes, so a cable session ends only after 10 minutes without being seen. A move to another port / AP or between Wi-Fi and cable is the **moved** event. A MAC seen on Wi-Fi in the last 24 h is never recorded as a cable at the router (its AP may just be offline), and one seen on Wi-Fi in the last 10 minutes not as a cable on a switch port (a phone that dropped off Wi-Fi is still in the switch's table). A device seen only on a port leading to another managed AP / switch, or only in the router's ARP, stays at its last deeper port (the AP forgot the MAC before the switch above it).
- **Unknown** = devices without a name from the administrator: not in `names`, not named in the app, not in the Home Assistant device registry and without a DHCP reservation on the router (only the DHCP host name, or nothing; a reservation counts even while the device has an active lease). For each: first seen, connected now / last seen, where it connected (AP + SSID, or AP / switch + port) and the network. Currently connected first. The **new** tag is the same as with the new-device notification (`new_device_hours`). The router's device table has a "history" link at every device as well.
- **Name… / Save as known** (full access only) at every unknown device and in the device detail: name (prefilled with the DHCP name) and an optional note (what it is, where). An empty name just marks the device as known. Stored only in the app (`/data/device_names.json`, with who and when) – nothing changes on the devices. The name is used everywhere in the app (clients, map, router, notifications); `names` takes precedence, Home Assistant comes after it. **Forget name** in the detail or in Settings → Device names (list of devices named in the app). **Add DHCP reservation** opens the router's DHCP tab with the MAC, name and network filled in (fixed IP and name on the router as well, saved with the usual preview).

- **Roams** = moves to another AP without being offline for more than 90 s. **Ping-pong** = A → B → A within 10 minutes – the client can't decide; usually a sign of weak overlap or a similar signal from both APs (lower the TX power of one, or set a minimum signal).
- Clicking a device shows its events: connected, AP roam (signal before → after), band change on the same AP, disconnected (with duration and last signal).
- The "history" link at every client in the client tables opens its detail.
- Recorded on every read (`poll_interval`) into `/data/client_history.sqlite` as sessions (MAC, AP / switch / router, interface or port, SSID, band, network, VLAN, IP, from–to, signal min/max); a database from an older version gets the new columns automatically (older sessions without a network). The start is taken from the client's connected time, so it is exact; a reconnect between reads is recognised. Clients of an AP that did not answer are not ended (they continue when it answers again). Nothing new is read from the APs.
- `client_history_days` (default 30, 0–365, 0 = off, the page disappears). Older sessions are deleted once a day. Delete the file to start over.

### Updates

Every `update_check_hours` (default 12) the app runs `apk update` + `apk list --upgradable` (older devices `opkg update` + `opkg list-upgradable`) on each device, one after another. The overview shows the number of packages to update (tile and on every card), the device page lists them with the installed and new version. The **Check for updates** button refreshes the list right away; after **Upgrade packages** it is checked again.

A result from before a firmware change (`sysupgrade`, new version or revision from `ubus call system board`) or before the device last restarted (boot = now − uptime is later than the check) is dropped and a new check runs right away (unless `update_check_hours` is 0). Without this the page would still list packages from the old image.

**Selected packages only:** in the list on the device page tick the packages and press **Upgrade selected** – runs `apk upgrade <packages>` (`opkg upgrade <packages>`); dependencies that need a newer version are upgraded with them. Packages tied to the kernel or base system (`kmod-…`, `kernel`, `base-files`, `busybox`, `procd`…) are marked **kernel** and unticked by default – a kmod must match the kernel, they are updated with the whole firmware. **Upgrade packages** in the device actions still upgrades everything. Only the names from the last check are accepted.

**Little overlay space (under 1 MiB, e.g. 8 MB flash devices):** package upgrades are blocked – each new package is stored in full on the overlay next to the version in ROM, it does not fit and may leave packages at different versions (e.g. `hostapd-common` newer than `wpad-basic-mbedtls`, after which apk refuses any installation). Upgrade such devices with a new image (firmware-selector + `sysupgrade`). For one small package the update list offers **Try anyway**. Typical apk / opkg errors (out of space, `unable to select packages … breaks:`) get a plain-language hint below the output.

A new **OpenWrt release** is looked up in `https://downloads.openwrt.org/.versions.json` (needs internet from HA): a newer release of the same series (e.g. 25.12.2 → 25.12.3) has priority, otherwise a newer stable series. The firmware itself is not upgraded by the app – use firmware-selector and `sysupgrade`.

### Configuration backups

The **Back up now** button on an AP or router page (full access) and, every `backup_interval_days` (default 7), an automatic backup run `sysupgrade -b` on the device. The archive is transferred over SSH and stored in the app's `/data/backups/<device>/<device>-YYYY-mm-dd_HHMMSS.tar.gz`; the last `backup_keep` (default 10) are kept. `/data` is part of Home Assistant backups, so the AP configurations are backed up with HA.

- The archive contains **Wi-Fi passwords and keys** – only users with full access can download it (link in the backup list).
- **Restore:** upload the file to the device (e.g. `scp file.tar.gz root@ap:/tmp/`) and run `sysupgrade -r /tmp/file.tar.gz && reboot`, or use LuCI → System → Backup / Flash Firmware → Restore. The app does not restore by itself.
- Which files are included is set on the device in `/etc/sysupgrade.conf` (same as for `sysupgrade`).

### Disconnecting and blocking Wi-Fi clients

In the client tables (AP page, **Clients**) users with full access have a **Disconnect…** menu:
- **disconnect only** – the client is disconnected (deauthentication) and usually reconnects right away; useful to make it roam to a closer AP or to reconnect a stuck device,
- **+ block 10 min / 1 h / 24 h** – disconnected and refused for that time on **all APs broadcasting the same SSID** (otherwise it would just join another AP).

The block is kept in `hostapd` memory: a Wi-Fi restart (`wifi reload`, SSID change) or an AP reboot clears it. A permanent block is a MAC filter (`macfilter`/`maclist`) in the SSID configuration – not done by the app.

Blocked clients are listed above the client table (Clients page, AP page) with the APs and the remaining time; **Unblock** lifts the block on all APs with that SSID (`del_client` with `ban_time: 0`). The list comes from `ubus call hostapd.<if> list_bans`; on older hostapd without it only blocks set from the app are shown.

### Users and permissions

Login is handled by Home Assistant (Ingress); the app has no passwords of its own. It assigns a role based on the HA user who opened the panel:

| Role | Who | Can |
|---|---|---|
| full access | in `full_access` | everything: reboot, packages, SSID changes, backups (incl. download), disconnecting clients |
| read-only | in `read_access` | overview, clients, SSIDs, AP details, list of updates and backups – no action buttons, no backup download |
| no access | in neither list | "Access denied" page |

- Use the HA **username** (Settings → People → Users, Username field) or the user ID shown on the Settings page, case-insensitive. The **display name is not used** – every user can change it in their profile. The Settings page lists entries that match no HA username (e.g. a display name from before 0.32.1) and suggests the username.
- **Both lists empty:** HA **administrators** have full access, other users read-only. The app reads the HA user list every 5 minutes; if it cannot, non-listed users are read-only. The Settings page warns about it.
- **Ingress sends no username:** read-only, never full access.
- Permissions are enforced on the server, not only hidden in the UI. Actions are logged with the user name.
- The panel is visible to all HA users (`panel_admin: false`). Hiding the panel alone would not be enough: HA does not block the ingress URL for regular users.

### Device names

Devices with a static IP (typically ESPHome) never ask the router for DHCP, so the router does not know their name. The app therefore combines several sources; the name is taken in this order:

1. **`names`** in the app configuration (manual, tag *manual*),
2. **name given in the app** – History → **Name…** (tag *app*, see below),
3. **Home Assistant** – device registry by MAC (ESPHome, Shelly, …; tag *HA*). The app has `homeassistant_api: true` and reads `config/device_registry/list` over the Supervisor websocket every 10 minutes; switch off with `ha_names: false`,
4. **DHCP lease** on the router,
5. **static DHCP reservation** on the router (`uci show dhcp`, `host` sections; tag *reservation*).

IPs come from the DHCP lease, the reservation, or the ARP tables of the router and APs (marked *static IP*). The router page lists all devices the router knows (lease, reservation or ARP); those that are not on the network right now are in a collapsed **Inactive** section. A device counts as present when it is a Wi-Fi client, is seen on a switch port of an AP, or has a complete entry in the ARP table of the router or an AP – reservations and old DHCP leases alone do not count. The map shows only present devices. The Settings page shows how many names came from each source.

### Tabs by what the router has
The **Proxy** and **WireGuard** tabs are shown only when the router has them (nginx or the app's proxy configuration; WireGuard support, the `wg` tool or a WireGuard interface). The check is a few quick commands with every router read; the last known state is kept while the router is offline, and until the first read all tabs are shown. A direct link to a hidden tab still works (it shows what to install).

**+ More** (full access only, shown when something is missing): features the app can use with what they do and the install commands – WireGuard (`luci-proto-wireguard`), reverse proxy (`luci-nginx`), adblock (`luci-app-adblock`), banIP (`luci-app-banip`). The commands are for newer OpenWrt with `apk` (25.12 and later). The app installs nothing; after installing press **Check again** and the tab appears. Option `all_tabs: true` shows all tabs always.

### Router

The router (the device with `type: router`) is a device of its own, without radios and SSIDs. It has its own tab, card on the overview and page with:
- system info (model, firmware, uptime, load, RAM, overlay),
- **interfaces** from `ubus call network.interface dump`: WAN/LAN/VLANs, state, protocol, IPv4/IPv6, gateway, uptime,
- **DHCP leases**: every device with an IP from the router, Wi-Fi clients with their AP/SSID/band, the rest marked as wired or not on Wi-Fi,
- the **network** of each device (LAN / VLAN and interface name, by the subnet its IP belongs to) and the number of active devices per interface,
- the same actions as APs: reboot, check for updates, upgrade packages. Rebooting the router takes the whole network and the internet down for a moment.

The app's SSH key must be on the router too.

ARP entries on the WAN and on tunnel/VPN interfaces (WireGuard `wg*`, PPPoE, OpenVPN…) are ignored – the ISP gateway or VPN peers are not clients.

### Network map

The **Map** page draws the network as a tree: Internet → router → access points → SSIDs → **clients**, plus a node for wired/other DHCP clients with those devices under it. Each node links to its page (SSID nodes to the filtered client list); hover over a client for IP, MAC, band and signal.

- **Clients** are shown with name (or MAC) and signal (green ≥ −60 dBm, orange ≥ −72 dBm, red below); wired devices with their IP. The **Clients** toggle switches them off (then SSIDs show only the count).
- **SSIDs without clients are hidden** by default; the **SSIDs without clients** toggle shows them.
- **Zoom and pan:** mouse wheel zooms around the cursor, dragging moves the map, buttons **+ / − / Fit**. The position is kept when the page refreshes itself.
- **APs working as switches:** wired devices plugged into an AP's ports are shown under that AP in a **LAN** group with the port number, and an AP plugged into another AP is drawn under it (elbow line). Source: the switch MAC table on each AP (`swconfig dev switch0 get arl_table`); the uplink is the port where the router's MAC is seen (from the AP's ARP table), the CPU port is the one tagged in all `switch_vlan`s. If the same MAC is seen on several chained APs, it belongs to the last one. Wired devices that are on no AP port stay under the router, **split by network**: **LAN / other** for the untagged LAN and one branch per VLAN (e.g. **VLAN 100 · dmz**) in that network's colour. The network is the router interface whose subnet contains the device IP. The router page shows for each DHCP lease whether it is on Wi-Fi, on an AP port, or elsewhere.
- **Last known place:** a switch forgets a MAC after a few minutes without traffic (e.g. a TV that is switched off). The app remembers where each wired device was last seen (AP + port, stored in `/data/wired_seen.json`) and keeps it there, greyed out with "last seen …", while it still has a DHCP lease on the router (without a lease for 24 hours). Entries older than 30 days are deleted.
- **Quiet devices:** a device that rarely sends anything (e.g. an IP phone) drops out of the switch table before it is ever seen. Once every 4 minutes the router pings wired devices whose place is unknown (one `ping -c1 -W1` each, at most 64), so the AP switch learns them again and the next refresh places them.
- **Switch diagnostics** (collapsible section at the bottom of an AP page): every switch port with its MAC addresses and role (uplink, CPU, local), whether the AP sees the router in its ARP table, and the "last seen" memory for that AP. Use it when a device appears in the wrong place.
- Works only where the switch can list its MAC table (swconfig chips such as Atheros/Qualcomm AR8xxx, MediaTek). Unmanaged switches in between are not visible: devices behind them appear at the nearest OpenWrt AP.
- Lines to Wi-Fi clients are dotted, wired lines are solid.

- **Line types:** WAN (grey, thick), LAN untagged (thin), LAN + VLANs = trunk (thick; the tagged VLANs are shown as coloured chips in the AP node), Wi-Fi (dotted). Offline devices: red dashed line.
- **Colours = networks:** the untagged LAN and every VLAN have their own colour, the same on the router, APs and SSIDs. The legend lists the VLAN IDs and the interface names used for them on each device.
- **VLAN IDs** come from device names (`eth0.30`, `br-lan.10`), bridge members (`br-host` → `eth0.30`) and `uci show network` (`ifname`/`device`/`ports`, also older OpenWrt). The interface with the device's own IP (or named `lan`) is always the untagged LAN, even if it is `eth0.1` internally. If a VLAN cannot be detected on an AP, a router interface with the same name (case-insensitive) is used. Works with swconfig and DSA.
- On APs only an interface named `wan*` counts as WAN; VLAN interfaces with their own gateway (DHCP or static) are shown as VLANs. On the router, the interface with the default route is the WAN.
- VLANs that exist only in the switch (`switch_vlan` / `bridge-vlan`) without an interface are not shown.
- The map shows **logical** connections: switches and physical ports are not visible from OpenWrt.

### Overview tiles

The first tile shows **devices online**: the router and all configured APs. Hover over it to see the list.

### Page refresh

Open pages reload every `refresh_interval` seconds (0 = off). Each browser can choose its own value on the app's **Settings** page (stored in a cookie). The SSID page never reloads by itself, so a half-filled form is not lost.

A **change preview** opens directly below the button, form or table row it was requested from; opening another preview closes the previous one.

### What is read from the APs

| Data | Command |
|---|---|
| model, hostname, version | `ubus call system board` |
| uptime, load, RAM | `ubus call system info` |
| overlay | `df -k /overlay` |
| radios, SSID → network/VLAN | `ubus call network.wireless status` |
| SSIDs incl. disabled ones | `uci -q show wireless` (without passwords) |
| clients (signal, rate, traffic) | `ubus call hostapd.<if> get_clients` |
| switch MAC table (wired devices on AP ports) | `swconfig dev <switch> get arl_table`, `/proc/net/arp` |
| waking quiet wired devices (router, every 4 min) | `ping -c1 -W1 <ip>` |
| packages to update (every `update_check_hours`) | `apk update -q; apk list --upgradable` / `opkg update; opkg list-upgradable` |
| port speeds | `swconfig dev <switch> show`, `ubus call network.device status` |
| configuration backup | `sysupgrade -b` |
| interfaces and VLANs (router, APs) | `ubus call network.interface dump`, `ubus call network.device status` |
| client names and IPs (router) | `ubus call luci-rpc getDHCPLeases`, else `/tmp/dhcp.leases`; `uci show dhcp` (reservations), `/proc/net/arp` |
| device names (Home Assistant) | websocket `config/device_registry/list` (MAC connections) |
| statistics (router, every `stats_interval`) | `/proc/net/dev`, `/sys/class/thermal`, `/proc/loadavg`, `ping -c 1 -W 1`, `nlbw -c json -g mac,ip` or `/proc/net/nf_conntrack` |
| switch port traffic | SNMP `ifHCInOctets`, `ifHCOutOctets` |
| radios: real channel, width, power, noise; channel utilisation | `iwinfo`, `iw dev <if> survey dump` |
| neighbouring networks (only on Scan, `radio_scan`) | `iwinfo <if> scan` |
| configuration fingerprint (with the firewall / DHCP / VLAN reads, for the stale-preview check) | `uci -q show <package> \| md5sum` |
| where the app connects from, how its key is limited (Settings) | `$SSH_CLIENT`, `grep` of the app key in `/etc/dropbear/authorized_keys`, `/etc/dropbear/owadmin-allow` |
| services, adblock, banIP (only when the Services tab opens) | `ubus call service list`, `ls /etc/init.d /etc/rc.d`, `/etc/init.d/adblock status`, `/etc/init.d/banip status`, allow/block list files |
| DHCP and DNS (only when the DHCP or DNS tab opens; lookup test: `nslookup <name> 127.0.0.1`) | `uci -X show dhcp`, `uci show network` (proto/ipaddr/netmask), `/tmp/dhcp.leases`, `resolv.conf.auto`, `ls /etc/config/*.apk-new` |
| firewall (only when the Firewall tab opens) | `uci -X show firewall`, `fw4 print` (zone order per interface), `netstat -tulpn` / `ss -tulpn`, `ip route` + `ip addr` (WAN), `ls /etc/nftables.d`, owadmin lines in `/etc/crontabs/root`, `date` |

Works on APs without LuCI (only `wpad`/`hostapd` and `ubus`, present in every OpenWrt).

### JSON API

`…/api/state` returns the whole state (APs + clients) as JSON, `…/api/stats` the current statistics (interfaces, ping, top clients, Wi-Fi traffic, switch ports).

### Languages

- **Web UI:** English and Czech. The language is chosen in this order: the choice on the app's **Settings** page (per browser) → `language` in the configuration (if not `auto`) → the language of the Home Assistant user → the browser's language → English.
- **Configuration** in Home Assistant (option names and descriptions): `translations/en.yaml`, `cs.yaml`; HA picks the language of the user's profile.
- **Documentation:** this file is bilingual (HA shows one `DOCS.md` for all languages).

**Adding a language** (e.g. German):
1. Copy `app/i18n/en.json` to `app/i18n/de.json`, translate the values (keep the keys and `{placeholders}`), set `_language_name` to `Deutsch`. Values that are lists are plural forms.
2. If the plural rule differs from English, add it to `PLURALS` in `app/i18n.py`.
3. Add `de` to `language: list(auto|cs|en|de)?` in `config.yaml` and optionally `translations/de.yaml`.
Missing keys fall back to English.

### Troubleshooting

| Symptom | Cause |
|---|---|
| `PermissionDenied` | Public key missing in `/etc/dropbear/authorized_keys` on that AP. |
| `TimeoutError` / `ConnectionRefused` | AP off, wrong IP, or dropbear not listening on LAN. |
| Clients without name/IP | `dhcp_router` not set, key not on the router, or a static IP. |
| No SSIDs | Wi-Fi disabled on the AP (`ubus list 'hostapd.*'` is empty). |
| Switch: `SnmpError: SNMP timeout` | Wrong IP or community, SNMP not enabled, or the Home Assistant address is not allowed (Management Station IP). |
| No notification about a new device | `notify_new_devices` off, the device was already known (first start = baseline), or the call to HA failed (Settings page shows the error). |
| Backup fails | `sysupgrade -b` missing or `/tmp` full on the device; the error is shown after **Back up now** and in the app log. |
| Wired device under the router instead of its AP | Open the AP page → **Switch diagnostics**: is the uplink detected, is the MAC on a local port, is it in "last seen"? Quiet devices are found within a few minutes (router ping). |
| "Access denied" | HA user is in neither `full_access` nor `read_access`. |
| Everyone is read-only | Ingress sends no username (Settings shows "Přihlášen jako –"), or the name does not match the HA username. |
| App does not start, `python-multipart` | Old version 0.2.0, update. |
| Repository cannot be added | Wrong place (Marketplace), HA cannot reach the Git server (try the IP), wrong token. Details: Settings → System → Logs → **Supervisor**. |

Logs: the app's **Log** tab.

---

## Česky

Aplikace pro Home Assistant (do verze HA 2026.2 se aplikacím říkalo *add-ony*) na správu OpenWrt access pointů: stav AP (uptime, load, RAM, volné místo na overlay), rádia, SSID a všichni připojení Wi-Fi klienti se jmény a IP z DHCP na routeru. Restart AP, aktualizace balíčků a změna SSID na více AP najednou. Na AP se nic neinstaluje, vše jde přes SSH (`ubus`, `uci`).

Článek o aplikaci se screenshoty na blogu: [OpenWrt-Admin – správa domácí OpenWrt sítě z Home Assistantu](https://tadyk.info/openwrt-admin-sprava-domaci-openwrt-site-z-home-assistantu.html).

### Instalace

**Z Git repozitáře (doporučeno, HA nabízí aktualizace sám)**

1. **Nastavení → Aplikace (Doplňky) → obchod → ⋮ → Repozitáře**, přidat URL repozitáře, např. `https://git.example.com/ty/OpenWrt-Admin`.
   - Nebo v terminálu HA: `ha store add <URL>` (dá přesnější chybovou hlášku).
   - Soukromé repo: `https://uzivatel:TOKEN@git.example.com/ty/OpenWrt-Admin` (token jen pro čtení).
   - **Ne** přes *Nastavení → Marketplace → Přidat z odkazu*: od HA 2026.11 bere jen veřejné repozitáře z GitHubu/HACS a aplikace neinstaluje („Nelze načíst repozitář GitHub“).
2. **⋮ → Zkontrolovat aktualizace**, nainstalovat **OpenWrt-Admin** (image se staví na zařízení, pár minut).
3. Nastavit kartu **Konfigurace** (níže), **Spustit**, zapnout **Zobrazit v postranním panelu**.

**Jako lokální aplikace:** složku `openwrt_admin` zkopírovat do `/addons/` (Samba share nebo SSH), pak **⋮ → Zkontrolovat aktualizace**, objeví se v **Místní doplňky**. Aktualizace: znovu zkopírovat a **Přestavět**.

### Konfigurace

```yaml
ssh_user: root
poll_interval: 30            # s, 10–600: jak často se sbírají data z AP
refresh_interval: 30         # s, 0 = vypnuto: jak často se otevřené stránky obnovují (prohlížeč si může změnit)
language: auto               # auto | en | cs – jazyk webového rozhraní (auto = podle uživatele HA)
demo: false                  # true = vymyšlená data, bez SSH
full_access:                 # uživatelská jména HA s plným přístupem (restart, balíčky, SSID)
  - alice
read_access:                 # uživatelská jména HA jen pro čtení
  - bob
ha_names: true               # jména zařízení z Home Assistantu (podle MAC), např. ESPHome
names:                       # vlastní jména podle MAC, nejvyšší priorita
  - mac: aa:bb:cc:dd:ee:ff
    name: Rele-kotel
notify_new_devices: true     # upozornění v HA, když se v síti objeví zařízení, které aplikace ještě neviděla
notify_service: ""           # volitelně, např. notify.mobile_app_telefon (i do mobilu)
notify_random_mac: true      # false = neupozorňovat na náhodné (soukromé) MAC telefonů
new_device_hours: 24         # h, 0 = vypnuto: jak dlouho má zařízení štítek „nové“
client_history_days: 30      # dny, 0 = vypnuto: historie klientů (Wi-Fi i kabel), roaming, neznámá zařízení (stránka Historie)
radio_scan: false            # true = tlačítko Skenovat na stránce Rádia (okolní sítě)
all_tabs: false              # true = záložky Proxy a WireGuard, i když na routeru nejsou nainstalované
update_check_hours: 12       # h, 0 = vypnuto: kontrola balíčků k aktualizaci a nové verze OpenWrt
backup_interval_days: 7      # dny, 0 = vypnuto: automatická záloha konfigurace každého zařízení
backup_keep: 10              # kolik záloh se drží pro každé zařízení
aps:                         # všechna spravovaná zařízení – aplikace používá jen tato
  - name: Router
    host: 192.168.1.1
    type: router             # jeden router: rozhraní, DHCP klienti, jména/IP klientů
  - name: AP-Living
    host: 192.168.1.2
    type: ap                 # výchozí
  - name: AP-Office
    host: 192.168.1.3
    port: 22                 # volitelné
switches:                    # volitelně: spravované switche čtené přes SNMP (jen čtení)
  - name: Switch-Core
    host: 192.168.1.5
    community: public        # read community SNMP v2c (výchozí public)
stats: true                  # stránka Statistiky (rychlosti, ping, kdo vytěžuje internet, porty switche)
stats_interval: 5            # s, 2–60: jak často se čtou router a čítače switchů
ping_targets:                # adresy v internetu, které router pinguje (IP nebo jméno)
  - name: Cloudflare
    host: 1.1.1.1
  - name: NIC.CZ
    host: nic.cz
ping_devices: true           # pingat i bránu poskytovatele, AP a switche
traffic_source: auto         # auto | nlbwmon | conntrack | off – kdo nejvíc vytěžuje internet
top_clients: 10              # 3–50
ha_sensors: false            # true = statistiky jako entity sensor.openwrt_admin_* v HA
ha_sensors_interval: 30      # s, 10–600
```

`dhcp_router` a `router_name` z verzí do 0.7.0 fungují dál, ale jsou zastaralé: když je `dhcp_router` vyplněný a žádné zařízení nemá `type: router`, router se stane zařízení se stejnou IP (nikdy se tedy nezobrazí dvakrát); jinak se router vytvoří z `dhcp_router`. Doporučeno: `dhcp_router` smazat a routeru dát `type: router`.

### SSH klíč

Při prvním startu si aplikace vygeneruje klíč `ed25519` (uložený v `/data`, je součástí záloh HA). Veřejnou část najdeš v aplikaci na stránce **Nastavení**. Přidej ji na každý AP i na router:

```sh
echo 'ssh-ed25519 AAAA… ha-openwrt-admin' >> /etc/dropbear/authorized_keys
chmod 600 /etc/dropbear/authorized_keys
```

`/etc/dropbear/authorized_keys` přežije běžný `sysupgrade`. Po `sysupgrade -n` ho přidej znovu, nebo ho dej do first-boot skriptu (uci-defaults).

> Klíč dává na zařízeních práva root a aplikace umí AP restartovat a měnit jeho konfiguraci. Kdo má přístup do `/data` aplikace (zálohy HA), má root na AP. **Zálohy HA šifruj.**

#### Doporučeno: vlastní uživatel místo `root`

Aby bylo v logu zařízení vidět, co dělala aplikace a co ty, ať se aplikace přihlašuje jako vlastní uživatel, např. `owadmin`, s právy root (UID 0). Nic se neinstaluje; na každém AP a routeru:

```sh
grep -q '^owadmin:' /etc/passwd || echo 'owadmin:x:0:0:OpenWrt-Admin:/root:/bin/ash' >> /etc/passwd
grep -q '^owadmin:' /etc/shadow || echo 'owadmin:*:0:0:99999:7:::' >> /etc/shadow
```

Pak v konfiguraci aplikace nastav `ssh_user: owadmin` (nebo `user: owadmin` jen u jednoho zařízení v `aps`). Stránka Nastavení ukáže příkazy i s tvým jménem uživatele.

- Uživatel nemá heslo (`*`), přihlásit se jde jen klíčem.
- Dropbear v OpenWrt bere klíče **všech uživatelů s UID 0** ze souboru `/etc/dropbear/authorized_keys`, klíč aplikace tedy zůstává tam (`~/.ssh` by se ignoroval). Stejný klíč by proto pořád fungoval i pro `root` – přínos je jasná stopa v logu, ne technické omezení. Uživatel bez práv root by potřeboval na každém zařízení nainstalovaný `sudo` a každý příkaz přes něj, čemuž se aplikace záměrně vyhýbá.
- `/etc/passwd` a `/etc/shadow` přežijí běžný `sysupgrade`; po `sysupgrade -n` řádky přidej znovu (first-boot skript).

#### Kdo co dělal (syslog zařízení)

Každou akci spuštěnou z aplikace (restart, změna SSID, nové SSID, nastavení rádií, `apk`, záloha, sken, odpojení/blokace klienta) aplikace zapíše i do syslogu zařízení, s tagem `openwrt-admin` a jménem uživatele Home Assistantu, který ji spustil; hesla jsou nahrazená `********`. Běžné čtení dat (každých pár sekund) se nezapisuje. Na zařízení:

```sh
logread -e openwrt-admin     # co se dělalo a kterým uživatelem HA
logread -e dropbear          # přihlášení (s vlastním uživatelem uvidíš „owadmin“ místo „root“)
```

#### Kontrola klíče zařízení (known hosts)

Při prvním připojení si aplikace uloží otisk klíče SSH každého zařízení do `/data/known_hosts.json` (důvěra při prvním použití). Když se klíč později změní, aplikace **spojení odmítne dřív, než pošle jakýkoli příkaz** (neodejde heslo Wi-Fi ani konfigurace), a na každé stránce ukáže červený pruh se starým a novým otiskem. Po reinstalaci nebo `sysupgrade -n` je to v pořádku: otisk ověř na zařízení (`dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key`, řádek *Fingerprint*) a klikni na **Přijmout nový klíč** (jen plný přístup). Jinak se může za zařízení vydávat někdo jiný v síti.

#### Omezení klíče aplikace podle IP

Klíč aplikace má root na všech zařízeních; kdyby unikl (třeba ze zálohy HA), fungoval by z kteréhokoli počítače v síti. **Nastavení → Omezení klíče aplikace podle IP** ukáže u každého zařízení adresu, ze které se aplikace připojuje (`$SSH_CLIENT` na zařízení – Home Assistant může do různých sítí chodit z různých rozhraní, adres tedy může být víc), jestli je klíč omezený, a dá příkazy, které na každém zařízení spustíš.

Dropbear v OpenWrt volbu `from="…"` v `authorized_keys` **nezná** – řádek s ní odmítne celý a aplikace by se už nepřihlásila. Omezení proto dělá malý skript `/etc/dropbear/owadmin-gate.sh` přes `command="…"`: původní příkaz pustí jen tehdy, když je adresa klienta v `/etc/dropbear/owadmin-allow`, jinak zapíše do logu `app key used from … - refused` (`logread -e openwrt-admin`) a skončí. Řádek klíče navíc dostane `no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty` (nic z toho aplikace nepotřebuje). `/etc/dropbear/` se přidá do `/etc/sysupgrade.conf`, aby přežil upgrade. Tvůj vlastní klíč ani heslo se nemění. Home Assistant musí mít pevnou IP; stránka Nastavení ukáže i příkaz pro zrušení omezení.

### Co umí

| Akce | Kde | Příkaz na AP |
|---|---|---|
| Restart | stránka AP nebo routeru | `reboot` |
| Zkontrolovat aktualizace | stránka AP | `apk update && apk list --upgradable` (starší AP: `opkg`) |
| Upgrade balíčků | stránka AP | `apk upgrade` (starší AP: `opkg upgrade …`) |
| Název, heslo, skrytí, zapnutí SSID | stránka SSID | `uci set wireless.<sekce>.… && uci commit wireless && wifi reload` |
| Nové SSID na vybraných rádiích | stránka SSID → Přidat nové SSID | `uci set wireless.owadmin_<ssid>_<rádio>=wifi-iface` + device, mode, ssid, network, encryption, key → commit, `wifi reload` |
| Kanál, šířka, výkon, země rádií | stránka Rádia → Upravit rádia | `uci set wireless.<rádio>.channel/htmode/txpower/country` → commit, `wifi reload` |
| Záloha konfigurace | stránka AP nebo routeru | `sysupgrade -b /tmp/…` (archiv se přenese přes SSH a na zařízení smaže) |
| Odpojit / zablokovat Wi-Fi klienta | tabulky klientů (stránka AP, Klienti) | `ubus call hostapd.<if> del_client '{"addr":…,"deauth":true,"ban_time":…}'` |
| Spustit / zastavit / restartovat / zapnout / vypnout službu | stránka zařízení → Služby | `/etc/init.d/<služba> …` (`dropbear`, `network`, `rpcd`, `log`: jen restart, na pozadí) |
| Pozastavit / obnovit adblock, znovu načíst seznamy | stránka routeru → Služby → adblock | `/etc/init.d/adblock suspend` / `resume` / `reload`; pozastavení na čas: časovač na zařízení (`/tmp/owadmin-adb-resume`) |
| Odblokovat / zablokovat doménu (adblock) | stránka routeru → Služby → adblock | řádek v `/etc/adblock/adblock.allowlist` / `adblock.blocklist`, pak `adblock reload` |
| Odblokovat / zablokovat IP nebo síť (banIP) | stránka routeru → Služby → banIP | řádek v `/etc/banip/banip.allowlist` / `banip.blocklist`, pak `banip reload` (jen když je zapnutý) |
| Statická DHCP zápůjčka: přidat / upravit / smazat | stránka routeru → DHCP | `uci add dhcp host` / `uci set dhcp.<cfg…>.name/mac/ip/dns` / `uci delete dhcp.<cfg…>` → `uci commit dhcp`, `dnsmasq reload` (při chybě `uci revert`) |
| Rozsah DHCP, doba zápůjčky, zapnutí/vypnutí | stránka routeru → DHCP | `uci set dhcp.<síť>.start/limit/leasetime/ignore` → commit, `dnsmasq reload` |
| Místní jméno / alias: přidat / upravit / smazat | stránka routeru → DNS | `uci add dhcp domain` / `uci add dhcp cname`, `uci set …`, `uci delete …` → `uci commit dhcp`, `dnsmasq reload` |
| Nadřazené DNS / přesměrovaná doména v dnsmasq | stránka routeru → DNS | `uci add_list dhcp.<cfg…>.server=…`, `noresolv=1` → commit, `dnsmasq reload`, kontrola `nslookup nic.cz 127.0.0.1`, při chybě návrat |
| Nadřazené DNS na WAN | stránka routeru → DNS (červená sekce) | `uci add_list network.wan.dns=…` (`peerdns=0`) → commit, `network reload` na pozadí, kontrola, při chybě návrat |
| Služba reverse proxy: přidat / upravit / zapnout-vypnout / smazat | stránka routeru → Proxy | `uci set owadmin_proxy.owa_px_<id>.…` → nový `/etc/nginx/conf.d/owadmin-proxy.conf`, `nginx -t`, `nginx reload`, pak `uci commit` (při chybě návrat) |
| Zapnout / vypnout pravidlo firewallu nebo přesměrování | stránka routeru → Firewall | `uci set firewall.<cfg…>.enabled=0` / smazat → commit, `fw4 check`, `firewall reload` – s pojistkou (návrat po 90 s bez potvrzení) |
| Zablokovat zařízení (teď na / do / rozvrh / trvale), odblokovat | stránka routeru → Firewall → Blokovaná zařízení, „⛔ internet“ u klienta | `uci set firewall.owa_blk_<id>=rule …` (src_mac, REJECT do WAN), řádky cronu v `/etc/crontabs/root`, `cron restart`, `firewall reload` – s pojistkou |

- **Přidání SSID:** název, heslo (8–63 znaků), šifrování WPA2 (`psk2`), WPA2/WPA3 (`sae-mixed`) nebo WPA3 (`sae`; u obou SAE se nastaví i `ieee80211w`), síť (rozhraní na AP, např. `lan` nebo VLAN síť) a skrytí; zaškrtnou se rádia (AP + pásmo). Síť musí na každém vybraném AP existovat a stejné SSID na tom rádiu ještě nesmí být. WPA3 potřebuje wpad s SAE (wpad-basic-mbedtls a novější).
- Úprava SSID mění **existující** SSID (sekce `wifi-iface`). Zaškrtnutím se vybírají AP a rádia (pásma), kterých se změna týká. Nejdřív se zobrazí náhled příkazů `uci`, zapíše se až po potvrzení. Heslo se nikde nezobrazuje.
- Restart a upgrade se potvrzují.
- **Upgrade balíčků** OpenWrt obecně nedoporučuje: nové verze jdou do overlay a na malých AP (8 MB flash) může místo dojít. Pro větší změny je lepší nový image a `sysupgrade`.

### Spravované switche (SNMP)

Do `switches` lze přidat spravované switche (Netgear GS7xxT, TP-Link, Cisco SG, Zyxel, HP…). Čtou se přes **SNMP v2c jen pro čtení** – na switchi se nic nemění ani neinstaluje. Používají se standardní MIB, takže funguje jakýkoli switch se SNMP:

| Data | MIB / OID |
|---|---|
| model, firmware, uptime | SNMPv2-MIB `system` |
| porty: stav, rychlost, duplex, název, popis | IF-MIB `ifOperStatus`, `ifHighSpeed`, `ifName`, `ifAlias`; EtherLike-MIB |
| MAC adresy na portech (po VLAN) | Q-BRIDGE-MIB `dot1qTpFdbPort` (záložně BRIDGE-MIB `dot1dTpFdbPort`) |
| VLANy na portech (netagované / tagované) | Q-BRIDGE-MIB `dot1qVlanStaticEgressPorts`, `…UntaggedPorts` |

- **Mapa:** switch je samostatný uzel. Jeho uplink je port, na kterém je MAC routeru; AP zapojená do switche se kreslí pod ním, každé s vlastní čárou (s rychlostí portu), kabelová zařízení na jeho portech jsou ve skupině **LAN**, obarvená podle sítě (LAN, IoT, DMZ…). Zařízení za AP zůstávají u toho AP (MAC patří nejhlubšímu zařízení, které ji vidí lokálně).
- **Stránka switche:** systém, panel **Porty** (všechny porty jako políčka; tabulka připojených portů s rychlostí, VLANy `U:`/`T:` a zařízeními) a diagnostika switche (tabulka MAC podle portů).
- **Nastavení SNMP na switchi** (Netgear GS724Tv4: System → SNMP → SNMP V1/V2 → Community Configuration): Management Station IP = adresa Home Assistantu (nebo LAN, např. `192.168.1.0` / `255.255.255.0`), Community String = vlastní community, Access Mode **Read Only**, Status **Enable**, pak **Add** (ne Apply).
- Test z libovolného Linuxu: `snmpwalk -v2c -c <community> <switch> 1.3.6.1.2.1.17.7.1.2.2.1.2`.
- LLDP není potřeba – stačí tabulka MAC adres.

### Porty a rychlost spojení

Stránka AP i routeru má panel **Porty**: každý fyzický port se stavem, vyjednanou rychlostí a duplexem, rolí a zařízeními, která jsou do něj zapojená (z tabulky MAC adres switche).

- Zařízení se **swconfig** (switch čipy jako Atheros/Qualcomm AR8xxx, MediaTek): porty switche z `swconfig dev <switch> show` (`link: port:N link:up speed:1000baseT full-duplex`). CPU port je samotné AP, uplink je port směrem k routeru. Zobrazují se jen porty použité ve `switch_vlan` (čip má často víc portů, než má zařízení zásuvek); bez `switch_vlan` se switch nepoužívá a ukážou se porty zařízení níže.
- Zařízení s **DSA** a bez switche (např. UniFi AP s jediným `eth0`, router se dvěma síťovkami): fyzická zařízení (`lan1`, `wan`, `eth0`…) z `ubus call network.device status` (`speed: "1000F"`). Ukážou se jen zařízení, která síť používá (členové bridge, zařízení rozhraní, `wan*`). Bez switche se za uplink bere jediný připojený port.
- Barvy: zeleně 1 Gb/s a víc, oranžově 100 Mb/s, červeně 10 Mb/s, čárkovaně = odpojeno; half-duplex je označený. **100 Mb/s místo 1 Gb/s** bývá poškozený nebo 4žilový kabel, případně zařízení, které víc neumí.
- Na **mapě** je u čáry ke každému AP rychlost jeho uplink portu a kabelová zařízení na portech AP mají rychlost svého portu (1 Gb/s zeleně, pod 1 Gb/s oranžově).

### Rádia a kanály

Stránka **Rádia** ukazuje všechna rádia všech AP v jedné tabulce a kontroluje nastavení:

| Sloupec | Zdroj |
|---|---|
| kanál (a frekvence), šířka, vysílací výkon, šum, čip | `iwinfo` – skutečné hodnoty; u kanálu `auto` ten, na kterém rádio opravdu vysílá, výkon po omezení hardwarem |
| nastavený kanál a výkon | `uci`/`network.wireless status` (ukáže se vedle skutečné hodnoty, když se liší) |
| vytížení kanálu teď, průměr a graf za poslední hodinu | `iw dev <if> survey dump` – `channel busy time` / `channel active time` mezi dvěma načteními AP (každých `poll_interval`) |

- **Upozornění a tipy:** dvě tvoje AP na stejném nebo překrývajícím se kanálu, 2,4 GHz mimo kanály 1/6/11, 40 MHz na 2,4 GHz, 5 GHz jen 20 MHz, kanál `auto`, DFS kanál (52–144), kanál vytížený nad 50 %, vysoký šum, 2,4 GHz vysílá silněji než 5 GHz na stejném AP (telefony se pak drží 2,4 GHz), různá nebo chybějící země.
- **Mapa kanálů** pro každé pásmo: které kanály každé AP zabírá i se šířkou; kanály 1/6/11 a DFS kanály jsou zvýrazněné.
- Stránka AP ukazuje v tabulce rádií skutečný kanál, šířku, výkon a vytížení kanálu.
- S `ha_sensors` má každé rádio i senzor `sensor.openwrt_admin_<ap>_<rádio>_channel_utilization` (%).
- **Sken okolí** (volba `radio_scan`, výchozí vypnuto, jen plný přístup): tlačítko **Skenovat** u každého rádia nebo pro všechna. Spustí `iwinfo <if> scan`; rádio na pár sekund přeskakuje po kanálech, připojení klienti můžou zaznamenat krátký výpadek. Výsledky zůstávají v paměti do restartu aplikace:
  - seznam okolních sítí pro každé rádio (SSID, BSSID, kanál, šířka i se sekundárním kanálem, signál, šifrování); vlastní AP se poznají podle BSSID (z `iwinfo`) nebo SSID a jsou označené,
  - sloupce obsazenosti kanálů pod mapou kanálů (počet cizích sítí na kanálu, výška podle síly signálu),
  - upozornění: silné cizí sítě (≥ −70 dBm) na tvém kanálu a návrh méně obsazeného kanálu (2,4 GHz: 1/6/11; 5 GHz: bloky v 36–48 pro tvou šířku – DFS a 149–165, které EU povoluje jen s nízkým výkonem, se nenavrhují).
- **Upravit rádia** (plný přístup): jeden formulář pro všechna rádia – kanál (povolené kanály z `iwinfo freqlist`, DFS označené, `auto`), šířka (z `iwinfo htmodelist`; starší iwinfo nevrací nic, pak podle rodiny rádia: rádio 802.11n nikdy nedostane VHT80), výkon (`iwinfo txpowerlist` nebo `auto`) a země pro všechna rádia. Změní se jen hodnoty, které se liší od současného nastavení. **Náhled změn** ukáže příkazy `uci` pro každé AP, **Použít** je zapíše (`uci commit wireless && wifi reload`, při chybě `uci revert wireless`). Klienti se na pár sekund odpojí; DFS kanál asi minutu nevysílá.
- **Navrhnout nastavení** předvyplní formulář: tvoje AP na různých kanálech (nejdřív vybírají rádia s nejvíc klienty), mimo kanály obsazené sousedy podle posledního skenu (2,4 GHz 1/6/11, 5 GHz 36–48; s *povolit DFS kanály* i 52–144), šířka na 2,4 GHz 20 MHz a na 5 GHz co nejširší, co rádio umí (max. 80 MHz), výkon: 5 GHz nejvyšší povolený, 2,4 GHz o 3 dB méně. U každé změny je důvod. Nic se nezapíše, dokud nedáš náhled a Použít. Bez skenu návrh jen rozdělí tvoje AP navzájem.

### Služby, adblock a banIP

Záložka **Služby** na stránce každého zařízení (router a AP: Přehled | Služby) ukazuje služby toho zařízení (`ubus call service list`, spouštění po startu z odkazů `S..` v `/etc/rc.d`): běží, dokončeno (jednorázové skripty jako adblock s kódem 0), zastaveno, selhalo (kód ≠ 0, když se má spouštět po startu), bez procesu (init skripty bez procd služby, např. `firewall`) a jestli se spouští po startu. Skripty, které jen něco nastaví při startu (`boot`, `sysctl`, `led`…), se neukazují. Stav se čte při otevření záložky (drží se 60 s, po každé akci znovu) – jen čtení, do logu zařízení se nic nezapisuje.

S plným přístupem: spustit, zastavit, restart, spouštět / nespouštět po startu. Každá akce nejdřív ukáže příkaz a provede se po **Použít**. `dropbear`, `network`, `rpcd`, `log`, `ubus`, `system` jdou jen restartovat, a to na pozadí za 2 s – bez nich by se aplikace na zařízení nedostala.

**adblock** (když existuje `/etc/init.d/adblock`): stav, počet blokovaných domén, seznamy, poslední běh a DNS backend.
- **Neblokuje** = adblock je zapnutý, ale blokovací seznam (`adb_list.overall`) je prázdný – typicky pozastavený z LuCI/příkazové řádky a zapomenutý, nebo se po startu routeru nestáhly seznamy. Pomůže **Obnovit blokování** nebo **Znovu načíst seznamy**.
- Když neblokuje, panel ukáže **proč**: poslední zprávy adblocku z `logread` (chyby zvýrazněné) a známou příčinu – **`/usr/bin/sort` je BusyBox místo GNU sort** (`coreutils-sort`). adblock 4.5 volá `sort` s GNU volbami; BusyBox je odmítne a každý seznam skončí `preparation of '…' failed, rc: 2` (stahování přitom funguje). Typicky po aktualizaci busyboxu, která přepíše odkaz. Oprava na routeru: `ln -sf /usr/libexec/sort-coreutils /usr/bin/sort` (nebo `apk add coreutils-sort`, když chybí), pak **Znovu načíst seznamy**. Aplikace jen čte, sama to neopravuje.
- **Pozastavit** na 15 min, 1 h, 4 h nebo do obnovení. Pozastavení na čas obnoví časovač přímo na routeru (`sleep` na pozadí, hlídá `/tmp/owadmin-adb-resume`), takže funguje, i když se mezitím restartuje Home Assistant; restart routeru pozastavení zruší (adblock normálně naběhne). Stránka ukazuje, kdy se blokování obnoví, a upozorní, když čas uplynul a adblock je pořád pozastavený.
- **Proč je blokovaná?** spustí `/etc/init.d/adblock search <doména>` (ve starších verzích `query` – pozná se samo): aktivní seznam a zálohy jednotlivých seznamů (ve kterém seznamu doména je). Smí i uživatel jen pro čtení.
- **Odblokovat (povolit) / Zablokovat** přidá doménu do `/etc/adblock/adblock.allowlist` / `adblock.blocklist` (a smaže ji ze druhého seznamu), pak `adblock reload` (desítky sekund). Povolení platí přesně – `ads.example.com` nepovolí `x.ads.example.com`. Seznamy pod tím jde upravit křížkem ✕.
- **Obnovení seznamů** – naplánování pravidelného znovunačtení seznamů (čas + dny, výchozí 4:30 denně). Je to jeden řádek v crontabu routeru se značkou `# owadmin adblock-reload` (nové naplánování ho nahradí, ✕ ho smaže); spustí `/etc/init.d/adblock reload` jen tehdy, když adblock není pozastavený z aplikace, a funguje i bez Home Assistantu. Jiné řádky crontabu s adblockem (LuCI timer, ručně) se ukážou jako *nastaveno jinde*. Aplikace podle potřeby zapne a spustí cron.

**banIP** (když existuje `/etc/init.d/banip`): stav (vypnuto / běží / neběží), počet prvků v sadách, seznamy. **Proč je blokovaná?** spustí `/etc/init.d/banip search <IP>` a ukáže sadu (např. `blocklistv4`, `cinsscorev4`). **Odblokovat / Zablokovat** pracuje s `/etc/banip/banip.allowlist` / `banip.blocklist` (IPv4/IPv6 adresa nebo síť CIDR); sady se znovu načtou jen když je banIP zapnutý. Samotný banIP (seznamy, země, rozhraní) se nastavuje v LuCI.

### DHCP (router)

Záložka **DHCP** na stránce routeru (Přehled | Služby | DHCP) pracuje s dnsmasq na routeru (`/etc/config/dhcp`):

- **Sítě a rozsahy** – u každé sítě s DHCP: podsíť, adresa routeru, dynamický rozsah (adresa sítě + `start` … + `start` + `limit` − 1, jako v LuCI), doba zápůjčky a obsazenost: statické zápůjčky v rozsahu, dynamické zápůjčky, volné adresy. S plným přístupem: úprava začátku, počtu, doby, zapnutí/vypnutí DHCP. Sítě se statickou adresou bez DHCP sekce jsou uvedené jako „Bez DHCP“ s možností DHCP zapnout. Když zbývá 5 a méně volných adres, objeví se upozornění.
- **Statické zápůjčky** (`dhcp.@host`) – jméno, MAC, IP, síť, „jméno do DNS“ (`dns=1`), stav online; hledání. Přidat / upravit / smazat. Navržená IP pro novou zápůjčku je první volná adresa **pod** dynamickým rozsahem (nemá ji jiná rezervace, zápůjčka, záznam v ARP ani místní jméno), aby rozsah zůstal volný pro ostatní zařízení.
  - Chyby změnu zastaví: neplatné jméno (písmena, číslice, pomlčka), MAC nebo IP, IP mimo sítě routeru, adresa sítě/broadcast/routeru, IP nebo MAC už v jiné rezervaci.
  - Varování se ukážou v náhledu: IP má teď zapůjčené jiné zařízení, leží v dynamickém rozsahu, používá ji místní jméno, nebo síť nemá DHCP.
- **Aktuální zápůjčky** (`/tmp/dhcp.leases`) se zbývajícím časem; **Udělat statickou** předvyplní formulář jménem, MAC a současnou IP.

Každá změna: náhled příkazů `uci` → **Použít** → `uci commit dhcp` a `/etc/init.d/dnsmasq reload` (DNS i DHCP běží dál); při chybě `uci revert dhcp`. Před první změnou dne aplikace udělá zálohu konfigurace routeru (stejně jako tlačítko Záloha). Anonymní sekce se čtou přes `uci -X` (jména jako `cfg0a1b2c`), takže úprava trefí správnou zápůjčku, i když mezitím přibyla jiná. Nová statická IP platí, až si zařízení obnoví zápůjčku. IPv6 (odhcpd) se nemění.

Záložka také upozorní na nesloučený `/etc/config/dhcp.apk-new` (nebo `dhcp-opkg`) – výchozí konfiguraci, která zůstala po aktualizaci balíčku; porovnej ji přes `diff -u` a smaž. Ostatní takové soubory (luci, uhttpd…) jsou v jednom sbaleném řádku – jsou neškodné, apk tvoji upravenou konfiguraci nikdy nepřepíše.

### DNS (router)

Záložka **DNS** na stránce routeru (Přehled | Služby | DHCP | DNS) pracuje se stejnou konfigurací dnsmasq (`/etc/config/dhcp`):

- **Test překladu** – spustí na routeru `nslookup <jméno> 127.0.0.1`, tedy se zeptá dnsmasq stejně jako klienti. Ukáže adresu (adresy), řetěz aliasu (alias → cíl → IP), **blokováno**, když je odpověď `0.0.0.0` (adblock), a **NXDOMAIN**, když jméno neexistuje; celý výstup je ve sbaleném řádku. Jen čtení, smí i uživatel jen pro čtení.
- **Místní jména** (`dhcp.@domain`, v LuCI „Hostnames“) – jméno → IPv4/IPv6 adresa; přidat, upravit, smazat, hledat. Jméno bez domény (`grafana`) se přeloží i jako `grafana.<místní doména>`; funguje i jméno ve vlastní doméně (`server.home`) nebo veřejná doména, kterou chceš doma posílat na vnitřní adresu (split DNS, např. web server v DMZ). Chyby: neplatné jméno nebo adresa, stejné jméno se stejnou adresou dvakrát, jméno, které už je alias. Varování: jméno už má jinou adresu (bude mít dvě), adresa je mimo sítě routeru.
- **Aliasy** (`dhcp.@cname`) – alias → cílové jméno; přidat, upravit, smazat. dnsmasq alias vrátí jen tehdy, když cíl zná sám (místní jméno, statická nebo aktuální zápůjčka) – jinak náhled varuje a v seznamu je „?“.
- **Nadřazené servery** – panel ukazuje, které servery se teď používají (z WAN přes `resolv.conf.auto`, nebo z dnsmasq, když je nastavené `noresolv`). Změnit je jde dvěma způsoby:
  - **Servery v dnsmasq (doporučeno)** – seznam `server` v dnsmasq s `noresolv=1`; má přednost před servery z WAN a mění se jen reloadem dnsmasq, bez výpadku internetu. Prázdné pole = zpět na servery z WAN. Předvolby: CZ.NIC ODVR, Cloudflare, Quad9, Google. Tady se přidávají a mažou i **přesměrované domény** (`server=/doména/ip`, např. firemní doména za VPN).
  - **Servery na rozhraní WAN** (červená sekce) – `network.wan.dns` (u WAN přes DHCP/PPPoE i `peerdns=0`); reload sítě, internet může na pár sekund vypadnout. Skript běží na routeru na pozadí, aby ho odpojení SSH nepřerušilo uprostřed. Dokud má dnsmasq vlastní servery, servery z WAN se nepoužijí (náhled upozorní).
  - Pojistky: před uložením se router zeptá každého nového serveru (`nslookup nic.cz <server>`) – neodpovídající označí, a když neodpoví žádný, změnu nepovolí. Po uložení router přeloží `nic.cz` přes sebe (několik pokusů); když to nejde, sám vrátí původní nastavení (servery, `noresolv`, `peerdns`). Servery s vlastním portem (`127.0.0.1#5053`, lokální DoH/DoT proxy) se předem netestují.
- **Nastavení DNS** (jen čtení) – místní doména, kolik statických zápůjček dává jméno do DNS (`dns=1`), ochrana proti rebind a její výjimky.

Změny fungují stejně jako u DHCP: náhled → **Použít** → `uci commit dhcp` + `/etc/init.d/dnsmasq reload`, při chybě `uci revert dhcp`, záloha konfigurace před první změnou dne, záznam do syslogu se jménem uživatele HA. Klienti můžou mít starou odpověď chvíli v mezipaměti; test překladu ukáže odpověď routeru hned.

### Reverse proxy (router, jen vnitřní sítě)

Záložka **Proxy** na stránce routeru (Přehled | Služby | DHCP | DNS | Proxy | Firewall) udělá ze jmen služby v LAN bez psaní portu: `http://jellyfin.docker.lan` → `192.168.1.10:8096`. Běží na **nginx na routeru** a je **jen pro vnitřní sítě** – bez certifikátů, nic se nepublikuje do internetu.

**Příprava routeru (jednou, ručně).** Aplikace na zařízení nic neinstaluje. nginx musí nahradit uhttpd, protože na portu 80 může poslouchat jen jeden server; LuCI pak běží přes nginx na stejné adrese a OpenWrt-Admin to neovlivní (s routerem mluví přes SSH):

```sh
apk update
apk add luci-nginx          # nebo luci-ssl-nginx pro LuCI přes HTTPS (self-signed)
/etc/init.d/uhttpd disable; /etc/init.d/uhttpd stop
/etc/init.d/nginx enable;  /etc/init.d/nginx restart
```

Záložka ukáže, jestli je nginx nainstalovaný a běží, jestli ještě běží uhttpd a jestli hlavní konfigurace nginx načítá `conf.d/*.conf` (na OpenWrt s UCI – výchozí stav – ano).

**Služby:** jméno, cílová IP a port, WebSocket (Home Assistant, Portainer, Node-RED…), **přístup ze sítí** (zaškrtni např. `lan` a `host`, IoT může zůstat venku) a volitelně **DNS jméno** – zajistí, aby jméno vedlo na adresu routeru v první vybrané síti (přidá ho, nebo přesměruje existující záznam, který vede jinam, např. na NPM na serveru; náhled to řekne). Sloupec DNS ukáže ✔ jen když jméno vede na router, **→ IP** s tlačítkem **DNS → router**, když proxy obchází. Úprava, zapnutí/vypnutí, smazání (smaže i DNS jméno, pokud ukazuje na router). **Otestovat z routeru** se zeptá routeru samotného na každé jméno (paralelně, pár sekund): přes BusyBox `nc` na `127.0.0.1:80` s hlavičkou `Host`, nebo – bez `nc` – přes `wget http://<jméno>/`, když jméno v DNS vede na router. Výsledky: odpovídá / neodpovídá / nginx běží, ale služba ne (502) / **není v nginx** (odpověděla LuCI – proxované služby posílají hlavičku `X-Owadmin-Proxy`) / nejde otestovat. Jen čtení, smí i uživatel jen pro čtení.

**Zastaralý soubor:** soubor pro nginx se přepisuje jen při změně. Panel Stav porovná soubor na routeru s tím, co by aplikace vygenerovala teď (otisk) – po aktualizaci aplikace nebo ruční úpravě ukáže upozornění s tlačítkem **Přegenerovat** (náhled → Použít, beze změny uci).

**Jak je zajištěno „jen vnitřní sítě“:**
- každá služba má `allow <podsíť>` vybraných sítí (+ `127.0.0.1` kvůli testu) a `deny all` – ostatní dostanou 403;
- nginx poslouchá na `80` jako LuCI, ne na `<IP LAN>:80` – server s konkrétní adresou by tu adresu převzal a `http://<router>/` by místo LuCI ukázal proxovanou službu;
- aplikace hlídá firewall: když je port 80/443 routeru z internetu otevřený nebo povolený (nebo zóna WAN přijímá vstup), přidání ani zapnutí služby **nedovolí**, dokud se to neopraví na záložce Firewall.

**Ukládání:** když hlavní konfigurace nginx nenastavuje `server_names_hash_bucket_size`, generovaný soubor ho nastaví (64, u dlouhých jmen 128). Služby jsou v `/etc/config/owadmin_proxy` (sekce `owa_px_<id>`), aplikace z nich generuje `/etc/nginx/conf.d/owadmin-proxy.conf` (ručně neupravovat – přepíše se). Náhled → **Použít**: změna uci (zatím bez commitu) → nový soubor → `nginx -t` → `nginx reload` → když nginx běží, `uci commit` (u DNS jména i `dnsmasq reload`). Když test selže nebo nginx spadne, vrátí se původní soubor i uci. Soubor se přidá do `/etc/sysupgrade.conf`. Záloha konfigurace před první změnou dne, záznam do syslogu se jménem uživatele HA.

**Home Assistant za proxy** potřebuje v `configuration.yaml` `http: use_x_forwarded_for: true` a `trusted_proxies: [<IP routeru>]`, jinak vrací 400.

#### Přístup z internetu (záměrně nepodporováno)

Proxy na routeru zůstává interní. Vystavit služby z routeru by vyžadovalo veřejné jméno (DDNS), certifikáty (Let's Encrypt, HTTP-01 nebo DNS-01), server bloky jen přes HTTPS, pravidlo firewallu otevírající 80/443, **oddělení LuCI od WAN** (jinak je přihlášení do routeru výchozí stránkou do internetu), autentizaci před službami a omezení počtu požadavků – a každá chyba vystaví samotný router. To je mimo rozsah aplikace; ta naopak službu neuloží, dokud je port 80/443 routeru dostupný z internetu.

Doporučené cesty:
- **Proxy na serveru** – Nginx Proxy Manager, Caddy nebo Traefik s přesměrováním 80/443 z routeru a automatickými certifikáty Let's Encrypt. Router zůstane zavřený.
- **Bez otevřených portů** – WireGuard na OpenWrt (interní jména jako `jellyfin.docker.lan` pak fungují i zvenku), Tailscale nebo Cloudflare Tunnel.
- **Obojí najednou** – veřejná jména na proxy na serveru, interní na proxy na routeru a split DNS na záložce **DNS**, aby se veřejné jméno doma překládalo na vnitřní adresu.

### WireGuard (router)
Záložka *WireGuard* u routeru. Potřebuje existující rozhraní WireGuard (`proto wireguard`, založené v LuCI) a `wireguard-tools` na routeru – aplikace nic neinstaluje.

- **Přehled:** po rozhraních adresa, port, veřejný klíč routeru, počet připojených; u peeru IP, stav (*připojený* = handshake do 3 minut, *nepřipojený*, *vypnutý*), poslední handshake, odkud a přenos. Upozornění, když UDP port není povolený z WAN.
- **Nový peer** – dvě možnosti:
  - *Vygenerovat na routeru (QR)* – při Použít router spustí `wg genkey`/`wg pubkey`/`wg genpsk`; konfigurace klienta a její QR kód se ukážou **jednou** (naskenovat aplikací WireGuard nebo stáhnout `.conf`). Soukromý klíč si router ani aplikace neukládají; po zavření okna je pryč (stačí založit nový peer).
  - *Vložit veřejný klíč klienta* – pro klienta, který si klíče dělá sám (aplikace v PC, jiný router). Výsledek ukáže konfiguraci s místem pro soukromý klíč klienta a PSK.
  - IP = první volná v síti rozhraní; tunel *jen domácí sítě* (síť WireGuardu + vnitřní sítě routeru) nebo *veškerý provoz* (`0.0.0.0/0, ::/0`); *DNS přes router* přidá WireGuard IP routeru jako DNS. *Adresa zvenku* (veřejná IP nebo jméno DDNS) se uloží k rozhraní (`owa_endpoint`) pro další peery.
- **Zapnout / vypnout / smazat:** uci + `uci commit network`, hned naživo přes `wg set` – bez `ifup`, ostatní peeři nevypadnou.
- **Nastavení rozhraní** (plný přístup): adresa, port, adresa zvenku; zóna firewallu (*lan* nebo vlastní *vpn*), když rozhraní žádnou nemá; otevření portu z WAN. Změna adresy nebo portu restartuje rozhraní (`ifup`). Vlastní pravidlo aplikace z WAN (`owa_wg_<iface>`) se při změně portu upraví samo; pravidlo nebo přesměrování založené jinde je potřeba upravit ručně (náhled ho jmenuje).
- **Nové rozhraní:** jméno, adresa (navrhne volnou `10.x.0.1/24`), port, zóna *lan* (klienti VPN jako zařízení v LAN) nebo vlastní zóna *vpn* (vstup na router, přesměrování do lan a internetu), volitelně pravidlo z WAN. Soukromý klíč si router vygeneruje sám. Změny rozhraní se ukládají s pojistkou (návrat, když se aplikace nepřipojí).
- **Není nainstalováno:** záložka ukáže `apk update && apk add luci-proto-wireguard` (stáhne i `wireguard-tools` a `kmod-wireguard`).
- **Senzory v HA** (`ha_sensors: true`): `sensor.openwrt_admin_wg_<iface>_connected`, `binary_sensor.openwrt_admin_wg_<iface>_<peer>`.
- **Tajné klíče:** soukromý klíč rozhraní a PSK se odstraní už na routeru při čtení; aplikace je nikdy neukazuje, neloguje ani neukládá.

### Firewall (router)

Záložka **Firewall** na stránce routeru čte fw4 (na fw3 – OpenWrt 21.02 a starší – ukáže omezený přehled jen pro čtení): `uci show firewall`, skutečné pořadí zón na rozhraních z `fw4 print` (která zóna dostane provoz z rozhraní jako první) služby, které na routeru poslouchají, z `netstat` (nebo `ss`) a rozhraní WAN podle výchozí cesty (`ip route`), takže funguje, ať se WAN jmenuje jakkoli.

- **Kontroly** nahoře: rozhraní WAN v zóně se vstupem ACCEPT (router je z internetu dostupný kromě toho, co blokuje pravidlo – otevřené služby se vypíšou), zóna WAN s průchodem ACCEPT, síť nebo rozhraní ve více zónách (platí jen první, pravidla ostatních ne), WAN bez maškarády, staré include z fw3 (`/etc/firewall.user`), které fw4 ignoruje.
- **Co je otevřené z internetu** – přesměrování portů (`redirect` z WAN), pravidla ACCEPT z WAN a služby na routeru se stavem: otevřená (nic ji neblokuje), povolená pravidlem, blokovaná pravidlem, port přesměrovaný jinam (DNAT má přednost), zavřená politikou zóny. Celý seznam poslouchajících služeb je ve sbalené části.
- **Mapa zón** – řádky = odkud, sloupce = kam; sloupec „router“ je vstup na samotný router (politika input zóny), ostatní sloupce průchody mezi zónami, na diagonále politika forward uvnitř zóny. „+ N pravidel“ = výjimky pro konkrétní porty nebo adresy.
  - S plným přístupem jde mapu **upravovat klikáním**: kliknutí políčko přepne (změněná jsou čárkovaná, „Vrátit“ je vrátí) a „Náhled změn“ uloží všechny najednou s pojistkou. Sloupec router nastavuje input zóny na ACCEPT/REJECT, úhlopříčka její politiku forward, ostatní políčka přidají sekci `forwarding` (pojmenovanou `owa_zf_<id>`; vypnutou sekci pro stejnou dvojici jen zapnou) nebo smažou ty zapnuté. Pravidla mají dál přednost; průchod je jednosměrný (odpovědi projdou vždycky).
  - Červeně v náhledu: otevření routeru, jiné zóny nebo zóny samotné provozu z internetu a zavření vstupu ze zóny, odkud se připojuje aplikace, když její port SSH nepovoluje žádné pravidlo. Upozornění: celá zóna dostane přístup do jiné, zóna přijde o internet, zavření vstupu bez pravidel pro DHCP/DNS, výjimky z pravidel, které platí dál, zóna s WAN i dalšími sítěmi (změna platí pro všechny), zóna bez rozhraní.
- **Přesměrování portů** a **pravidla** v pořadí konfigurace (první shoda vyhrává) – zóny, protokol, porty, zdrojová IP/MAC, časové podmínky; pravidla, která zahazují provoz konkrétních zařízení, mají štítek „blokace“. Vlastní soubory v `/etc/nftables.d/` se jen vypíšou.

S plným přístupem jde existující pravidla a přesměrování **zapnout a vypnout** (zapnutí přesměrování upozorní, že otevře port).

**Přesměrování portů** (plný přístup) – **nové**, **upravit** a **smazat** (✕) v panelu Přesměrování portů; upravit jdou i přesměrování vytvořená v LuCI.
- Název, protokol (TCP, UDP, TCP+UDP), port z internetu (jeden port nebo rozsah `5000-5010`), cílová IP (nabídka ze zápůjček a statických zápůjček DHCP), port uvnitř (prázdný = stejný; rozsah musí být stejně velký) a volitelně **Jen z adresy** – jedna IP nebo síť (CIDR), která smí přesměrování používat.
- Zdrojová zóna je zóna WAN, cílová zóna se určí podle IP (`ip -4 addr` + zóna rozhraní z `fw4 print`). Nová přesměrování dostanou pojmenovanou sekci `firewall.owa_fwd_<id>` (`target=DNAT`).
- Chyby náhled zastaví: neplatný port nebo IP, IP mimo sítě routeru nebo ve WAN, různě velké rozsahy, stejný port už přesměrovaný jinam (fungovalo by jen první přesměrování).
- Upozornění: na portu poslouchá sám router (z internetu pak na něj nepůjde), často napadané porty (SSH, RDP, SMB, databáze, MQTT…) bez „Jen z adresy“, velký rozsah, IP není statická zápůjčka DHCP (může se změnit), adresa samotného routeru.
- Ukládá se s pojistkou.

**Pravidla firewallu** (plný přístup) – **+ Nové pravidlo** pod tabulkou pravidel a **↑ ↓**, **Upravit** a **✕** u každého pravidla (i u pravidel z LuCI).
- Pravidlo: název, akce (povolit / odmítnout / zahodit), odkud (zóna nebo kterákoli) a volitelně jen z IP / sítí / MAC, kam (router, zóna nebo kamkoli) a volitelně jen na IP / sítě, protokol (vše, TCP, UDP, TCP+UDP, ICMP) a porty (jeden, rozsahy, víc). IP jde vyloučit přes `!`. Rodina IP se nastaví sama.
- **Záleží na pořadí** – ve fw4 platí první pravidlo, které sedí. Nové pravidlo jde na konec, na začátek, nebo **před zvolené pravidlo**; existující se posouvají ↑ ↓ (`uci reorder`). Příklad: *IoT bez internetu kromě jednoho zařízení* = „povolit 10.10.20.5 → wan“ **před** „odmítnout 10.10.20.0/24 → wan“.
- Kontroly: chybné vstupy; **červeně** povolení z internetu na router (s výčtem napadaných portů) nebo do celé zóny a pravidla, která by nejspíš přerušila SSH aplikace; upozornění na pravidlo bez účinku (zóna to už povoluje / zakazuje), pravidlo **zastíněné** dřívějším s opačnou akcí (nikdy nezabere), pravidlo, které **zastíní** pozdější výjimku, a smazání výchozího pravidla OpenWrt.
- Pravidla s volbami, které formulář nezná (čas, ICMP typy, limity…), jde jen zapnout, posunout a smazat – upravit v LuCI. Nová pravidla mají pojmenovanou sekci `owa_rule_<id>`. Ukládá se s pojistkou.

**Ochrana proti odříznutí správy.** Při čtení firewallu si aplikace poznamená, odkud se připojuje (`$SSH_CLIENT`: svou IP a port SSH na routeru), a zónu té IP. Náhled se ukáže červeně, když by změna nejspíš přerušila její SSH: vypnutí nebo smazání pravidla ACCEPT, které z té zóny povoluje port SSH (pokud ho nepovoluje už politika zóny), zapnutí pravidla REJECT/DROP, které ho blokuje, přesměrování z té zóny na portu SSH, nebo blokace MAC počítače, na kterém aplikace běží (ten přijde jen o internet). Je to upozornění, ne zákaz – změnu jde uložit, a když aplikaci opravdu odřízne, pojistka router po 90 s vrátí do původního stavu.

**Blokovaná zařízení** (nahoře na záložce; také „⛔ internet“ u klienta v tabulkách klientů, které otevře formulář s vyplněným zařízením) – blokuje přístup do internetu podle MAC; v domácí síti zařízení funguje dál:
- **teď na** 15 min – 24 h, **do** data a času (čas routeru), **rozvrh** (od–do a dny; když je „do“ dřív než „od“, blokace končí ráno dalšího dne) nebo **trvale**. Jedna i více MAC, volitelný popis.
- Aplikace vytvoří pravidlo firewallu v pojmenované sekci `firewall.owa_blk_<id>` (`src='*'`, `dest=<zóna WAN>`, `src_mac`, `target=REJECT`) a u časových blokací řádky cronu v `/etc/crontabs/root` končící `# owadmin <sekce> on|off|until`. Cron běží v místním čase routeru: rozvrh pravidlo zapíná a vypíná, dočasná blokace v danou minutu smaže pravidlo i svůj řádek cronu. Funguje i při vypnutém Home Assistantu a po restartu routeru (dočasná blokace, jejíž konec proběhl při vypnutém routeru, se ukáže jako „mělo skončit“ – odeber ji ručně). Časové volby fw4 se nepoužívají, protože není jisté, jestli berou UTC, nebo místní čas, a rozsahy přes půlnoc neřeší.
- Seznam ukazuje čas routeru, každou blokaci s režimem, zbývajícím časem a jestli teď platí. **Odblokovat** smaže pravidlo i jeho řádky cronu. Blokovací pravidla nevytvořená aplikací (DROP/REJECT s MAC nebo IP) jsou uvedená jako vlastní pravidla a jde je zapnout a vypnout; pravidlo omezené na některé porty to uvádí.
- Upozornění v náhledu: zařízení už je blokované, MAC vypadá jako náhodná (soukromá) – telefony ji můžou změnit, rozvrh začíná hned nebo později.
- Ukládá se s pojistkou; ta zálohuje a vrací i `/etc/crontabs/root` spolu s konfigurací firewallu a podle potřeby zapne a restartuje `cron`.

**Pojistka při ukládání.** Změny firewallu (a později sítí a VLAN) se ukládají jako „apply with rollback“ v LuCI: zařízení si zazálohuje dotčenou konfiguraci do `/tmp/owadmin-rb/<token>/`, spustí odpočet 90 s, změnu provede na pozadí (aby ji nepřerušilo odpojení SSH) a spustí `fw4 check` – když kontrola selže, záloha se vrátí hned. Aplikace pak otevře nové SSH spojení a změnu potvrdí. Když se připojit nejde (změna ji odřízla), zařízení po 90 s samo vrátí zálohu, znovu načte a zapíše do logu `rollback … not confirmed`. Před první změnou dne se konfigurace zálohuje jako u DHCP. Dokud změna čeká na potvrzení, další změna, restart nebo upgrade balíčků téhož zařízení se odmítne se zbývajícím časem (návrat by ji jinak vrátil taky). Když se konfigurace na zařízení mezi náhledem a **Použít** změnila (LuCI, jiná záložka nebo uživatel), nic se neuloží a aplikace požádá o nový náhled – náhled si pamatuje otisk konfigurace, ze které vznikl (`uci show <balík> | md5sum`, čte se spolu s daty).

### VLAN a sítě

Stránka **VLAN** (horní lišta) načte sítě a SSID routeru a všech AP najednou a ukáže je v jedné tabulce – jen čtení, na zařízeních se nic nemění. Klíče a hesla se odfiltrují už na zařízení (`grep -v`), do aplikace vůbec nedorazí.

- **Řádky** jsou podle toho, jak jde provoz po kabelu k routeru (uplink): číslo VLAN, nebo „bez tagu“. Jména sítí se na zařízeních často liší (`HOST` / `host`), proto se párují podle VLAN, ne podle jména.
- **V každé buňce**: síť (adresa, nebo `none` = AP ji jen přemosťuje), 📶 SSID s pásmy (přeškrtnuté = vypnuté), 🔌 porty, kde je VLAN vyvedená (např. přístupový port), most. Záhlaví sloupce ukazuje, jak zařízení VLAN zapisuje a který port je jeho uplink.
- Podporované zápisy VLAN: **swconfig** (starší HW se switchem: `switch_vlan`, `eth0.<vid>`; CPU port = tagovaný ve všech VLAN, uplink = port tagovaný v nejvíc VLAN), **DSA** (`bridge-vlan`, `br-lan.<vid>`), **VLAN na portu bez switche** (`eth1.<vid>`, zařízení `8021q` nebo jen jméno v portech mostu) a starý zápis **19.07** (rozhraní `type=bridge` + `ifname`).
- **Kontroly** – chyby: stejné VLAN zařízení ve dvou mostech (platí jen jeden, sítě se můžou spojit), VLAN použitá, ale nenastavená na switchi zařízení, SSID u sítě, která neexistuje, stejné SSID v různých sítích na jednom AP nebo v různých VLAN na různých AP (při přechodu se klient ocitne v jiné síti), VLAN, kterou AP používá, ale router ji nemá. Upozornění: AP má adresu i v jiné než správcovské síti (je z ní dostupné – použij proto `none`), výchozí brána u víc sítí, holý CPU port vedle svých VLAN v mostu, SSID v síti, která nikam nevede, adresa AP mimo síť routeru v té VLAN.
- **Spravovaný switch** (když je v `switches`): vlastní sloupec čtený přes SNMP (Q-BRIDGE-MIB – členové VLAN, netagované porty, PVID). V buňce každé VLAN jsou porty s **T** (tagovaně) / **U** (netagovaně) a se zařízením na portu; volné odpojené porty jen jako počet. V řádku bez tagu je vidět, o kterou VLAN switche jde (tu netagovanou na portu k routeru). Porty k routeru a AP se najdou podle MAC zařízení v tabulce switche, nebo podle popisu portu se jménem zařízení.
- Kontroly switche: port k AP nebo routeru nemá VLAN, kterou zařízení používá, má ji netagovaně, ačkoli ji zařízení čeká tagovanou, nebo má jinou netagovanou (nativní) VLAN než router; VLAN na portech switche, ale ne na portu k routeru; víc netagovaných VLAN na jednom portu; PVID jiné než netagovaná VLAN; VLAN, kterou zařízení nepoužívá (jen upozornění); zařízení, jehož port se nepodařilo najít. Bez switche stránka vysvětlí, co musí switch přenášet. Na switch se nic nezapisuje.

**Nová síť na routeru** (plný přístup, router s fw4) – formulář na stránce VLAN založí celou síť najednou: název, VLAN ID (navrhne volné), kudy VLAN povede, adresa routeru s maskou (navrhne volnou podsíť), rozsah DHCP a zóna firewallu. Jeden náhled ukáže všechny příkazy `uci` pro network, dhcp i firewall a uloží se najednou s pojistkou.
- Způsob VLAN podle routeru: **DSA** s bridge-vlan → nová sekce `bridge-vlan` (tagovaně na zvolených portech, obvykle uplink), rozhraní na `<most>.<VLAN>`; **swconfig** → nová `switch_vlan` (CPU port + zvolené porty tagovaně) a most `br-<síť>`; **VLAN na portu bez switche** → zařízení `8021q` `<port>.<VLAN>` a most `br-<síť>`. DSA bez VLAN filtrování se nemění (zapnutí by změnilo celou LAN) – stránka popíše, jak ho zapnout v LuCI.
- Zóna: **nová** (izolovaná – internet volitelně, do ostatních sítí ne, na router jen DHCP a DNS přes pravidla `Allow-<zóna>-DHCP/DNS`), **existující**, nebo žádná. Nové sekce mají jména `owa_bv_/owa_sv_/owa_vd_/owa_br_/owa_zn_/owa_zf_/owa_r_<síť>`.
- Chyby: název nebo VLAN už existuje, podsíť se překrývá, rozsah DHCP mimo síť, obsazené jméno zóny. Upozornění: veřejný rozsah, bez internetu, důvěryhodná existující zóna, VLAN je ještě potřeba přidat na switch a AP (a které AP ji už mají).
- **Smazání sítě** (✕ ve sloupci routeru): smaže rozhraní a uklidí jen to, co používala jen ona – její most, VLAN zařízení, `switch_vlan` / `bridge-vlan`, sekci DHCP a zónu i s průchody a pravidly (ze sdílené zóny jen odebere síť). Nenabízí se u lan, wan, sítě, přes kterou se aplikace připojuje, a rozhraní bez IP (např. WireGuard). Červené upozornění, když VLAN ještě používají AP.

**VLAN na AP** (plný přístup) – VLAN, kterou má router, jde přidat na AP přímo z tabulky: **+ přidat** v buňce AP, nebo **+ na všechna AP** u řádku. Na AP aplikace založí VLAN tak, jak ji AP zapisuje (swconfig: nová `switch_vlan` s CPU portem a uplinkem tagovaně; DSA: `bridge-vlan` s uplinkem tagovaně; port bez switche: zařízení `8021q` `<port>.<VLAN>`), most `br-<síť>` a síť **bez adresy** (`proto none` – AP ji jen přemosťuje, DHCP a bránu dává router). Síť dostane jméno podle routeru (s příponou, když ho AP už používá).
- Každé AP se uloží zvlášť s pojistkou; když se jedno nepovede, další se už nemění. Síť AP se znovu načte – klienti na něm se na pár sekund odpojí.
- Náhled upozorní, když port spravovaného switche k AP VLAN ještě nemá (na switch aplikace nezapisuje), a že síť zatím nemá SSID – připojení SSID je další krok.
- **✕** u sítě na AP ji odebere i s mostem a VLAN – ne u nativní sítě, správcovské sítě a sítě s připojeným SSID.

**SSID v síti VLAN** – na stránce SSID se síť nového SSID vybírá **podle VLAN** (např. „VLAN 30 (HOST / host)“); každé AP použije své jméno té sítě a rádia AP, které ji nemá, nejdou vybrat. Existující SSID jde **přesunout do jiné sítě** (Síť: beze změny / VLAN …) – náhled ukáže novou síť pro každé AP a upozorní, že se klienti připojí už do ní. Ze stránky VLAN má síť na AP bez SSID odkaz **📶 přidat SSID**, který otevře formulář s předvybranou VLAN. Nová síť tak jde switch (ručně, s kontrolou) → router (Nová síť) → AP (+ přidat) → Wi-Fi (přidat SSID).

### Statistiky

Stránka **Statistiky** (volba `stats`, ve výchozím stavu zapnutá) ukazuje, co síť dělá teď a za poslední hodinu:

| Panel | Zdroj |
|---|---|
| stahování/odesílání WAN, rozhraní (WAN, LAN, každá VLAN, tunely): RX/TX, pakety/s, špička, graf za poslední hodinu | router `/proc/net/dev` |
| teplota CPU a zátěž routeru | `/sys/class/thermal/thermal_zone*/temp`, `/proc/loadavg` |
| ping: cíle v internetu (`ping_targets`), brána poskytovatele, AP a switche – poslední/průměrná odezva, ztráta, pruh historie | `ping -c 1 -W 1` na routeru; router samotný = odezva SSH z aplikace |
| kdo nejvíc vytěžuje internet (top `top_clients`) | **nlbwmon** (`nlbw -c json -g mac,ip`), když na routeru běží, jinak **conntrack** (`/proc/net/nf_conntrack`) |
| aktuální provoz Wi-Fi klientů | rozdíl `bytes` z hostapd mezi dvěma načteními AP |
| nejvytíženější porty switche – i provoz mezi zařízeními uvnitř sítě (např. notebook ↔ server), který neprochází routerem | SNMP IF-MIB `ifHCInOctets`/`ifHCOutOctets` (záložně 32bitové `ifInOctets`/`ifOutOctets`) |

- Router a switche se čtou každých `stats_interval` sekund (výchozí 5) přes **jedno trvalé SSH spojení** (žádné nové přihlášení pokaždé, nic v logu routeru). AP se dál čtou podle `poll_interval`.
- Na zařízeních se nic neinstaluje. `nlbwmon` se použije jen tehdy, když už na routeru je; `traffic_source` umí vynutit `nlbwmon`, `conntrack` nebo to vypnout (`off`).
  - **nlbwmon** obnovuje data po svém `refresh_interval` (výchozí 30 s), rychlost je proto průměr za ~90 s. Navíc dává součet za aktuální účetní období.
  - **conntrack** potřebuje `net.netfilter.nf_conntrack_acct=1` (výchozí v OpenWrt; ověření `cat /proc/sys/net/netfilter/nf_conntrack_acct`). Počítá se jen IPv4 provoz mezi LAN/VLAN a internetem, včetně přesměrovaných portů. Se zapnutým **flow offloadingem** jdou pakety mimo conntrack a část provozu chybí.
- Cíle pingu musí být IP adresa nebo jméno; nic jiného se nepinguje (žádné skenování).
- Historie (1 hodina) je jen v paměti a po restartu aplikace zmizí. Na dlouhodobou historii zapni `ha_sensors`.
- **Mapa:** čáry k AP a switchům ukazují aktuální provoz na jejich přívodu (`↓` k zařízení / `↑` od něj) z čítačů portů switche, čára z internetu provoz WAN, kabelová zařízení na portech switche provoz svého portu. Nad polovinou rychlosti portu červeně a silně.
- **Stránka switche** má v tabulce portů sloupec *Provoz*, **stránka routeru** ukazuje u každého rozhraní RX/TX teď, tabulky **Klienti** mají sloupec *Teď ↓/↑* a přehled dlaždice *Internet* a *WAN*.

#### Senzory v Home Assistantu

S `ha_sensors: true` aplikace každých `ha_sensors_interval` sekund zapisuje statistiky do Home Assistantu přes jeho REST API (`homeassistant_api`, MQTT není potřeba):

| Entita | Stav |
|---|---|
| `sensor.openwrt_admin_<router>_<rozhraní>_rx` / `_tx` | Mbit/s (`device_class: data_rate`) |
| `sensor.openwrt_admin_<router>_<rozhraní>_packets` | pakety/s |
| `sensor.openwrt_admin_<router>_cpu_temperature`, `…_load` | °C, zátěž |
| `sensor.openwrt_admin_ping_<jméno>` / `binary_sensor.openwrt_admin_ping_<jméno>` | odezva v ms (atribut `loss_1h`) / dostupnost on/off |
| `binary_sensor.openwrt_admin_internet` | on, když odpovídá aspoň jeden cíl v internetu |
| `sensor.openwrt_admin_top_clients` | počet aktivních klientů; atribut `clients` = seznam (jméno, IP, MAC, download, upload v Mbit/s) |
| `sensor.openwrt_admin_<switch>_port<N>_down` / `_up` | Mbit/s, jen připojené porty |
| `sensor.openwrt_admin_<ap>_<rádio>_channel_utilization` | % (atributy kanál, htmode, výkon, šum) |
| `sensor.openwrt_admin_<ap>_clients` | Wi-Fi klienti na AP (atribut `ssids` = počet po SSID); `unavailable`, když je AP offline |
| `sensor.openwrt_admin_<ap>_<ssid>_clients` | klienti SSID na AP, obě pásma sečtená (atributy `network`, `bands` = po pásmech) |
| `sensor.openwrt_admin_<ap>_<ssid>_<pásmo>_clients` | klienti SSID na AP v jednom pásmu – `2_4ghz`, `5ghz`, `6ghz` (atributy `band`, `network`) |
| `sensor.openwrt_admin_ssid_<ssid>_clients` | klienti SSID na všech AP (atribut `aps` = po AP) |

Entity vzniknou při prvním zápisu. Nemají `unique_id`, takže je nejde přejmenovat v UI, a po restartu HA se objeví znovu s další aktualizací. Počty klientů nahrazují skripty na AP, které je posílaly přes MQTT – na AP nemusí běžet nic. Mají `state_class: measurement`, takže HA drží dlouhodobé statistiky a jdou do InfluxDB a do **Grafany**. Stránka Nastavení ukazuje, kolik entit se posílá, a poslední chybu.

### Nová zařízení v síti

Když se v síti objeví zařízení (MAC adresa), které aplikace ještě nikdy neviděla – na Wi-Fi, na portu AP nebo v ARP tabulce routeru – pošle upozornění do Home Assistantu (zvoneček, `persistent_notification`). Je v něm jméno (pokud je známé), MAC, IP, síť/VLAN a kde zařízení je (AP + SSID, port AP, router). S `notify_service` (např. `notify.mobile_app_telefon`) jde upozornění i do té služby.

- Při **prvním spuštění** se všechna zařízení, která jsou zrovna v síti, berou jako známá – žádná záplava upozornění. Seznam je v `/data/known_devices.json` (smazáním souboru se začne znovu).
- Zařízení poprvé viděná za posledních `new_device_hours` hodin (výchozí 24, 0 = vypnuto) mají v tabulkách klientů a na stránce routeru štítek **nové**.
- Telefony používají pro každou Wi-Fi **náhodnou (soukromou) MAC**; takové adresy jsou v upozornění označené. `notify_random_mac: false` je vynechá.
- Samotné AP a router se nehlásí.

### Historie klientů, roaming a neznámá zařízení

Stránka **Historie** ukazuje, kde byla zařízení připojená – přes Wi-Fi i kabelem: řádek na zařízení, časová osa obarvená podle AP / switche / routeru (Wi-Fi: vyšší pruh = 5/6 GHz, nižší = 2,4 GHz; kabel = čárkovaný pruh; najetím myší SSID nebo port, síť, čas a rozsah signálu). Období 24 h, 7 dní nebo 30 dní; **Vše / Wi-Fi / Kabel / Neznámá**; filtr podle jména / IP / MAC / sítě, podle AP nebo jen klienti s přechody.

- Sloupec **Síť**: rozhraní routeru, do jehož podsítě patří IP zařízení (`lan · LAN`, `guest · VLAN 30`), stejně jako na mapě. Dokud IP není známá, aspoň síť SSID na AP (`guest (síť na AP)`).
- **Kabelová zařízení:** z tabulek MAC adres portů AP / switchů (stejně jako mapa, `wired.locate`) – AP nebo switch + port; zařízení, které je jen v ARP routeru (zapojené do routeru nebo nespravovaného switche) = router, port neznámý. Switch tichou MAC po pár minutách zapomene, proto úsek na kabelu končí až po 10 minutách bez vidění. Přesun na jiný port / AP nebo mezi Wi-Fi a kabelem je událost **přepojení**. MAC viděná na Wi-Fi za posledních 24 h se nikdy nezapíše jako kabel u routeru (její AP může být zrovna offline), a MAC viděná na Wi-Fi za posledních 10 minut ani jako kabel na portu switche (telefon, který na chvíli spadl z Wi-Fi, je ještě v tabulce switche). Zařízení vidět jen na portu vedoucím k jinému spravovanému AP / switchi nebo jen v ARP routeru zůstává na posledním hlubším portu (AP zapomnělo MAC dřív než switch nad ním).
- **Neznámá** = zařízení bez jména od správce: není v `names`, není pojmenované v aplikaci, v registru zařízení Home Assistantu ani nemá rezervaci DHCP na routeru (jen jméno z DHCP, nebo žádné; rezervace platí i ve chvíli, kdy má zařízení aktivní zápůjčku). U každého: kdy se poprvé objevilo, připojeno teď / naposledy, kde se připojilo (AP + SSID, nebo AP / switch + port) a síť. Nahoře ta, která jsou připojená teď. Štítek **nové** je stejný jako u upozornění na nová zařízení (`new_device_hours`). Odkaz „historie“ je i u každého zařízení v tabulce na stránce routeru.
- **Pojmenovat… / Uložit jako známé** (jen plný přístup) u každého neznámého zařízení a v detailu zařízení: jméno (předvyplněné jménem z DHCP) a nepovinná poznámka (co to je, kde to je). Prázdné jméno zařízení jen označí jako známé. Ukládá se jen v aplikaci (`/data/device_names.json`, i kdo a kdy) – na zařízeních se nic nemění. Jméno se použije všude v aplikaci (klienti, mapa, router, upozornění); přednost má `names`, Home Assistant až po něm. **Zapomenout jméno** v detailu nebo v Nastavení → Jména zařízení (seznam pojmenovaných v aplikaci). **Přidat rezervaci DHCP** otevře záložku DHCP routeru s předvyplněnou MAC, jménem a sítí (stálá IP a jméno i na routeru, ukládá se s obvyklým náhledem).

- **Přechody** = přesun na jiné AP bez výpadku delšího než 90 s. **Skákání** = A → B → A do 10 minut – klient se nemůže rozhodnout; obvykle slabé překrytí nebo podobný signál z obou AP (snížit výkon jednoho AP nebo nastavit minimální signál).
- Kliknutím na zařízení se ukážou jeho události: připojení, přechod AP (signál před → po), změna pásma na stejném AP, odpojení (s dobou trvání a posledním signálem).
- Odkaz „historie“ u každého klienta v tabulkách klientů otevře jeho detail.
- Zapisuje se při každém čtení (`poll_interval`) do `/data/client_history.sqlite` po úsecích (MAC, AP / switch / router, rozhraní nebo port, SSID, pásmo, síť, VLAN, IP, od–do, signál min/max); databáze ze starší verze dostane nové sloupce sama (starší úseky bez sítě). Začátek se bere z doby připojení klienta, takže je přesný; nové připojení mezi čteními se pozná. Klienti AP, které neodpovědělo, se neukončují (pokračují, až zase odpoví). Z AP se nečte nic navíc.
- `client_history_days` (výchozí 30, 0–365, 0 = vypnuto, stránka zmizí). Starší úseky se mažou jednou denně. Smazáním souboru se začne znovu.

### Aktualizace

Každých `update_check_hours` (výchozí 12) spustí aplikace na každém zařízení postupně `apk update` + `apk list --upgradable` (starší zařízení `opkg update` + `opkg list-upgradable`). Přehled ukazuje počet balíčků k aktualizaci (dlaždice a na každé kartě), stránka zařízení je vypíše s nainstalovanou a novou verzí. Tlačítko **Zkontrolovat aktualizace** seznam hned obnoví; po **Upgrade balíčků** se zkontroluje znovu.

Výsledek z doby před změnou firmwaru (`sysupgrade`, jiná verze nebo revize z `ubus call system board`) nebo před posledním restartem zařízení (start = teď − uptime je později než kontrola) se zahodí a hned se spustí nová kontrola (pokud `update_check_hours` není 0). Jinak by stránka dál vypisovala balíčky ze starého image.

**Jen vybrané balíčky:** v seznamu na stránce zařízení zaškrtni balíčky a dej **Aktualizovat vybrané** – spustí `apk upgrade <balíčky>` (`opkg upgrade <balíčky>`); závislosti, které potřebují novější verzi, se aktualizují s nimi. Balíčky svázané s jádrem nebo základem systému (`kmod-…`, `kernel`, `base-files`, `busybox`, `procd`…) mají štítek **jádro** a ve výchozím stavu nejsou zaškrtnuté – kmod musí sedět k jádru, řeší se celým firmwarem. **Upgrade balíčků** v akcích zařízení dál aktualizuje vše. Přijmou se jen jména z poslední kontroly.

**Málo místa na overlay (pod 1 MiB, např. zařízení s 8 MB flash):** upgrade balíčků je zablokovaný – každý nový balíček se uloží na overlay celý vedle verze v ROM, nevejde se a může nechat balíčky v různých verzích (např. `hostapd-common` novější než `wpad-basic-mbedtls`, pak apk odmítne jakoukoli instalaci). Taková zařízení aktualizuj novým imagem (firmware-selector + `sysupgrade`). U jednoho malého balíčku nabídne seznam aktualizací **Přesto zkusit**. Typické chyby apk / opkg (došlo místo, `unable to select packages … breaks:`) dostanou pod výstupem srozumitelnou nápovědu.

Nová **verze OpenWrt** se zjišťuje z `https://downloads.openwrt.org/.versions.json` (HA potřebuje internet): přednost má novější verze stejné řady (např. 25.12.2 → 25.12.3), jinak novější stabilní řada. Firmware aplikace neaktualizuje – na to firmware-selector a `sysupgrade`.

### Zálohy konfigurace

Tlačítko **Zálohovat teď** na stránce AP nebo routeru (plný přístup) a jednou za `backup_interval_days` (výchozí 7) automatická záloha spustí na zařízení `sysupgrade -b`. Archiv se přenese přes SSH a uloží do `/data/backups/<zařízení>/<zařízení>-RRRR-mm-dd_HHMMSS.tar.gz` aplikace; drží se posledních `backup_keep` (výchozí 10). `/data` je součástí záloh Home Assistantu, takže konfigurace AP se zálohují spolu s HA.

- Archiv obsahuje **hesla Wi-Fi a klíče** – stáhnout ho může jen uživatel s plným přístupem (odkaz v seznamu záloh).
- **Obnova:** soubor nahrát na zařízení (např. `scp soubor.tar.gz root@ap:/tmp/`) a spustit `sysupgrade -r /tmp/soubor.tar.gz && reboot`, nebo LuCI → Systém → Zálohování / Flash firmware → Obnovit. Aplikace sama neobnovuje.
- Které soubory se zálohují, určuje na zařízení `/etc/sysupgrade.conf` (stejně jako pro `sysupgrade`).

### Odpojení a blokace Wi-Fi klientů

V tabulkách klientů (stránka AP, **Klienti**) mají uživatelé s plným přístupem nabídku **Odpojit…**:
- **jen odpojit** – klient se odpojí (deautentizace) a obvykle se hned připojí znovu; hodí se, aby přešel na bližší AP nebo aby se zaseklé zařízení znovu připojilo,
- **+ blokovat 10 min / 1 h / 24 h** – odpojí a po tu dobu nepustí zpět na **všech AP, která vysílají stejné SSID** (jinak by se připojil k jinému AP).

Blokaci drží `hostapd` v paměti: restart Wi-Fi (`wifi reload`, změna SSID) nebo restart AP ji zruší. Trvalé blokování je MAC filtr (`macfilter`/`maclist`) v nastavení SSID – to aplikace nedělá.

Zablokovaní klienti jsou vypsaní nad tabulkou klientů (stránka Klienti, stránka AP) s AP a zbývajícím časem; **Zrušit blokaci** ji zruší na všech AP s tím SSID (`del_client` s `ban_time: 0`). Seznam je z `ubus call hostapd.<if> list_bans`; u staršího hostapd bez této metody se ukazují jen blokace zadané z aplikace.

### Uživatelé a oprávnění

Přihlášení řeší Home Assistant (Ingress), aplikace vlastní hesla nemá. Podle uživatele HA, který panel otevřel, přidělí roli:

| Role | Kdo | Co smí |
|---|---|---|
| plný přístup | je v `full_access` | vše: restart, balíčky, změny SSID, zálohy (i stažení), odpojení klientů |
| jen čtení | je v `read_access` | přehled, klienti, SSID, detail AP, seznam aktualizací a záloh – bez tlačítek akcí, bez stažení záloh |
| bez přístupu | není v žádném seznamu | stránka „Přístup odepřen“ |

- Píše se **uživatelské jméno** HA (Nastavení → Lidé → Uživatelé, pole Uživatelské jméno) nebo ID uživatele ze stránky Nastavení, velikost písmen nehraje roli. **Zobrazované jméno se nebere** – každý uživatel si ho může změnit v profilu. Stránka Nastavení vypíše položky, které neodpovídají žádnému uživatelskému jménu v HA (např. zobrazované jméno z doby před 0.32.1), a navrhne uživatelské jméno.
- **Oba seznamy prázdné:** plný přístup mají **administrátoři HA**, ostatní jen čtení. Aplikace čte seznam uživatelů HA každých 5 minut; když nejde načíst, mají neuvedení uživatelé jen čtení. Stránka Nastavení na to upozorní.
- **Ingress nepošle jméno uživatele:** jen čtení, nikdy plný přístup.
- Kontroluje se na serveru, ne jen v zobrazení. Akce se logují se jménem uživatele.
- Panel vidí všichni uživatelé HA (`panel_admin: false`). Samotné schování panelu by nestačilo, HA ingress adresu u běžného uživatele neblokuje.

### Jména zařízení

Zařízení s pevnou IP (typicky ESPHome) o DHCP nežádají, takže router jejich jméno nezná. Aplikace proto skládá jména z více zdrojů v tomto pořadí:

1. **`names`** v konfiguraci aplikace (ručně, štítek *ručně*),
2. **jméno dané v aplikaci** – Historie → **Pojmenovat…** (štítek *aplikace*, viz níže),
3. **Home Assistant** – registr zařízení podle MAC (ESPHome, Shelly…; štítek *HA*). Aplikace má `homeassistant_api: true` a každých 10 minut čte `config/device_registry/list` přes websocket Supervisoru; vypnout jde přes `ha_names: false`,
4. **DHCP** na routeru,
5. **statická rezervace DHCP** na routeru (`uci show dhcp`, sekce `host`; štítek *rezervace*).

IP se bere z DHCP, z rezervace, nebo z ARP tabulek routeru a AP (označeno *pevná IP*). Stránka routeru ukazuje všechna zařízení, která router zná (DHCP, rezervace nebo ARP); ta, která teď v síti nejsou, jsou ve sbalené sekci **Neaktivní**. Zařízení je přítomné, když je Wi-Fi klientem, je vidět na portu switche AP, nebo má kompletní záznam v ARP tabulce routeru či AP – samotná rezervace nebo starý DHCP záznam nestačí. Mapa ukazuje jen přítomná zařízení. Na stránce Nastavení je vidět, kolik jmen přišlo z kterého zdroje.

### Záložky podle toho, co router má
Záložky **Proxy** a **WireGuard** se ukážou, jen když je router má (nginx nebo konfigurace proxy aplikace; podpora WireGuardu, nástroj `wg` nebo rozhraní WireGuardu). Zjišťuje se to pár rychlými příkazy při každém čtení routeru; když je router offline, platí poslední známý stav, a do prvního čtení jsou vidět všechny záložky. Přímý odkaz na skrytou záložku funguje dál (ukáže, co doinstalovat).

**+ Další** (jen plný přístup, jen když něco chybí): funkce, které aplikace umí využít, s popisem a příkazy k instalaci – WireGuard (`luci-proto-wireguard`), reverse proxy (`luci-nginx`), adblock (`luci-app-adblock`), banIP (`luci-app-banip`). Příkazy jsou pro novější OpenWrt s `apk` (25.12 a novější). Aplikace nic neinstaluje; po instalaci **Zkontrolovat znovu** a záložka se objeví. Volba `all_tabs: true` ukazuje všechny záložky vždy.

### Router

Router (zařízení s `type: router`) je samostatné zařízení, bez rádií a SSID. Má vlastní záložku, kartu na přehledu a stránku s:
- informacemi o systému (model, firmware, uptime, load, RAM, overlay),
- **rozhraními** z `ubus call network.interface dump`: WAN/LAN/VLANy, stav, protokol, IPv4/IPv6, brána, jak dlouho běží,
- **DHCP klienty**: všechna zařízení, která mají IP od routeru; Wi-Fi klienti s AP/SSID/pásmem, ostatní jako kabel nebo nepřipojeno k Wi-Fi,
- **sítí** každého zařízení (LAN / VLAN a název rozhraní, podle podsítě, do které patří jeho IP) a počtem aktivních zařízení u každého rozhraní,
- stejnými akcemi jako AP: restart, kontrola aktualizací, upgrade balíčků. Restart routeru na chvíli odpojí celou síť i internet.

SSH klíč aplikace musí být i na routeru.

Záznamy ARP na WAN a na tunelových/VPN rozhraních (WireGuard `wg*`, PPPoE, OpenVPN…) se ignorují – brána poskytovatele ani VPN protějšky nejsou klienti.

### Mapa sítě

Stránka **Mapa** kreslí síť jako strom: Internet → router → access pointy → SSID → **klienti**, k tomu uzel pro DHCP klienty na kabelu a ostatní se zařízeními pod ním. Každý uzel je odkaz na svou stránku (SSID na vyfiltrovaný seznam klientů); po najetí na klienta se ukáže IP, MAC, pásmo a signál.

- **Klienti** jsou se jménem (nebo MAC) a signálem (zeleně ≥ −60 dBm, oranžově ≥ −72 dBm, červeně slabší); zařízení na kabelu s IP. Přepínač **Klienti** je vypne (SSID pak ukazují jen počet).
- **SSID bez klientů se skrývají**, přepínač **SSID bez klientů** je zobrazí.
- **Zoom a posun:** kolečko myši přibližuje kolem kurzoru, tažením se mapa posouvá, tlačítka **+ / − / Vše**. Pozice zůstane i po automatickém obnovení stránky.
- **AP jako switch:** zařízení zapojená kabelem do portů AP se ukážou pod tím AP ve skupině **LAN** s číslem portu a AP zapojený přes jiný AP se nakreslí pod ním (lomená čára). Zdroj: tabulka MAC adres switche na každém AP (`swconfig dev switch0 get arl_table`); uplink je port, na kterém je MAC routeru (z ARP tabulky AP), CPU port je ten tagovaný ve všech `switch_vlan`. Když stejnou MAC vidí víc AP zapojených za sebou, patří poslednímu. Kabelová zařízení, která nejsou na portu žádného AP, zůstávají u routeru **rozdělená podle sítě**: **LAN / ostatní** pro netagovanou LAN a pro každou VLAN vlastní větev (např. **VLAN 100 · dmz**) v barvě té sítě. Síť je rozhraní routeru, do jehož podsítě patří IP zařízení. Stránka routeru u každého DHCP klienta ukazuje, jestli je na Wi-Fi, na portu AP, nebo jinde.
- **Poslední známé místo:** switch MAC po pár minutách bez provozu zapomene (např. vypnutá televize). Aplikace si pamatuje, kde bylo každé kabelové zařízení naposledy vidět (AP + port, v `/data/wired_seen.json`), a nechá ho tam šedě s „naposledy viděno …“, dokud má na routeru DHCP záznam (bez záznamu 24 hodin). Záznamy starší než 30 dní se mažou.
- **Tichá zařízení:** zařízení, které skoro nic nevysílá (např. IP telefon), vypadne z tabulky switche dřív, než ho aplikace uvidí. Router proto jednou za 4 minuty pingne kabelová zařízení s neznámým místem (každé jedním `ping -c1 -W1`, nejvýš 64), switch AP se je znovu naučí a při dalším načtení se umístí.
- **Diagnostika switche** (sbalená sekce dole na stránce AP): každý port switche s MAC adresami a rolí (uplink, CPU, lokální), jestli AP vidí router ve své ARP tabulce, a paměť „naposledy viděno“ pro ten AP. Hodí se, když je zařízení na mapě jinde, než má být.
- Funguje jen tam, kde switch umí vypsat tabulku MAC adres (swconfig čipy jako Atheros/Qualcomm AR8xxx, MediaTek). Hloupé switche mezi zařízeními vidět nejsou: zařízení za nimi se ukážou u nejbližšího OpenWrt AP.
- Čáry ke klientům na Wi-Fi jsou tečkované, kabelové plné.

- **Druhy spojnic:** WAN (šedá, silná), LAN netagovaná (tenká), LAN + VLANy = trunk (silná; tagované VLANy jsou barevné štítky v uzlu AP), Wi-Fi (tečkovaná). Offline zařízení: červená přerušovaná.
- **Barvy = sítě:** netagovaná LAN a každá VLAN mají vlastní barvu, stejnou u routeru, AP i SSID. Legenda ukazuje VLAN ID a názvy rozhraní, pod kterými je síť na zařízeních.
- **VLAN ID** se bere z názvů zařízení (`eth0.30`, `br-lan.10`), ze členů bridge (`br-host` → `eth0.30`) a z `uci show network` (`ifname`/`device`/`ports`, i starší OpenWrt). Rozhraní s vlastní IP zařízení (nebo pojmenované `lan`) je vždy netagovaná LAN, i když je interně `eth0.1`. Když se VLAN na AP zjistit nepodaří, použije se rozhraní routeru se stejným názvem (bez ohledu na velikost písmen). Funguje se swconfig i DSA.
- Na AP se za WAN považuje jen rozhraní pojmenované `wan*`; VLAN rozhraní s vlastní bránou (DHCP nebo statická) se zobrazí jako VLAN. Na routeru je WAN rozhraní s výchozí trasou.
- VLANy, které jsou jen ve switchi (`switch_vlan` / `bridge-vlan`) bez rozhraní, se nezobrazí.
- Mapa ukazuje **logické** propojení: switche a fyzické porty z OpenWrt vidět nejsou.

### Dlaždice na přehledu

První dlaždice ukazuje **zařízení online**: router a všechny nastavené AP. Po najetí myší se ukáže seznam.

### Obnovování stránky

Otevřené stránky se obnovují po `refresh_interval` sekundách (0 = vypnuto). Každý prohlížeč si může nastavit vlastní hodnotu na stránce **Nastavení** aplikace (uloží se do cookie). Stránka SSID se sama neobnovuje, aby se neztratil rozepsaný formulář.

**Náhled změn** se otevře hned pod tlačítkem, formulářem nebo řádkem tabulky, odkud byl vyžádán; otevření dalšího náhledu ten předchozí zavře.

### Co se čte z AP

| Údaj | Příkaz |
|---|---|
| model, hostname, verze | `ubus call system board` |
| uptime, load, RAM | `ubus call system info` |
| overlay | `df -k /overlay` |
| rádia, SSID → síť/VLAN | `ubus call network.wireless status` |
| SSID včetně vypnutých | `uci -q show wireless` (bez hesel) |
| klienti (signál, rychlost, data) | `ubus call hostapd.<if> get_clients` |
| tabulka MAC adres switche (kabel na portech AP) | `swconfig dev <switch> get arl_table`, `/proc/net/arp` |
| buzení tichých kabelových zařízení (router, každé 4 min) | `ping -c1 -W1 <ip>` |
| balíčky k aktualizaci (každých `update_check_hours`) | `apk update -q; apk list --upgradable` / `opkg update; opkg list-upgradable` |
| rychlost portů | `swconfig dev <switch> show`, `ubus call network.device status` |
| záloha konfigurace | `sysupgrade -b` |
| rozhraní a VLANy (router, AP) | `ubus call network.interface dump`, `ubus call network.device status` |
| jména a IP klientů (router) | `ubus call luci-rpc getDHCPLeases`, jinak `/tmp/dhcp.leases`; `uci show dhcp` (rezervace), `/proc/net/arp` |
| jména zařízení (Home Assistant) | websocket `config/device_registry/list` (MAC v connections) |
| statistiky (router, každých `stats_interval`) | `/proc/net/dev`, `/sys/class/thermal`, `/proc/loadavg`, `ping -c 1 -W 1`, `nlbw -c json -g mac,ip` nebo `/proc/net/nf_conntrack` |
| provoz na portech switche | SNMP `ifHCInOctets`, `ifHCOutOctets` |
| rádia: skutečný kanál, šířka, výkon, šum; vytížení kanálu | `iwinfo`, `iw dev <if> survey dump` |
| okolní sítě (jen po Skenovat, `radio_scan`) | `iwinfo <if> scan` |
| otisk konfigurace (se čtením firewallu / DHCP / VLAN, pro kontrolu zastaralého náhledu) | `uci -q show <balík> \| md5sum` |
| odkud se aplikace připojuje, jak je omezen její klíč (Nastavení) | `$SSH_CLIENT`, `grep` klíče aplikace v `/etc/dropbear/authorized_keys`, `/etc/dropbear/owadmin-allow` |
| služby, adblock, banIP (jen při otevření záložky Služby) | `ubus call service list`, `ls /etc/init.d /etc/rc.d`, `/etc/init.d/adblock status`, `/etc/init.d/banip status`, soubory povolených/blokovaných |
| DHCP a DNS (jen při otevření záložky DHCP nebo DNS; test překladu: `nslookup <jméno> 127.0.0.1`) | `uci -X show dhcp`, `uci show network` (proto/ipaddr/netmask), `/tmp/dhcp.leases`, `resolv.conf.auto`, `ls /etc/config/*.apk-new` |
| firewall (jen při otevření záložky Firewall) | `uci -X show firewall`, `fw4 print` (pořadí zón na rozhraních), `netstat -tulpn` / `ss -tulpn`, `ip route` + `ip addr` (WAN), `ls /etc/nftables.d`, řádky owadmin v `/etc/crontabs/root`, `date` |

Funguje i na AP bez LuCI (stačí `wpad`/`hostapd` a `ubus`, které jsou v každém OpenWrt).

### JSON API

`…/api/state` vrací celý stav (AP + klienti) jako JSON, `…/api/stats` aktuální statistiky (rozhraní, ping, top klienti, provoz Wi-Fi, porty switche).

### Jazyky

- **Webové rozhraní:** angličtina a čeština. Jazyk se vybírá v tomto pořadí: volba na stránce **Nastavení** aplikace (pro daný prohlížeč) → `language` v konfiguraci (pokud není `auto`) → jazyk uživatele Home Assistantu → jazyk prohlížeče → angličtina.
- **Konfigurace** v Home Assistantu (názvy a popisy voleb): `translations/en.yaml`, `cs.yaml`, HA vybere jazyk podle profilu uživatele.
- **Dokumentace:** tento soubor je dvojjazyčný (HA zobrazuje jeden `DOCS.md` pro všechny jazyky).

**Přidání jazyka** (např. němčiny):
1. Zkopírovat `app/i18n/en.json` na `app/i18n/de.json`, přeložit hodnoty (klíče a `{proměnné}` nechat), `_language_name` nastavit na `Deutsch`. Hodnoty, které jsou seznamem, jsou tvary množného čísla.
2. Pokud se pravidlo množného čísla liší od angličtiny, doplnit ho do `PLURALS` v `app/i18n.py`.
3. Do `config.yaml` doplnit `de` do `language: list(auto|cs|en|de)?`, volitelně `translations/de.yaml`.
Chybějící klíče se vezmou z angličtiny.

### Řešení problémů

| Příznak | Příčina |
|---|---|
| `PermissionDenied` | Veřejný klíč chybí v `/etc/dropbear/authorized_keys` na daném AP. |
| `TimeoutError` / `ConnectionRefused` | AP vypnutý, špatná IP, nebo dropbear neposlouchá na LAN. |
| Klienti bez jména/IP | `dhcp_router` nenastaven, klíč není na routeru, nebo statická IP. |
| Žádná SSID | Wi-Fi na AP vypnutá (`ubus list 'hostapd.*'` je prázdné). |
| Switch: `SnmpError: SNMP timeout` | Špatná IP nebo community, SNMP není zapnuté, nebo adresa Home Assistantu není povolená (Management Station IP). |
| Nepřišlo upozornění na nové zařízení | `notify_new_devices` vypnuté, zařízení už bylo známé (první spuštění = výchozí stav), nebo selhalo volání HA (chybu ukáže stránka Nastavení). |
| Záloha selže | Na zařízení chybí `sysupgrade -b` nebo je plné `/tmp`; chyba se ukáže po **Zálohovat teď** a v logu aplikace. |
| Kabelové zařízení u routeru místo u svého AP | Stránka AP → **Diagnostika switche**: je poznaný uplink, je MAC na lokálním portu, je v „naposledy viděno“? Tichá zařízení se najdou do pár minut (ping z routeru). |
| „Přístup odepřen“ | Uživatel HA není v `full_access` ani `read_access`. |
| Všichni mají jen čtení | Ingress neposílá jméno uživatele (Nastavení ukáže „Přihlášen jako –“), nebo jméno neodpovídá uživatelskému jménu HA. |
| Aplikace nenastartuje, `python-multipart` | Stará verze 0.2.0, aktualizovat. |
| Repozitář nejde přidat | Špatné místo (Marketplace), HA nevidí Git server (zkusit IP), špatný token. Detail: Nastavení → Systém → Protokoly → **Supervisor**. |

Logy: karta **Protokol** u aplikace.
