# FRITZ!Box (local API): read adapter

Lanloom reads a FRITZ!Box (the home router, with or without mesh repeaters) over **TR-064**, the box's documented local interface, with **an account made only for Lanloom**. Nothing is ever changed on the box from Lanloom in this release: the adapter can send exactly one kind of `POST` - a SOAP call that is a row of a fixed table of `Get` actions - and `GET` of the two documents those calls hand out. A request outside that table is refused before it leaves Lanloom: no `Set`, no `Add`, no `Delete`, no reconnect, no reboot, no firmware action (Lanloom only asks whether one is offered, it never starts or checks for an update), no change of any setting (no port forwarding, no change of the guest access, no password).

What you get:

- **Hosts:** every device the box knows - name, address, wired or wireless, active now or only remembered. Active devices feed the network view and the inventory.
- **Mesh:** where each device hangs - on the box or on which repeater, on which LAN port of it, on which radio band (2.4, 5 or 6 GHz). This is the part a plain host list cannot tell, and the reason for the family: behind a FRITZ!Box that Lanloom does not otherwise see into, the network view shows the real tree. Repeaters and other mesh devices appear as network equipment with model, firmware and state.
- **Line rates:** every cable and wireless link of the mesh carries the rate it runs at now and the most it could run at (kbit/s, separately toward the device and from it). The device card shows them in the connection section.
- **Wireless signal:** the box's own reading of every wireless device (the power it receives, in dBm). The access point views show it per band (good, fair, weak) and name a device that clings to a far repeater; the readings stay in memory only.
- **LAN ports:** the box and the repeaters show a front panel like a switch: link, speed, the uplink port, what hangs behind each port. A port the device blocks to break a loop is shown and reported as a check.
- **Switches:** a switch the box learned over LLDP appears as network equipment of its own (with the devices behind it on their ports). When Lanloom also reads the same switch over SNMP it is the same device, found by its chassis ID, never twice.
- **Radio cells:** each access point of the mesh shows its radios: network name, channel, channel width, how busy the channel is and the noise on it (guest networks are left out).
- **Firmware:** the box tells whether a new firmware is offered for itself and for each repeater; the inventory marks it and the night report says so.
- **The box itself:** model, firmware, uptime, the home network with its address range and DHCP, and the state of the internet connection.
- **Wireless networks:** every wireless network the box sends (two to four radios) with its name, band, channel, standard and security (only its kind, such as WPA2 or WPA3 - never the key). Which radio is which band is what the box says about it (`X_AVM-DE_FrequencyBand`), never what the number of its service suggests: the guest access can sit on the third or the fourth service, and the 6 GHz radio on either of the others. A name on two radios is one network with two bands.
- **Wireless clients:** for each device on air its signal (in percent, as the box reports it - not dBm), link rate, channel and whether it is a guest. A device is named with its wireless network only when its band has exactly one network of that kind; Lanloom never guesses.
- **Guest access as a network of its own:** see *Guest network and VLANs* below.
- **The internet line:** how the box is connected (DSL, fibre, cable, Ethernet, mobile network, or *behind another router*), the rates it knows (line rate, rate booked with the provider), for a DSL line the noise margin and attenuation in both directions, the error and retrain counters, the modulation and profile, for a fibre line the optical level with its two thresholds and the resyncs, the throughput and the IPv6 state. They show in the control room under *Internet*, see *The internet line* below.
- **Checks** in plain words: the internet connection is down, the noise margin of a DSL line is low, an optical level is near one of its thresholds, a mesh device is not connected, a port is blocked against a loop, a new firmware is offered, the guest access is timed, and a note on what the box cannot separate.
- **Behind another router:** a box that only shares an existing connection (its *IP client* mode: access point, phone system and DECT base behind another router) is recognised and shown as such - see *Behind another router* below.
- **Several connections:** a box and a repeater with a TR-064 interface of its own, or two boxes, can each be connected; every device still shows once - see *Several boxes* below.
- **Night report:** the family contributes its own section (mesh devices that went offline, came back, joined or left, firmware changes of the box or a mesh device, a new firmware on offer, devices the box had not known at the last report, and the checks above); it appears only when this connection exists.

Never kept: the serial number, the device log (the reply that carries it is read and dropped), passwords and keys (the network key of a wireless network is never asked), the external address (the reply of the connection carries it and it is dropped on reading), the serial number of a fibre module or optical unit and its PON and ONU numbers, VPN details. Hardware addresses are only used to match devices in the topology; in the configuration view every object has an opaque id.

## Before any account: what the scan finds out

When the scan recognises a FRITZ!Box, the setup assistant asks it - **without any user or password** - for the two device descriptions every box hands out (`/tr64desc.xml` and `/igddesc.xml` on port 49000) and for one call that answers without a sign-in (`GetSecurityPort`). The suggestion then reads, for example, *Home router <model>, system version 7.57 · Remote-control interface (TR-064) is on – create a user for Lanloom*. When TR-064 is off it says to switch on **Allow access for applications** first. Rules: only addresses the scan recognised as such a box, only private addresses, each box at most once per scan, from a fixed positive list (`lanloom/integrations/fritzbox/anon.py`, `ALLOW`), and never a sign-in attempt - there is no credential in that code path at all. The field names are those of the AVM descriptions (`modelName`, the `systemVersion`/`Display` extension, the service list; `IGD_v1.pdf` for the gateway services).

### When the box is not suggested, or the suggestion says something is missing

A box can hide from the scan: a web interface that answers only over `https`, status over UPnP switched off (no announcements), a box in IP-client mode behind another router, a provider version with a title of its own. Lanloom therefore recognises it in more than one way and asks the box itself before it suggests anything:

| sign | where it comes from | how sure |
|---|---|---|
| web page title | the box's login page on port 80 or 443 | probable, the anonymous look confirms it |
| SSDP announcement | the box announces itself when status over UPnP is on | probable, confirmed by the look |
| the name the box gives itself | its own name service answers the address with `fritz.box` | probable, confirmed by the look |
| the maker of its network card | the first half of the hardware address | weak, confirmed by the look |
| the default gateway | every scanned network's gateway is looked at once per scan, even without any sign (the box is usually the gateway) | only when the box answers the look |

A gateway of another maker that does not answer the look gets no suggestion. When a recognised box does not answer, the suggestion says why instead of staying silent:

| the suggestion says | what to do |
|---|---|
| the interface port 49000 refused | in the box: **Home Network › Network › Network Settings › Allow access for applications** - or Lanloom is outside the box's home network (guest network, behind another router) |
| no answer on the interface port 49000 | a firewall or another router is in between; Lanloom has to be in the box's home network |
| the box answers, but hands out no interface description | switch on *Allow access for applications* |
| this is a mesh device (repeater or powerline adapter) | connect the main box instead; its mesh list holds the repeaters |
| status information over UPnP is off | only needed for reading without a user (see below) |

A failed connection test (and a connection whose status turns red) shows the matching step with the clicks in the box: wrong user or password, a missing right, port 49000 closed or not answering, the certificate over `https`, status over UPnP off, the pause after a refused sign-in, an answer that is not the box.

## Reading without an account (UPnP gateway)

If you switched on **Transmit status information over UPnP** you can add the connection with **user name and password left empty**. Lanloom then reads only what the box's UPnP gateway hands out to anyone in the home network: the link (up or down, the maximum rates) and the two byte counters of the internet connection (`WANCommonIFC1`: `GetCommonLinkProperties`, `GetTotalBytesSent`, `GetTotalBytesReceived`). This is a separate, smaller kind of reading, shown as *Connected without an account*: no devices, no mesh, no model. The counters are 32 bit and wrap (and restart with a new dial-in); Lanloom counts a wrap once and a restart as nothing. The external address is never asked. If the box does not offer status information over UPnP the connection says so and asks you to switch it on or to create a user.

## Create a user for Lanloom

1. Open the box's web page and sign in. Under **Home Network → Network → Network Settings** switch on both **Allow access for applications** (TR-064) and **Transmit status information over UPnP**. Without the first the box answers nothing on the TR-064 port.
2. Under **System → FRITZ!Box Users** add a user just for Lanloom (for example `lanloom`) with a long password of its own, **with access from the home network only** (not from the internet). A user of the main box is **not** valid on a repeater: Lanloom reads the repeaters through the main box's mesh list, so one user on the main box is enough.
3. Give it the right **FRITZ!Box settings**. With it Lanloom reads everything listed above. The box has no read-only user; what keeps Lanloom from changing anything is Lanloom's own side (the allow-list below), not the box's rights. So never use your own account and never reuse its password.

Then in Lanloom: **Settings → Connections → + FRITZ!Box (local API)**.

### Smallest right (only hosts and mesh)

If you do not want to hand out the settings right, give the user only the right **Voice messages, fax messages, FRITZ!App Fon and call list** (the box lists it as the right for apps and phone). The host list and the mesh list need nothing more (AVM's interface descriptions: *Required rights: App or Phone*). What this costs:

| area | what is missing without the settings right |
|---|---|
| device information | model, firmware version and uptime of the box (Lanloom takes model and firmware of the box from the mesh list instead, when the box has one) |
| home network settings | the box's own address and hardware address, the address range and DHCP |
| internet connection | the state of the internet connection and the check "the internet connection is down" |
| guest access details | whether a wireless network is the guest network, its client isolation and its timer (these need the right for apps; the guest network is then recognised only by the devices the host list marks as guests) |

The topology (which device hangs on the box, on which repeater, on which LAN port or radio band) stays complete. The right opens the call list and the voice messages for this user, so use a long password of its own here, too, and keep the access to the home network.

Lanloom does not try the rights out and does not ask extra questions for them: it sees which actions the box refuses (UPnP error `606`, or HTTP `403`) while it reads. Every action is read on its own; a refused one leaves only its area out. The connection then runs and says so: **Connected (read only) – this account may not read: device information, internet connection state, guest access details** (the status line of the connection and the result of the connection test). The only must is the host list: an account that may not even read that one is shown as *Access denied for this account*.

## The internet line

Read every five minutes with the rest, every action on its own (an action the account may not call, or a release does not offer, leaves out only its part; the status then names the area *internet*). What the box offers depends on how it is connected:

| connection | what Lanloom shows |
|---|---|
| DSL | line rates (current and maximum), noise margin and attenuation down and up, modulation and profile, CRC and FEC errors, errored seconds, retrains (resyncs) |
| Fibre (point-to-point or GPON) | optical level and its lower and upper threshold, transmit level, resyncs, receive errors; the extra GPON details only when the fibre mode says GPON (any other answers *action unknown*) |
| Cable | the kind of access and the rates only: the box's interface description documents no levels for a cable line |
| Ethernet, mobile network | the kind of access and the throughput |
| Box behind another router | the kind *behind another router*; the box has no connection of its own, so there is no internet state and no outage to report |

**Throughput** comes from the box's online monitor (sync group 0), in bytes per second as the box counts, shown as the unit you chose. When a release or the account does not give it, Lanloom falls back on the byte counters of the connection: two readings five minutes apart. The counters are 32 bits wide and restart at 0 with every new connection; Lanloom counts one overflow between two readings, counts the new value after a new connection, claims nothing when the counters stay at 0 (the box then does not offer its status over UPnP) or when the rate would be above what the line can carry (it ran over more than once). The page says which of the two a figure comes from.

**Levels and the ring.** The control room keeps one row per five minutes for seven days (throughput, noise margin, line rate, optical level, retrain counter) and judges against the line's own past:

| check | limits |
|---|---|
| Noise margin | below 6 dB yellow, below 3 dB red |
| Dip of the margin | 3 dB below the median of the last days yellow, 6 dB red (needs a few hours of readings) |
| Drop of the line rate | 15 % below the best of the last days yellow, 40 % red |
| Resyncs in 24 hours | 2 or more yellow, 6 or more red (a counter that fell means the box restarted: one) |
| Optical level | nearer than 2 dB to a threshold yellow, beyond it red |

The *night report* names resyncs (a single one as a note, several as a point), a dip of the margin and a drop of the line rate inside the night. The external address, the serial numbers of the fibre module and unit and the PON and ONU numbers are in the box's replies; none of them is read into anything Lanloom keeps, and a test fails if one shows up.

Field names come from the interface descriptions the box maker publishes (WAN common interface config, WAN DSL interface config, the optical service, WAN IP connection); the units are the ones they give (link rates in bit/s, DSL rates in kbit/s, margin and attenuation in tenths of a dB, optical levels in thousandths of a dBm). Lanloom has not yet read them from a running box; until it has, the list of tested versions says so.

## Port forwardings (what is reachable from the internet)

Lanloom reads the port forwardings of the box (`GetPortMappingNumberOfEntries` and `GetGenericPortMappingEntry` of the
WANIPConnection or WANPPPConnection service, entry by entry from index 0, at most 64) and shows them as *external port to
device and port* with protocol and on/off. Every enabled forwarding is a check, *"port 443 from the internet leads to the NAS"*
(a note instead of a warning when the forwarding is limited to one source address; that address is never kept). The night report
says when a forwarding appeared (a warning) or was removed.

* Reading needs the right *FRITZ!Box settings*; without it the area `forwards` is left out and the box says so in one note, the rest still shows.
* Only `Get` actions are sent. Adding or removing a forwarding, looking one up by its port and the IPv6 pinholes are not in the table of calls (a test pins it).
* Behind another router (IP client mode) the forwardings of the box are not internet-facing: no check is raised.
* The external address of the box is never asked for or kept.

## Guest network and VLANs

**This box separates only a home network and a guest network. It does not know VLANs.** (The only VLAN number it has is the one it uses towards the internet provider.) Lanloom therefore shows the guest access as **one more network without a VLAN tag** - no VLAN number, no zone, nothing invented - and says so in the network view and in the night report. Its properties:

- **Address range:** read from the addresses of the devices in it (the guest flag of the host list and of the wireless client list). Only when no guest device shows an address does Lanloom assume the box's usual guest range, and then it says *range assumed*.
- **Who is in it:** guest devices on the guest wireless network and, when the box has a guest LAN port, a device on that port - the host list marks both with the guest flag. They sit in the guest network, not in the home network.
- **Isolation:** whether guest devices may reach each other (the box's client isolation of the guest access), shown as read, or left out when the account may not read it.
- **Timed guest access:** when the guest access switches itself off after a while, the checks and the night report say so.

A guest range that lies inside the home range (as can happen when the box only shares an existing network) is not a segment of its own: the devices stay in the home network.

## Behind another router (IP client mode)

A box can run behind another router: it shares that router's internet connection, hands out no addresses and does the access point, the phone system and the DECT base. Lanloom tells the two modes apart from the replies it reads anyway (no extra call):

| signal | read from | means |
|---|---|---|
| the default router the box hands out is not the box | `LANHostConfigManagement:GetInfo` `NewIPRouters`, compared with the address Lanloom reads the box at, the box's own mesh node and the host list | another router owns the network |
| no internet connection is configured | `WANIPConnection` / `WANPPPConnection` `GetStatusInfo`: none answers, or each says `Unconfigured` | no line of its own |
| DHCP is off | `NewDHCPServerEnable` | the addresses come from elsewhere |
| the box is a repeater of a mesh | the box's own node in the mesh list has the role `slave` | never the gateway |
| the internet line names another router | `WANCommonInterfaceConfig:GetCommonLinkProperties` access type `IP-Client` (read for the internet line anyway) | the line belongs to another router |

The box counts as *behind another router* when the default router is another device, when it is a repeater, when the internet line names another router, or when it has no internet line **and** no DHCP. (The mesh list carries no counters of an internet line, so the mesh master alone says nothing about the mode.) With an account that may read neither the home network settings nor the internet connection the mode stays *unknown* and the box is shown as the router, as before.

Behind another router:

- **The box is network equipment *access point and phone system*** in the other router's network, with its own address (never the other router's, which is the first default router the box hands out).
- **No network of its own:** the network belongs to the other router's source (a controller connection, a firewall connection or the scan). Lanloom adds no second *Home network*. A guest access the box sends is still shown as its guest network.
- **No internet line of its own:** no internet state, so never a *connection down* check for a line the box does not have.
- **Only the box's own clients hang below it:** its wireless clients, its mesh, and devices on its other LAN ports. The host list of such a box also names devices of the other router's side (it learns them through its uplink, LAN 1 as a rule); they are only an observation (*visible at this box*) and the box card counts them.
- **Together with a controller:** when a controller connection of the other router's side lists the box on a switch port, that port wins (the box's own guess of its uplink is weak), and the box's wireless clients - which the switch only sees on the box's port - hang below the box with their radio band.
- **Connection test and status:** the test names the mode in plain words (*behind another router (access point and phone system)*) and the router in front; the firewall view says it on the box's card; the night report says once when the mode changed.

This mode is checked against a stand-in box built from the published interface descriptions; a recording of a real box in this mode is still to come.

## Several boxes

Each box or repeater with TR-064 can be a connection of its own (a repeater does not take the user of the main box: it needs its own). When two connections see the same devices - a box and its repeater, two boxes of one mesh, or one box behind the other - **one connection leads** and the others show only what it does not: the mesh master first, then the box that is the router of its network, then the one that sees the most mesh devices. A device both see stays with the connection it really hangs on (a box without mesh data that only guesses gives way). The following connection says on its equipment card which connection shows the rest. The address `169.254.1.1` is shared by every device of this family; Lanloom refuses it as a connection address and never takes an address of `169.254.0.0/16` as anyone's address.

## What the mesh list adds

The mesh list (a JSON document the box hands out, one of nine schema versions from 1.0 to 8.7; Lanloom keeps the version it saw) carries the readings behind the features above. Lanloom reads only these fields, and what a version does not have stays *unknown*: no rate, no signal, no radio detail, never `0`.

| reading | field | unit and how Lanloom reads it |
|---|---|---|
| link rate now / most | link `cur_data_rate_rx/tx`, `max_data_rate_rx/tx` | kbit/s; `rx` = from node 2 to node 1, `tx` = from node 1 to node 2; turned around so that "toward the device" always points away from the box. 0 and absurd values are unknown |
| wireless power | link `rx_rcpi`, `tx_rcpi` | RCPI, dBm = RCPI/2 − 110 (255 = unknown); `rx_rcpi` is measured at node 1, `tx_rcpi` at node 2; the access point's own reading counts, the device's reading stands in when it is missing; values outside −100…−10 dBm are dropped |
| signal-to-noise | link `rx_rsni`, `tx_rsni` | RSNI, dB = RSNI/2 − 10 (255 = unknown); kept next to the power |
| LAN port | interface `type` LAN: `link_detected`, `cur_data_rate`, `is_upstream`, `blocking_state` | link up, down or *not reported* (null is not down), speed in Mbit/s, the port that leads to the main box, `BLOCKED` = loop protection |
| radio cell | interface `type` WLAN with `opmode` AP: `ssid`, `current_channel`, `current_channel_info.channel_width`, `channel_utilization`, `anpi` | name, channel, width in MHz, percent busy, noise in dBm (same encoding as RCPI) |
| switch | node `device_name_lldp`, `device_id` (chassis ID), `device_class`, `device_capabilities`; link `learned_via_lldp` | a node that is not a mesh device and is a switch by its class or its bridge capability; its chassis ID is its address in the topology |
| firmware offer | host list `X_AVM-DE_UpdateAvailable`; `UserInterface:GetInfo` `UpgradeAvailable`, `X_AVM-DE_Version` | yes or no, and the offered version of the box; the download and information addresses are never read |

The field names follow the vendor's published mesh topology schema (v8.7) and interface descriptions; they have been checked against those documents and a stand-in box, not yet against a running box.

## Data paths of the whole network (packet capture, off by default)

The box has no NetFlow / IPFIX, no SNMP and no byte counter per device (checked against the published interface descriptions: the host list carries no bytes, the online monitor and the byte counters of the internet connection are totals). Without another source the data paths therefore show only the traffic of the computer Lanloom runs on. What the box does have is the packet capture its web interface offers for support cases. Lanloom can use it - **only when you tick *Data paths of the whole network: use the box's packet capture*** in this connection and confirm the question that follows.

Then Lanloom

1. signs in to the box's web interface with the same user (session id as in the maker's paper *Session ID*: PBKDF2 challenge and answer, MD5 for releases before 7.24 - the password itself never travels) on port 80, or 443 when the address is `https` (the certificate rule of the connection applies);
2. checks that the user holds the right for the box settings - the capture needs it; otherwise the connection says *Right missing* and Lanloom signs out again;
3. asks for a live recording of the box's interface to the home network (`/cgi-bin/capture_notimeout`, interface `1-lan`, snap length 128 bytes) and reads the stream it sends;
4. reads only the IP header of each packet - sender, receiver, length - and adds the bytes up in memory. A packet is never written anywhere. Every 15 seconds the sums go into the data paths with the same rules as NetFlow (a device to the internet is a data path of that device, device to device a conversation on the map, this host's own traffic is skipped because the host source counts it exactly). Stored are, as always, device, country and bytes.

The recording runs while the tick is set; removing it (or the connection) closes the stream, which ends the recording on the box, and Lanloom signs out. The connection card and the sources card of the data paths show its state: *Running*, *Starting*, *Sign-in refused* (Lanloom tries again after 15 minutes), *Right missing*, *Sign-in locked* (the box's own lock after wrong tries, or more than 6 sign-ins in an hour), *Not reachable* (web interface), *Not offered* (the box answered with a page instead of a recording - some provider versions hide the capture).

Limits, honestly: the box records what passes its own processor - every packet between a device and the internet, and between devices on different parts of the home network (cable and radio, box and repeater). Traffic that a switch inside the box forwards from one LAN port to another may not pass it. On very fast lines the box can get slower while it records. The interface name `1-lan` is the one current releases use; checked against a stand-in so far, not yet against a running box.

## Settings

| field | meaning |
|---|---|
| Address | `http://<box>` (for example `http://192.168.178.1`, or the name the box answers to in your home network). Without a port Lanloom uses `49000` for `http` and `49443` for `https` |
| User name | the user from step 2 |
| Password | its password; stored encrypted, never shown again |
| Accept a self-signed certificate | needed for `https` (the box uses its own certificate); plain `http` inside the home network needs nothing |
| Data paths of the whole network: use the box's packet capture | off by default; see *Data paths of the whole network* above. Needs a user with the right for the box settings; asks once more before it is set |

## What Lanloom sends

Exactly one code path sends requests, through an allow-list that is checked before anything leaves the app (`lanloom/integrations/fritzbox/read.py`, `ALLOW`):

- `POST` to the control path of one service with a SOAP call from this table, each without arguments: `X_AVM-DE_GetHostListPath` and `X_AVM-DE_GetMeshListPath` (service Hosts), `GetInfo` (DeviceInfo, LANHostConfigManagement, LANEthernetInterfaceConfig, UserInterface - the UserInterface reply is read for two fields only: a firmware is offered, which version), `GetStatusInfo` (WANIPConnection, WANPPPConnection), `GetInfo` (WANIPConnection again, for the IPv6 state), for the internet line `GetCommonLinkProperties`, `X_AVM-DE_GetAddonInfos`, `GetTotalBytesSent` and `GetTotalBytesReceived` (WANCommonInterfaceConfig), `GetInfo`, `GetStatisticsTotal` and `X_AVM-DE_GetDSLInfo` (WANDSLInterfaceConfig, DSL only), `GetInfo`, `GetStatistics` and `GetInfoGPON` (the optical service, fibre only, the last one only for GPON), and on each of the four wireless services (WLANConfiguration 1 to 4) `GetInfo`, `X_AVM-DE_GetWLANExtInfo`, `X_AVM-DE_GetWLANDeviceListPath` and `GetTotalAssociations`. Lanloom builds the envelope itself from the checked row.
- Three calls with an argument (the third: `GetGenericPortMappingEntry` of the WAN connection services with the index of a port forwarding, 0 to 63; `GetPortMappingNumberOfEntries` takes none): `GetGenericAssociatedDeviceInfo` with the number of the client (0 to 63, at most 64 per reading; only for releases that have no wireless device list) and `X_AVM-DE_GetOnlineMonitor` with the sync group `0` (the throughput).
- `GET` of the host list (XML), the mesh topology (JSON) and the wireless device list (XML) at the path the box handed out; the path must match one exact pattern (`hostlist.lua`, `meshlist.lua` or the wireless device list with a session ID).
- `GET /tr64desc.xml`, the box's public description (no sign-in), only on a fibre line: the optical service has no fixed control path in the maker's paper, so Lanloom takes it from the description, accepts only a plain `/upnp/control/<name>` path and falls back on the usual one otherwise.

The box asks for HTTP digest authentication on the calls; Lanloom answers the challenge and reuses it. The box delays sign-ins after wrong passwords, so a refused sign-in pauses every further attempt for **15 minutes**, and sign-ins answered from a fresh challenge are capped at 60 an hour.

**When the box says "service unavailable" (HTTP 503)** it asks the client to slow down (AVM's description: it may answer 503 instead of 401 when one client sends too many unauthenticated requests). Lanloom then pauses **1 minute, then 5, then 15** (every further 503 in a row stays at 15; one answer starts the steps over). A 503 is never counted as a refused sign-in, so it never starts the 15-minute password pause. While paused Lanloom sends nothing. **A box that answers but not with anything usable** (UPnP error `714` entry not found, `820` internal error, or a request for a second factor, `866` to `868`) leaves the area out and the poll goes on; nothing is aborted for it.

With the packet capture ticked, a third list applies (`capture.py`, `ALLOW`): `GET /login_sid.lua?version=2` (the sign-in challenge), `POST` of exactly the two fields `username` and `response` to the same page, `GET /cgi-bin/capture_notimeout?ifaceorminor=<interface>&snaplen=<n>&capture=Start&sid=<session>` and `GET /login_sid.lua?version=2&logout=1&sid=<session>` - each with a strict pattern. No other page of the web interface is ever asked. **The connection test** with the packet capture ticked uses exactly these four requests: it signs in once, checks the right for the box settings, looks at the first bytes of the answer to the start request to see that the box offers a recording (the answer is closed at once: nothing is read on, counted or kept, and no recording keeps running) and signs out. A missing right or a box that offers a web page instead of a recording therefore fails the test with the clicks to fix it, not only the status line later. When Lanloom reaches its own limit of six sign-ins an hour (so the box is not hammered), the state says so and names the time of the next try; it is not shown as the box locking sign-ins.

The anonymous half has its own, shorter list (`anon.py`, `ALLOW`): `GET /tr64desc.xml`, `GET /igddesc.xml`, `GetSecurityPort` (DeviceInfo) and the three gateway actions above. `GetExternalIPAddress` is not in it.

What Lanloom never asks, whatever the account may do: the keys and passwords of the wireless networks (`GetSecurityKeys` is not in the table, and a test fails if a call that could return a key is added), the call list and phone book, the device log and system log, smart home devices, configuration files, and the box's undocumented web pages. The table above is the complete list; a test fails if anything else is added to it.

Cadence: every minute the hosts and the mesh, every five minutes everything else (the wireless networks and clients included: up to 9 calls on a box with four services and the device list, one more for each of up to 64 clients on a release without the list; the internet line adds about 8 calls on a DSL or fibre line, 5 or 6 on any other).

## Releases

| release | reads |
|---|---|
| FRITZ!OS 7.x and 8.x with TR-064 and the mesh list (schema 1.0 to 8.7) | everything above (the line rates, signal, LAN port and radio details need a schema version that has them; older ones give the tree); field names checked against the published interface descriptions and the published mesh topology schema, not yet against a running box |
| Releases without the wireless device list | wireless networks as above, clients one by one (at most 64 per reading) |
| Releases without the addon information (older than the 2026 interface description) | the internet line without the booked rate and the line rates of that action; the link rates of the common interface still show |
| Releases without the mesh list | hosts, box information and internet state; devices all hang on the box in the network view (no repeater tree), the family reports it |
| Boxes with TR-064 switched off | not readable; the connection test says so |

An area a release does not have, or an action the account may not call (see *Smallest right* above), is left out and the others still show. Tested versions are listed in [COMPATIBILITY.md](../COMPATIBILITY.md).

## Troubleshooting

| status | what to do |
|---|---|
| Account was rejected | user name or password wrong, or the user may not sign in from the home network; Lanloom pauses for 15 minutes and does not try again meanwhile |
| Unexpected answer | TR-064 is not switched on (see step 1), or the address is not the box (check the name or address and the port) |
| Access denied for this account | the user may not read the host list; give it at least the right for apps and phone (see *Smallest right*) |
| Connected (read only) – this account may not read: … | the connection works; the named areas need the right *FRITZ!Box settings* (see *Smallest right*); *wireless networks and clients* and *guest access details* need the right for apps |
| The box asked to slow down | the box answered 503; Lanloom pauses 1, 5, then 15 minutes and goes on by itself, nothing to do |
| Settings incomplete or invalid | address or user name missing or not valid |
| A link-local address names no box | the address is `169.254.x.x`, which every device of this family answers on: enter the box's address in the home network |
| The box shows no home network | it runs behind another router (see *Behind another router*): the network belongs to that router; connect the router or its controller to see the network |
| Not reachable | check the address; the TR-064 port is `49000` (`49443` for `https`) and the box answers it only inside the home network |
| TLS / certificate problem | `https` uses the box's own certificate: tick *Accept a self-signed certificate*, or use `http` inside the home network |
| Sign-in paused for a while | a refused sign-in: fix the password, Lanloom tries again after the pause |
| The suggestion says the port refused or did not answer | see *When the box is not suggested* above |
| Packet capture: Right missing | the user needs the right for the box settings: System › Users, open the user, tick it |
| Packet capture: Not offered | the box returned a page instead of a recording; the data paths keep their other sources |
| Data paths say *Only this computer* | no source of the whole network runs: tick the packet capture in this connection, or use NetFlow / IPFIX of a router that sends it |
| Devices do not hang below their repeater | the release has no mesh list, or the account may not read it, or the repeater is not part of the mesh; the host list alone cannot tell |

The box's own error codes behind these statuses (the connection log shows the reason, never the reply):

| code | meaning | what Lanloom does |
|---|---|---|
| `401` | not signed in, or an action this release does not know | a refused sign-in pauses 15 minutes; an unknown action leaves its area out |
| `402` | arguments of the call not as expected | Lanloom sends no arguments; the area is left out |
| `503` (HTTP) | the box asks to slow down | pause 1, 5, 15 minutes, no sign-in count |
| `606` | signed in, but the account lacks the right for this action | the area is left out and named in the status; for the host list: *Access denied* |
| `714` | the entry asked for does not exist | the area is left out, the poll goes on |
| `820` | internal error of the box | the area is left out, the poll goes on |
| `866` / `867` / `868` | the action wants a second factor (confirmation on the box) / blocked / busy | the area is left out, the poll goes on; Lanloom's read actions do not need it |

## Help us test

If you run Lanloom against a real box, the most useful feedback is: the FRITZ!OS version, whether the hosts, the repeaters and the place of each device match what the box shows in its home network overview, an area that is missing or looks wrong, and the status line of the connection. Before you share a screenshot or a log, black out public addresses, host names and names you consider private.

---

Product names are used only to identify compatible products. No affiliation or endorsement: Lanloom is not affiliated with, endorsed or sponsored by their owners; all trademarks belong to their owners.
