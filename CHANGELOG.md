# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.86.0] – 2027-01-02

### Added
- Device card: one plain sentence on top says what the device is (with the maker when recognised), which network it is in (guest network or name, when a controller integration knows it), since when Lanloom knows it and whom it was seen talking to in the last 24 hours (only when data paths are measured). No new requests; all six languages.

## [1.85.3] – 2027-01-01

1.85.1 and 1.85.2 below were not released on their own; they are part of this release.

### Security
- Image scan: exception for CVE-2026-72896 (OpenSSL, CCM nonce can be cut short when its parameters are set after the key, no fixed package in the base distribution yet). Lanloom uses no CCM cipher and TLS does not take that path, so the flaw is not reachable; review by 2027-04-01. A test now fails if product code starts using a CCM cipher.

## [1.85.2] – 2027-01-01

1.85.1 below was not released on its own; it is part of this release.

### Changed
- Collects the changes on main since 1.85.0.

## [1.85.1] – 2027-01-01

### Changed
- Nightly report, *Certificates*: **a certificate line you ticked off no longer comes back in the next reports.** A tick counted for one report only, and the line was also told apart by the number of weeks left, so the same certificate was an open point again every morning. A ticked line is now only named in one quiet line *ticked off earlier, nothing new since*. It is a point again when something really changes: fewer than 3 days left (the red level), expired, or a renewed certificate that comes close to its end; each of these can be ticked off again. Taking the tick back makes it a point again. This also holds after the report with the tick has left the archive. Ticks set before this version do not count yet: tick the line once more. The notification rule *certificate expiring* is unchanged. All six languages.

## [1.85.0] – 2026-12-28

1.84.0, 1.84.1 and 1.84.2 below were not released on their own; they are part of this release.

### Added
- Nightly report: a new first section "New since the last report" names new devices, new wireless clients (with wireless network, band and access point) and new open services, each with vendor and place in the network; empty gives one sentence "Nothing new". It folds like every section, is built from the existing events and the services list (no extra scanning) and exists in all six languages. The first report after the update takes the known services as the baseline.

## [1.84.2] – 2026-12-27

1.84.0 and 1.84.1 below were not released on their own; they are part of this release.

### Security
- Image scan: exception for CVE-2026-159452 (SQLite FTS5 heap overflow, no fixed package in the base distribution yet). Lanloom creates no FTS5 tables and runs no MATCH query, so the flaw is not reachable; review by 2027-03-27. The previous exceptions of the same kind (CVE-2026-154739, CVE-2026-154740) are unchanged.

## [1.84.1] – 2026-12-27

1.84.0 below was not released on its own; it is part of this release.

### Changed
- Collects the changes on main since 1.83.0.

## [1.84.0] – 2026-12-27

### Added
- Language gap report `scripts/i18n_gaps.py`: per language the missing and orphaned keys, texts equal to English and English leftover words in translations (all six languages are currently complete and clean); the same rules run as a fast test in the gate.
- Reports on a phone: every report section can be folded with a tap (the choice is remembered in this browser; clearing the browser data just opens everything again), and the three most important open findings stand at the top of the report; a tap on one opens its section and jumps to it. Long names in the sections already wrap instead of being cut. Available in all six languages.
- Backup round-trip test (`tests/test_backup_rundlauf.py`): a backup is sealed through the API, restored into a fresh instance through the set-up page and compared table by table (users, devices, manual links, sites, settings, integrations, secrets). Failure cases leave the target untouched: wrong passphrase, truncated file, flipped byte, newer version (refused with the version); a backup of an older version restores.
- Updater failure cases as tests (`tests/test_updater_fehler.py`): a wrong or missing signature, an unknown or missing image, the network lost during the check or the download, and a full disk (download, probe copy, backup). Each case shows the running version stays untouched, the database is unchanged, no helper container is left over, the failing stage is named, and the same request succeeds once the cause is gone.
- Documentation check against the program (README and docs): the database check is described in the performance page and its switch in the install page, the adapter regression suite is described in the adapter foundation page and in the contribution guide, and the README documentation list now names the mobile-WAN, energy, site separation and dependency scan pages and the adapter pages.

## [1.83.0] – 2026-12-26

1.82.6 and 1.82.7 below were not released on their own; they are part of this release.

### Added
- Adapter regression suite with fixed reply files (`tests/adapter/`): empty answers, wrong shapes, error replies and older-firmware replies for the DNS filter and mobile-router adapters, each checked against the neutral model, plus a coverage table (adapter x case).
- Database check in the nightly clean-up: orphaned rows (cables, inventory and liveness of removed devices, sessions and passkeys of removed users), duplicate device identities (same MAC, or same IP without MAC) and fast-growing tables are counted and written to the log; the health query shows the result as `dbcheck` (counts only). It only reports and never deletes. Switch off with `LANLOOM_DBCHECK=0`.

## [1.82.7] – 2026-12-26

1.82.6 below was not released on its own; it is part of this release.

### Changed
- Collects the changes on main since 1.82.5.

## [1.82.6] – 2026-12-26

### Fixed
- Device text cleaning: long URL and file paths that devices announce (WS-Discovery addresses of cameras and printers, SSDP fields, banners, mDNS texts, SNMP descriptions) are no longer cut to `http:[hidden]`. A long run is now split at `/` and each piece judged on its own; only random-looking pieces (a digit and both letter cases with frequent changes of the kind of character), hex strings and base64 keys of 32 characters and more are replaced. Passwords in `user:password@`, secret URL parameters (`token`, `key`, `sig`, `signature`, `password`, `secret`, `auth`, `access_token`, the name stays), JSON web tokens and `Bearer` values stay hidden; the host agent keeps its stricter rule. Texts cleaned by an older version heal with the next scan. The device card lists announced WS-Discovery addresses under *Announcements*.

## [1.82.5] – 2026-12-25

1.82.4 below was not released on its own; it is part of this release.

### Fixed
- Data paths on wide screens: when the hop chain of a route is longer than its card and scrolls sideways, the first hop (your own network) keeps the width of its text instead of shrinking and cutting the country name.

## [1.82.4] – 2026-12-25

### Fixed
- Phone and wide-screen walk-through (light and dark, two languages): the status pill in the webhook delivery log no longer breaks inside its word (it was split into three lines); the two filter menus of the audit log (period and result) take a full row on a phone instead of cutting their text; the two-factor Set up button no longer reaches over the card edge; the exchange point label of a route hop no longer breaks inside its word on wide screens; the notes under the data-path map keep to about 80 characters per line.

## [1.82.3] – 2026-12-24

### Fixed
- Wide screens (2000 px and up): explanatory paragraphs and field hints in Settings are capped at about 60 characters per line (about 75 to 85 characters of text), including plain paragraphs and definition lists in cards,, with balanced last lines, instead of running 100 to 140 characters across the card.
- Board: port and wireless labels now move together with the tiles and traces while the board scrolls. Before, they were placed again by script at most every 90 ms and stood still in between, so they jumped behind the board like a slideshow; their layer now lies on the board itself, and they are only placed again once the scroll has come to rest. The traffic dots follow a new scroll position in the next frame instead of waiting for the next animation frame of the budget (#49).
- Network board: a known port is no longer dropped from its cable when there is no room at the cable end. A cable between two tiles of one row (for example a switch and an access point on the *Switches and access points* bank) ends in the narrow gap at the side of the tile, where no spot for the port mark fitted, so the mark vanished without a hint. The mark now also tries spots shifted along the tile edge and, as a last resort, takes the nearest free spot and hangs on a thin line in the trace colour back to the cable end; it still never lies over a tile, a group title or another label (#51).

## [1.82.2] – 2026-12-24

1.82.0 and 1.82.1 below were not released on their own; they are part of this release.

### Fixed
- A device marked *often switched off* no longer shows a red *Interrupted* next to its grey *Off*: while it does not answer, its live reading is the grey *No reading* on the card and the tile, and the legend counts it there instead of under *Interrupted* (#52).
- Image scan: six new advisories in the base distribution without a fixed package yet (two Perl Module::Load flaws, three SQLite flaws in the FTS5 search and the command-line shell, one OpenSSL certificate-chain slowdown) are recorded as exceptions with their reasons and a review date; they turned the image scan of the release train 1.82.0 red. The OpenSSL one is kept as waiting for a fix, not as unreachable.
- Nightly report: a healthy host is no longer reported as "not answering" on port 9 (or port 0). Some hosts announce their workstation or device-info type over mDNS on the discard port, where nothing listens; such announcements stay in the discovery data and on the map as announcements, but they are no longer treated as services to probe. Rows older versions already remembered for them are dropped.

## [1.82.1] – 2026-12-24

1.82.0 below was not released on its own; it is part of this release.

### Fixed
- 3D view: a small single-board computer whose name says nothing about it no longer stands on the table as a laptop or desk computer. Where no word in the name picks a model, the maker of the device decides as well, so a board keeps the board model even when it counts as a computer; a word in the name still wins and a hub keeps its hub model.

## [1.82.0] – 2026-12-24

### Added
- First start: the empty map and the empty Overview now explain in three steps (find devices, connect router / wireless network / home-automation hub, what fills in afterwards) with links into the settings; the steps disappear as soon as data exists. All six languages.

## [1.81.5] – 2026-12-15

1.81.4 below was not released on its own; it is part of this release.

### Fixed
- Phone: the remaining controls below 44 px are real fingertips now (filter chips, firewall cells, control-room buttons, resilience and inventory links, report "Open", slider, file field, energy "Hide"); a lone last card in the vitals and firewall tiles spans the row instead of standing half alone. Map end marks and the incident calendar keep their small cells, with a stated reason.

## [1.81.4] – 2026-12-15

### Fixed
- Outage counts agree: the network banner and the "is down, n parts hang on it" line on the Overview now use one counting function and both say how many of the parts are sure and how many rest on assumptions (for example "14 parts depend on it (3 sure, 11 assumed)"), in all six languages.

## [1.81.3] – 2026-12-13

### Fixed
- Energy on a phone: the name and its actions (long in other languages) take a full row and the numbers sit in a row below, so the cost per hour no longer prints over "Use as whole home" / "Hide"; those actions and the segmented tabs of the hub views are now 44 px tall.
- Overview: the "Online" tile now also counts devices that are switched off on purpose (36 online + 1 offline + 2 switched off = 39), so the tile adds up to the device count.
- Automations on a phone (up to 430 px): the room and finding filters take the full row, so long labels in French and Spanish are no longer cut off.

## [1.81.2] – 2026-12-12

1.81.1 below was not released on its own; it is part of this release.

### Fixed
- Image scan: the new Perl advisory CVE-2026-148636 (the Perl CPAN YAML reader taking quadratic time on a very long whitespace run), without a fixed package in the base distribution yet, is recorded as an exception that does not reach Lanloom; the release build no longer stops on it.

## [1.81.1] – 2026-12-12

### Changed
- Collects the changes on main since 1.81.0.

## [1.81.0] – 2026-12-11

### Added
- Home router connection: a `Retry-After` header on the box's 503 is followed (up to an hour; never shorter than the 1, 5, 15 minute steps), and the connection test names this reason with a text in all six languages (what Lanloom does, where to look in the box).
- Tests that replay what a real box does without one: the right missing per action (UPnP 606 and HTTP 403), the 503 brake under load, slow answers of 2 to 5 seconds, an ended session and a restarted box, and the requests per minute and sign-ins per hour of the reader.

## [1.80.1] – 2026-12-10

1.80.0 below was not released on its own; it is part of this release.

### Fixed
- Update stages and phone styles: the stage marks take their colour from the design tokens only, and the phone-wide tap-area rule sits after the phone block of the main stylesheet again (two tests of the release train failed on it).

## [1.80.0] – 2026-12-10

### Added
- Setup assistant: the step and the agreement to scan are kept on the server (admin only, `GET`/`PUT /api/setup/progress`), so a new browser session carries on where the last one stopped. The agreement counts only for exactly the networks it was given for (a changed choice asks again), nothing starts a scan by itself, and the note is deleted when the assistant is finished.
- Update dialog: the release notes are shown as headings, paragraphs and lists instead of raw markup (drawn from text nodes only, nothing from the notes is ever treated as HTML), and a running update shows its stages with ticks: signature, download, self-test, trial start, backup, switch, health check and the renewal of the updater. The updater records the last stage it entered, so a failed run says where it stopped.

### Changed
- A connection of the home router family with the packet capture ticked is tested for the capture, too: the test signs in to the web interface, checks the right for the box settings and looks at the first bytes of the answer to the start request (closed at once, nothing read on or kept). A missing right, a refused web sign-in, a locked box or a box that offers a web page instead of a recording fails the test with the clicks to fix it, not only the status line later.
- Phone: the whole row of a switch or a choice in the settings, the rows of the countries and devices on the data paths, the update button and the logo link in the header are at least 44 px high; the two long select texts in the settings no longer end in the middle of a word (shorter option texts and a hint).

### Fixed
- Setup assistant: a gateway that neither announces itself nor answers the anonymous look now gets a card "Router not recognised" with what the look found out (port refused, no answer, no interface description) and a button to the other sources, instead of nothing. A mesh repeater is shown apart ("Mesh devices"), without the "sure" mark and with a quiet "Set up anyway" button; a title that is only the address is shown once; the addresses on the cards no longer show a gap before the last digit ("172.29.77.2 2": tabular digits); the "unknown" mark in the review is "not sorted yet"; with an odd number of devices the last review card takes the whole row.
- Packet capture state: after the connection is changed or saved again the old state ("Stopped") is dropped at once and the new reader shows "Being checked"; its first state follows within seconds (it was sent only every 15 s), so the real reason ("right missing", "not offered") is no longer hidden for minutes. Lanloom's own limit of six sign-ins an hour now says so and names the time of the next try instead of blaming the box.
- Data paths: the country and the device card end at the same edge whatever the length of their lists.
- Settings no longer asks for the connections list with a role that may not read it (a 403 in the console), and the sample network no longer sends the browser time zone (a 409).

## [1.79.1] – 2026-12-10

1.79.0 below was not released on its own; it is part of this release.

### Fixed
- "My phone" page: no colour literals of its own any more; background and button text come from the design tokens (the palette check was red).

## [1.79.0] – 2026-12-10

### Added
- Mobile map: **sectors of every mast** as wedges (direction, opening, reach) estimated from the local cell list and labelled confirmed / estimated / set by hand; the serving sector is drawn stronger, and when a bearing is entered the part says whether the router lies inside, at the edge of or outside it. Administrators can overrule a mast position or a sector direction by hand (never overwritten by an import; the audit line names no position).
- Mobile map: the **carriers of carrier aggregation and the 5G anchor are assigned to masts and sectors** by physical cell id (sure / likely / possible), with a dotted line to the mast of a carrier that is on another mast.
- Cellular card: **masts over time** (a strip per mast, one line style per mast in the signal plot) and a **best mast** (median SINR, median ping and throughput under load) once two masts have 30 minutes of measuring time each; memory only.
- Mobile map: never a silent empty area - a loading text while the library loads, a note above the map when tiles cannot be loaded (masts and sectors stay), and the same data as a sketch without WebGL 2 or when the library cannot start.
- Mobile map, optional **My phone** (off by default, a switch in the map's corrections): a button for administrators on a secure page asks the browser for the place once and sends it to a route that computes the masts around and the probable sector as an estimate; nothing is stored or logged, the answer is `no-store`, and only this page's permissions policy allows geolocation.
- Cell lists now keep the physical cell id; a list imported before needs a new import to assign carriers.

## [1.78.2] – 2026-12-10

### Fixed
- Sensor page: on a slow home-automation server the recorded course no longer shows "Loading" for 20 s and then an error. An older answer is shown at once (marked "As of … ago", kept for up to 6 h for 24 h and 24 h for 7 d / 30 d) while exactly one request renews it in the background; simultaneous requests for the same series share that one request and one budget token, and a request the browser gave up still fills the cache. After 4 s the page says calmly that the server is answering slowly, after 12 s it offers "Try again" (44 px touch target) instead of a raw error, and only the answer of the range chosen last is drawn. Budget, privacy filter and the hub message allow-list are unchanged.
- Phone layout: the one-time setup code command in the first-start notice now wraps instead of reaching past the card edge at 390 px.

## [1.78.1] – 2026-12-09

1.77.0 and 1.78.0 below were not released on their own; they are part of this release.

### Fixed
- Image scan: the two new glibc advisories CVE-2026-146837 (catopen with a crafted LANG) and CVE-2026-146838 (CP1255 locale only), without a fixed package in the base distribution yet, are recorded as exceptions that do not reach Lanloom; the release build no longer stops on them.

## [1.78.0] – 2026-12-09

1.77.0 below was not released on its own; it is part of this release.

### Added
- Data paths of the **whole network** with a home router that has no NetFlow / IPFIX: the router family's own **packet capture** as a source (off by default; a tick in the connection plus a confirmation). Lanloom signs in to the router's web interface by session id (PBKDF2 challenge and answer, MD5 for old releases - the password never travels), checks the right for the box settings, reads the live recording of the home network interface and keeps only sender, receiver and size of each packet in memory; the sums are booked every 15 seconds like NetFlow (device, country, bytes; device-to-device conversations on the map; this host skipped). Strict positive list of four requests, sign-ins capped, pauses after a refusal, stream closed and signed out when the tick goes. State on the connection card and in the data paths: running, starting, sign-in refused, right missing, sign-in locked, not reachable, not offered. Checked against a stand-in until a real router is recorded ([docs/DATA-PATHS.md](docs/DATA-PATHS.md)).
- Data paths: a card **Where the numbers come from** lists every source with three honest facts - whole network, per device, destinations (this computer: *only this computer*; NetFlow / IPFIX and the router capture: yes, yes, yes; host agents: per device for their computers; a router's internet counter: the whole network in total only, shown as the throughput now). Without a source of the whole network a note says **Only this computer** and names the ways to see every device.

### Fixed
- Home router recognition no longer fails silently. Besides the web page title and the SSDP announcement the scan now recognises the box by the name it gives itself in its own name service and by the maker of its network card, and the default gateway is looked at anonymously once per scan even without any sign (a box with an https-only web page, UPnP off, a provider title or in IP-client mode was not suggested before). A recognised box that does not answer says why - interface port refused (switch on access for applications, or Lanloom is outside the home network), no answer (firewall or another router in between), no interface description, a mesh repeater instead of the main box, status over UPnP off - and a failed connection test or a red connection names the step with the clicks in the router for each result (user or password, right, port, certificate, UPnP, pause, wrong device). New texts in all six languages.
- The home router's connection card described a network controller (controller, a self-hosted port, rule hit counters). It now has its own texts: what is read, the address without a port, that both account fields may stay empty for the internet counters only, and which right the packet capture needs. Texts follow the family's way of reading (`integ.hint.<guide>.<field>`), so other families can get their own words the same way.

## [1.77.0] – 2026-12-09

### Added

- Automatic update at night (off until an administrator switches it on under Settings > Updates, with its own audit entry). Inside the night window (02:00-05:00, local time of the server) Lanloom installs the stable version by itself: the app decides and writes exactly the request that the *Update* button writes, so the updater runs the same checked run (signature, self-test, trial start on a copy of the data, backup, swap, health check, automatic way back) and nothing about it is relaxed. It stands back for a held version, a switched-off search, the preview channel, a run that is going, an update or renewal that failed or was rolled back in the last 24 hours, a version younger than one day (when the release feed names a date), a version that was rolled back here before, and a version it already tried that night. The page shows the next night window and the last automatic update with its result; each automatic start is an audit entry of the system, and the nightly report names the update once as maintenance (*Updated ... by itself*). While it is on, the release feed is also asked inside the night window. Six languages; manual, README, install guide and compose file describe it.

### Changed

- The Updates page and the update dialog no longer show a command to copy. Where they showed `docker compose ...` (no updater, an updater that is too old or did not renew itself, a signature that needs a by-hand update) they now say in words what to do (open the compose project, pull the new images and start it again) and link to the manual; the commands stay in the manual and the installation guide. All six languages.

## [1.76.3] – 2026-12-07

### Fixed

- A slow server no longer looks like a missing one (O18). When the first answer takes longer than 8 seconds (first start, deep scan or backup on small hardware) a calm line in the middle of the page says that Lanloom is answering slowly and the page appears by itself; before that the start stays quiet. A deadline or a server error at start now reads *answering slowly, trying again in a few seconds* instead of *not reachable - is the container running?*; only a failure without any answer keeps that message. A view that is already on the screen stays when a navigation is slow or fails, with one line above it instead of the start message. The notes are announced politely once, the retry every 4 seconds never overlaps, and the texts are in all six languages.

## [1.76.2] – 2026-12-07

### Fixed

- Long words no longer break in the middle without a hyphen on a phone (O17). Human text (titles, names, chips, explanations, translated words) is hyphenated at syllables by the browser in the page language (`hyphens: auto`, set once on the page instead of on every rule); `overflow-wrap: anywhere` stays only as the last resort for a single word that has no hyphenation point. Technical strings (host names, addresses, MACs, ids, paths) are never hyphenated: the shared `Lanloom.breakable()` lets them break only after a dot, slash, dash, underscore or colon. Nothing is cut shorter than before.

## [1.76.1] – 2026-12-06

### Fixed
- Switch front view: a port the controller gives no link state for (a controller release without per-port state reads only a port that a wired client, an uplink or an LLDP neighbour shows to be in use) now takes its state from an SNMP connection to the same switch, when there is one and its reading is at most two minutes old: *Online* becomes *Link up*, *Offline* becomes *No link* instead of *Not reported*. Interfaces are matched by their name (`gigabitEthernet 1/0/4 : copper` or `GigabitEthernet1/0/4` is port 4 of the first unit), never by the interface index; VLAN interfaces, other stack units, uplink modules and states other than up and down are left out, a combo port is up when one of its media is. The controller's own word always wins; without an SNMP connection nothing changes ([docs/integrations/omada.md](docs/integrations/omada.md)).
- A switch port that the switch itself names with the word "port" (an access point found through the switch's neighbour table showed *Port Port4*) now reads as the number, so every place that puts the word in front shows *Port 4*: the card, *Depends on*, the port list and the reasons. The cut happens where the switch's own port texts enter the cabling (neighbour table and forwarding database), for a leading *port* (also *porta*, *poort*, *puerto*) with a plain number; names such as `eth0`, `ge-0/1` or `Port Two` stay as they are. As a result a controller reading *4* and the switch reading *Port4* now agree instead of counting as a conflict.
- Board: a wireless client could be held as a wired device for a few minutes (#45). The hold for ordinary devices that a controller reading leaves out took a link of unknown type as a cable. A switch's address table (SNMP) cannot tell cable from radio, so a wireless client of an access point shows up there on the access point's switch port; when the next reading left it out, Lanloom kept it on that switch port and logged it as a held wired device. Now an ordinary device is only held when a source said its link is a cable; an address-table link on the same switch keeps an already noted cable. Switches, access points and routers are held as before.

## [1.76.0] – 2026-12-05

### Added

- FRITZ!Box connection: **port forwardings are read** (XF7) - which device is reachable from the internet. The box's forwardings (`GetPortMappingNumberOfEntries`, then `GetGenericPortMappingEntry` entry by entry, at most 64) become the neutral port forwardings (external port to device and port, protocol, on or off, limited to one source or not) and are pointed at the device by its address. Every enabled forwarding is a check (*port 443 from the internet leads to the NAS*; a note when limited to one source), the night report names a new forwarding (warning) and a removed one, and an account without the right to read them only gets a note while everything else still shows. Reading only: no add or delete, no lookup by port, no pinholes, never the box's external address; a test pins the table of calls. Sample home router in the demo with a forwarding and a new one overnight; new texts in all six languages; checked against a stand-in until a real box is recorded ([docs/integrations/fritzbox.md](docs/integrations/fritzbox.md)). Product names are used only to identify compatible products; no affiliation or endorsement.

## [1.75.2] – 2026-12-05

### Changed
- Collects the changes on main since 1.75.1.

## [1.75.1] – 2026-12-04

1.74.0 and 1.75.0 below were not released on their own; they are part of this release.

### Fixed
- Setup assistant: the reason chips of an adapter suggestion (for example the two sentences about the remote-control interface and the status information of a home router) wrap inside their chip; on a phone they pushed the page 350 px wide. The outage note on a phone keeps its icon at the first line when the sentence runs over several lines.

## [1.75.0] – 2026-12-04

1.74.0 below was not released on its own; it is part of this release.

### Added
- FRITZ!Box connection: **the internet line in the control room - kind of access, DSL and fibre values with levels, throughput.** The connection now reads how the box is connected (DSL, fibre, cable, Ethernet, mobile network, or behind another router) and the rates it knows (`GetCommonLinkProperties`, `X_AVM-DE_GetAddonInfos` where the release has it); for a DSL line the line rates, noise margin and attenuation in both directions, CRC and FEC errors, errored seconds, retrains, modulation and profile; for a fibre line the optical level with its two thresholds, the transmit level, resyncs and receive errors (the extra GPON reply only when the fibre mode says GPON, because any other box answers 401); the throughput from the online monitor (sync group 0) and, when that is not available, from the byte counters (32-bit overflow counted once, restart at 0 after a new connection handled, nothing claimed when the counters stay at 0 or when the rate would exceed the line); and the IPv6 state. Every action is read on its own as before; an account that may not call one leaves out only its part and the status names the new area *internet*. The external address, the serial numbers of the fibre module and unit and the PON and ONU numbers are in those replies and are never read into anything that is kept (a test checks the state, the topology event and the reader). The control room's *Internet* section gets a card *Connection and line* with the values and a level mark each, the throughput plot of 24 hours at one point per five minutes, and a ring of readings (seven days, `inet_ring`) against which a *dip* of the noise margin, a *drop* of the line rate and the resyncs of the last 24 hours are judged; the checks show in the Internet block and under *Needs a look*; the night report names resyncs, a dip of the margin and a drop of the line rate. New checks of the connection itself: noise margin of a DSL line below 6 dB (below 3 dB red), optical level nearer than 2 dB to a threshold. The sample home router now has a VDSL line with a week of throughput. A cable line shows its kind only; the maker documents no levels for it. Six languages, guide and manual updated. Field names are from the maker's published interface descriptions; Lanloom has not yet read them from a running box. No affiliation or endorsement.
- FRITZ!Box connection: **the mesh list is read for everything it knows** (XF2). Every link of the mesh carries its **line rate** (now and most, toward the device and from it; shown in the device card and carried on the resolved topology link as `rate`, information only), every wireless link the box's own **reading of the signal** (RCPI turned into dBm; it feeds the signal view of the access points and the "clings to a weak repeater" hint, memory only), the **LAN ports of the box and the repeaters** become a front panel like a switch (link up, down or not reported, speed, uplink port, the device behind the cable; a port the device blocks to break a loop is marked and reported as a check), **switches the box learned over LLDP** appear as network equipment of their own with the devices behind them and merge with an SNMP reading of the same chassis ID instead of showing twice, the **radio cells** of every access point show network name, channel, channel width, how busy the channel is and the noise on it (guest networks left out), and the box and its repeaters tell whether a **new firmware is on offer** (the inventory shows a chip, the night report says so; Lanloom only asks whether one is offered, `UserInterface:GetInfo`, and reads two fields of the answer). Every schema version from 1.0 to 8.7 is read; a field a version does not have, `null` and the schema's 255 are *unknown* and never shown as 0. The read allow-list stays *get* only; a test pins that no update can be started or checked for. Sample home router in the demo with rates, signal, a switch, radio cells and a firmware offer. New texts in all six languages ([docs/integrations/fritzbox.md](docs/integrations/fritzbox.md)).
- Topology: a controller observation may carry `link_kbps` (line rates) and `macs` (further addresses of one device); a resolved link carries `rate` (additive, API 1 unchanged).
- FRITZ!Box connection: **a box behind another router** (its IP client mode: access point, phone system and DECT base) is recognised (XF5) from the replies already read - the default router it hands out is another device, no internet connection configured and DHCP off, or the box is a repeater of a mesh - and shown as network equipment *access point and phone system* in the other router's network: no second home network (the network belongs to the other router's source or the scan), no internet line of its own and so no false *connection down* check, the box's own address instead of the other router's, and only the box's own wireless and LAN clients below it; the other hosts of its list are only *visible at this box*. Together with a controller source the controller decides the box's switch port and the box's wireless clients hang below the box with their band. **Several connections** (a box and a repeater with its own interface, two boxes of one mesh, one box behind another) show every device once: the mesh master leads, the others show only what it does not and say so. The shared address `169.254.1.1` (and the whole link-local range) is refused as a connection address and never taken as anyone's address. The connection test names the operating mode in plain words, the box's card says it, the night report notes a change of mode. A second sample box behind the demo router; new texts in all six languages; IP client mode checked against a stand-in until a real box is recorded ([docs/integrations/fritzbox.md](docs/integrations/fritzbox.md)). Product names are used only to identify compatible products; no affiliation or endorsement.
- Topology: a controller client or device uplink may carry `weak: true` (a guess of its source; any other controller reading wins), and of two controller readings that disagree the one whose parent hangs on the other's parent on the same port wins (additive, API 1 unchanged).

### Fixed
- Phone layout: the header (brand, search, ask, live capsule, icon buttons), the tab bars of the map, network, rewind and incident views and the legend rows are now 44 px high on a phone; an outage sentence on the map wraps instead of ending in an ellipsis; the English grade word *Unknown* reads *No reading* (the other languages were already translated).

## [1.74.0] – 2026-12-04

### Added
- FRITZ!Box connection: **the setup assistant recognises the box before any account exists.** For a device the scan recognised as such a box, Lanloom now reads the box's two public device descriptions (`/tr64desc.xml`, `/igddesc.xml`, port 49000) and one call that answers without a sign-in, and the suggestion names the model, the FRITZ!OS version and whether TR-064 is on or off ("create a user for Lanloom" or "switch on access for applications first"). Only recognised boxes at private addresses are asked, each at most once per scan, from a fixed positive list, and never with a sign-in attempt. New texts in all six languages; the sample network shows a sample home router in the assistant. No affiliation or endorsement.
- FRITZ!Box connection: **reading without an account (UPnP gateway).** With user name and password left empty, and status information over UPnP switched on in the box, the connection reads the link and the two internet byte counters from the gateway - a separate, plainly named kind of reading, shown as "Connected without an account". The external address is not asked. The read allow-lists stay *get* only; a test pins what is never asked (keys, passwords, call list, logs, smart home, configuration files, `data.lua`). Guide step 6 and the handbook page explain both.

## [1.73.0] – 2026-12-04

### Added
- FRITZ!Box connection: **wireless bands, wireless clients and the guest access as a network of its own - honest about VLANs.** The connection now reads each wireless service of the box (name, channel, standard, security kind, and the extended information: access point type normal or guest, client isolation, timed guest access) and, in one document, the wireless clients with signal (percent, as the box reports it), link rate, channel and the guest flag; a release without that document is read client by client (at most 64 per reading). Which service is which band is what the box says, never its number (the guest access may sit on the third or the fourth service). The wireless networks show in the firewall tab (a name on two radios is one network with its bands) and wireless devices carry their band, network name, signal, rate and channel. The guest access is shown as **one more network without a VLAN tag** (its range read from the guest devices, only assumed - and marked so - when none shows an address; the guest LAN port and the guest wireless network both land in it; isolation and timer as properties), together with the plain note **that this box separates only a home and a guest network and knows no VLANs** (network view and night report); a timed guest access is a check. No VLAN number or zone is invented. The table of calls stays *get* only: the wireless keys (`GetSecurityKeys`) are not in it, a test pins that, and the one call with an argument is checked (client number 0 to 63). Two more areas an account may not read are named in the status and the night report (wireless networks and clients, guest access details). The sample home router shows a guest network and two wireless networks. New texts in all six languages; manual page [docs/integrations/fritzbox.md](docs/integrations/fritzbox.md). Not yet checked against a running box: the field names follow the published interface description (version 49) and the sample answers are made up.

## [1.72.8] – 2026-12-03

### Fixed
- FRITZ!Box connection: **an account with a smaller right no longer loses the whole reading.** Until now the adapter gave up with "Access denied" as soon as the device information was refused, although the guide promised that an action the account may not call is left out and the others still show. Every action is now read on its own: when the box answers *action not authorized* (`606`, or HTTP `403`) for the device information, the home network settings or the internet state, only that area is left out and remembered. The host list stays the one must. The mesh list still gives the topology, and without the device information the box's model and firmware come from the mesh master. The connection then shows **Connected (read only) – this account may not read: …** (in the connections list, as a warning chip, and in the connection test) instead of an error; the account scope is reported as `partial` or `full` from what the polls saw, without asking anything extra.
- FRITZ!Box connection: **HTTP 503 is the box's brake, not a failed sign-in.** The box may answer 503 instead of 401 when it is asked too much. Lanloom now pauses 1, then 5, then 15 minutes (one answer starts the steps over), sends nothing meanwhile, shows "The box asked to slow down" and never counts it towards the 15-minute pause after a refused password. Answers that are not usable (`714`, `820`, a second-factor request `866` to `868`) leave their area out and the poll goes on.
- FRITZ!Box connection: the mesh list of schema v8.7 gives the address of a device as `ip_addresses` (with its prefix) and the firmware with a build number (`154.06.92-57341`); both are read now, so the address of a repeater and the firmware version show up with current boxes.
- FRITZ!Box guide: the account guide asks for both switches (access for applications and status information over UPnP), names the right for the box settings for the full picture and the smallest right (hosts and mesh only) with what is missing then, says that a user of the main box is not valid on repeaters, explains the 503 pause, and the troubleshooting table lists the box's own error codes (401, 402, 503, 606, 714, 820, 866 to 868). New texts in all six languages. The read allow-list is unchanged and still only *get* actions; a test now also pins what is never asked (keys and passwords, call list, device log, smart home, configuration files, undocumented pages).
- Connections: a source can now give a status with blanks (`params`), shown in the connections list.
- Plots on the phone: **the read-out of a history plot stays after you tap it.** On touch screens the pointer-leave event arrives right after the finger lifts, so the crosshair and value of the traffic plot vanished before they could be read, and the sensor chart only reacted to mouse events. Both now share one rule: a tap or drag shows the value, it stays for 5 seconds after lifting, and a tap elsewhere, another plot or a page scroll ends it; the mouse behaves as before (leaving the plot ends it). The screen-reader table is unchanged.

## [1.72.7] – 2026-12-03

1.72.6 below was not released on its own; it is part of this release.

### Fixed
- Stability: **the big answers built in the worker threads keep the request's context.** In 1.72.6 the device list, overview, map and search were built in the new worker pool without the asked site and the sample view, so a second site or the sample network could be answered from the wrong inventory. The workers now run inside a copy of the request's context, as before.

## [1.72.6] – 2026-12-03

### Changed
- Stability: **an event-loop watch and the big answers off the loop.** `/api/health` now also reports `loop` (lag p50 / p99 / max over the last five minutes, stalls over one second, and where the loop stood during stalls over half a second as module:line, never data); the same figures are in the diagnostic file; at most one log line a minute names a stall. Big views (maps, device list, overview, data paths, search) are now built and encoded in two worker threads instead of in the loop, one calculation of the same overview or map at a time, and the database lock serves waiting callers in order so two busy workers cannot starve the loop. Memory only, nothing leaves the instance ([docs/PERFORMANCE.md](docs/PERFORMANCE.md)).

## [1.72.5] – 2026-12-03

### Fixed
- Network: **ordinary wired devices no longer drop into their subnet group for a minute when one controller reading leaves them out.** Since 1.72.2 the last cable of a switch, access point or router is kept when a reading misses it; a server or small computer on a switch port still fell back to *Default · subnet* in the same minute and the board was rebuilt. Their last wired cable is now kept as well, for up to ten minutes, but only while the device still answers: a device that was really unplugged stops answering and leaves its old port then. The log notes such gaps in one line per reading. Manual entries, wireless links and a cable seen elsewhere are never held ([docs/TOPOLOGY.md](docs/TOPOLOGY.md)).

## [1.72.4] – 2026-12-03

### Fixed
- Reports: **the services of a device marked *often switched off* no longer count as gaps.** The device card showed no gap for the time a phone was away from home, but the *Availability* section of the nightly report still listed its sync port as away again and again. Such a service now books only good looks while its device is marked (so a failed look no longer starts a gap), and the report leaves out the services of a marked device, also their gaps from before the mark, exactly as it already did for the device itself ([docs/AVAILABILITY.md](docs/AVAILABILITY.md)).

## [1.72.3] – 2026-12-02

1.72.1 and 1.72.2 below were not released on their own; they are part of this release.

### Changed
- Collects the changes on main since 1.72.0.

## [1.72.2] – 2026-12-02

1.72.1 below was not released on its own; it is part of this release.

### Fixed
- Network: **a switch no longer drops to the "behind the gateway" guess for a minute every few minutes.** When one controller reading left out the cable of a network device (for example a firewall the controller lists as a client of the switch port facing it), the cable disappeared until the next reading: the board was rebuilt with a dashed LAN line, the front view lost the uplink marker and the failure chain said *no known port, behind the gateway*. The last resolved wired cable of a switch, access point or router now stays for up to ten minutes when a reading leaves it out, and the log notes it once per gap. A cable seen elsewhere, manual entries and wireless links are never held ([docs/TOPOLOGY.md](docs/TOPOLOGY.md)).

## [1.72.1] – 2026-12-02

### Changed
- Nightly report, *Availability*: **a wobbly line you ticked off no longer comes back every morning with the same count.** The section is built from the last 7 days, so the same gaps named the same device again each day until they aged out, unticked, which read like something new had happened. A line ticked off in a report (of the last 7 days) is now no point in the next reports while nothing new happens; it is only named in one quiet line *ticked off earlier, nothing new since*. A gap that starts after the report it was ticked in makes it a point again, as *… was away 2 more times since you ticked it off (21 in 7 days)*; tick it again and it is quiet again, untick it and it is an ordinary point. The 7-day window, the wobbly rule and the sums stay the same. All six languages.

## [1.72.0] – 2026-12-01

### Added
- Cellular card: an optional **Map** for administrators (M3). It does nothing until you bring something of your own and ships no map data and no cell data. *Tile file*: upload a vector base map in the PMTiles format (checked, size capped) or put it into the data folder; the browser reads it from Lanloom in small pieces, nothing comes from a map service. *Cell list*: put the CSV files of a public cell database into the data folder and import them into a local file, or store a token of your own and download one country on request (the only connection the feature can make, one HTTPS file from the provider's host, no other destination; the token is encrypted at rest and never shown or logged). The map shows the serving mast, the masts around it, the range of the serving mast and, from the bearing and distance already entered for the sketch, the router as a labelled estimate (never stored). Licence notices stay visible: the cell data (CC BY-SA 4.0) and the attribution text your tile file carries. The map library, tile reader, fonts and symbols are files of the app under `lanloom/web/vendor/` (BSD-3-Clause, OFL, MIT; notices added); the content security policy keeps `connect-src 'self'` and gains `blob:` for images only. New administrator routes `GET /api/cellmap`, `GET /api/cellmap/view`, `GET|PUT|DELETE /api/cellmap/tiles(.pmtiles)`, `PUT|DELETE /api/cellmap/token`, `POST /api/cellmap/cells/import|download`, `DELETE /api/cellmap/cells`; audit entries without positions or tokens; all six languages; the sample network shows invented positions at an invented place at sea ([docs/MOBILE-WAN.md](docs/MOBILE-WAN.md#the-map-optional)).

### Fixed
- 3D view: **long device names are no longer cut off.** A name wider than the label breaks onto a second line (up to 240 px wide, 180 px on a phone) instead of ending in an ellipsis; the label is measured, so placement and overlap checks follow.

## [1.71.0] – 2026-12-01

1.70.0 below was not released on its own; it is part of this release.

### Fixed
- Energy: **Today, CO₂ today and the nightly report no longer read 0 when there is no main meter.** A "today" energy sensor of the hub that belongs to a single consumer (for example a daily helper of one plug) or that is stuck at 0 was taken for the counter of the whole home, so Today, CO₂ today and the day's total in the nightly report stayed at 0 kWh / 0.00 while *Home now* and *Cost now* were right. The sum of the consumers is now counted next to such a counter, all day; as soon as it adds up to at least 0.05 kWh and the counter reads less than half of it, the counter is not trusted and the day is the sum of the consumers (each counted once, as in *Home now*). A counter of the whole home still wins, and a total saved by an older version carries on.

### Added
- Energy: a small note under the key figures says where *Today* comes from: *Today and CO₂ today add up the consumers (no main meter found)* or *… are read from <sensor>*. All six languages.

## [1.70.0] – 2026-12-01

### Changed
- Network view, 3D: the 3D face is now a small data centre instead of a stack of circuit boards. The network gear stands in one or more racks along the back wall (gateway on top, then the switches, storage and servers, each as a 19-inch unit with port rows and blinking lights), every network (VLAN or address range) has a table of its own with little models of its devices in front of the racks, access points hang from the ceiling above the table that holds most of their clients, and the Internet is a plate on the back wall. Each kind of device has its own small, friendly model, shown a little larger than life on its table (laptop, desk computer, phone and tablet on a stand, TV, printer, speaker, game console, smart plug, bulb, sensor, robot vacuum, camera, single-board computer, mini PC, hub, guest, and an open cardboard box with a question mark for an unknown device), chosen from the kind the classifier gave and neutral words in the name; no maker's logo or product design. The containers of a host stand as small server blades in a tray, with a strip of lights and the colour of the host's network. Screens glimmer softly and the fans in the rack roof turn. Cables run like real ones: patch cables sag between two units of a rack, a cable to a table drops to the floor, runs along the aisle and climbs the table's back edge, coloured by its network, uplinks thicker; the cable of an access point runs along the floor too and climbs a riser behind its table to the ceiling. Measured traffic runs along the cables as small glowing packets; radio traffic flies through the air in arcs from the access point, coloured by band (2.4, 5 and 6 GHz; smart-home radio networks have a colour of their own), slower and paler when the device's signal is weak, and an access point that sends shows wave rings. An offline device sleeps (grey, lights off, a little *zzz*), a network device that is gone turns red with a warning light, a busy device glows and bobs a little, and the device in focus lifts (a rack unit slides out like a drawer). A legend names only what the room shows; one card beside each rack names its units from top to bottom with the light of their live grade, and the names of devices on the tables appear as the camera comes closer, so no names pile up. Containers, guests and devices of smart-home radio networks that are not in the physical chain stand on the table of their network, linked to their host or coordinator, instead of on one heap. All colours come from the design tokens, so light, dark and every colour theme follow.
- Network view, 3D: the frame budget stays as before, with a calm idle rate for the lights and fans (*Automatic* 12, *Smooth* 24, *Saver* 6 frames per second, *Off* none); packets and camera flights draw at most at the motion ceiling and step down on their own (30, 20, 15, 10 frames per second, then simpler models and fewer pixels). With reduced motion nothing flies, blinks or turns, and with a software renderer (*Try anyway*) there is no idle animation and fewer packets. Every model is drawn once per kind (instancing), devices far away use a simpler model, and a refresh that changes no structure only updates states. Turn, tilt, zoom, the keys, the touch gestures and the card work as before; switching to 3D flies into the room and ends close on the racks and the main table (the network table with most devices), and zooming out reaches the whole room.
- Network view: a wireless link now carries the client's current signal strength when the controller reports one (memory only, as on the access point's front view), which the 3D view uses for the radio packets.

### Added
- **Cellular card: signal, carriers, cell changes and a sketch relative to the router.** A mobile modem now shows what it tells in parts one can read at a glance, in the device card of the device it is read from and under the mobile-router card of the control room: every aggregated carrier (and the 5G anchor of a non-standalone link) with its band, bandwidth, channel and its own grade, a signal plot of the last hours (signal strength, quality or interference ratio, with the cell changes marked on the line and a hole shown where the readings stopped), and a timeline of cell, band, technology, carrier and state changes. The signal line lives in the program's memory only; a restart starts it fresh. New `GET /api/cellular[?device=<id>]`. There is no position by default. Only when an administrator types in a compass bearing (and a distance) of the serving base station, or the coordinates of the router and the mast, the card draws a sketch with north up and the router in the middle; the coordinates are turned into bearing and distance on the server and forgotten at once, only the bearing and the distance are stored (`PUT /api/cellular/mast`, `DELETE /api/cellular/mast/{key}`, administrators only, the audit line never carries a position). No map and no cell database ship with Lanloom and nothing is sent anywhere. All six languages, touch targets of at least 44 px on the phone, demo data with invented values.

## [1.69.4] – 2026-11-30

1.69.0, 1.69.1, 1.69.2 and 1.69.3 below were not released on their own; they are part of this release.

### Fixed
- Phones: the name of a part in a dependency row is a fingertip high again. In the *Depends on* list of a device card (and in the rows of the failure chain and of an incident) the linked name was an 18 px line with the reason right under it, so the tap area could only grow to about 32 px and a finger easily hit the line below. On a phone the name now takes a 44 px line of its own; wide screens are unchanged.

## [1.69.3] – 2026-11-30

1.69.0, 1.69.1 and 1.69.2 below were not released on their own; they are part of this release.

### Fixed
- Network view (bus layout): the line between a bus and the port or band tag of each box is now clearly visible. The drop line from the bus onto a box was only 14 to 18 px long and the tag (port number on wired boxes, 2.4 GHz / 5 GHz on wireless ones) covered most of it, so the tag looked as if it sat right on the bus line. The drop line is now 24 px long (the boxes of a bus get 10 px more room above and between their rows); the tag and the box are unchanged. The phone layout has no bus lines and the other boards keep their spacing.

## [1.69.2] – 2026-11-30

1.69.0 and 1.69.1 below were not released on their own; they are part of this release.

### Fixed
- Omada: a switch without power over Ethernet no longer shows the power symbol on every port of its front view, and a port's details no longer say *Power over Ethernet: on* there. When the switch's port statistics did not arrive or carried no PoE flag, Lanloom took the stored PoE mode of each port as proof, but a switch without PoE carries that setting as well. Lanloom now also reads the site's list of ports that can deliver power (once every five minutes with the full read) and shows power only on the ports it names; an empty list means the switch has none. Without that list the switch's own PoE flag decides, and with neither the port shows no power rather than a guess. A controller that does not offer the list, or a role that may not read it, changes nothing else.
- Switch front panels: the uplink port is now marked when the switch hangs off a device the controller does not manage, such as a router or firewall of another make. The controller names an uplink port only for a cable to one of its own devices, so the front view had no *Uplink* marker although the card said *Own port 1*. When the controller names none, the front view now takes the switch's own port of its cable upwards from the network view (wired cables only); a port the controller names still wins. This only changes the display; which ports count as uplinks for changes and power is unchanged.

## [1.69.1] – 2026-11-30

1.69.0 below was not released on its own; it is part of this release.

### Fixed
- Omada: an access point whose own wired uplink names the switch but no port now gets its port, and the ports of a switch whose port statistics do not arrive show their real link state. Some controller releases answer the per-switch port statistics with `HTTP 404` and leave the port out of the access point's wired uplink, so 1.68.0 drew the cable to the right switch, but without a port, and the switch's ports read *Not reported*. Lanloom now also reads the site-wide port overview of the switches (or, where that is missing, the port counters, which carry the same port state) for switches whose statistics did not arrive: each port's link, speed, power over Ethernet and LLDP neighbour. The port of the access point then comes from the LLDP neighbour on that switch; failing that, from the one linked port of that switch that nothing else explains (no wired client, no other device's uplink, no LLDP neighbour, the access point's speed), and only while the access point is the only device on that switch without a port. Two such ports, a port without a state, or a second device without a port leave the port empty rather than guessed. Read once in each five-minute poll, only when a switch's statistics are missing; the connection test counts those switches under *port state (switches)* and names the reply of each source that did not answer.
- Resilience: the card of a part nothing hangs on (a printer, a smart plug) no longer recommends *Put it on the battery backup* and no longer shows its power source as a red weak point. On such a part (impact *none*, not infrastructure) a battery backup or a spare would keep nothing else running, so Power and a noted Spare are still shown with their value but read *does not count here*, with a line saying why; they no longer add to its risk, the recommendation goes to an axis that matters, and the *Enter … below* links are not offered there. The list of parts that matter, the score, the power-cut scenario and the list of open power sources are unchanged. A Spare of *none* on such a card comes from a value noted on the card; *Not noted* removes it, and Spare then reads *not needed*.
- Device card: the *Connections* list of a switch or an access point no longer shows the gateway twice. After 1.68.0 the board drew one cable line, but the card still listed the dashed guess of the overview ("Gateway · LAN · not measured") next to the measured cable ("Gateway · Cable · bytes measured"), and the same happened on the cards of access points and of devices behind them. The card now takes the lines of the network view, which knows the cables, and leaves out the overview's *behind the gateway* guess wherever the network view has dropped it between two of its own devices; without any known cable the guess is still listed. Each line is listed once, and the history chart of the card follows the same list. Lines only the overview knows (hub areas, topics, radio networks) are unchanged.
- Network view: traffic between two devices on the same switch no longer shows on the switch's cable up to the router. The live rate a switch controller reports for each client was booked on every cable from the client up to the router, as if all of it went to the internet; for a transfer from a wireless device to a wired one on the same switch, the upload of one and the download of the other added up on that uplink cable (a steady 94 Mbit/s copy read about 98 Mbit/s each way on the cable to the firewall, whose own tile showed a few kbit/s). A cable with several clients beneath it now carries only what cannot have stayed among them: the most that one of them can have sent to another is taken off both directions, a client alone keeps its whole cable, and traffic to the internet still runs up to the router. Cables that port counters measure are unchanged. It is a lower bound: while one device downloads from the internet and another below the same cable uploads, that cable shows less than it carries.

## [1.69.0] – 2026-11-30

### Added
- Network view: a device behind a wireless repeater that rewrites hardware addresses now hangs on that repeater on its own. Such a repeater puts a locally administered prefix of its own in front of the last three bytes of each client's address, so a switch controller only sees the rewritten address and lists the device as a direct wireless client of the access point. When the device's card already groups the rewritten address with its real one (same last three bytes) and exactly one known access point, switch or router owns that prefix (one of its own addresses, with the locally administered bit set, starts with it), the link goes to that repeater (wireless) and the card says why. The reported access point never counts as the repeater, two candidate repeaters change nothing, and a manual *Connected via* keeps priority. When the rewritten address belongs to the second entry inside a grouped device and the device itself has no link, the link now moves to the device, so it is no longer left without a line. A repeater counts once it is typed as an access point or a manual entry points at it.

## [1.68.0] – 2026-11-29

### Added
- Omada: an optional poll interval for the connection (Settings › Connections, *Poll interval (seconds)*), 30 to 300 s, empty = 60 s as before. The devices report to the controller only about every 30 s, so 30 s is the lowest value; it cuts the worst-case delay of the live picture from about 90 s to about 60 s, at the price of twice as many requests to the controller. The full read (networks, rules, ports) stays at every five minutes.

### Fixed
- A wireless repeater that answers under its IP address with several private hardware addresses of its own (the same first five bytes, another last byte) no longer loses the address after a scan. Since 1.67.0 a scan that found the other address behind the IP treated it as a new device taking the address over: the entry you had named gave the address up and turned *Offline*, and another entry of the same repeater took it. Such addresses are no longer a takeover, so the named entry keeps the IP address and the presence check counts the answer of either address. Two of them are offered as *Same device* when they share the IP address or the host name, and are drawn as one device on their own when both fit; the reasons on the card name it. A pair that is already one device for a stronger reason keeps its reasons, a user's *Show separately* still wins, and registered addresses and addresses with another fifth byte are treated as before.
- Resilience: a leaf device such as a printer or a smart plug no longer counts as a part that matters just because the hub reads its own device and entities. A device that is one component with its hub device had that hub device and its entities counted as "others depend on it", so it landed in the weak spots with *Put it on the battery backup*, Spare said *unknown*, and *Why?* showed both "others depend on it" and "No other device fails with it". A part's own entry in the hub is now left out of Impact, Spare and the list of parts that matter: such a device reads *Nothing hangs on it* and Spare *not needed*. What hangs on that entry from outside still counts (an automation started by one of its entities, the devices behind a merged radio coordinator, a dependency entered by hand), and the failure chain still lists the hub device and its entities as affected. The score can change a little, because the list of parts that matter gets shorter and the own entities no longer add to the impact of merged infrastructure.
- Omada: the upload of a client now shows in the network view. The controller's *activity* value covers only the traffic toward a client, so 1.67.0 split that download rate by the byte counters and an upload-only transfer showed little more than its returning acknowledgements (a steady 94 Mbit/s upload on a wireless device read about 2 Mbit/s). The *activity* value is now the download alone, and the upload is worked out from how much the client's upload byte counter grew between two readings, divided by the time between them, the way switch ports are handled. A client with upload but no download rate is booked too, a counter that the controller refreshes only every other reading still gives the mean, and right after a reconnect or a counter that starts over one reading has no upload. Still read once a minute with the client list that was already requested.
- Network view: a switch whose controller lists the gateway (a router or firewall the controller does not manage) as a wired client on one of its ports no longer gets two lines to the gateway. Before, the gateway was stored as hanging on the switch, so the switch itself had no known parent and also got the dashed *LAN · not measured* guess, its card listed the gateway twice under *Connections*, and *Depends on* said "no known port, behind the gateway". The gateway now stays the root of the tree: the switch hangs on it, and that port is the switch's own uplink port, so there is one cable line, still measured by the port's counters. *Depends on* names the port ("Cable to …, port 1"), and the guess is also left out when the gateway is set by hand to hang on a device. A gateway reported as a wireless client is not turned around, and a device row of the controller that names the switch's uplink still wins.
- Network view: a guest of a virtual machine host no longer shows the traffic of another guest. A switch cannot tell apart the devices behind one of its ports, so the live rate a switch controller reports for a wired client is the rate of the whole port; since 1.67.0 that port rate was booked on every guest the controller lists there (a download in one guest also lit the tile of an idle guest, and the host's tile added both). A wired client's rate is now used only when it is the only wired client the controller lists on its port, and never for a guest that hangs below its host; wireless clients are unchanged.
- Omada: an access point that the controller's device list names no uplink for gets its cable line again when the switch's port statistics do not arrive. Lanloom now asks the access point for its own wired uplink (the switch and port its cable ends on) and also reads the LLDP neighbours of each switch; the port statistics still count when they come. A device seen behind two ports, a gateway, and two switches that each see the other are left alone rather than guessed. Only connected access points without a listed uplink are asked, once in each five-minute poll.
- Switch front view without port state: when a switch sent its port list but no port state, its ports no longer all read *No link*. A port that a wired client, a device's uplink or an LLDP neighbour shows to be in use counts as up (with that device as its neighbour), a port switched off stays down, and the others read *Not reported* with a dotted outline and their own legend entry, in all six languages; the firewall tab's port list says the same.
- Omada connection test: it reports how many switches sent their port state (*port state (switches)*), the controller's reply when one did not (for example `HTTP 404` or an error code, never an address), the LLDP neighbours read and the access point uplinks found.
- Omada: a device row that carries the detailed status code (14 for connected) or a status category is read as connected; before, such a switch would not have been asked for its ports.

## [1.67.1] – 2026-11-29

### Fixed
- Overview: the cards of one row (*Early warnings* next to *Control room* and so on) end on the same edge when they are open instead of leaving a blank area under the shorter one; a folded card still stays a slim bar.
- Settings › Storage: the scan history is drawn hatched in the bar and in the table, so it is no longer mistaken for the reports' plain blue.

## [1.67.0] – 2026-11-29

### Added
- Mobile-WAN adapters (read only) with one shared record, `cellular/1` ([docs/MOBILE-WAN.md](docs/MOBILE-WAN.md)): technology, operator, serving cell (base station and sector from the 28-bit identity), tracking area, physical cell id, channel and band, bandwidth, aggregated carriers, the 5G anchor of a non-standalone link, signal levels (RSRP, RSRQ, SINR, RSSI, CQI), traffic and a list of cell, band, technology, carrier and state changes (in memory, at most 50). New families: Zyxel 5G/LTE routers (web interface data layer), OpenWrt with ModemManager (ubus, one status script you install, allow-list of exactly one program), Teltonika RutOS (REST API) and HiLink-style mobile routers (XML API; the transport gained a checked XML sign-in). Placeholders and unreal values become unknown, never numbers. Cell identity, tracking area, physical cell id and channel number reach administrators only; no adapter reads text messages, the SIM's identities or any setting, and no cell or map data ships with Lanloom. The control room's mobile-router card carries the record as `cell`.
- Omada: the live rate of each client (the controller's *activity*, bytes per second) now shows in the network view. A download on a wireless device lights its tile and its line to the access point, and the cables above it (access point, switch, up to the router), the way the uplink already did; wired clients without a port counter do too. The direction follows the growth of the client's byte counters, otherwise the rate counts as download. A cable that switch port counters already measure is skipped, and the host's own traffic is not counted twice. Read once a minute with the client list that was already requested, so the picture trails by up to a minute.

### Fixed
- A reused IP address no longer keeps a replaced device alive. When a new device takes over the fixed address of an old one (or a phone comes back with a new private hardware address), the presence check now compares the hardware address in the neighbour table before it counts an answer, and the next scan hands the address to the device that answers under it: the older entry gives the address up, keeps its hardware address, history and inventory data, and turns *Offline*. A decommissioned entry stays decommissioned and no longer reports *Back on the network* because of somebody else's answer, and a controller's client list does not hand the old address back. An address a wireless repeater rewrote is still treated as the same device.
- Settings › Connections, *Test*: the result line of a working connection no longer shows raw keys such as `integ.detail.site`, `integ.detail.ssids` or `integ.detail.ports`. Every figure an adapter reports (site, wireless networks, switch ports, port forwards, model, network devices, mesh, hosts, guests, bridges, storage pools, firewall rules, MQTT messages and retained topics, host mode and connections) now has a label in all six languages, yes/no figures read as words instead of `true`/`false`, and a figure of a newer adapter without a label of its own shows as plain words. A test reads the figures each adapter's connection test sends and asks for a label in every language.
- Omada: an access point whose device row names no uplink is no longer drawn as an unmeasured line to the gateway. The switch port that reports the device behind it (the *downlink* of the port statistics) now gives the cable: the line goes to that switch and port. The device list still wins when it names an uplink, a device seen behind two ports (or behind the switch's own uplink port) is left alone, and the picture of the last full poll stands in for the light polls in between. No new request; the line stays dashed until the controller reports traffic for the port.

## [1.66.8] – 2026-11-29

### Fixed
- Network board, bus layout: a switch or access point stays in **Switches and access points**, whatever it hangs on. Before, a device with a known parent (for example an access point set with *Connected via*) moved into *LAN on …* between the wired clients, while a switch without a known parent stayed on the bank. The boxes of what hangs on them still lie in the rows below, with one line each.

## [1.66.7] – 2026-11-28

1.66.5 and 1.66.6 below were not released on their own; they are part of this release.

### Fixed
- Phone, fingertips: two links of one line far below the fold of a page (the map sources in the settings) no longer count each other as hidden. A clipping parent that holds both (the page scroller) moves them together and hides neither from the other, so the lower link no longer grows its invisible area over the upper one. Only a neighbour cut away by a parent the control is not inside of (a report row behind the page header) takes no room.

## [1.66.6] – 2026-11-28

1.66.5 below was not released on its own; it is part of this release.

### Fixed
- Phone, fingertips: a control that is scrolled out of sight (a row of a long report behind the page header) no longer shrinks the invisible fingertip area of the header buttons next to it. Only the part of a neighbour that can be seen counts now; *Right now* and *About this view* keep their 44 px on every page, however far it is scrolled.

## [1.66.5] – 2026-11-28

### Fixed
- SummerGlass and WinterGlass: layers that float over the page (the hover card of a tile, the site menu, dialogs, the sheet of a device, the assistant, the command palette, cable and sensor tooltips, the draft bar) are now nearly opaque (97 %) in every palette, light and dark. Before, they used the glass fill of an ordinary box, so cards and plots behind them shone into their text. Ordinary boxes stay glass. One token, `--ll-glass-float`, sets it.

## [1.66.4] – 2026-11-27

### Fixed
- Phone, failure chain: the bar no longer floats over the board. It sits under the board, above the tab bar, and takes its own room, so every tile and every legend entry of Network and Map stays reachable with a finger (a floating sheet of up to 62 % of the screen had covered more than a hundred of them).
- Phone, keyboard: a field at the end of a card or page that is not a full-screen layer (the name and type of a device, the field of a firewall rule) now moves above the keyboard; the scroller gets as much room at its end as the keyboard hides.
- Phone, fingertips: the grip of a sheet, *Right now* and *About this view*, the *Plan a maintenance window* line, the rows of the sensor list, the container rows and device names of a device card, the *See all changes* link and the two source links under the maps are 44 px high; the site row of the two-row header is 44 px, and the rows of the header have 8 px between them so each capsule keeps a fingertip.
- Phone, data paths map: a line is thinner than a finger, so a tap beside it picks the nearest line within a fingertip; the map and its lines no longer take the keyboard focus on a phone (there is no Tab key), the country list under the map stays the full-size way in.
- Phone, Automations: a tile whose filter is already set brings the list up to the top instead of doing nothing.
- Phone, Settings: the sub navigation is marked as a swipe row from the start.

## [1.66.3] – 2026-11-27

1.66.1 and 1.66.2 below were not released on their own; they are part of this release.

### Fixed
- Network board, bus layout: every line is horizontal and vertical, with as few bends as the picture allows (two for a line straight down from its parent), and none runs through a tile. The boxes of a row follow the order of their parents and share the row so that each lies under its parent; a block of tiles moves under the parent, and a device that has children of its own stands at the end of its box, so its line to them runs straight down. Before, the line from a host into its box of guests zigzagged along the whole row and the line from a repeater into its radio box was a diagonal across a neighbouring box. The other traces of the bus layout lose their slanted pieces too (they became corners). A line whose way is blocked by the tiles of a box in between takes one detour, never a zigzag. The other layouts of the board are unchanged.
- Phone, failure chain from a device card: the chain sheet now starts where the card's head ends, so the card's name and its close button stay in view and can be tapped (with the site name on its own header row the sheet covered the close button completely).
- Phone, *More* sheet: the dot of *What's new?* sits at the text again instead of floating above it (the link is a 44 px fingertip).

## [1.66.2] – 2026-11-26

1.66.1 below was not released on its own; it is part of this release.

### Fixed
- Phone, header: with several sites the site name has a row of its own under the logo and the buttons and wraps instead of being cut to two letters ("Ho…"); the pin and the arrow stay visible and the live capsule keeps its text where it fits.
- Phone, footer: the version and *What's new?* no longer take a bar of 84 px under every page. They sit at the end of the *More* sheet, and the *More* button carries the dot when there is something new.
- Phone, *More* sheet: it opens at full height, so all tiles are whole and in view (half open, the last of fifteen tiles was cut in two).
- Phone, outage note: one line (title, *Details*, close) instead of a quarter of the screen; the sentence and *Show the chain* open below on a tap.
- Search: countries (*Data paths of …*) come after the devices and other hits, in a group of their own, with the globe symbol of the data paths instead of the map symbol; *Data paths* itself carries the globe too. Typing "cam" now lists the cameras first.
- Device sheet: the traffic plot shows a placeholder of its own height while the first answer is on its way (it was an empty area for seconds on a busy device).
- *How fresh is the data?* dialog: the source table wraps inside its cells, so a longer language (French) no longer scrolls the dialog sideways.
- Phone: close buttons of sheets, dialogs and panels are 44 px themselves, also in browsers that do not count the invisible hit area.
- Automations: the search field has a short placeholder that fits a phone (the full sentence stays as its label).
- Network: on wide screens the filter bar wraps into a second row instead of running out of the picture; on a phone it keeps the swipe row with its faded edge.
- Settings: the section tabs fill whole rows edge to edge instead of leaving a half-empty last row; on a phone they are one swipe row with a faded edge.
- Settings › API: a webhook address breaks at dots and slashes, never inside a word; its events sit as small chips under the name; the *Expires* chip of a token stays on one line.
- Automations, plain words: a condition that holds other conditions is told as one clause ("… and (the door is closed or the lock is locked), then …") instead of its list heading ("… and all of this holds:, then …"). One new text for the "not" clause, in all six languages.
- Audit log: detail keys and values are words, not raw fields: a key without a text is spelled out ("Scans kept"), a timestamp becomes a date, and the settings keys of the storage page and the maintenance periods have texts in all six languages.
- Sensors: the list and the sensor page no longer show the raw entity id as a second line; the list names the device instead (search still finds the id).

## [1.66.1] – 2026-11-26

### Fixed
- Storage boxes: the ZFS cache fix of 1.64.9 did nothing on a box whose firmware answers 0 at the documented place of the cache size and serves the figure as a scalar beside it, so memory stayed at 84 % ("Busy") instead of the real ~23 % and the early warning "Memory grows slowly" was a false alarm. Lanloom now asks that second place as a fallback when the first gives nothing usable (zero, missing or larger than the memory of the host) and takes only that exact scalar, never a table row. Boxes that answer at the documented place are unchanged.

## [1.66.0] – 2026-11-26

### Added
- Network board: an optional **Bus layout** (chip in the filter row, kept per browser, `#/network?bus=1`). The boxes are cut by parent and medium instead of by network (*LAN on <switch>*, *Wireless on <access point>*, *Guests on <host>*), the rows follow the chain from the internet edge, and on wide screens every parent has one line that runs along the top of its box with a short drop to each device, so the dots of all its devices travel on one bus instead of many lines side by side. Devices without a known parent stay in their network box; in this layout the quiet devices are not folded. Off by default; the usual board, the tree, the 3D view and the export are unchanged. Available in all six languages.

## [1.65.1] – 2026-11-25

### Fixed
- Resilience: a device marked *often switched off* still had its off times counted against it. Its *Health* showed the availability and the gaps from before the mark, the advice said to find the cause of its outages, and the *Is it often switched off?* link appeared although the box was already ticked. For a marked device *Health* now reads *off on purpose* and does not count towards the risk or the grade, so that advice and the link are gone; an early warning from a host agent still counts. The stored history stays and *Devices > Stability* still shows it. The *Availability* section of the nightly report no longer names a marked device as wobbly. The text is available in all six languages.
- Counter check: with a router that exports a flow only when its connection ends (no active timeout), the nightly report showed the *Internet uplink vs. NetFlow* comparison as "not counted" (0 %) for the hours a long connection was open and as "counted twice" (several hundred %) for the hour it ended, although the day added up. Flow bytes are booked when the record arrives, so a single hour cannot be compared fairly. The uplink comparison is now judged on the rolling sum of the last 24 hours, quiet hours included; the hourly ratios stay visible, an hour that is off while the day adds up is marked *24 h ok*, and the nightly report raises one point with the day ratio only when the day is off. The hint texts no longer lead with "two exporters" where it does not fit. Available in all six languages.
- Overview: with seven summary tiles the last one no longer stands alone under a row of six. Seven tiles share one row on wide screens; where the grid has fewer columns, a tile left alone in the last row spans it, so edges stay flush on desktop, tablet and phone.
- Selection lists that were drawn with the browser's own look (the update channel, the firewall, forwarding and virtualization pickers) now use the same dark-aware field and arrow as every other selection field; in the dark theme the update channel list was a flat grey box.
- Automations on a phone: the three filter lists sit two per row, so "All rooms" and "Any finding or none" are no longer cut off at 16 px text.
- Local AI setup: a cancelled or refused setup-code request is shown as a message in the card instead of failing silently.

### Changed
- The nightly report's Backup section no longer says "No backup yet" when a current backup chain covers the computer Lanloom runs on, or the hypervisor it is a guest of: it names the chain and the age of its last good run (*Covered by Nightly VM backup (last good run 11 h ago)*) as a note, never as a point. Lanloom's own backup still takes over as soon as one exists, and an overdue schedule of its own is still a point. In all six languages.

## [1.65.0] – 2026-11-25

1.64.9 below was not released on its own; it is part of this release.

### Added
- Tiles can show the received and the sent rate apart (`↓7.3 ↑434 kB/s`) instead of one sum: *Settings > General > Appearance > Show received and sent apart* (off by default, so nothing changes until it is switched on). The unit of the larger direction is written once so the text fits the tile; the arrows are read out in words for screen readers. Applies to devices, containers, the router and the internet tile, in all six languages.

## [1.64.9] – 2026-11-25

### Fixed
- Storage boxes: a healthy ZFS storage box showed "Memory 96 %" and the whole box as "Problem" because the ZFS read cache (ARC) counted as used memory. Lanloom now reads the cache size from the box's vendor MIB over SNMP and counts it like buffers and cache as given back; a value that does not fit into the memory of the host is ignored. Boxes without ZFS are unchanged.
- Resilience: the backup axis said "none" for a device although backup chains you had set up covered it. A chain you declare could not name the device it saves, so the axis and the storage card never saw it. The chain form now has *Covers device(s)* (a filtered list, up to 20 devices); the backup axis and the storage card count such a chain for every device it names, and a chain on a host also covers its guests and containers. The chain card shows what it covers. The text is available in all six languages.

## [1.64.8] – 2026-11-25

1.64.6 and 1.64.7 below were not released on their own; they are part of this release.

### Changed
- Collects the changes on main since 1.64.5.

## [1.64.7] – 2026-11-25

1.64.6 below was not released on its own; it is part of this release.

### Changed
- Collects the changes on main since 1.64.5.

## [1.64.6] – 2026-11-25

### Fixed
- Home-automation hub: a radio device counted as "ok" (and a battery as fine) for as long as an old value sat in the buffer, even after the connection to the hub had dropped. A source is now fresh only while no failure is recorded and its last event is younger than max(120 s, 4 x its usual rhythm). Otherwise the radio devices, the on-site list, the receiver list, the network tiles on the map and the nightly report show "No current data" - never "silent" or "offline", no battery verdict, no live value; the last snapshot stays visible with its age, and `connected` in the API now means a fresh connection. When the connection returns, everything is fresh at once.
- Nightly report: a silent hub is one point of the source instead of one point per device.
- Wireless signal: weak readings and "clinging to an access point" no longer stay on the faceplate (and keep growing) after the controller stopped delivering.

## [1.64.5] – 2026-11-25

### Fixed
- Phone, "More" list: the entry for the reports read "1 unread" instead of "Reports" when a report was unread (the list took the title of the tab, which carries the unread mark); it now shows the name, and the number as a small mark at the end of the row.
- Buttons without a variant (for example "Show the chain" in the outage note, or the buttons of the control room and the incident list) took the browser's own button colours: light grey with light text in the dark theme. A plain button now has a surface and text colour of its own in every theme.
- Start: when the first request of the page failed (a dropped connection, a slow start), the page stayed on "not reachable" until it was reloaded; it now asks again every few seconds and draws the view as soon as the answer arrives.
- SummerGlass (light): boxes looked pressed in instead of bulging out, because the foot of a box was as bright as its top, or brighter (on a tile with a state, the tinted top was even darker than the body). A soft shade toward the foot (new token `--ll-glass-shade`, light face only; dark, WinterGlass dark and automatic stay unchanged) lets a box read as lit from above. The sheet of a map device gets it too, above its solid base. The *down* tint of a tile is a little lighter, and the green and amber text colours of the light glass face a touch darker, so the contrast on the shaded foot stays at 4.5:1 or better.
- Controller read half: a view-only account was refused as "This account can change settings" when a self-hosted controller also listed it as an owner, so the source never started and the switch ports had no counters. The role on the site now decides; a super administrator is still refused. The write half applies the same order, so a view-only account is never taken as a write account.
- Network view: the cable from a switch up to its parent now follows the counters of the switch's uplink port (flagged by the controller or named by the topology); before, only the parent's port could light it. When both ends are measured, the parent's port counts the cable once.
- Map: the tile of a device on a measured cable showed "—" although the cable carried dots; the cable's rate now shows on the tile of the device at its lower end (its own flows are not added on top).
- Network view: a port counter delta was always spread over 60 seconds, whatever the real time between the two readings; after a slow poll or on the five-minute fallback the cable read several times too high. It is now spread over the measured time (at most 15 minutes).

## [1.64.4] – 2026-11-24

### Changed
- Resilience, *Why?*: every axis now has the same layout — a status pill, one plain sentence, a small line with the details and, only where something can be changed, a link (the failure chain behind *Impact*, the *Spare* and *Power source* fields, the backup chains, the *often switched off* option of a device with long gaps).
- Resilience, *Impact*: the headline names the devices that fail with the part ("When it fails, 29 devices fail with it.", or "No other device fails with it."); hub devices, automations, entities and connections follow on a smaller *Also affected* line that leaves out zeros and uses the right singular or plural for each group. The scenario cards name the entities too.

### Fixed
- Resilience, weak spots: hovering a red square always said "missing", also where the panel shows *mains only* or a measured availability. A square now names the axis, the status the panel shows and the rating its colour stands for (e.g. *Power: mains only · very weak*); the red rating reads *very weak*.

## [1.64.3] – 2026-11-24

1.64.2 below was not released on its own; it is part of this release.

### Fixed
- Image scan: the new OpenSSL advisory CVE-2026-107494 (QUIC stack, no fixed package in the base distribution yet) is recorded as an exception that does not reach Lanloom, like the other QUIC advisories; the release build no longer stops on it.

## [1.64.2] – 2026-11-24

### Fixed
- SummerGlass and WinterGlass: the sheet of a map device (effect chains, radio signal, traffic) is no longer see-through; the board tiles behind it shone through its rows. It keeps the glass look on a solid base.

## [1.64.1] – 2026-11-24

1.63.0, 1.63.1 and 1.64.0 below were not released on their own; they are part of this release.

### Changed
- Collects the changes on main since 1.62.1.

## [1.64.0] – 2026-11-23

1.63.0 and 1.63.1 below were not released on their own; they are part of this release.

### Added
- **A device can be marked as often switched off.** A television that leaves the network in standby on purpose, a console, a laptop or a printer in deep sleep no longer counts as an outage every time. The new section *Often switched off* on the device card (operators) has a tick *This device is often switched off or may sleep* and *Warn if it has not been seen for* (days, 14 unless changed, 0 = never). While a marked device does not answer, Lanloom books nothing for it: no outage or incident, no nightly-report line, no notification, its availability is not counted down, and because it gets no gap it can no longer count as evidence for a probable root further up. The card, the map tile, the tree and the device list show a grey *Off* instead of a red *Offline*, and the start page does not count it as offline. Only a device that stays away for the set days gets one report line (*... is marked as often switched off and has not been seen since ...*), once per absence. The mark moves along when a device first seen by its address gets its hardware address as id (the protection class now does too), it is removed when the device is forgotten, and a marked device is no longer removed on its own from the inventory as a provisional entry. Clearing the mark brings everything back; slots and incidents that were booked before stay as they are. The REST API knows the status `off` (`GET /api/v1/devices?status=off`) and the route `POST /api/devices/{id}/sleepy`. All six languages; [docs/AVAILABILITY.md](docs/AVAILABILITY.md) and the devices manual describe it.

### Changed
- **SummerGlass and WinterGlass: a map tile shows its state in its light and its outline.** The top of a tile's sheen now takes the state colour (green for reachable, amber for flapping, red for down) and the outline of a reachable tile is green; a tile whose state is unknown keeps the plain white sheen and the neutral line, and the fold tile of a large network is unchanged. Selected, chained and lensed tiles keep their own border colour. Circuit green, Aurora, the list and the 3D view are unchanged.
- **The device card says what its stored time means.** The row *Last scan* showed the last time a scan found the device, which looked frozen for a device the scans keep missing while it is still seen alive. It is now called *Last found by a scan* (in the device card and the inventory, all six languages); the row *Reachable* below it is the live sign of life.

### Fixed
- **The outline of a tile that is down was almost invisible in the glass themes.** Its colour reached only about 1.2:1 (dark) and 1.5:1 (light) against the tile; it is now the danger colour of the theme (at least 3:1), and a test covers the line and the text on the tinted sheen in all six glass modes.
- **The unit price under *Cost now* keeps its decimal places.** A price such as 0.2916 per kWh was saved correctly but the tile still read *at €0.29 per kWh*: the money format took a fourth argument for the most places it may show, but the function only had three parameters and dropped it. It now shows up to four places (*at €0.2916 per kWh*, *at €0.30 per kWh*); totals keep two. A test now runs the function itself instead of only looking at the call.
- ***Cost now* shows a figure without a grid sensor.** The tile only counted the grid reading and fell back to *—/h* when there was none, while every consumer row showed its own cost per hour. Without a grid reading the tile now counts the whole home, the same rule the rows use (303 W at 0.2916 per kWh = €0.088/h), and shows the same decimal places as the rows; with a grid reading nothing changes.
- **A guessed outage root no longer reads as "It was down".** When two devices behind an access point drop at the same time, Lanloom names what they share upstream as the probable root, marked as not seen down itself. The overview said so, but the device card of that root still said *It was down at ...* and *2 more parts went down with it*, next to 100 % availability. The card now says that the parts behind it dropped, that Lanloom did not see the device itself go down and why it is named, with the *probable root* chip. All six languages.
- **SNMP memory no longer counts buffers and cache as used.** On the common open-source agent the physical memory row of HOST-RESOURCES-MIB reports total minus free memory, so a host with a large page cache looked almost full and raised a *memory full in about 7 h* early warning (93 % for a host that really used 51-60 %). Lanloom now prefers *MemAvailable* where the agent serves it (UCD `memSysAvail`), then the UCD free memory plus buffers and cache, and otherwise subtracts the *Memory buffers* and *Cached memory* rows the same agent lists. [docs/HOST-HEALTH.md](docs/HOST-HEALTH.md) describes the order.

## [1.63.1] – 2026-11-23

1.63.0 below was not released on its own; it is part of this release.

### Changed
- Collects the changes on main since 1.62.1.

## [1.63.0] – 2026-11-23

### Added
- **Remaining-time estimate for a running scan.** The status line under *Settings › General › Network scan* now ends with `about 1 min left` (estimated from the time so far and the bar; shown once the scan is 5 % in and 5 s old, in all six languages). The bar, phase, share and *Cancel* were already there; the page was checked in a real browser at 1512 and 390 px wide.

### Changed
- Core stage 2: the topology resolution (`lanloom/topology.py`) is now part of the documented core. `core-manifest.json` uses format 2 and lists pure Python modules next to the browser files; each declares its API level, uses the standard library only and imports nothing from the package (checked by a test). No behaviour change.

## [1.62.1] – 2026-11-23

### Changed
- **Much less written to the disk.** Lanloom often runs on small machines with an SD card or on NAS disks, where every write costs lifetime. Measured with the real app over 30 minutes after the start (database log frames assigned to tables): the sample network went from 842 frames (about 166 MB a day) to 14 (about 3 MB a day, -98 %), an install with one device from 911 frames (about 180 MB a day) to 87 (about 17 MB a day, -90 %); commits fell from 14-15 a minute to 0.3 and 1.5. A host agent that reports every 10 seconds caused about 1,140 row writes an hour and now 26. What changed: a setting is only written when its value differs from the stored one (the notification state alone was written every 5 seconds, unchanged, and made up four fifths of all writes); the state of a host agent is written at the next save when something lasting changed (units, timer failures, containers, listening ports) and otherwise at most every 5 minutes, in one transaction for all hosts; its facts and device link only when they change; pure "last seen" times (host agents, the heartbeat for the downtime at the next start, data path countries, the memory of long-waiting points) reach the database at most every 5 minutes while the exact time stays in memory and is what every view shows; incidents, places and network operators write only changed rows; availability slots whose counters are full are not stored again. Stopping Lanloom writes everything that is pending (data paths, energy totals, host states, the exact heartbeat), so a restart loses nothing. Backups, restores and the schema are unchanged. [docs/PERFORMANCE.md](docs/PERFORMANCE.md) has the numbers.
- **A timer's service that fails once is no longer an alarm.** A backup or fetch timer that trips over a short network gap and works at its next run used to raise *host unit failed*, count in the overview and appear under *timers failed* in the nightly report at the first failure. Now a failed run of a service started by a timer is only a finding when it fails a second time in a row, or when the fault lasts longer than two cycles (the cycle is the time between the last and the next run, at least 15 minutes, at most 3 hours; no new agent field, older agents work). Until then *Running* shows a quiet *Failed once · next in …* chip; a successful run resets it. Failed services without a timer stay a finding at once. The counter lives in the host's saved state, so a restart does not lose it. All six languages.

### Fixed
- **README pictures are readable on a phone.** The picture grids of the README (two to three pictures per table row) shrank every screenshot to a thumbnail of about 90 pixels on a phone-width page. Desktop screenshots now stand one per row at full width, phone screenshots two per row at 150 pixels, and long groups fold into a *more pictures* list. Documentation only, no change to the program.
- **Rows that swipe sideways on a phone now say so.** The filter chips of the inventory and the map, the network mode switch, the chips of the pending-change bar and the wide firewall tables scroll sideways without a visible scroll bar, so a chip at the right edge was simply not there for the user. A row with content beyond an edge now fades out at that edge (only on the side that still has content, also right-to-left); a row that fits looks as before, and the chip that is selected when the row appears is scrolled into view. Stacked port plates in the firewall no longer reach past the card on a narrow phone. All six languages are unaffected (no new text).
- **The data path maps and the energy figure no longer draw a frame for every refresh of the screen.** On a 120 or 166 Hz monitor the moving dots of the world map (Rain and Real cables, also in the country sheet) and of the energy figure were redrawn 120-166 times a second, which kept the graphics card busy for a calm animation. One shared frame gate now caps them by the motion setting, like the network board: Auto 30, Full 60, Saver 15 frames per second, Off none. The old step-down on slow frames stays below that ceiling, the dots still move by the clock (same speed at any rate), pause out of view and in a hidden tab, and stand still with reduced motion.

### Security
- **A high vulnerability now stops the release, like a critical one.** The dependency scan (pinned Python packages against the OSV database, the image's operating system and Python packages with grype; in CI, on the published image and in the release gate) used to list a high finding only as a notice. Now critical and high are both red unless a valid exception in `security/vulnerability-policy.json` covers the finding - the same rule as the shared release gate of the sibling projects. An exception needs the advisory id, the packages it applies to, its kind (*not-reachable* or *must-wait*), a reason that says why, the date it was checked and a review date at most 183 days later; an expired exception counts as missing, a covered finding stays visible with its reason, and an exception that matches nothing any more is listed for removal. The rule cannot be lowered in the policy file: the scan refuses such a file and never reports it as green. The self-check now proves every run that a known critical and a known high package both come back red. Unknown findings stay notices, medium and low ones are counted.
- **Today's high findings were checked one by one.** The 23 high advisories in the base image (TLS library, database library, C++ runtime, Perl, terminal library, C library, mount tools, access control lists) have no fixed package in the base distribution yet; none of them reaches Lanloom, and each has its own dated exception with the reason. No Python package has a high or critical finding.
- **No set-user-ID files in the image.** The build removes every set-user-ID and set-group-ID bit (mount, su, passwd and others), and the self-test in the image checks it, so a local flaw in such a tool cannot be used to gain rights whatever options the container runs with. [docs/DEPENDENCY-SCAN.md](docs/DEPENDENCY-SCAN.md) describes the rule, the exception format and today's exceptions; SECURITY.md and the security model are updated.

## [1.62.0] – 2026-11-23

1.60.0 and 1.61.0 below were not released on their own; they are part of this release.

### Added
- **SummerGlass and WinterGlass: a glass colour theme.** Two new entries under *Settings > Appearance > Colour theme* are the light and the dark face of one theme. Every box - cards, the overview and data path figures, control room blocks, automation tiles, the map tiles, chips, ghost and icon buttons - is a pane of glass: a fill the light behind it shines through, a sheen along its upper edge, an edge of light and a soft shadow, and a glare that crosses it while the pointer rests on it. Behind the panes lie soft colour fields over a calm gradient (sky blue, mint and a warm sun on a bright ground for SummerGlass; ice blue, teal and polar violet on gunmetal for WinterGlass). A box with a state keeps its colour under the sheen, so an incident or a warning still reads at a glance; primary buttons get a gloss that fades out before the label, the selected tab a glow, fields a soft inner shade. Picking SummerGlass picks the light mode and WinterGlass the dark one, and switching between light and dark (also by the system in automatic mode) switches between the two. Boxes stand clearly apart from the page and their edges are real lines: the box against the page at least 1.3:1, the outline of fields and buttons at least 3:1 (WCAG 2.2, non-text contrast), text contrast checked over every colour field behind the glass. The glass needs no blur - one fixed gradient painted once, the rest are layers of the boxes themselves - so it stays smooth on small machines, and the glare stands still when the system asks for reduced motion. All six languages; README, FAQ, accessibility notes and the landing page show it.
- **Your own colour theme.** *Import theme...* under the colour themes loads a small JSON file (`lanloom-theme/1`: a name and the colour tokens for light and dark), *Export current theme* saves the active one as a starting point, *Remove imported theme* deletes it. Only colour values for a fixed list of tokens are accepted (hex colours, `rgb()`/`rgba()`, shadows made of offsets and a colour, two plain numbers); anything else - addresses, style code, variables, comments - is refused, unknown entries are ignored and missing ones come from the default theme. Before it is used, a preview shows the theme in light and dark with warnings wherever text or graphics would fall below the contrast of the built-in themes. The theme is kept in the browser of this device and never sent anywhere. All six languages.
- **More cables and fuller tooltips in the Real cables view, from open sources.** A second, separate cable file (`lanloom/data/cables-open.json.gz`, CC0 1.0) joins the community-mapped one: the submarine cable corridors of U.S. waters published by NOAA Office for Coastal Management and BOEM, turned into centre lines (named systems in service or under construction; power, utility, telegraph, research, range, military and retired cables left out), and the facts of 184 submarine communications cables from Wikidata. The map now has 864 sea cables instead of 779 (307 instead of 222 with a name): 83 cables the community map lacks - among them the inter-island cables of Hawaii, Alaska and the Caribbean and the U.S. ends of transoceanic systems - and 3 more from the community map itself, which now also reads cables tagged `submarine=yes` or `telecom=line` under water. Every cable is drawn once: a line whose cable the community map already holds (same name, alias or the same Wikidata item) is left out, and facts only fill gaps. Pointing at a cable shows the owners, the year it went into service and the design capacity where known (56 cables), and where the line comes from; a line that stops where the U.S. data stops says *only the part in U.S. waters is known*, and such an end at sea is never taken for a landing point. A cable that Wikidata lists as out of service no longer counts as a candidate of the route estimate (one so far). The attribution line beside the map and *Settings > General > Cable data* name both sources with their licence and the counts. Everything is built at build time by `scripts/build_cables.py` (new step `open`, with its own checks, size budget and checksum) and never downloaded at run time; `lanloom/data/CABLES-LICENSE.md` explains the sources, the changes and which sources were checked and not used. All six languages.

### Changed
- **Updates has a tab of its own.** The Updates card was one of many cards on *Settings > General* and sank lower with every new section; it now lives at *Settings > Updates* (`#/settings/updates`, administrators), the tab before *Sites*, with the same content as before (version, channel, hold, going back, signature check, the update check). The *What's new* window from the version badge gets a *Go to Updates* button for administrators, and *Update now* beside it when a newer version is waiting (it opens the update dialog). `Ctrl K` has *Open Settings › Updates*, and *Check for updates* now opens that page instead of the top of *General* when it finds a newer version. *General* no longer asks for the update state on every visit. Handbook and palette documentation updated; all six languages.

### Fixed
- **The signal bars of an access point read on every colour theme.** The track behind the bands used the colour of a hairline, so on a theme with darker lines the translucent band colours showed the line through them; it is a surface now.
- **The landing page no longer scrolls sideways on a narrow phone.** The two buttons in its header were 3 px too wide for a 390 px screen.
- **A very long device name is no longer cut with an ellipsis in the title of its card.** The title above the card of a device (and of a map tile, an inventory item) now wraps onto further lines instead of ending in an ellipsis, so the full name stays readable on a phone as well.
- **The cable build waits for a busy server that stops answering**, not only for one that says it is busy.
- **The header fits a phone again, with the live time.** Since 1.60.0 the phone header squeezed Search, Ask, the live state and the panel buttons into circles of 34 px: the live time no longer fitted and spilled out of its circle, and the invisible hit area beside each control read as content sticking out of it. Every header control is now a capsule 44 px wide by itself; the live capsule grows with its time (only the dot when a site switcher or a long language needs the room), the demo mark and the site name give up room first. A control that is already 44 px wide gets no invisible area to its sides, and the clear cross of the data paths selection is a full fingertip inside its chip.
- **Long button labels break inside their button on a phone** (French *Delete files and stored figures* ran out of its card).
- **The 3D view draws its labels again.** The label arrangement lived outside the module that draws the scene, so every frame of the 3D view stopped with a script error in the browser (only the unit test could reach it).
- **Coming back to a view no longer leaves another page on screen.** After a sheet had been opened on a view (for example *More* on *Devices*) and another view was visited, a tap back on the first tab changed the address but kept the other page; the sheet host now forgets its view when the address moves to another view.
- **No tap on a phone that changes nothing.** The grip of a sheet names its state (*expanded* when the sheet fills the screen), and the brand in the header draws the map afresh when the map is already open.
- **Two more links of the device card and the time range chips are a fingertip high on a phone** (the peer link of a connection, *Open the data paths map*).

## [1.61.0] – 2026-11-22

1.60.0 below was not released on its own; it is part of this release.

### Added
- **Effect chains: what led to a switch.** *Who switches what* names the automation or script that switched a device, but not why it ran. A **Chain** now follows the switch back through the runs the home-automation hub stored: the sensor that started the first automation, then the automations and scripts that called one another (up to four), then the device and its new state, each step with its time and every name a link. Only runs that started at most one hour before the switch count, and a run that was called counts only when it started no earlier than its caller; a loop of callers ends the chain and says so. The chains show in the card of a hub device (also in the phone sheet), on the page of an automation or script (every chain it takes part in) and as a list in *Who switches what*, with a note when the runs were read and a warning when that is long ago. They need admin mode on the connection, because the hub only gives its stored runs to an administrator; without it the section says so instead of failing. The hub is asked for them with the same two lists as the nightly report (one per domain, never one per automation), at most every five minutes and only while someone looks, within the bridge's budget; no new message type, nothing leaves the bridge but display names and ids for links, and everything stays in memory like the rest of the hub's data. `Ctrl K` has *Show effect chains*. The sample network has a motion sensor that starts a hallway light automation, which calls a scene script that switches two lamps.
- **Mode conflicts from real runs.** Until now the *Drops starts* finding was only a guess from the configuration. From the same stored runs the *Automations* tab now shows what the hub really did because of the mode: a `single` automation that dropped starts because its run was still going, a `restart` automation that was stopped three times within an hour by new starts, a `queued` or `parallel` automation that found its maximum number of runs full. It is a finding of its own (*Mode conflict*, with a filter in the list and the count, the last time and the mode in its text) and a point in the *Automations* section of the nightly report (the automation, how often, the last time, a link; five named, the rest counted; it stays a point every night like the failed runs). The hub keeps only its last few runs per automation, so the numbers are "at least". Without admin mode nothing is asked and nothing is shown. All six languages; handbook and API documentation updated; the sample network has one example of each.
- **Rule changes made outside Lanloom reach the event journal and the incident file.** Every read of a controller's configuration is boiled down to a small state per connection - zones, network to zone, rules (name, action, from and to as zones, on or off, position and a fingerprint of what the rule does, also of the contents of the groups it points to), port forwards (name, outside port, on or off; never the destination), the zone pairs that may talk and the mode of the intrusion detection - without any address; hit counters and times do not belong to it, and a name that contains an address is made unreadable. A new state counts only when it arrived in two reads in a row, so a half-read configuration does not give "rule gone" and "rule new" one after the other; the first state of a connection is the base state and gives no events; a change the editor wrote itself (or was writing at that moment) is taken over silently, it is in the journal as before. The difference becomes events of the new kind `fw_drift`: a zone pair now open or closed (danger when it is open from the internet to the inside or the gateway), a rule new, removed, switched off or on, moved (one event for the rule that moved, not one for every rule that moved down) or acting differently (with the old and the new action), a port forward new, removed, switched or on another port, the intrusion detection switched (not read is never "off"), a network in another zone, a zone new or removed; the controller's own rules only count. The overview's change list shows them, and the incident file lists the rule changes of the site in the 24 hours before its start under *What changed before* (the most serious first, at most six, with the controller named when a site has several) with the hint that this is something to check, not necessarily the cause. The nightly report gets a section *Changed outside Lanloom* that leaves out what *Zone matrix* and the own rule section of a device family already say. In six languages; the demo shows four such changes the day before the core switch outage. Nothing is sent anywhere and nothing is written to a controller; each site keeps its own state.

### Fixed
- **A price per kWh with four decimals can be saved.** *Energy > Price and CO2* built the price and the feed-in tariff fields with a step of 0.001, so the browser refused a contract price such as 0.2916 ("the two nearest valid values are ...") before the form was even sent, and with it any change to the other three fields. The fields now take any decimal (the server always did: 0 to 10 per kWh, kept to six places). The unit price in the *Cost now* tile showed two places and made a saved 0.2916 look rounded; it now shows up to four (0.29 stays 0.29, 0.2916 shows as 0.2916), sums keep their two.
- **Resilience: the impact total now matches its breakdown.** The line *When it fails, N parts fail with it* counted every part of the failure chain, but its brackets named only devices, hub devices and automations; a socket that takes its hub device and eleven measurement entities with it showed "12 parts (1 device, 1 hub device, 0 automations)". The brackets now also name the entities and the connections, so the numbers always add up to the total (the rating itself is unchanged: an entity still weighs 0.05). Translated into all six languages.
- **A device behind a repeater is one row, and an unclassified device with a hub match is no longer "Unknown device".** After *Same device* the Devices list still showed one row per entry; a second interface of a device is now part of its row (its address stays searchable, the count counts devices). When both facts of the repeater pattern fit - the same IP address and the original hardware address inside the announced host or mDNS name - the two entries are merged on their own instead of staying a 50 % suggestion; one fact alone is still only offered. A device the scan could not classify, whose hardware address the smart-home hub lists with at least 60 % confidence (hardware address, tracker or configuration page address), takes the class of that hub device (words of its model and name through the classifier, else smart device); the card names the reason, a class the scan found or you chose is never replaced. Six languages; documentation updated.
- **A single spike no longer flattens a history chart.** The history charts (sensor values, the trend lines of the host health cards) share one axis block: the top of the axis is the highest value of the chosen range with head room, on fine steps (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8 times a power of ten, so 5.2 kW does not jump to 10 kW). When the highest value lies far above the 98th percentile (a kettle at 2 kW, one burst of 800 Mbit/s) the axis follows the percentile, the spike is cut off at the top and marked "▲ up to ...", and the tooltip still shows the real value. Percent charts stay 0-100, and a very small chart shows only the two ends of the axis. Translated into all six languages.
- **Labels of the 3D view no longer cover each other or leave the picture.** Each label is measured once (a hidden label has no size, so it is measured when first shown), kept entirely inside the picture, and when it would cover another one it is lifted up to four times by its own height instead of being hidden; the element in focus or selected is placed first and always shown.
- **The lines of the Real cables view share one sign.** Instead of one title per line (twice as many elements while zooming) a single tooltip shows kind, name or end points, destinations and amount, and for each share how the way is known: measured by hops, sea cable likely, land path estimated, radio link likely, satellite likely. It opens on hover, tap and keyboard focus (Escape closes it).

## [1.60.0] – 2026-11-22

### Added
- **Signal strength of wireless devices at an access point, and devices that cling to a far one.** The controller adapters now read the signal strength of wireless clients (whole dBm, -100 to -10, anything else is dropped) from the client lists they already request - the generic controller family, the UniFi classic list, Omada (`rssi`, never the percentage), MikroTik (both registration tables, also `-62@5GHz`) and OpenWrt - without an extra request. The access point card shows one bar per band (good from -65 dBm, fair down to -75 dBm, weak below) and the weakest devices, in six languages. A device that stays at -80 dBm or weaker on the same access point for ten minutes although the site has another is marked *clinging*, with the time - a hint, never an error; a move, a missing reading or a better value starts the clock again. The nightly report gets a line per clinging device (only when there are any) and counts the moves between access points during the period. The demo shows a tablet at -86 dBm at the far access point. The signal strength, the moves and the clinging state are kept in memory only - never who was at which access point when - and each site keeps its own.
- **NetFlow / IPFIX: one block per exporter.** *Settings > NetFlow / IPFIX from your router* now shows every allowed exporter on its own: protocol (NetFlow v5, v9 or IPFIX), *Sending* / *Quiet for* / *Nothing received yet*, last packet, flows and bytes to the internet, the templates it sent (known, expired, restarts seen) and its own waiting and unreadable counts. `GET /api/netflow` carries these figures per exporter.
- **Flow packets from an address that is not allowed are offered, never taken.** A router often sends from another of its addresses than the gateway; the card lists such senders (flow packets only, the last 8 of the past 24 hours, with packet count, last packet and protocol) with an **Allow** button that adds the address to the allowed exporters and saves. Packets from them stay dropped until then. `GET /api/netflow` carries `refused_senders` (administrators only, memory only).
- **Recorded sample packets for the receiver.** Made-up NetFlow v5, v9 and IPFIX packets (`tests/fixtures/netflow/`, written by `tests/netflow_samples.py`, documentation and loopback addresses only) are replayed into the receiver and through a real UDP socket into the core: data before its template, IPv4 and IPv6 templates, options records with a sampling rate, a v9 restart, a cut-off packet, IPFIX variable-length and vendor fields, an options template, a template withdrawal, and a sender that is not allowed. A manual page *NetFlow / IPFIX* describes the receiver.

### Changed
- **Templates expire when the exporter stops repeating them.** NetFlow v9 and IPFIX templates are kept per exporter, protocol, observation domain and template id as before, and now have a lifetime: one hour at first, then three times the longest gap seen between two repeats (at most six hours). Records of an expired template wait for the next one instead of being read with a layout that may have changed; a full template table makes room from expired templates first. A sampling rate announced in options data is forgotten after six hours without a repeat.
- **A NetFlow v9 exporter that restarts starts clean.** When the uptime in its header jumps back by more than a minute (not the 49.7-day counter wrap, not a late packet), its templates and sampling rate of that observation domain are dropped before the packet is read, and the restart is counted in its block.

### Fixed
- **The country sheet of the data paths no longer shows a line with the text "null".** With *Network routes* switched off (the default) the sheet of every country with traffic had a stray "null" between *Destinations* and the footnote: the missing *Routes there* card was still handed to the page, and the browser prints an empty child of a direct page update as the text "null". The short form for a country without traffic had the same gap for its data note. A missing card is now left out. The same mistake was closed in twelve more places that could show "null" in some states: an AI suggestion for a device without a reason, the zone notes in discovery, the availability card and the stability list in history, the run path of a hub automation, the site list and the focus view, the power scenario line of the resilience view, the area filter of the sensors, the counter check findings in the settings, the exporter and refused-sender lists of the NetFlow card, and the radio block of an access point without radio data. A new check reads every browser file and fails on a child of a direct page update that can be null (a conditional with a null branch, a short-circuit, a constant or a function of the same file that can give null), unless the children are filtered.
- **Lanloom can be used with a finger.** A walk over every view and every layer of the phone layout (tap by tap, from the list of controls in the page itself) found what a finger could not do. Controls smaller than 44 × 44 px (chips, icon buttons, close crosses, filters, small links) now get an invisible, larger hit area without any change of look; it never reaches further than half the gap to the next control and follows every control that appears later. Where the gap was too small the layout makes room: buttons, segmented controls and filter chips are taller on a phone, the header controls sit 10 px apart, a switch port is 44 px wide, the firewall pads and the legend entries are fingertip-sized, two buttons that did not fit side by side wrap instead of running out of their card.
- **Fields have 16 px of text on a phone.** Phone browsers zoomed into the page whenever a field below that size was tapped.
- **The keyboard no longer hides the field.** A phone shrinks only the visible part of the window when the keyboard opens; Ask, the search and the other screen-filling layers kept their full height and the field lay behind the keyboard. They now follow the visible part, a field outside it is scrolled into view, and the Ask conversation keeps at least 120 px above the field. An empty "Send" puts the cursor into the field instead of doing nothing.
- **The site menu closes with a tap beside it on a phone.** It listened for a mouse press, which many phone browsers do not send for a tap on a place that is not a control.

## [1.59.2] – 2026-11-21

1.59.1 below was not released on its own; it is part of this release.

### Fixed
- **The test job of the image build no longer ends as cancelled at its own time limit.** The test suite (5622 tests, about 14.5 minutes on the hosted runner) had grown up to the 15 minute limit of the job; for the release train 1.59.1 every step passed and the job was still cancelled by the clock, so the image of that commit was never built. The limit of the test job in the publish and test workflows is now 45 minutes (three times the measured run); the hang guard per test stays as it is.

## [1.59.1] – 2026-11-21

### Security
- **Python packages raised, the image holds exactly the pinned list.** uvicorn 0.34.0 → 0.54.0, argon2-cffi 23.1.0 → 25.1.0, webauthn 2.5.2 → 3.0.1, FastAPI 0.163.1 → 0.165.0 and the dependencies that come with them (pydantic 2.14.4, PyYAML 6.0.4, pyasn1 0.6.5 and pyasn1_modules 0.4.2 instead of asn1crypto), resolved in the base image of the Dockerfile on amd64 and arm64 (the same list on both). The image now installs pip from its own pin (26.3; the base image brought 25.0.1 with five medium and one low advisory that the list scan could not see), then every package with `--no-deps`, then runs `pip check`: a package without a pin stops the build instead of being fetched unpinned behind the back of the dependency scan. The self-test (CI on both architectures, the release gate, the updater before every swap) compares the installed packages with `requirements.txt` again - nothing missing, nothing extra, every version as pinned - and checks that a password hash stored by the older library still verifies and is not rewritten. `scripts/dep_scan.py python`: 0 findings, pip included. The package table in THIRD-PARTY-NOTICES.md lists exactly the pinned packages again (it had fallen behind), kept so by a test.
- **Passkeys and passwords keep working across the update.** A passkey registered with the older library signs in with the new one (sign-in and step-up, the counter moves on, a replayed counter is refused), stored password hashes verify unchanged and are not rehashed on the next sign-in; checked against an account and a passkey written by the previous version, also in a browser with a virtual authenticator.
- **Unix-socket addresses in one form.** Newer uvicorn reports the server of a unix socket as (socket path, none) where older versions reported none. Without a Host header the web framework then built the request address with the socket path as its host, and the path the access checks read no longer began with `/api/` while the router still served the API route - a request over a unix socket without a Host header could reach an API route without a session. A first layer now gives every part behind it the classic form (no server and no client address), and peer checks treat a socket path as no address (never a trusted proxy, never loopback; the add-on gate refuses it). Lanloom itself listens on TCP; this matters when it is started behind a unix socket by hand.

### Fixed
- **A row of tabs never reaches past its box and never hides a tab.** The sections of the settings (twelve of them for an administrator) were wider than the page and scrolled sideways without any hint, so the last tab was cut off ("API" looked like "AI"). Every segmented row of tabs and choices now breaks into a second line when the labels do not fit (settings sections, the source picker of the firewall page on every width, the tabs of Automations on a phone) and the corners stop being a full pill when it does; a row that fits looks exactly as before. Checked on the 390, 1280, 1512 and 2560 pixel widths in two browser engines; a test keeps the rule in the style sheets.
- **Backups Lanloom found by itself can be set to "not used", and "Checked today" can be taken back.** A backup chain that Lanloom adds on its own (a hypervisor guest, the backup of a home-automation hub, a host-agent timer) but that the person saves another way - for example through the hypervisor, reported by a script - stood in "no backup at all" or "needs a look" for ever, with no way to remove it. Each such card now has *Not used*: the chain leaves the counts, the warnings, the sentence on top, the nightly report, the storage cards and the resilience grade; it is listed under *Not used* with the date, never comes back by itself (it survives a restart and a silent source) and can be used again with *Use again*. A backup you declared yourself is removed as before. *Checked today* now has *Take back* next to the date, so a click by mistake can be undone. New routes `POST /api/backups/ignore` and `POST /api/backups/restore-check/undo` (operators, in the audit log as `chain.ignore` and `chain.restore_uncheck`); `GET /api/backups` and `GET /api/v1/backups` carry `ignored`. Translated into all six languages; manual, control room page and API reference updated.
- **Failure chain and host containers while an agent reports.** Building the failure chain, the container parts of a host on the map and the agent's device view read the list of host agents while a report could add one at the same moment; that ended in an internal error instead of an answer. They now read a snapshot of the list.
- **Data paths stay with a device whose id changes.** A device first known by its address and later by its hardware address (since 1.57.3 this host, whose own interface now tells its hardware address) kept its data paths under the old address id: the list under *Data paths > Devices* showed a raw id such as `d-ip-…` with a few countries while *This host* was missing, and the bytes booked before the first scan after a restart landed there again. When an entry takes the id of its hardware address - renamed or merged into an entry that had it already - its hours, days, first-seen dates, cities and conversations now move to the new id (sums added, a conversation with itself dropped; before, a merge threw them away), including what was booked in memory meanwhile. This host's own flows are always booked on the entry marked as this host, never through a stale address index. Leftovers of earlier versions move once at start to the entry that owns the address now (a copy of the moved rows is kept with the settings, the last five moves; the step finds nothing the second time); ids that match no device stay as they are. A former id is never shown raw: the list shows its address or "Unknown device" and does not link to a device page.
- **Energy: "Home now" no longer adds up totals, means and doubles.** Without a grid sensor the home figure was the sum of every power sensor of the hub, so a sensor that already is the total of the home, its one-minute mean, a circuit sensor and the plug below it were all added (four times the real power in a reported setup). A sensor that names itself a sum and reads at least as much as every single consumer, without a device of its own, is now the home figure (*from Total Power* under *Home now*); its mean over a window is left out, as are other sums. A device's own total stands for that device and its channels are left out; two sensors of one device that read the same power count once, different channels all count; a mean next to the plain reading of the same device or name is left out; a circuit sensor is never added on top of the device sensors below it (it is a lane of its own only where there are no device sensors). An operator can mark any power sensor as the whole home (*Use as whole home*, it wins over everything else) and hide single sensors (*Hide*); a new section *Not counted* lists every sensor left out with the reason and brings a hidden one back. Lanes carry the device's name when the sensor's own name is generic ("Power"). With a grid sensor the home figure, the flows and the rule that cost and CO2 only count the grid's share are unchanged. New settings `home_entity` and `hidden` on `PUT /api/energy/settings`; translated into all six languages.

## [1.59.0] – 2026-11-21

1.58.0 below was not released on its own; it is part of this release.

### Fixed
- **Cable tooltip no longer shows the text "null".** A sea cable without a mapped operator showed "null" as a third line when hovered, because a missing line was handed to the DOM as an empty value. The line is now left out; the same pattern is closed in the device detail sheet and in the data paths and country views, and a test guards the tooltip with and without an operator.

### Added
- **Nightly report, Automations: runs that ended with an error, and only what is new.** With *Admin mode* on the hub connection, the report now reads the stored run summaries of all automations and scripts once per report - one list request per domain within the existing trace budget, never one per automation, none without admin mode - and counts the runs that ended with an error between the last report and this one. Each automation is a point with the number of runs, the time of the last one, a short error text and a link *Open* to its page in the Automations tab; five are named, the rest is counted, and the summary line counts them. The text is cleaned in the bridge before anything is kept: entity ids become display names (ids of hidden domains, addresses, links, hardware and e-mail addresses and long keys become "…"), an error that came from a template is counted but its text is dropped, and the text is one line of at most 90 characters; the data stays in memory like everything of the hub. When the hub cannot be asked (budget used up, no answer in 40 s, a hub without the command) the section says so in one calm line, never as a failure. The findings of the rules (missing entity, self trigger, `single` with waiting, bundle of unavailable entities, integration with an error) are now a point only the first time; when the next report has the same finding it is counted in one calm line "still open since ...", and a finding that was gone for 36 hours is new again. The first report after the update takes what it finds as known and says so in one line. The small register (finding, first and last seen) is kept per site with the report and goes with the archive; conflicts and failed runs stay points every night. The sample network shows an automation with two failed runs and the standing findings as known. Translated into all six languages; manual and reference updated.

### Fixed
- **The header never scrolls sideways.** With a longer language (French), a wider font, a badge on a tab and the site switcher together, the header of the signed-in app could be a few pixels wider than a 1512-pixel window and the whole page scrolled sideways. The header now tightens itself one step at a time when it would not fit (search and ask as icons, the live text as its dot, the product name as its logo) and loosens again as soon as the room is back. Nothing changes where it already fitted.

## [1.58.0] – 2026-11-21

### Added
- **Infrastructure routes for the "Real cables" view (back end).** Every data path can now be drawn over infrastructure instead of an arc: `GET /api/paths/infra` returns, for every country of the world map and for every stored route, a way over land routes along long-distance corridors, mapped submarine cables, estimated sea routes where the cable data has gaps, microwave links to nearby islands and, for remote places and geostationary latencies, a satellite hop via an earth station. One search tree from the home country serves all countries, so equal corridors share their edges and the view can bundle them; a measured route follows its places and prefers the cable estimated for a sea crossing, an unsure place that forces a large detour drops out, and a latency that excludes the database country (anycast) ends the way where it was measured. The home is always the point of the home country, never a real place. Answers carry data only, no sentences; they work without cable data and without measured routes (corridors and sea routes only), are kept in memory per cable version, home country and route state, and come with an ETag (`304` on a repeat) and a one-hour private cache. `GET /api/paths/routes` carries `infra_stand` so the page knows when to fetch again. Operators in the country sheet and the data paths carry `sat` (`leo` or `geo`) when they are a satellite network, recognised by AS number or the words "satellite" and "satcom" only.

### Changed
- **"Real cables" shows only lines.** The default view of the data paths map (world map, full screen, phone, country sheet) no longer draws an arc or a dashed line: every country's traffic runs over infrastructure, bundled into strands that get thicker with the traffic (colour: inside or outside the EU). Measured ways are drawn full, estimated ones lighter, mapped sea cables a little stronger; sea routes the data does not hold are marked as an estimated course, land lines run along long corridors, an island close to a hub gets a calm radio wave, and a remote destination or a satellite network gets a thin line from the earth station up to a small satellite (it keeps its size while zooming) and down. Hubs appear only on strands that carry traffic. A latency that excludes the database country (anycast) ends the way, its marker and label, at the place where it was measured. In the country sheet the way reaches the first hub of the country, goes on over the country's inland net to the hub nearest each city and ends in a short feeder; the route chosen in the list lights up on the lines, and the routes option no longer draws straight lines in this view. The legend names only the lines that are drawn (neutral patterns), the attribution notes that gaps and land paths are estimated. The ways are fetched only while this view is shown, once per change (`infra_stand` in the data paths and country answers). The sample network gains one remote destination reached over a low-orbit satellite network. "Rain" is unchanged. Translated into all six languages.
- **License: free for private, non-commercial use with up to 100 devices; commercial use requires a paid license.** The license no longer allows internal business use free of charge. Free use is limited to one person's private, non-commercial use for their own household, on machines they own or control, with up to 100 devices in total (every device or host Lanloom discovers or keeps in its inventory, counted across all installations and sites; the sample network does not count). Every commercial use (a company, a self-employed person, a public authority, an association or other organisation, an educational institution, a service provider for its customers, or any use connected with a trade, business or profession) and private use with more than 100 devices need a separate paid license; until a way to buy one is published, contact the copyright holder. The license now ends automatically on a breach. These terms apply to this release and later ones; releases published earlier keep the license they shipped with. Restrictions on modification and redistribution, your data, scanning, third-party components and the warranty disclaimer are unchanged. The README, the FAQ, the landing page, the add-on pages, the API description and *Settings > General > About* (in all six languages) say the same.

## [1.57.3] – 2026-11-20

Collects the changes since 1.57.2: the self-renewing updater sidecar, complete site separation, and the fix for the duplicated "This host" entry.

### Changed
- **The updater sidecar renews itself.** After an update that came up healthy, a sidecar older than the version it installed re-creates itself from that very image (already checked: signature, self-test, trial start, health; nothing is pulled again). A short-lived helper container (no network, read-only, no root, every capability dropped, only the runtime socket's group added) creates the sidecar anew with the same name, mounts, socket, network, restart policy, user and labels (compose labels included, so a later `compose up` creates nothing twice), parks the old one (restart policy off, stopped), starts the new one and waits up to 90 seconds for its heartbeat with the new version. Without it the helper removes the new container and starts the old sidecar again; one sidecar at a time, never none after a failure. The result is in `/data/update/renew.json`; the Updates card names the updater's version and "renews itself after each update", a failed renewal shows a calm note with the manual command, and the nightly report mentions only a renewal that did not go through. The manual command now appears only for a sidecar from before self-renewal (once), after a failed renewal, or where the sidecar does not renew itself: own images, `LANLOOM_UPDATER_RENEW: "0"`, own container not found (`--once-check` reports it under `self_renew`), or a socket that only root may use. The update of the app itself is unchanged. Manual: Updating; security model and troubleshooting updated (the security model no longer calls the signature check "planned").

### Fixed
- **Sites stay apart everywhere** (checked route by route and view by view). A request that names a site - the header of the page, `?site=` in an address, the remembered cookie - now gets exactly that site or a refusal: an empty, unknown, malformed or not released site is `404` on every site-bound route and is never answered from another site, not even the person's first one (before, the server quietly answered from the first released site and the page had to throw the answer away). A trailing slash never redirects into another answer, and an empty or broken site release of an account no longer counts as "all sites". Every answer names the site of the data it actually read (an answer that read two sites says so and is never drawn), and every live frame names its site; the page drops a frame or an answer of another site and counts it (`Lanloom.siteStats`, 0 in a working installation). A link with `?site=` asks for that site from the very first request of the page, so a cold start never draws the remembered site first; a link into a site that does not exist opens the own site with a short notice. Switching keeps the view but never a device, filter or sheet of the site that was left, and drops what a view remembered for the next page of the tab. File downloads and uploads that bypass the normal request path check the site of their answer too, and the board's stored routes are kept per site. External reports (`POST /api/v1/ingest`) now belong to the site they name (header or field `site`) and show only in that site's list and nightly report; with several sites a report that names none is refused instead of landing in the home site. A host agent reports only for the site it paired with. Links in notifications, delivered nightly reports and webhook events of a further site open that site. The rules for code that reads site data, and what a reverse proxy has to pass through (`X-Lanloom-Site` both ways, `Vary`), are in [docs/SITE-SEPARATION.md](docs/SITE-SEPARATION.md), linked from CONTRIBUTING, INSTALL and the sites manual page; three new error texts in all six languages.
- **"This host" no longer appears twice.** The host never shows up in its own neighbour table, so its entry only had an address, and the hardware address of its own network card that a switch controller reports became a second, nameless device ("Unknown device", found by *Controller or switch data*). A scan now writes the hardware address of the host's own interface on *This host*, and addresses of the host's own interfaces are never booked as devices found by a controller or switch. A duplicate booked by an earlier version is removed on its own and the next scan merges nothing twice.

## [1.57.2] – 2026-11-20

### Fixed
- **No false "Data stale" band after waking up.** A computer that sleeps with the tab still visible (lid closed, timers frozen) used to show the band at once on wake-up, before anything was asked. Lanloom now recognises the wake-up on its own one-second beat as well (a gap of more than 5 s between two checks, like the clock-jump case), asks again at once, and keeps the band away until the first answer is there or has failed - 45 s at most (it was 5 s, too short behind a slow server or reverse proxy). After that the real state counts again. The time in the band is written fresh each time.

## [1.57.1] – 2026-11-20

1.57.0 was not published on its own; the release scan stopped it, so everything listed under 1.57.0 below is part of this release.

### Fixed
- Three example addresses in the demo data and in two tests lay inside address ranges that the release scan treats as private (a `/16` route network in the demo data and in the OpenWrt fixtures, a shared-range address in a test). The demo route now uses another example network, the test builds its address from parts. No behaviour change.

## [1.57.0] – 2026-11-20

1.44.0, 1.44.1, 1.45.0, 1.46.0, 1.46.1, 1.47.0, 1.48.0, 1.49.0, 1.50.0, 1.50.1, 1.51.0, 1.52.0, 1.53.0, 1.54.0, 1.55.0 and 1.56.0 below were not released on their own; they are part of this release.

### Added
- **Landing page, demo clip and tour** (`docs/site/`, `docs/TOUR.md`). A static page in the design of the app (light, dark and automatic; the colour themes Circuit and Aurora) that loads nothing from other servers - font, icon, pictures and clip are files in the folder and a content security policy in the page allows nothing else. It has the hero clip, the features, a tour viewer with every view in every mode and colour theme, the phone layout, the install steps with the notes to read first, and a preview image for links. The clip (map with moving dots, data paths, nightly report from the sample network) comes as WebM, MP4 and a GIF of at most 5 MB as fallback; a still picture shows before it plays and stays when the visitor prefers reduced motion. The preview image is addressed as `social.png?v=<version>` because link previews are kept per address; `scripts/site_stamp.py` writes the current version into it. `.github/workflows/pages.yml` publishes the folder with Pages, started by hand only and with pinned actions; it has no effect until Pages is switched on for the repository. The README gets a tour with the clip and one picture per view, `docs/TOUR.md` shows all 14 views in the four looks (light and dark, Circuit and Aurora) and the phone views; `docs/site/README.md` describes the page, its preview and its publishing. The pictures show the sample network only. The app itself is unchanged.
- **Now and Focus on the phone** (`#/now`, `#/focus/<device>`). *Now* is the phone's start into the network: a health ring with the share of devices online, offline and without a reading and the overall word, how many sources are fresh and incidents open, the sites (with several), what changed in the last six hours and the last 24 hours as a strip of five-minute bars with incidents marked - a tap on a moment replays the map from there. *Focus* puts one device in the middle and its partners in a ring around it (internet line, cable, radio, virtual, each in the colour of its trace, a dashed line where Lanloom assumes the link, a small live light on every device), with the same in words below; a tap on a partner moves the focus. Details open in **sheets you can drag**: up for the whole sheet, down to half, further down to close, or a tap on the handle. A link from one sheet to another keeps the way back - the address carries the sheet, the back key returns to the sheet before, forward opens it again, and a reload opens it again. **Pull down to refresh** at the top of *Now*. The **phone bar** keeps *Now*, *Map*, *Control room* and *Devices*, adds the open view and puts every other view behind *More*. **Installed on the home screen** Lanloom opens on *Now*, the status bar takes the colour of the theme, the manifest has shortcuts and symbols for round and square masks. Palette entries *Go to Now* and *Go to Focus*, *About this view* texts, all six languages, the sample network shows it, manual page [docs/manual/now.md](docs/manual/now.md) and screenshots.
- **Energy with cost and CO₂ per lane** (`#/energy`, only with a home-automation hub that has power sensors). Grid, solar and battery feed the home, the home feeds its consumers, drawn like the network: the dots on a trace carry watts instead of bytes (one per 150 W, all at the same pace, still with reduced motion). Every power sensor that is not grid, solar, battery or a home total becomes a lane with its watts, share of the home, cost per hour and CO₂ per hour - counted only for the share the grid supplies right now, so power from the roof or the battery costs nothing; a consumer that is also a network device links to its card. Key figures for the home now, the cost now, today's energy and cost (from a daily counter of the hub or added up by Lanloom) and today's CO₂. Price and CO₂ intensity come from a sensor of the hub (a price per kWh, a CO₂ intensity) or a number an operator enters under *Price and CO₂* (with a feed-in tariff); without anything CO₂ uses 400 g per kWh and no cost is shown. A control-room block *Energy*, a nightly-report section with yesterday's energy, cost, CO₂ and solar share, cards on the start page and on *Now*, a palette entry, new routes `GET /api/energy` (everybody who sees the map) and `PUT /api/energy/settings` (operators, written to the audit log). Nothing leaves the device. The sample house has solar, a battery, a price and a CO₂ sensor and six consumers. See [docs/manual/energy.md](docs/manual/energy.md) and [docs/ENERGY.md](docs/ENERGY.md).

## [1.56.0] – 2026-11-20

1.44.0, 1.44.1, 1.45.0, 1.46.0, 1.46.1, 1.47.0, 1.48.0, 1.49.0, 1.50.0, 1.50.1, 1.51.0, 1.52.0, 1.53.0, 1.54.0 and 1.55.0 below were not released on their own; they are part of this release.

### Added
- **Real cables, a view of the data paths map** (`#/paths?view=cables`): the sea and land telecommunication cables of OpenStreetMap as fine lines under the map, and the traffic of each country running as dots over its measured network routes - over land and between the places of the hops dashed, at each sea crossing over the cable Lanloom estimated for it, which lights up; a country without a measured route gets a dashed arc (*path estimated*). Received data runs towards home, sent data away from it, number and speed by bytes. **Which cable** is always an estimate, never a measurement: from the places of the hops, their round-trip times (light in glass, about 200 km per ms) and where the cables land, with the length along the cable itself; the routes list says *Probably via …*, *Possibly via … or …* or *Cable unknown*, with the reason and the note *estimated route, not a measurement*; nothing of it is stored (computed in memory from the stored route sections). Hover, tap (zoomed in on a phone) or Tab shows a cable's name, length and operator. The country sheet gets the same view: every bubble's traffic arrives over the route that reaches the country. Settings > General > *Cable data* shows source, date, counts and licence; administrators can import an Overpass answer of their own (off until used, nothing is fetched for it, audit entries `paths.cables.import` and `paths.cables.reset`) and go back to the bundled data. New routes `GET /api/paths/cables`, `GET /api/paths/cables/info`, `POST /api/paths/cables/import`, `POST /api/paths/cables/reset`; routes in the data paths answers carry `crossings`, `cables` and `path`. Command palette entries *Data paths: Real cables* and *Data paths: Rain*, all six languages, sample network routes across the North Sea, the Atlantic and the Irish Sea, manual section and screenshots ([docs/DATA-PATHS.md](docs/DATA-PATHS.md#real-cables-and-rain-two-views)).
- **Cable data from OpenStreetMap as a separate file under the Open Database License** (`lanloom/data/cables-osm.json.gz`, © OpenStreetMap contributors, ODbL 1.0; 779 sea cables, 18 land cables), with its notice in the file, `lanloom/data/CABLES-LICENSE.md` (what was changed, derivative and collective database) and an entry in THIRD-PARTY-NOTICES. Built at build time only by `scripts/build_cables.py` (three Overpass queries with pauses; working telecommunication cables only - power cables, pipelines, disused and retired systems left out; checks for licence header, minimum count, geometry, known samples, size budget and checksum before anything is replaced); the app never downloads cable data. The view always names the source and says *incomplete, community-mapped*. Data of commercial cable maps is not used (their databases are for paying subscribers only).

### Changed
- **The data paths map opens in the Real cables view by default**; a two-part switch *Real cables | Rain* above the map, in the full screen and in the country sheet returns to the arcs (*Rain*, unchanged). The choice is remembered per device like the period and travels in the address (`?view=cables|rain`; a link shows its view once without changing the stored choice), the map draws the same sum in both views, and with *reduce motion* no dots run in either view. In the Real cables view the measured routes are the paths the dots run on, so their separate quiet lines are drawn in the Rain view only.

## [1.55.0] – 2026-11-19

1.44.0, 1.44.1, 1.45.0, 1.46.0, 1.46.1, 1.47.0, 1.48.0, 1.49.0, 1.50.0, 1.50.1, 1.51.0, 1.52.0, 1.53.0 and 1.54.0 below were not released on their own; they are part of this release.

### Added
- **MikroTik RouterOS family, read only** (stage A; product names identify compatible products only; no affiliation or endorsement; guide [docs/integrations/mikrotik.md](docs/integrations/mikrotik.md), entry in [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md)). Lanloom reads a router with RouterOS 7.1 or later through its REST interface with a user whose group only reads: the router and the neighbouring equipment, ports (link, speed, power over Ethernet, untagged and tagged VLANs), networks with DHCP range and VLAN, clients from leases, the address table, the bridge host table and the wireless registrations, static leases, port forwarding, the internet connections and the filter rules (shown, never written). The adapter sends `GET` requests on fixed paths and nothing else - the router's REST interface also takes changes and commands through other methods, and none of them can leave the app - and refuses a user whose group can change anything where the router lets it check. The setup assistant suggests it for a router it recognises, with a guide for the read-only user; the demo has a sample switching router.
- **Checks and night report section for the switching router family:** an internet connection is down, no enabled rule on the input chain drops unwanted traffic, filter rules are switched off; since the last report: the router started again, a new release, neighbouring equipment appeared or vanished, an internet connection went down or came back, filter rules and port forwarding added, removed, switched or acting differently, and devices the router had not known. All texts in the six languages of the app.

### Fixed
- **Spanish and Italian numbers read alike everywhere.** A four-digit whole number is written without the grouping separator in both languages (1234, but 12.345); the page now applies that rule itself instead of relying on the browser's number data, so older browsers and the server-side report texts agree.

## [1.54.0] – 2026-11-19

1.44.0, 1.44.1, 1.45.0, 1.46.0, 1.46.1, 1.47.0, 1.48.0, 1.49.0, 1.50.0, 1.50.1, 1.51.0, 1.52.0 and 1.53.0 below were not released on their own; they are part of this release.

- **Plain wording in the translations and one screenshot cropped to a screen.** Dutch, French and Spanish texts say *wireless network* instead of the trademarked spelling, a few labels name the signal strength instead of the bare word, and the control room picture in the README is cut to a real screen height.

### Added
- **The network in 3D**, a third face of the Network view next to the board and the tree (*Board | Tree | 3D*, `#/network?v=3d`): the physical chain as a stack of circuit boards - Internet on top, then the gateway, switches and access points, devices at the bottom - with every component as a chip and status light on its board, cables as copper traces with vias down to the board below (wireless dashed, guests dotted) and the live traffic running along them as dots, like on the flat board. Devices in no chain yet get a board of their own. Drag or one finger turns, right drag or *Shift* moves, the wheel or two fingers zoom; buttons zoom, turn and reset. Keyboard: one tab stop, arrows turn and tilt, `+`/`-` zoom, `0` resets, `Page Down`/`Page Up` walk the chain with the camera following and the element read out, a letter jumps by name, `Enter` opens the card; pointer and focus light the chain up to the Internet. It draws with the graphics card only: a software renderer or a browser without WebGL gets a note and the flat board (*Try anyway* is remembered per browser and then draws fewer frames and dots). Frame budget as on the board: nothing is drawn while nothing changes, the motion setting caps the frame rate, it steps down on its own when frames take too long (also when the time is spent outside the script) and rests while hidden or out of view; reduced motion shows only the glow. Plain WebGL, no new library and no new connection. Command palette entry, keyboard help, all six languages, the sample network shows it, manual section and screenshots ([docs/manual/network.md](docs/manual/network.md#the-network-in-3d)).

## [1.53.0] – 2026-11-19

1.44.0, 1.44.1, 1.45.0, 1.46.0, 1.46.1, 1.47.0, 1.48.0, 1.49.0, 1.50.0, 1.50.1, 1.51.0 and 1.52.0 below were not released on their own; they are part of this release.

### Added
- **Resilience: risk lens, weak spots and emergency scenarios.** A new page under the control room (`#/resilience`) shows how well the network copes when something fails: a score with a grade from A to F and its last 90 days, the ten weak spots with the one step that would help most and its size, emergency scenarios and the layers everything rests on. Every part is rated on seven axes - impact (what fails with it, from the failure chain), spare, backup (chains of the control room and when a restore was last tried), power, up to date (vulnerability hints, end of updates, certificates), watch (reachability and a second source) and health (availability of 35 days, early warnings); an axis without a source counts as half weak, never as fine. Scenarios: a *power cut* with a slider from 0 to 240 minutes over the battery backup's live runtime (minus a reserve for a clean shutdown), with what is off at once, what runs on the battery until when, when the home automation hub stops and which power sources nobody noted; *internet down* with the reserve line and the automations that keep running locally; the gateway, storage boxes, servers and the hub host *off*. *Show on the map* opens a scenario in the failure bar with several roots. The **risk lens** colours the tiles of both maps by risk level, with the number from *elevated* up (chip above the map, key `B`, palette). Power source (UPS, mains, own battery, PoE from its switch) and spare (second unit, partly, spare on the shelf, none) are new fields per part on the component card; PoE follows the switch, guests and containers their host, and the device a UPS reports through counts as on the UPS. A dependency entered by hand can now point at the *Internet*, so the scenario names the services that need it. Palette: *Go to Resilience*, *Risk lens on/off*, *Emergency scenarios*, *Simulate a power cut*, *Simulate the internet going down*, the hit action *Risk and resilience*; incident files get *Risk of the root*; the overview gets a resilience card; the nightly report a section when the score moved by five points or a part is critical. Changing the fields or the battery figures needs an operator and is written to the audit log. Everything is a simulation: nothing is switched and nothing is sent anywhere. See [docs/RESILIENCE.md](docs/RESILIENCE.md) and [the manual page](docs/manual/resilience.md).
- **Four more languages: French, Spanish, Dutch and Italian**, complete (about 6,900 texts each, the app and the map), chosen like English and German: the browser's language is the first guess, *Settings > Appearance* (the language picker) and the account preference change it. Numbers, dates and times follow the language (French narrow-space grouping, Spanish and Italian without a separator in four-digit numbers, day order per language), plurals follow the language's rule (French counts zero as singular), the AI features answer in the chosen language, the delivered night report writes its dates and weekdays in it, and the PDF export carries the characters of all six languages. New checks: the existing completeness checks run over every language, texts equal to the English original must be listed per language with a reason, short labels may not balloon, search words are lowercase word lists, and a browser check reads the main views in every added language at 1512 and 390 px for raw keys, page errors and cut-off text. See [CONTRIBUTING.md](CONTRIBUTING.md#translations) for how corrections arrive.
- **Home router family, read only** (stage A; product names identify compatible products only; no affiliation or endorsement; guide [docs/integrations/fritzbox.md](docs/integrations/fritzbox.md), entry in [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md)). Lanloom reads a FRITZ!Box through its documented local interface (TR-064) with an account made only for Lanloom: the host list (name, address, wired or wireless, active now), the mesh topology (which repeater, which LAN port, which radio band each device hangs on), the box and its mesh devices with model, firmware and state, the home network with its DHCP range and the state of the internet connection. Hosts and mesh feed the topology and the inventory every minute, everything else every five minutes; behind a router that Lanloom does not otherwise see into, the network view now shows the real tree. The device log and the serial number the box hands out are read and dropped, no hardware address leaves the translation module. The setup assistant suggests the family after a gentle scan (page title and device announcement) with a step-by-step guide; texts in English and German; a *Sample home router* in the demo.
- **Checks and night report section for the home router family:** the internet connection is down, a mesh device is not connected; since the last report: mesh devices gone offline, back, joined or left, firmware changes of the box or a mesh device, and devices the router had not known at the last report (a note with the first names). The section appears only when the connection exists.
- **Read-only SOAP in the integration transport:** a read allow-list can hold a *soap* rule per control path - a table of the `Get` calls it may make with their argument names and value checks; the transport builds the envelope from the checked row (a call that is not a row, or any non-`Get` action, cannot be expressed or sent) and answers the device's HTTP digest challenge itself, reusing it. A refused sign-in pauses the family for 15 minutes; sign-ins from a fresh challenge are capped per hour.
- **Network routes, an option that is off by default** (Settings > General > Network routes; administrators change it, operators can measure at once): per destination group of the data paths (the 5 with the most bytes by default, 1 to 20, each at most every 6 hours) the measured chain home, provider, exchange point, transit, destination network and destination with the time each section adds, in the country sheet and on the world map (quiet lines, a list, a click frames the route; estimated parts dashed). One probe per hop from a worker thread with the lowest priority, never while the machine is busy; UDP and TCP Paris-style probes over ordinary sockets, no extra container rights. Places come from router names (the new table `lanloom/data/route-places.json`, built from OurAirports by `scripts/build_route_places.py`), exchange points and the city data, each checked against the round-trip time. Stored for 30 days: networks, operators, cities and time bands, never an address or a host name. A calm *route changed* note (also in the night report), keyboard and phone layout, sample network routes, command palette entry. Optional *Exchange points from PeeringDB* (off by default; three public lists, at most one check a day, kept only for this instance and deleted when switched off).

### Changed
- The country sheet places traffic without a city at a measured place when a route knows it: with network routes on, the approximate bubble of an operator is drawn at the place of its destination network in that country instead of the middle of the country (still approximate, the sum rule is unchanged).

### Fixed
- **Switching sites never mixes two sites.** Every request of a page carries the site the page shows (header `X-Lanloom-Site`; the cookie that remembers the last site is shared by all tabs of a browser and could not tell), every answer of a person's session names the site it was made for in the same header, and `Vary: Cookie, X-Lanloom-Site` keeps any cache from handing one site's answer to a request for another. An answer that names another site than the page shows is thrown away, never drawn; the page follows the server once (no reload loop). A tab keeps its own site while another tab switches, in its requests, in the live feed (the socket now carries `?site=`; the server closes it with code 4409 when that site is not, or no longer, released for the person) and in what it draws.
- **Leaving a site is quiet.** When the page switches, every running request is cancelled and never settles (no error, no stale band, no "Disconnected" in the live indicator) and the live socket closes without a message. Browser storage that belongs to one site (the hidden outage, the unfolded hosts, recent palette choices, the assistant's talk, section folds) is kept per site.
- **Deep links into another site** (`#/devices/<id>?site=<id>`) switch before anything is drawn, also from a cold start (signed out, sign in, then the link); a link into a site the person may not see, or that is gone, opens the current site with a quiet notice.
- **A request cut off half way is a failed request, not an empty answer.** The page's request helper treated every error while reading an answer as "empty body" and handed the views `{}` as if it were a complete answer; a page that was left in the middle of an answer (or a dropped link) then threw script errors such as reading `items` of the outage list or `moves` of the firewall draft. Only a truly empty body counts as an answer without data now; a body that breaks off fails the request and the view keeps what it shows and asks again. The outage list also ignores an answer that lacks its lists.

## [1.52.0] – 2026-11-19

1.44.0, 1.44.1, 1.45.0, 1.46.0, 1.46.1, 1.47.0, 1.48.0, 1.49.0, 1.50.0, 1.50.1 and 1.51.0 below were not released on their own; they are part of this release.

### Added
- **Wireless networks and blocked devices in the firewall editor** (stage B, through the executor like every change; simulation by default). A *Wireless networks (n)* card lists every SSID with its network, bands, security and the devices that use it; in Change mode *New SSID* and *Change...* open a dialog for name, network, bands (2.4, 5, 6 GHz), security (open, WPA2 personal, WPA2/WPA3 personal, WPA3 personal) and hidden; an SSID can be switched off and on and deleted when Lanloom created it. Never written: radio settings (channel, width, transmit power), enterprise (RADIUS) security, the network or security of an SSID with private pre-shared keys. Passwords are never part of a plan, a preview, the history, a snapshot or a log: a new protected SSID (or an open one that becomes protected) gets a random password of 24 characters from the executor, to be read, shown as a QR code or replaced in the controller's own app. Protection, checked in the preview and again by the executor with its own fresh read: a change that drops clients (off, delete, rename, another network, a dropped band, another security) is refused while a protected device, the approver's device, the executor, the controller or Lanloom's host is connected over that SSID; hiding never drops anyone. An open SSID only on a guest network and only with its own confirmation; the management network on an SSID needs its own confirmation and is never open there; 6 GHz only with WPA3 personal; names are unique; one change per SSID and device and plan; a warning when more than 4 SSIDs share a band.
- **Block and unblock a device:** a *Blocked devices (n)* card, a *Block a device...* picker and a block switch in the device sheet. Always its own confirmation; never a protected device, the approver's own device, the executor, the controller or Lanloom's host; unblocking goes back on the way back (undo). Disconnecting a device (a kick) is never offered because it comes back at once.
- **UniFi family writes wireless networks and blocks** (product names identify compatible products only; no affiliation or endorsement): the executor's write half creates, changes and deletes SSIDs over the classic API (`rest/wlanconf`) with a field allow-list and blocks or unblocks a device with `cmd/stamgr` (`block-sta`, `unblock-sta`; `kick-sta` is refused), with the same local account as the other stage-B changes. Capability keys `ssid.create`, `ssid.update.<field>`, `ssid.delete` and `client.block` (confirmed separately). Tested against a recorded test fake; real writes only after acceptance at a tester. See [docs/integrations/unifi.md](docs/integrations/unifi.md#wireless-networks-and-blocked-devices-stage-b).
- **Night report section *Wireless networks*** (only when a connection reads wireless networks): a baseline the first night, then new, gone and renamed SSIDs, a changed network (point), a changed security, a password removed (danger point), an SSID switched off (point), hidden or visible again and devices blocked or unblocked; names only. Texts in English and German.
- Command palette: *Change a wireless network* (`#/firewall/wireless`) and *Block a device* (`#/firewall/block`).
- Sample network: 6 wireless networks and one blocked device (*Visitor phone*) to rehearse with.
- **OpenWrt family, read and rule changes** (stage A, and stage B through the executor; product names identify compatible products only; no affiliation or endorsement; guide [docs/integrations/openwrt.md](docs/integrations/openwrt.md), entry in [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md)). The read half signs in to the router's ubus endpoint with a login whose access list only reads, and every JSON-RPC call passes a check of object, method and arguments below the adapter (sign-in, board, `uci get` of four configurations, interface and device state, host hints and leases, wireless state); one session of 15 minutes for many polls, at most four sign-ins an hour, a refused password pauses for 15 minutes, a call the access list leaves out is skipped for an hour without a new sign-in. Firewall zones become zones and the router itself the zone *This router*; rules appear in configuration order, followed by the zone forwardings and each zone's input policy, pairs nothing decides follow the global forward policy; port forwards, fixed addresses, wireless networks (band, security, hidden, on/off, clients on air), clients (leases, host hints, wireless clients, which hang below the router in the topology), WAN links, plain checks (management open on the internet side, open rules from there, any to any, forward policy *accept*, rules switched off, an open wireless network, a WAN link down) and a night report section *Router*. Options that hold a secret (wireless keys, dial-up passwords, tunnel keys, PINs, certificates) are dropped on arrival; a login whose access list allows any change is refused. Unnamed UCI sections change their name when a section before them is added or removed, so rules are referred to by their name and position among rules of that name; rules without a name are shown, never changed.
- Router rule changes through the executor (stage B, a login of its own): add a rule from one zone to another, to the router itself, change and switch simple rules, remove Lanloom's own rules (named sections `lanloom_…` marked `[lanloom]`). Changes are staged in the session, then put live with `uci apply` and the router's own revert timer (90 seconds); the executor confirms only after reading every changed rule back, rolls back at once on trouble, and the router reverts by itself if the executor is cut off. A field-exact allow-list of calls sits below the adapter (only `lanloom_…` sections can be deleted as a whole). Checked against the real API of the 22.03, 23.05 and 24.10 root file systems in a test container, and in the adapter tests against a stateful stand-in (session changes, the timer, renamed sections; also a firewall3 configuration).
- Demo: a *Sample router* with zones, rules, wireless networks, clients and a night report section.
- **Control room** (tab *Control room*, `#/controlroom`, also `#/wan`, `#/nas`, `#/backups`; command palette entries). One page with a block each for the gateway, the internet, switches, storage boxes, battery backup, home automation, the DNS filter and backups, a list of what needs a look, and the freshness of every connection. Each block says how old its picture is; a reading that went quiet for 15 minutes is dimmed and counts as unknown, never as fine. Everything only reads. See `docs/CONTROL-ROOM.md` and the manual page.
- **Internet watch with two readings.** What the gateway says (the `wans` list of a controller family, or the uplink port over SNMP) and what Lanloom measures (an optional probe: a name lookup and up to four TCP connections to targets an administrator picks, every 20 seconds; nothing is probed until targets are set). A fresh measurement wins over a disagreeing gateway; a flap guard (3 equal results to go down, 2 to come back, four changes in ten minutes = flapping) writes one history line instead of twenty; the history is 15-minute slots for 35 days plus a log; the gateway's own event stream is merged where an adapter has one. A reserve line (role backup) shows whether it carries the traffic and how often the line switched.
- **Mobile-router card.** Signal quality from RSRP, RSRQ and SINR (one threshold table, the worst measure counts), bands with duplex mode, centre frequency and role (coverage or capacity), technology, data volume against its limit; read from the new `cellular` list of an adapter or from the entities of a home hub. Cell id, tracking area and position are administrator data.
- **Storage box card.** A ring for the fullest volume, every volume (HOST-RESOURCES-MIB, host agent, hypervisor), processor, memory, temperature, containers, virtual machines, the backups of the box and the battery backup that carries it.
- **Battery backup (UPS).** A new connection type for the Network UPS Tools protocol (read only: `LIST UPS`, `LIST VAR`, `VERSION`, `LOGOUT`, no login) and the UPS-MIB of an SNMP agent; state, charge, load, voltages, the UPS's own runtime estimate (about X min if the power fails now / left on battery), a state log for the nightly report. The device class *UPS* of the connect catalog is available.
- **Backup chains.** One list for hypervisor guests, the backup of a home hub, host-agent timers whose names say backup, and chains you declare. *Current* only with a recent success and a fresh source; *Cannot be judged* when nobody reports (never *current*); *No backup* for a guest outside every job; progress as a bar instead of a stopwatch, estimated from the throughput learned from earlier runs or reported by the script; *Restore last checked on ...* (a date you set, with a hint when missing or older than 180 days).
- **Public API:** `GET /api/v1/backups` and `POST /api/v1/backups/{chain}/run` (scope operate) so a backup script can report its run.
- Nightly report section *Control room* (internet outage or flapping, switch to the reserve line, battery backup on battery, backup failed, overdue or not judged).
- Sample network: two internet lines with a mobile reserve, a UPS, a storage box with a volume at 87 %, a week of history with an outage and a night on the reserve line, backup chains in every state.
- Telemetry list: two new places that open connections (`own-internet-check`, `configured-source`) with their purpose; there is still no telemetry.

### Changed
- Wireless networks show more security kinds in plain words (encrypted open, WEP, WPA personal and enterprise) in every language.
- Setup assistant: a device recognised by its plain web page on port 80 is pre-filled with an `http://` address.
- Wireless network security in the neutral step contract uses the names the adapters read: `open`, `wpa2_personal`, `wpa2_wpa3_personal`, `wpa3_personal`.
- Neutral model: optional lists `wans` (now with `up`, `active`, `role`, `kind`, rates, latency), `cellular`, `wan_events` and `ids`; the first gateway family fills the line state, rates and roles of its internet lines from the gateway's own record.
- SNMP host values carry every fixed disk as a volume (`volumes`) next to the fullest one.

### Fixed
- **Requests have a deadline.** Every request through `LL.api` ends after 20 s (120 s for the ways that really work long: AI, update, backup, export and import, the vulnerability feed, clean-up, scans and tests of connections; a caller can set its own) with a calm error ("The request took too long and was stopped") instead of waiting for ever. A change that ran into its deadline is never sent a second time. Before, a server, reverse proxy or network that never answered left a view stuck until the page was reloaded.
- **No view is blocked by a request that never ends.** The "one request at a time" locks of the map, the data paths view and its country sheet, and the port front now give a request up after max(30 s, three cadences) and ask again; a late answer of the abandoned request is not drawn. The firewall view keeps its state and asks again after a failed request instead of staying on the error.
- **A stale view says so.** Every view that shows its own data remembers the age of its last good state; when it is older than three cadences (at least three minutes) a calm band "Data stale since HH:MM - refreshing by itself" appears over the view (all languages), the content is dimmed, and the view is asked again by itself every 15 s. It is checked every second against the clock, so it also appears when no answer arrives at all, while the live channel still says *Live*; the next good state removes it.
- **Back from sleep or after a network change, views fetch again at once** (the tab becomes visible, `online`): every visible view whose state is older than 30 s asks immediately; a state of a few seconds is left alone so that open parts and focus stay. A page that could not start (no state) starts again by itself.

## [1.51.0] – 2026-11-19

1.44.0, 1.44.1, 1.45.0, 1.46.0, 1.46.1, 1.47.0, 1.48.0, 1.49.0, 1.50.0 and 1.50.1 below were not released on their own; they are part of this release.

### Added
- **Country detail in the data paths view.** A click on a country (map or list) opens a large sheet (a full screen on a phone; Esc, ×, a click beside it and the back gesture close it; deep link `#/paths/DE`, command palette *Data paths of …*): the country zoomed on a finer map (the base map 1:50m and places for orientation, public-domain data, loaded from the app's own files when the sheet opens, never from another server; the map zooms up to 64 times, lines and bubbles keep their screen size, smaller on small maps), key figures, history per hour or day, cities, network operators, devices and destinations (*operator · city*). Bubbles show the places the devices talk to; **the bubbles, the device list and the header always add up to the same number**: traffic without a known city is drawn as a dashed, approximate bubble at the operator's largest known city in that country or in the middle of the country, never dropped. The number of operators in the header equals the list (*Show all* above 40); sizes use the unit that fits (B to TB) in the language's number format. Route `GET /api/paths/country/<code>`.
- **Cities and network operators, an option that is off by default** (Settings > General, administrators; `paths_detail`). The city list and the operator list (*IP to City Lite* and *IP to ASN Lite* by DB-IP, CC BY 4.0) are not part of the image (about 90 MB to download). With the option on Lanloom fetches exactly these two files from their public source, checks at most once a day and loads a new file once a month; the files are read as a stream (nothing is held whole in memory), condensed into one file of about 90 MB in the data folder (a real build of the 2026-11 files: 194,000 cities, 83,000 operators, peak of 41 MB of Python heap) that is mapped read-only, and replace the old one only after the checks (size window, complete gzip, enough rows, ascending ranges, known samples; free space first); the previous file stays as the fallback; a failure keeps the old file or says *not available*, never 0. The settings card states what is fetched and what is stored, shows state, month, counts, size and the last problem, and has *Check now* and *Delete files and stored figures*. Stored (only with the option on): per hour and day the country, the city of the peer (name and region of the centre, never a position of the user), the operator and the device with the bytes; at most 250 cities and 250 operators per country and day, more are condensed into *other*; anycast, own and unassigned traffic never get a city; no addresses. New tables are part of backups, the storage page and the retention. The download is the single entry `lanloom/geocity.py::http_download::http` of the new category *optional-download* in `security/egress.json`; the nightly report notes a new file or a failed fetch. Attribution *IP Geolocation by DB-IP* in the sheet, the settings, the README and the third-party notices.
- Sample network: cities and (invented) network operators with approximate bubbles for the data paths of the sample countries.
- Tests: the streamed build with a check file (RFC 5737 and RFC 3849 ranges, invented names): merge of ranges, gaps, IPv6, fallback and pruning of files, daily limit also across a restart, cut-off and damaged sources, size window, free space, only the source host; booking with the option off and on, caps, the sum rule over all periods, no address in the database, retention; browser checks of the sheet at 1512 and 390 px.

### Changed
- `LL.fmtBytes` writes terabytes (TB) for sizes from 1 TB on (everywhere in the app).
- `scripts/build_worldmap.py` takes the populated places file as an optional third argument and then also writes `worldmap_fine.js` and `worldplaces.js`; `worldmap.js` stays byte for byte the same; `--exclude-places FILE` leaves out places whose names are listed in a file outside the repository.

### Fixed
- Sample network: the three dropouts of the flapping speaker were placed by hours before now, so depending on the minute the history was created they could land in adjacent slots and merge into one outage; the sample incident test failed at random (it broke the image build of a release train). They are now whole slots with one good slot between, and a test covers every phase of the clock.
- Plan export (SVG, PDF, draw.io): a line between zones in different rows of the plan went up or down the column gap beside its start pad all the way to the other row and could run across the pads of the zones in the rows between. It now stays inside the two zones, runs along the gap between the rows and, when other rows lie between them, along the left margin of the plan, which no zone reaches; a test with 8 generated layouts (adjacent rows, rows between, a full-width zone on top) covers it. The plan screenshots are renewed.
- English texts of the incident files: no curly quotation marks around the name of a maintenance window, and the wording around the maintenance window (incidents page, About this view, nightly report docs, manual) follows the product's style rules; incident screenshots renewed.

## [1.50.1] – 2026-11-19

1.44.0, 1.44.1, 1.45.0, 1.46.0, 1.46.1, 1.47.0, 1.48.0, 1.49.0 and 1.50.0 below were not released on their own; they are part of this release.

### Fixed
- Notification history: a condition that clears on its own and is reported at every reading (an unstable switch port) wrote a new history row every few seconds when its rule was *Nightly report* (or nobody could be told right away), until the history showed nothing else. It is now one row while the condition lasts, marked as resolved when it clears; an all-clear still goes only to those who were told.
- Network plan export (SVG, draw.io, PDF): a line between two devices of one zone that are not neighbours ran straight across the devices between them (seen with a switch and two access points in one row). It now goes around them through the gaps between the rows.
- Test suite: the hang guard watches progress instead of the clock, so the performance budget (minutes of measuring on a busy machine, in one test) no longer ends the whole run; a test that is really stuck still ends it after the limit.

## [1.50.0] – 2026-11-19

1.44.0, 1.44.1, 1.45.0, 1.46.0, 1.46.1, 1.47.0, 1.48.0 and 1.49.0 below were not released on their own; they are part of this release.

### Added
- **Rewind:** the last 24 hours (or 7 days) played back on the Map and Network boards. A bar above the board plays, pauses and steps, at 60x, 300x, 900x or 3600x; the tiles take the state of that moment (down, answered only part of the time, not checked), the dots carry the traffic of that minute (7 days: of those five minutes); a time line shows the activity, the incidents as coloured bands and the stretches when Lanloom itself was not running. Keys `Space`, `←` `→` (with `Shift` an hour or a day), `1`-`4`, `W`, `R`, `Esc`; `R` on a map opens it. Command palette: *Rewind the last 24 hours*, *Rewind the last 7 days* and *Rewind to …* with a typed time (`14:30`, `yesterday 9:15`, `mon 8:00`, `3 h`; German words too). On the phone the bar is a sheet with *At this moment* open.
- **Incident files** (`#/incidents`): faults bundled into incidents from the availability slots and the event journal. Devices that go down within ten minutes of each other are looked at together; a part that hangs on another one in the failure chain is listed under it (sure or probably), and several parts behind a part that kept answering name it as the probable root. Kinds: outage, flapping (three or more drop-outs in a row), blip (one short drop-out) and maintenance (a maintenance window, Lanloom's own update, or marked by an operator - never a fault). Phones and computers never start an incident on their own. A file shows the probable root with its reason, what changed before (new devices, own updates, controller changes, a failed connection, a changed internet line, firmware jumps of the day before), the timeline, the availability around it, the affected parts and the healing, with *Play in rewind* and *Failure chain*. Rows are kept 120 days.
- **Calendar of 90 days, heatmap of the last 7 days by hour, the event chronicle and *Timeline & data state*** (firmware and software jumps, own updates, new devices and outages longer than an hour, collected by Lanloom once a day and kept 400 days).
- **What happened?** on the card of a device that is down or was down in the last 24 hours: since when, the probable root, how many parts went with it and the latest change before.
- Start page: the key figure *Incidents* and the card *Incidents of the night* (also on the phone), a line in *Noteworthy* for a running incident that took other parts with it. Nightly report section *Incidents of the night*. *About this view* and a manual page ([docs/manual/incidents.md](docs/manual/incidents.md)); screenshots.
- Operators can mark an incident as maintenance or add a note (`PUT /api/incidents/<id>`, audit action `incident.mark`); reading (`/api/rewind`, `/api/incidents/...`) is for every role. The sample network has incidents to look at: the core switch took eleven parts with it three days ago (a firmware jump the evening before), the same switch inside its maintenance window, a flapping speaker, two devices behind an access point that kept answering, the garden access point down right now, and 90 days of history for the calendar.
- Performance budget: `rewind_ms` and `incidents_ms` in `scripts/benchmark.py` and `tests/test_budget.py` (finished days are kept encoded; the running day only adds its new steps).

### Fixed
- Firewall editor: an answer of the tab could show a finished change next to the state from before it, when the change ended while the page was asking (seen under load as a new port forward or guest setting missing after *done*). The job list is now read before the state, so *done* always comes with what the change wrote.
- The front panel of a switch, router or access point follows the light theme (a light plate instead of a dark one on a light page; the dark theme is unchanged), and redrawing it when the page is resized no longer makes the browser report a resize loop. The light screenshots of the front panel and the switch port editor were taken again.
- Long section titles of the nightly report (a source name such as a wireless controller's) wrap on a phone instead of running out of the screen.
- Overview: a device that a controller reports as disconnected before Lanloom saw it go read *offline for {age}*; without a known start the line now just says *offline*.

## [1.49.0] – 2026-11-19

1.44.0, 1.44.1, 1.45.0, 1.46.0, 1.46.1, 1.47.0 and 1.48.0 below were not released on their own; they are part of this release.

### Added
- **OPNsense family, read and rule changes** (stage A, and stage B through the executor; product names identify compatible products only; no affiliation or endorsement; guide [docs/integrations/opnsense.md](docs/integrations/opnsense.md), entry in [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md)). The read half uses an API key of a user made for Lanloom and sends `GET` requests to a fixed list of paths only: interfaces become zones (with network, VLAN and address), interface groups zones of their own, the firewall itself the zone *This firewall*; rules appear in the firewall's evaluation order (floating, group, interface; from release 25.1 also the classic rules, read only), with aliases, source NAT, NPT and 1:1 NAT, destination NAT (26.1 and later), fixed addresses, static routes, gateways and VPN instances. Fields that carry keys, secrets, passwords or certificates are dropped as the reply arrives.
- **Rule changes for this family through the executor** (a key of its own): add a rule between two interfaces or to the firewall itself (marked as Lanloom's own), change or switch simple rules, remove own rules; every field checked by the executor's allow-list; written into the configuration and put live with one apply. Way back: Lanloom's backup on every release, plus the firewall's savepoint and 60 second revert timer on releases 23.1 to 26.1 (the executor confirms only after reading every changed rule back; release 26.7 dropped the savepoint, the capability list then says so).
- **Checks and night report section for gateway firewalls with rules on interfaces:** management open on a WAN interface, everything from a WAN interface into an inside network, any to any, rules switched off, a gateway that is down; since the last report: rules added, removed, switched or acting differently, port forwarding added or removed.
- **Setup assistant:** a device whose web page on port 443 carries the firewall's login title is suggested with a step-by-step guide of its own (key of a user with only the pages Lanloom reads). Family manifests can name their guide (`guide`).
- Sample network: a *Sample gateway firewall* with five interfaces, an interface group, thirteen rules, a forwarding, a reservation, a route and two VPN instances; during the last demo night a rule from the internet side to the lab arrived and a rule was switched off.
- **Switch ports in the firewall editor** (stage B, through the executor like every change; simulation by default). A *Switch ports* card shows every switch as its faceplate; a port opens its panel and, in Change mode, *Change port ...*: name, port profile, untagged network, tagged networks (none, all networks or a choice) and power over Ethernet on or off, each only when the executor's family can write it, plus *Power cycle* (the device behind the port restarts; a one-off command). Ports with a change carry an accent ring and the panel says *Planned*. Lockout protection, checked in the preview and again by the executor with its own fresh read: only the name may change on the uplink of a switch, the internet port of a gateway, a port with network equipment or an LLDP neighbour behind it and mirror or aggregation ports; a port that carries a protected device, the approver's device, the executor or the controller keeps its networks and power; only local networks are used. Every change of power, every power cycle and the management network on a port need their own confirmation; one change per port and plan. The preview names the devices that change network, keep a fixed address, are used by address, restart or switch off, and the tagged networks that change. The sample network has a sample switch with 16 copper ports, a fibre cage, two access points on power over Ethernet and four port profiles; ports of protected sample devices show the lock. Command palette: *Change a switch port* (`#/firewall/ports`). Nightly report section *Port settings*: a baseline the first night, then profile, network and power changes per port (port and network names only). New capability keys `port.set.name`, `port.set.profile`, `port.set.native_network`, `port.set.tagged_mode`, `port.set.tagged`, `port.set.poe`, `port.cycle`. The read-only *Switch front panels* now show the port profile, the tagged networks and power switched off. Docs: [manual](docs/manual/firewall.md#switch-ports), [docs/FIREWALL-EDITOR.md](docs/FIREWALL-EDITOR.md#switch-ports); screenshots.
- **UniFi family writes switch ports** (product names identify compatible products only; no affiliation or endorsement): the executor's write half changes the port overrides of a switch over the classic API with the same site-administrator account as the other stage-B changes, and runs the power cycle command. It sends the override list exactly as read and changes only the planned entry and fields (name, profile, untagged network, tagged mode and choice, power mode automatic or off); any other difference refuses the write before it is sent. Everything is read back after writing and the way back restores the saved entries. Releases that keep tagged networks as a mode plus an excluded list support a choice; older ones refuse it. Passive and pass-through power modes are left alone. Tested against the adapter tests (console and self-hosted layout) and a switch record written through the real API of a self-hosted Network application 10.0.162. See [docs/integrations/unifi.md](docs/integrations/unifi.md#switch-ports-stage-b).


### Changed
- The neutral port model: `profile` is the id of the port profile and `profile_name` its display name (it was the name); ports carry `tagged_mode` and `tagged` (a list of network ids); power is written as on or off. The name of a port may now change even on an uplink.

### Fixed
- **A link to a page now survives the sign-in.** Opening a device, a map or network card, a nightly report or a bookmark while signed out used to end on the overview after signing in, and a session that ended in the middle of the work lost the view as well. The browser tab now remembers the address it was sent away from (only the part after the `#` of Lanloom's own pages, only a known view, at most 200 characters, ten minutes, usable once; it never reaches the server) and opens it after the sign-in with a password, with a password and a code, with a passkey and after the required set-up of a second factor. A page the role may not open, or one that does not exist any more, leads to the overview with a short note (in every language of the app). Invitation and reset links, the first set-up and the sample network work as before; signing out, ticking *Public or shared computer* and an invitation delete the remembered address. Browser tests start every case cold (no session, real address) at 1512 and 390 px, plus one cold start per main view.
- **Image build no longer cancelled by a later push:** the publish workflow used to cancel a running build as soon as another change reached the main branch, so the image of a release candidate could end as cancelled and the release gate went red without any real defect. A running build now finishes; a newer push waits behind it.

## [1.48.0] – 2026-11-19

1.44.0, 1.44.1, 1.45.0, 1.46.0, 1.46.1 and 1.47.0 below were not released on their own; they are part of this release.

### Added
- **Several sites in one Lanloom.** A site is the level above networks, connections, devices, history and nightly reports: a holiday flat, an office or a relative's home next to your own. Every site keeps its data in a database of its own; an existing installation becomes the site *Home* without moving or losing anything.
- **Reaching another site only over ways that are already there:** one more site of a controller that manages several (*All sites > A site of your controller* lists its sites read-only and copies the connection with the other site name; nothing is written to the controller), or the host agent on a machine there (a pairing code belongs to the site it was made in). A remote site never uses the interfaces of the Lanloom host: no scan, presence check or flow receiver there; a scan of a remote range needs the consent for that range.
- **Site switcher** next to the logo, remembered per browser (cookie `ll_site`, header `X-Lanloom-Site` for scripts), on the phone too; **All sites** (`#/sites`) with one card per site (state, devices online, new today, internet, what stands out, how the site is seen) and an *All sites* card on the overview; palette commands *Switch site: …* and *Open Sites*; *Settings > Sites*.
- **Who sees which site:** administrators release sites per person (*Settings > Users > Sites …*, also in an invitation): all sites (also later ones, the default) or a list. The server picks the site of every request only among the released ones, and names and addresses of other sites never reach an answer, the live feed or a report (tested against every route, the live socket and every static file). API keys follow the sites of their account.
- **Nightly report per site or combined:** each site writes its own report, delivered through the channels set up at Home with the site name in the title; or one combined report from Home with a *Sites* section (other sites only for readers who may see them). Notifications of a site go only to people who may see it; personal rules apply at every site, each maintenance window belongs to its site. Webhook events of a remote site carry a `site` object.
- Backups contain every site; a restore brings back the site list and each site's data. Adding, renaming, removing sites, the report mode and site releases are written to the audit log.
- Demo: a sample branch office (controller site and host agent, one switched-off desk). Docs: manual page *Sites*, screenshots.
- **Failure chain: what fails if a part fails, and what it depends on.** For every device, network part, container, connection, hub device, entity and automation Lanloom follows one dependency graph built from what it already knows: the topology (switch ports, radio, guests on a host), the gateway, the containers of a host, its own connections, and with a home-automation hub its devices (and the radio coordinator they are reached through), entities and automations (what starts, checks, reads and switches them). Over a *sure* link a part fails with the one before it and the chain goes on; over a *likely* link it is only impaired and the chain ends there. The bar above the board gives the numbers by kind, switches between *Fails with it* and *Depends on* and opens a list by stages with the reason of every part ("Cable to Core switch, port 5", "Started by Hallway motion"); the board frames the root, puts a stage mark on every part and keeps only the traces of the chain lit. Manual in [docs/manual/failure-chain.md](docs/manual/failure-chain.md).
- **Simulate maintenance on the map.** The same chain coloured by what would happen - what stops red, what is only impaired yellow - with a frame around the view and an *End simulation* button; only shown, nothing is switched and no state or message changes. A hub device drawn as one tile with its network device counts as impaired when only the hub fails.
- **Outage automatic.** When a device is down that was up before, a note above the board names it and how many parts probably depend on it (names wrap, never cut off), the parts get a calm dashed outline, their cards say *Probably affected: … is down*, and the *Automations* tab marks the automations it reaches. The note can be hidden until the outage changes. Phones and computers never start it.
- **Dependencies on the card.** A section *Dependencies* lists what a part depends on directly (with reason, *required* or *partly*), how many parts depend on it, and dependencies entered by hand: *hard* (fails with it), *soft* (impaired) or *none* (Lanloom's own guess is wrong). An entry decides the pair; entering or removing one needs the operator role and is written to the audit log (`failure.dependency`).
- **Hovering a tile shows only the traces it needs:** its way up through cables, radio, guests and hub rooms to the gateway, plus the dependencies entered by hand.
- **Search and commands:** *Show failure chain …*, *What does … depend on?* and *Simulate maintenance …* ask for the part in a second step; devices, automations and entities get the actions *Show failure chain* and *What does it depend on?*.
- **Nightly report section *Failure chains*:** per device that went offline in the night how many parts and automations depended on it (still down: a point to look at), and dependencies entered by hand that point at something Lanloom no longer knows.
- Sample network: the garden access point went down an hour ago (its controller lists it as disconnected), so the outage automatic shows what hangs on it, down to an automation of the vacuum behind it; two dependencies are entered by hand. Texts in English and German.

### Changed
- The firewall editor, the executor and the AI assistant work on the Home site; at a remote site their parts are hidden and the server answers `409 site.err.primary_only`.
- The read-only controller source may also read the controller's site list (`GET /api/self/sites`); the allow-list test names it.
- *Simulate maintenance* in the device card lists what would stop and what would only be impaired (devices, automations, Lanloom's own connections) from the failure chain, with *Show on the map*.
- The *Device offline* notification adds how many parts probably depend on the device, among them how many automations.
- Performance budget: the failure chain (graph from scratch, the chain of the gateway and the outage automatic) is measured at 250 and 1000 devices.

### Fixed
- A device that a switch controller still lists but reports as disconnected (or whose heartbeat is missing) no longer counts as a sign of life, so a dead access point shows as down instead of online.

## [1.47.0] – 2026-11-19

1.44.0, 1.44.1, 1.45.0, 1.46.0 and 1.46.1 below were not released on their own; they are part of this release.

### Added
- **Export and import** ([docs/EXPORT.md](docs/EXPORT.md), manual page [docs/manual/export.md](docs/manual/export.md), page `#/export`, button *Export* on the inventory page). **Network plan** as a **PDF** (A4 or A3 landscape; both views and the inventory list; one sheet when it stays readable, else cut between rows of zones; real text, standard fonts, no dependency added), as an **SVG** (vector, texts as text, no bitmap or script) and as a **draw.io** file (a box for every zone and device, lines that follow the boxes). Looks *light*, *dark* and *print-friendly* (white, state also in words). **Inventory** as **CSV** (UTF-8 with byte order mark, formula cells neutralised and restored on import) and **JSON** (`lanloom-inventory/1`): the found facts, your own fields, the network, the device and port a device hangs on, state and dates. **Import of own fields** from such a file (name, purpose, room, person, shop, note, serial number, dates, own firmware, "connected via" with port and medium): matched by id, hardware address or address, an empty cell changes nothing, a trial run reports rows read, would change, unchanged, not found and every wrong row, a wrong row is skipped as a whole. **Redact** for every file: names, addresses (one pseudonym network per real network), hardware addresses, ids, persons and rooms become neutral ones, serial numbers, notes, purpose, shop and dates are left out; a redacted file cannot be imported.
- Downloads need the viewer role (everybody who is signed in), the import the operator role; each download and import is an audit entry (`export.download`, `export.import`) with the kind of file and whether it was redacted, never the content. Search commands *Download PDF*, *Download network plan as SVG*, *Download network plan for draw.io*, *Download inventory as CSV*, *Download inventory as JSON*, *Open Export and import*. The sample network can download; its import stays read only. The export adds no outgoing connection. Texts in English and German.
- **Omada family, read only** (stage A; product names identify compatible products only; no affiliation or endorsement; guide [docs/integrations/omada.md](docs/integrations/omada.md), entry in [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md)). Lanloom reads a controller through its Open API with an application of its own whose role only views (client credentials; one token exchange, then reads; an exchange is capped per hour and a refused one pauses for 15 minutes). It reads the site's gateway, switches and access points with uplinks, state and client counts, the clients (switch and port or access point, wireless network and band, fixed addresses, blocked and guest), switch ports with link, speed, power over Ethernet, port profile and the device behind the port, LAN networks and VLANs with DHCP, wireless networks (bands, security, VLAN, hidden, guest) and the access rules of gateway, switch and access point (shown, never written). Devices and clients feed the topology and the inventory every minute, everything else every five minutes. The detail of a wireless network (the only reply that carries its passphrase) is never requested, and no hardware address, serial number or secret leaves the translation module. The setup assistant suggests the family after a gentle scan (default web port and page title) with a step-by-step guide.
- **Checks and night report section for the Omada family:** a device is not connected, an internet connection is down, a wireless network has no encryption (a guest network only as a note), access rules are switched off; since the last report: devices gone offline or back, new or removed devices, firmware changes, wireless networks that appeared, vanished or changed, access rules that were added, removed, switched on or off, or act differently. The section appears only when the connection exists. Texts in English and German.
- Sample network: a *Sample wireless controller* with a gateway, a switch, two access points, three networks, three wireless networks and three access rules; one access point went offline and a rule arrived during the last demo night. The sample controller of the firewall editor is unchanged.

## [1.46.1] – 2026-11-19

### Fixed
- Names, notes and sub-lines in lists (overview devices, device list, data-path rows, firewall tiles, inventory, connection peers, sensors, AI suggestions, session ids) wrap instead of being cut off with an ellipsis, so a very long name stays readable on a phone. Fixed-geometry board tiles and chips keep their short form; their card shows the full text.
- The Escape key now closes the open component card, like the close button (it did nothing before).
- Keyboard focus stays where it was when the live rhythm redraws the overview page or the map's area filter (it was dropped to the page before).

### Changed
- Browser guard tests (private test repository) cover three recurrences: no visible text cut off in any view at phone and desktop widths in both colour themes with very long names; open parts, filters, scroll position and focus survive the live rhythm; changing a view by anchor or with the back key leaves no sheet or full screen standing.

## [1.46.0] – 2026-11-19

1.44.0, 1.44.1 and 1.45.0 below were not released on their own; they are part of this release.

### Added
- **Services and web interfaces per device.** The *Services* section of a device card lists what the device offers: name, port, protocol, the version where the device names it itself (a `Server` header, a DNS-SD text record, the UPnP product line, never guessed from a port) and whether it is a web interface. Sources: the scan and its banners, mDNS, UPnP and the ports a host agent reports as listening.
- **Links view** (*Devices › Links*, `#/devices?view=links`, palette *Go to Links*): every web interface with the state of its probe and a button that opens it in a new tab. A probe runs every 3 minutes on **known** services only (one plain `GET /`, no sweeping, never a login). 2xx, 3xx and other non-error answers are alive, **401/403 is alive**, **5xx is red** and still a link; **two misses in a row switch the link off** (greyed out, not clickable) and the next good answer switches it back on by itself, without a message. Services without a web page get one TCP connection, closed at once, as the functional probe. Filters *All*, *Problems*, *Certificates*; the services without a web page sit under *Other services*.
- **Certificate clock.** The expiry date of every TLS service is read (also of a self-signed certificate; at most every six hours): a hint under 30 days, yellow under 14, red under 3, *expired* after. Issuer or *Self-signed* in the tooltip. The certificates also feed the nightly report (section *Certificates*, a point to look at under 14 days) and the notification rule *certificate expiring*.
- **Nightly report section *Web interfaces and services*:** interfaces that do not answer, answer with a server error, or are marked *Removed?*.
- **Removed? instead of a fault.** A service that stayed away for 24 hours of probing while its device answered is shown as *Removed?*: no longer booked as an outage, looked at only once an hour so it comes back by itself, and an operator can *Forget* it (audit entry `service.forget`; a newer scan that lists it brings it back).
- **Availability of services.** Every look is booked into the 5-minute slots as `svc:<device>|<port>`; the *Stability* list shows the services that have a history (a 5xx counts as a failed look, a 401/403 as a good one). A device that does not answer is the device's business: nothing is probed and booked for its services. When none of three or more services answers at all, nothing is booked (Lanloom's own network is the likelier cause).
- Settings › General: **Look at known services and web interfaces every 3 minutes** (administrators, on by default). Devices of the scan protection list keep their rules (printers never on the raw printing ports, industrial hosts only on 80 and 443, passive hosts not at all); only private addresses are probed. Lanloom only observes, it never repairs anything.
- Sample network: every case appears once (answers, redirect, login required, error 503, not answering, *Removed?*, certificates from valid to expired). Texts in English and German; manual in [docs/SERVICES.md](docs/SERVICES.md).
- **Host health on the card of every host** Lanloom reads: a health ring with the worst value and round gauges for processor, memory, disk, temperature, swap, load per core and the processor clock (where throttling is measurable). Green below 70 %, yellow 70–90 %, red above 90 % (temperature 70 / 85 °C, load per core 70 / 100 %). Every source with the age of its last reading; a source that stopped for 15 minutes is dimmed as *stale · x min ago*, never red.
- **Host values from every source:** the host agent (now also processor use, processor temperature, the clock share and the firmware's throttling flag), SNMP host tables (HOST-RESOURCES-MIB once a minute, with load and temperature from the UCD and LM-SENSORS tables where served), the hypervisor (now with swap), the network controller (processor and memory of routers, switches and access points) and the system sensors of a home hub merged with the device. One sample per source every five minutes, 35 days (storage area *Availability*, part of a backup with history).
- **Early warnings:** memory, swap, disk, load and temperature as a trend over 6 hours and 7 days (median support points, a steady trailing run, Theil–Sen slope). A limit reached in less than 72 hours with at least three support points is a warning: a calm yellow row on the host card, the overview card *Early warnings*, the nightly report section *Early warnings* (a point to tick off) and the notification event *Host value heading for its limit*. A daily rhythm or a sawtooth never warns; a short-window trend needs the long window's consent.
- **Waiting on someone:** a row of the overview that only a person can end (an infrastructure device that is off, a connection whose sign-in is refused, new devices nobody named, batteries to replace - new row *A battery needs replacing*) and that has been unchanged for more than 24 hours moves to its own card. It no longer colours the banner, says how long it has been waiting, and any change brings it back at once. The memory survives a restart.
- Routes `GET /api/hosthealth` and `GET /api/hosthealth/{device}` (read only, viewer role).
- Command palette: *Go to Early warnings*.
- Demo: seven days of host samples - a storage box whose big volume will be full in about two days, a backup server with slowly growing swap, a quiet SNMP source shown as stale, a battery that has been waiting for two days.
- Docs: [docs/HOST-HEALTH.md](docs/HOST-HEALTH.md), manual pages *Devices*, *Overview* and *Nightly report*, notifications, host agent, palette, compatibility; screenshots.

## [1.45.0] – 2026-11-19

1.44.0 and 1.44.1 below were not released on their own; they are part of this release.

### Added
- **Firewall board.** For a zone firewall that is read, the Firewall tab opens with three figures (*Blocked today*, *Own rules*, *Checks*), the rules that blocked most, and the zones as pads on a board with one line per pair that may talk: thin for the built-in defaults, thick for rules of your own or a busy pair (with the hits of the last hour), red dashed where traffic was blocked. A zone and a second one, or a line, filter the rule list to the rules between them; *Show as list* is the table form for keyboard and screen reader.
- **May one reach the other?** Two places (the internet, a zone, a network, a device or an address), optionally a protocol and a port, and the rules answer in their order: allowed, blocked or rejected, by which rule, as a sentence. A rule that depends on chosen devices, applications, regions, schedules or port groups makes the answer *Depends* and is listed with the reason. A palette command opens it. Read only, nothing is sent.
- **Rules in plain words** under every rule name, with *N in the last hour* and *N blocked today* where the firewall counts hits. Counters are kept per day and per hour in Lanloom's own store (a counter that starts over after a restart counts from zero).
- **Checks with a suggestion:** every check says what you can do. New checks: a rule that an earlier rule always overrides, a guest zone that reaches the inside with every service, and an intrusion-detection suppression list longer than 30 entries (the size is read, never the entries).
- **Switch front panels** in the equipment card of the Firewall tab and on the card of a switch, access point or router: ports as on the hardware (odd above, even below, SFP cages apart) with link, speed, duplex, power over Ethernet, uplink, VLAN, the devices behind each port, and link drops and error episodes of the last 24 hours (none: fine, one or two: some trouble, three or more: unstable). Access points show radios with channel and clients, and how often devices moved to or from them. Keyboard: one tab stop, arrows, *Home*, *End*, *Esc*.
- **Exact traffic on cables.** Where one device sits alone on a switch port, its cable follows the counters of that port instead of the host's own flows (no double counting). Optional setting *Take the background noise out of exact port counters* (off by default): the smallest sent rate among at least three measured ports of a network is subtracted from each.
- **Unstable switch ports** are a notification event (*Switch port unstable*, with an all-clear) and a section of the nightly report (ports with events in the period, devices that moved between access points).
- **Network view:** a mode switch *Live | Plan | Firewall | Data paths* (also at the top of the Firewall tab and of Data paths); networks with more than 12 devices fold their quiet devices (smart devices, printers, media players, online and fine) into one *N quiet devices* tile that unfolds on a click; the legend holds line styles and networks in one strip (a network in the legend filters like its chip); a full-screen button opens the board over the whole window (compact on a phone; *Esc*, the close button and the back gesture close it).
- **Devices list:** network and wireless-network tags on every row and a filter menu (a network, a wireless network, or wired only; `?net=` in the address).
- Demo: counters that keep counting, three hours of hit history, two ports with link drops and errors, two access points with radios and roaming, a long suppression list.
- Docs: manual pages *Firewall*, *Network*, *Devices*, *Settings*, the nightly report, notifications, palette, compatibility and topology; screenshots.
- **Zone firewall in the firewall editor** (stage B, through the executor like every change; simulation by default). *Zones* card: every zone with its networks and how many networks and rules refer to it; *New zone*, *Rename* (zones that are not built in), *Remove* only for zones Lanloom created and only when no network and no rule is in them any more (the controller would delete the rules of a removed zone without a word, Lanloom refuses instead), and per local network *Move to zone …* into a zone of its own or back into the internal zone - never the management network, never into another system zone. Built-in zones carry a *built-in* chip, zones Lanloom created *created by Lanloom*.
- **Rule tools on the rule list** in Change mode: *on* checkbox (switch a rule off or on), *Change* (name, action allow, block or reject, from zone and optionally one network of it, to zone and optionally one network, protocol, ports, allow answers back), move up or down within the own rules of a zone pair, *Remove* for rules Lanloom created, and *New rule* above the list; planned new rules are shown above the list marked *planned*. Only rules whose every setting Lanloom can carry over are changeable (no schedules, connection-state filters, address, region, app or domain matches, source ports, IPsec match or ICMP type); the others stay read-only, built-in rules of the controller are never changed.
- ***May one reach the other?* in the editor too** (simulation or executor): the same card answers from the editor's rules and adds the answer *after your draft*, so a new rule, a rule switched off, a new order or a network moved into another zone can be checked before the approval. API: `GET /api/firewall/ask?source=editor` (field `after`).
- **Preview for zone changes:** new, changed and removed zones and rules field by field, old → new; warnings which zone pairs open or close, a network that moves zone and a rule switched off; a rule that lets traffic in from the internet or from another zone into the management zone needs its own confirmation tick.
- **Nightly report section *Zone matrix*** (only when a connection reads zones and rules): the first night a baseline, then zone pairs that opened since the last report (a point to check), pairs that closed (a note) and whole zones that take traffic from the internet (a point, danger level). Zone names only.
- Command palette: *Zones of the firewall*, *New firewall rule*; deep links `#/firewall/zones`, `#/firewall/rules/new`, `#/firewall/ask` (*May one reach the other?* opens the editor's card when no firewall is read).
- New plan step capability keys: `network.update.zone`, `zone.create`, `zone.update.name`, `zone.delete`, `policy.create`, `policy.update`, `policy.delete`, `policy.reorder`. An executor of an earlier release does not declare them, so the controls are not offered until the executor is updated by hand.
- **UniFi family** (product names identify compatible products only; no affiliation or endorsement): the executor's write half creates, renames and deletes own zones, moves networks between zones, and creates, changes, switches, reorders and deletes own rules over the classic zone-firewall API, with the same local site-administrator account as the other stage-B changes. Every rule body is the complete checked set of fields, every request goes through a field-exact allow-list, everything is read back after writing, own objects are remembered in `unifi-own.json`, and the way back restores names, network membership, rule settings and the order per zone pair. Tested against a self-hosted Network application 10.0.162 switched to the zone-based firewall, including refused lockout scenarios, a partial write rolled back and a crash after creating a zone.

### Changed
- The read half of the controller family also reads port counters and errors, the radios of access points, the port and wireless network name of each client and (every five minutes, one extra read-only request) the size of the suppression list. The light poll carries the ports every minute.
- The *more radio devices* tile on the map now shows its count (the variable was not passed on to the text).
- The rule list in Change mode gains the rule tools described above; rules of the read-only views are unchanged.
- The sample network has zone rules (exactly its allowed zone pairs plus one rule of its own, *Printing for guests*) and its internal zone is marked as the system zone, so zones, networks in zones, rules and their order can be rehearsed in the simulation and the demo.
- Preview: labelled fields for zones and rules; *Answers back* is shown as *Return traffic*.
- *May one reach the other?*: two places in the same zone are allowed when no rule decides (as on the board), and a rule narrowed to one network of a zone (the shape of a rule Lanloom can change) is judged and worded like a network match.

### Security
- **Lockout protection for zone and rule changes**, checked in the app's preview and again by the executor right before it writes, against its own fresh read: never a blocking rule whose source or target is the management network, the management zone or the gateway; after the plan the device of the person who approves, Lanloom itself and the executor must still reach the gateway (name service) and the controller if they could before - a plan that would cut such a path is refused and the path is named; zones are deleted only when Lanloom created them and they are empty; the management network never moves zone. A refusal stops the plan and nothing is sent.

## [1.44.1] – 2026-11-18

1.44.0 below was not released on its own; it is part of this release.

### Changed
- API: a request with a token to a path under `/api/v1` that does not exist answers `404 api.err.not_found`, guesses with unknown tokens count against the per-client request limit of the routes without a session, and the bearer tokens of the host agents and the executor service are never taken for API tokens. The first group of the API reference is called *General*.

## [1.44.0] – 2026-11-18

### Added
- **API tokens.** *Settings › API* lets every person make tokens for scripts and other programs: a name, a scope (*Read*, *Operate*, *Admin*, or *Deliver only* for a script that only hands in reports and reads nothing), a lifetime of 7, 30, 90 or 365 days and a request limit of 60, 300 or 1200 per minute. The scope can never be more than the person's role - neither when the token is made nor later: a demoted account weakens its tokens at once, a disabled or deleted one stops them. Only a SHA-256 hash is stored; the token is shown once with a copy button and a ready `curl` line, and the list shows name, scope, expiry and when and from which address it was last used. Making a token needs a fresh second confirmation. Administrators see everybody's tokens and can revoke any of them. A token opens only the public API, never the routes of the web page.
- **Public API v1 with an OpenAPI description.** `/api/v1/…` offers status, devices, one device, topology, availability (list and one subject), data paths per window, nightly reports (with every line in the language you ask for), the webhook events and external reports. Every route is declared once in the code; the same declaration registers the route and becomes the OpenAPI 3.1 description (`GET /api/v1/openapi.json`) and the reference in *Settings › API* (method, path, scope, parameters, an example, download of the description). Within v1 fields are only added. Guide with examples: `docs/API.md`.
- **Webhooks.** Administrators add webhooks for new devices, devices gone for a day, devices going offline and coming back, the internet line going down and coming back, incidents opened and closed (once the installation has incidents), a finished nightly report and a backup that is too old. Each call is one `POST` with a JSON body, signed with HMAC-SHA256 over a timestamp and the body (`X-Lanloom-Signature`, `X-Lanloom-Timestamp`, a delivery id that stays the same on retries), so a receiver can refuse forgeries and replays. Failed calls are retried after 30 s, 2 min, 10 min, 30 min, 2 h and 6 h; `410 Gone` stops at once; redirects are never followed. A delivery log shows every attempt (status, error kind, duration, never the answer's body) with *Send again* for failed ones; *Test* sends a `ping`, *New secret* rotates the secret. Address and secret are stored encrypted, the list shows only the host. Nothing is sent before a webhook exists; the connection is listed in the no-telemetry allow-list.
- **External reports.** Another program delivers a short report of its own (`POST /api/v1/ingest`: source, title, level, summary, up to 50 lines; at most 64 KiB and 200 a day). It is listed under *Settings › API* and appears in the next nightly report.
- **Nightly report section "API":** tokens that expire within 14 days or expired overnight, webhook calls that could not be delivered, webhooks that keep failing, and the external reports of the night.
- Every change made with a token is in the audit log with the token's name (never the token); making and revoking tokens and every webhook change are audited as well.
- Demo: two sample webhooks with a delivery log, three external reports and a token of the sample operator; nothing is ever sent from the demo.
- Command palette: *Go to Settings › API*. Texts in English and German.

### Changed
- Settings › Storage counts the webhook log with the audit log and the external reports with the reports. Tokens move with a backup (as hashes), external reports with the history part of a backup; the delivery log stays with the instance.
- Docs: `docs/API.md` (new), manual page *API*, README section *API*, security model, nightly report sections.

## [1.43.0] – 2026-11-18

### Added
- **The legend filters the board.** On the map and the network view every line style in the legend (Uplink, LAN, Flow, Integration, Cable, Wireless, Virtual, and *Not measured*) is a switch: a click hides that kind of line on the whole board, a second click shows it again, *Show all* brings every kind back. A hidden kind is greyed and struck through. It leaves the drawing completely (traces, pads, vias, the exit to the board edge), its traffic dots stop at once, a selected component no longer lights neighbours over it, and its port and end marks go as well. The live redraw keeps the filter, so hidden lines never flicker back. Each board remembers its own choice in the browser (`lanloom.board.hide.<view>`), so the map and the network view keep separate filters across reloads. The switches are real buttons with a pressed state, keyboard focus stays on a switch while it is used, and on phones they are finger-sized and show no sticky hover after a tap. Texts in English and German. The dashed *Talks to* lines of the host agent have a switch of their own. Suggested in issue 6.

### Changed
- Live frames only update the dot size text of the legend instead of rebuilding it, so a focused switch keeps its focus.
- The legend is a labelled group instead of a note, since it now holds controls.
- Docs: manual pages *Map* and *Network* (legend switches, what is stored in the browser).

## [1.42.0] – 2026-11-18

1.41.0 and 1.41.1 below were not released on their own; they are part of this release.

### Added
- **Anycast networks get their own line in the data paths instead of a far-away country.** The offline country database only knows the country an address block is registered in. Anycast networks answer from the nearest of many locations worldwide, so a download from a content delivery server in the next city, the time service of a smart plug or a public DNS resolver was booked under the country of registration (a large content delivery network showed up as "Canada", its resolver as "Australia") and inflated the share outside the EU. Lanloom now ships a small list of well-known anycast networks with the image (the published ranges of the largest content delivery network, also its time and DNS services, and the networks of three public DNS resolvers) and books matching traffic as **Anycast (nearest location)**: its own line in the countries list (click it to see which devices use it), its own line under *Where does it talk to?* on a device card, a note under the key figures, never a country, never a "new country" hint, and never part of the share outside the EU. The bytes still count for the device and for *data exchanged with the internet*. A network listed under *Own networks and tunnels* wins. API: `GET /api/paths` totals `anycast`, `anycast_tx`, `anycast_rx`, `anycast_devices`, matrix bucket `~anycast`; `GET /api/paths/device/<id>` field `anycast`. Reported by a tester (issue #4).
- Demo: some anycast traffic on the laptop, the phone and the inverter.

### Changed
- Traffic already booked under a country before the update is not re-sorted (only country, device and bytes are stored, never addresses); it drops out as the periods roll over.

## [1.41.1] – 2026-11-18

1.41.0 below was not released on its own; it is part of this release.

### Fixed
- **A scan no longer stops with "The scan stopped with an internal error." when a device's hardware address is already known.** A device seen once without its hardware address (the neighbour entry was missing at that moment) is stored by its address; when the hardware address came back and a row with it already existed, the address row was renamed onto it and the database refused the duplicate. Now the address row is merged into the existing row: the row with the hardware address stays, a name or type set on the address row fills only what it lacks, a hidden mark is not carried over, its manual link wins, links that pointed to the address row move to it, and the leftovers of the address row (inventory entry, signs of life, data paths, availability) are dropped.
- **One device can no longer cost the whole scan.** Each scanned host is stored on its own: a host that cannot be stored is written to the log and skipped, the rest of the scan result is kept (before, the whole result was discarded).
- Troubleshooting: an entry for the internal error of a scan.
## [1.41.0] – 2026-11-18

### Added
- **Scan progress in Settings.** *Settings › General › Network scan* shows a progress bar next to the button while a scan runs, and *Scan now* turns into *Cancel* (stops the scan, then it is *Scan now* again). The status line adds the phase's progress and the percentage (`Scanning: Service ports 120/500 · 14 found · 58 %`). A scan that already runs when the page opens - started in the setup assistant or by the automatic rescan - is picked up with its bar and *Cancel*; leaving the page stops the polling. Suggested and tried out by a tester (issue #7).

### Fixed
- The scan progress bar (setup assistant and Settings) never moves backwards within one scan: the mDNS and SSDP listeners run at the same time and their reports interleave, which made the bar jump back. Both pages now share one meter.
- *Last scan* in Settings names the last finished scan; a stopped, failed or still running scan no longer shows up there as a scan with 0 devices (`GET /api/scan` field `last`).

## [1.40.0] – 2026-11-18

### Added
- **Lanloom as an add-on of a home-automation hub.** The folder `addon/lanloom` packages the released, signed image of the same version (amd64 and aarch64) with a small start script for add-on systems with ingress: Lanloom opens in the hub's side panel and signs people in with their hub account. The user header is believed only from the add-on system's ingress proxy (its fixed address in the add-on network), never from the network; the role comes from the option `ingress_role` (default admin, only administrators of the hub see the panel). Option `direct_access` (default off) also answers the network on port 7380 with Lanloom's own accounts; without it everybody except the ingress proxy and the host's own health check gets a short refusal. Host networking is the only extra it asks for: no added capabilities, no devices, no privileged mode. The start script runs as root only to create `/data/lanloom` in the add-on volume and drops every privilege before Lanloom starts. The folder `addon/` is laid out as an add-on repository; installing as a local add-on works today. See [docs/ADDON.md](docs/ADDON.md).
- **Add-on mode** (`LANLOOM_ADDON=1`, set by the start script): the built-in updater and the release check are off (the add-on system updates; *Settings › Updates* says so and still opens *What's new?*, the notification *Update available* is not offered), the data lives in the add-on volume (the hub's backups include it), and the page may be framed by the same origin only in this mode (`frame-ancestors 'self'`); a plain install still refuses every frame. The origin check of changing requests accepts the hub's address that the ingress proxy forwards, from that proxy only.
- **MQTT output, off by default.** *Settings › MQTT output* publishes ten figures as sensors of a hub through MQTT discovery, grouped under one device *Lanloom* and named in the instance language: devices, devices online, devices offline, new devices (24 h), the internet line (connectivity), open issues, the network health, open vulnerability hints, the last nightly report (timestamp) and its open points. Only counts, a level, a flag and a time - never a device name, address, hardware address, person or place. Values as plain text, retained, sent when they change and every ten minutes; availability with a last will. Switching off or changing the node id or a prefix removes the sensors again (empty retained messages on exactly the topics used before).
- **Only its own topics.** The output has its own small MQTT client: it sends only CONNECT, PUBLISH, PINGREQ and DISCONNECT (never SUBSCRIBE - nothing comes back), and every topic must be one of the topics computed for its own node; both are checked when a packet is built and again right before it is written, and tests read the source for any other write path. Lanloom still never writes to a device. In the add-on it can use the broker the add-on system offers (asked on each connect, credentials not stored); otherwise address, port, user name, password (encrypted) and optional TLS. *Test connection* publishes nothing.
- When the output cannot connect for ten minutes: a note on the overview and the notification event **MQTT output not connected** (with an all-clear). Audit entries `mqtt_out.change` and `mqtt_out.test` (never the password). API `GET`/`PUT /api/mqtt-out`, `POST /api/mqtt-out/test` (administrators).
- Command palette: *Open Settings › MQTT output* (deep link `#/settings/mqtt`). Demo: the output switched on towards a sample broker with every sensor and its value (the demo never connects).
- Documentation: [Add-on](docs/ADDON.md), [MQTT output](docs/MQTT-OUTPUT.md), manual page [Add-on and MQTT output](docs/manual/add-on.md), settings, updating, access, install, troubleshooting, compatibility, security model, README; screenshots.

### Changed
- The no-telemetry allow-list names the MQTT output (configured channel) and the add-on system's broker lookup (new category *add-on system*, add-on mode only).

## [1.39.1] – 2026-11-18

This is the first release since 1.19.0; everything in 1.20.0 to 1.39.0 below is part of it: the overview as the start page, one component with two sides, calm notifications, changing clients, networks and VLANs and guests through the executor, inventory and life cycle, availability over time, signed images, the Automations tab, a manual with one page per view, forgetting a device, data paths for devices, update channels with a way back, the tree view and accessibility, the optional host agent and container source, gateway changes in the firewall editor, read-only DNS filters and vulnerability hints from an offline feed.

### Fixed
- Tests: the guest-change test waits for the editor's picture to follow a finished job (it read it a moment too early on a busy test runner; 1.38.0 and 1.39.0 were not released on their own).

## [1.39.0] – 2026-11-18

### Added
- **Vulnerability hints from an offline feed.** A new view *Vulnerabilities* (the *Devices | Inventory | Vulnerabilities* switch, `#/vulnerabilities`) lists published vulnerabilities that match the maker, model and firmware Lanloom knows for a device, most serious first: severity with score, a mark for **exploited in the wild** (and ransomware use), the certainty, why Lanloom thinks so, and what to do - update the firmware to the first fixed version, look for an update, or disconnect or replace the device when no fixed firmware is known. Never phrased as an alarm.
- **Strict matching, better no hint than a wrong one.** The model must match exactly (no partial matches, no model without a digit), the maker must be the catalog's maker (whole words, never part of a word), and the firmware must lie inside an affected range and be comparable (another hardware branch or a pre-release is never compared). *Certain* needs firmware from a person (inventory), a connected controller, the hub or SNMP; firmware read from an announcement, a maker known only from the hardware address, or a catalog entry for every version gives *possible*. Devices that cannot be checked are listed with the reason (maker, model or firmware unknown, firmware not comparable) and a link to enter the firmware in the inventory.
- **The feed** (`lanloom/data/vulnfeed.json.gz`, about 0.3 MB) is built by `scripts/build_vulnfeed.py` from the public catalog of known exploited vulnerabilities and the affected-version ranges of the national vulnerability database: every catalog entry that names device firmware plus the critical device-firmware records since 2020 (3,717 entries, 250 of them exploited in the wild, as of 2026-11-18). It is read offline and renewed with every release; administrators can import a newer feed file built with the same script, and go back to the bundled one.
- Device card: a *Vulnerabilities* block with the open hints of the device, or why it was not checked, or that its firmware is outside every affected range.
- *Does not apply …* (operators) sets a hint aside with a note; it stays under *Set aside* and can be brought back. Audit entries `vulns.dismiss`, `vulns.restore`, `vulns.feed_import`, `vulns.feed_remove` (the length of a note, never its text).
- Nightly report section **Vulnerability hints** (hints first seen that night with what to do, the open total, a note when the feed is older than 180 days) and the notification event **Vulnerability hint** (once per device and hint; certain or exploited: warning, otherwise note).
- Command palette: *Open Vulnerabilities*, *Show hints exploited in the wild*, *Show devices not checked for vulnerabilities*.
- Demo: a sample feed with invented entries and every case (certain and exploited with a fixed firmware, certain from the hub's firmware, possible for every version, a hint set aside, a listed model with unknown firmware, devices not checked).
- Documentation: [Vulnerability hints](docs/VULNERABILITIES.md) (feed, building and importing a feed file, matching rules, API and roles, limits), manual page [Vulnerabilities](docs/manual/vulnerabilities.md), nightly report, notifications, command palette, inventory, README; screenshots; the sources and licences in THIRD-PARTY-NOTICES.

### Changed
- The sample gateway of the demo reports a model number (*Home gateway HG-1*).
- The no-telemetry allow-list names the public vulnerability record as a link (opened only when clicked).

## [1.38.0] – 2026-11-18

### Added
- **DNS filters, read only** (product names identify compatible products only; no affiliation or endorsement): read adapters for Pi-hole (version 6 and later) and AdGuard Home. They read **totals only** - queries and blocked queries per hour, the most blocked names, the busiest clients, the upstream resolvers with their answer times, the block lists with entries and last update, whether blocking is on - and never single queries: no path of a query log is on either allow-list (a static test checks it), the only request that is not a plain `GET` is the sign-in with the password, and after a refused sign-in the half waits 15 minutes. One reading every two minutes (block lists and version every 15 minutes). Guides: [Pi-hole](docs/integrations/pihole.md), [AdGuard Home](docs/integrations/adguard.md); overview: [DNS-FILTER.md](docs/DNS-FILTER.md).
- **The filter on the map.** The device the filter runs on gets a *DNS* mark; a filter on an address no scan has found is a component of its own with the blocked share under its name and the live grade of the connection. Its card has the section **DNS filter**: the blocked share of 24 hours as the big figure, 24 hours as bars (queries, the blocked part inside), plain findings, the facts, the most blocked names, the busiest clients (each linked to its device card), the resolvers, the block lists and the last days; a table below the bars for screen readers. A device that is among the busiest clients gets the section **DNS** (queries, share of all queries, blocked share where the filter tells) - never which names it asked for.
- **What is kept.** Per filter and hour two numbers (queries, blocked) for 35 days and per day the same sums for 400 days, in two small tables that count with the *Availability* area of the storage page; the top lists and per-client counts live in memory only. Deleting the connection deletes its sums.
- **Findings and the night report.** The filter does not answer, blocking is switched off, the name server is not running, the upstream resolvers do not answer, no query at all for three hours although there usually are some, an unusual blocked share (24 hours against the median of the days before, needs five days), block lists older than three weeks. The night report has the section *DNS filter* while a filter is connected (one calm line otherwise); the card shows the same findings.
- **Setup assistant and catalog.** The scan recognises a filter's web page (page title) and suggests the connection with the address filled in (`http://`, no TLS assumed), a four-step guide for the separate read access and the form; the catalog class *DNS filter* is now available instead of planned. A connection test shows version, queries, blocked queries and clients.
- **For dashboards.** `GET /api/dns` (every filter in short: totals, blocked share, health, findings, the 24 hours, the map component) and `GET /api/dns/<connection>` (one filter in full), for every signed-in role; command palette *Show the DNS filter*; the app state tells whether a filter exists. Everything in German and English.
- Demo: a sample filter with 35 days of sums, ten clients matched to sample devices, resolvers, block lists and one finding. Documentation: [DNS-FILTER.md](docs/DNS-FILTER.md), the two guides, compatibility matrix, troubleshooting, night report, palette, performance, security model, manual pages; screenshots.

### Changed
- The family manifest may name its catalog class and the address scheme the setup assistant pre-fills; the capability list knows the read area *dns*.

## [1.37.1] – 2026-11-18

### Fixed
- Tests: the host agent's check for leaked environment values accepts the host name the report names on purpose (inside a container the environment carries it as well), so the test passes on container test runners too.
- 1.37.0 was not released on its own; 1.37.1 contains all of it.

## [1.37.0] – 2026-11-18

### Added
- **Gateway changes in the firewall editor** (stage B, through the executor like every change): three cards in Change mode when the executor can change the gateway. **Networks** - every network with address range, VLAN, address service, zone and what uses it; *New network* from a template (IoT, Cameras, Work, LAN) with a free private /24, a VLAN no other network uses and an address service filled in; rename a network or change its address service; delete only networks Lanloom created that nothing uses any more. **Fixed addresses** - reserve an address for a known device inside its own network, release one. **Port forwarding** - add, change, switch on or off, delete forwards Lanloom created; every new forward and every change other than its name needs its own tick in the preview, switching one off never does. New plan steps `network.create|update|delete`, `dhcp.reserve|release`, `forward.create|update|delete` with before/after, inverse steps for undo and the same lockout rules in the preview and again in the executor right before it writes (private ranges /16 to /29 without overlap, free VLAN 2 to 4094, range inside the network without the gateway, no range or VLAN change of a network in use, no address service off while devices take dynamic addresses, management network, internet uplinks, VPN and guest-portal networks untouched, forwards only to private addresses of a local network and never to a gateway, the controller or network equipment, one forward per outside port).
- **UniFi family** (product names identify compatible products only; no affiliation or endorsement): the executor's write half creates internal VLAN networks, renames them and changes their address service, deletes networks it created itself (remembered in `unifi-own.json`) when nothing refers to them, reserves and releases fixed addresses and creates, changes, switches and deletes port forwards - field-exact allow-list per request (complete bodies for new objects), read back after every write, rollback of exactly the changed fields. Tested against a self-hosted Network application 10.0.162 (30 of 30 checks, including partial writes and a crash after creating a network).
- **Network plan** (segmentation plan): per device the network it should end up in - an existing one or the name of one still to come (*IoT*); progress *X of Y moved*, one row per target with its devices, a mark *→ IoT* on every device tile that still has to move, *Create this network* (opens *New network* with the name filled in) and *Draft N moves* for what is possible now (one plan's worth at a time). Lanloom's own note, stored by the devices' opaque ids, works with a read-only connection too. Route `PUT /api/firewall/segplan` (operators, in the audit log), deep links `#/firewall/plan` and `#/firewall/plan/edit`.
- **What uses a device by its address**, from what Lanloom already knows: hub integrations whose device page points to the address, presence trackers that follow it, automations and scripts with the address written in their configuration (the hub bridge now keeps literal private addresses found in a configuration, never the text around them) and Lanloom's own sources. Shown on the device sheet (*Uses it by its address*) and as a warning of its own in the preview when a device moves or loses its fixed address.
- Nightly report: section **Network plan** with the progress, one line per target and the devices moved since the last report (only when a plan exists).
- Command palette: *Networks and VLANs*, *Port forwarding*, *Fixed addresses*, *Network plan*; deep links `#/firewall/networks`, `#/firewall/forwards`, `#/firewall/reservations`.
- Demo and simulation: the sample gateway has an address service per network, two port forwards and fixed addresses; the demo has a network plan (four smart devices for an IoT network that does not exist yet, two devices for Media) and sample dependencies of every kind.

### Changed
- Preview: values of a new object are listed once (no struck-out empty value), a removed or released one is shown struck out once; the address service reads as a range.
- Docs: firewall editor (gateway changes, network plan), manual page *Firewall*, the family guide (what the write half changes and how it was tested), compatibility matrix, nightly report, command palette, README, screenshots.

## [1.36.0] – 2026-11-18

### Added
- **Host agent (optional).** A small agent for the other hosts of the network, started from the same signed image (`python -m lanloom.agent run`, standard library only). It reports every 10 seconds, only to the Lanloom it was paired with: bytes per TCP conversation (kernel socket diagnostics), listening services with the short process name, load, memory and disks, failed services and the results of timers (a read-only client of the system message bus that can only list and read properties), the containers of the host's container runtime and, when its status socket is there, the peers of an overlay VPN. Metadata only: never contents, environment variables, command lines, labels (except the compose project and service), mounts or health check output - a positive list on the agent and a second filter in Lanloom. It opens no port and takes no commands.
- **Pairing with a one-time code.** Settings › Agents › *Pair a host agent* shows a code (30 minutes, once) with a ready compose file and a `docker run` line for the host. The agent exchanges the code for a token of its own; Lanloom keeps only the token's hash, and *Remove* revokes it at once (the agent then stops sending and waits quietly). Reports wait in a buffer of about two hours when Lanloom cannot be reached (kept across restarts) and go out oldest first. The agent never loads code: when its version differs, Lanloom names the exact image to pull.
- **Container source without an agent.** Settings › Agents › *Add container source*: a container runtime API behind a socket proxy (`unix://`, `http://`, `tcp://`), read every 30 seconds with GET requests only; *Test* shows runtime, version and the number of containers.
- **Running view.** A new tab per host: system values with a 24-hour trend, containers (state, health, image, uptime, ports, live rate), listening services, timers with last and next run and their result, failed units, overlay VPN peers; *Problems only* and a search. Containers that lived less than 10 minutes (one-off jobs) are only counted, a known, restarting or unhealthy one always shows.
- **Containers on the map.** In the Network view the containers of a host are sub-parts in a zone right after it, folded until opened (chip *Containers*, the host's card, palette *Show containers on the map* / *Hide containers on the map*; remembered per host). A container stopped on purpose is grey, a failed, dead or restarting one red. Cards for a container and a *Host agent* section on the card of a host.
- **Who talks to whom across hosts.** Conversations an agent measures between two known devices become pairs of the data paths (the map's dashed lines and *Where does it talk to?* on the cards); when both ends run an agent, only one side counts them. Bytes to the internet go into the data paths of that host.
- Nightly report section *Hosts and containers* (silent agents, failed services and timers, unhealthy containers, full disks, agents waiting for an update) and notification events *Host agent silent*, *Service or timer failed*, *Container unhealthy*. 5-minute samples of load, memory, disk and failures per host are kept for 35 days (host health for the forecast feature). Demo with two agents and a container source.
- Documentation: [Host agent](docs/HOST-AGENT.md) (reference and installation), manual page [Running](docs/manual/running.md), compatibility, troubleshooting, security model, `deploy/agent-compose.yaml`; screenshots.

### Security
- New routes in the rights table: reading for every role, renaming for operators, codes, container sources and removal for administrators (with a fresh confirmation for codes and removal), the report route only with an agent token. The agent's outbound connection is a category of its own in the egress allow-list (`agent-link`); the runtime and bus clients are checked to send nothing but GET requests and listing/reading calls.

### Tests
- Secret filter with known secrets in environment, command line, labels, mounts and health output (on the agent, in the database and in every answer), a stand-in container runtime that records every request (GET only), the bus client's method list and wire format, pairing, one-time codes, token hashes, revocation, buffer and restart, noise filter, conversations counted once, samples, events, nightly section, demo; a browser check of the Running view, the pairing dialog, the folded containers and the cards at desktop and phone width.

## [1.35.0] – 2026-11-18

### Added
- **Tree view of the network.** The Network view has a switch **Board | Tree**: Internet, gateway, switches and access points, devices and guests as a tree that folds, each line with the link (cable and port on both ends, wireless band and network name, virtual), the live traffic as a number and the state as a word. Open and closed branches are remembered, also while the live data redraws the tree; devices without a known link are listed apart; the area chips and *Problems only* keep the way up to the Internet. On a phone the lines wrap. `#/network?v=tree` opens it directly. The tree is also the text alternative of the board for screen readers.
- **Keyboard everywhere.** Every clickable surface can be reached and used with `Tab`, `Enter` and `Space`; the focus is always visible and stays on its element when a view is drawn again; `Esc` closes a card and gives the focus back to the tile or line it was opened from; dialogs keep the focus inside and give it back. Key `?` (and the command *Keyboard help*) lists every key. A *Skip to content* link is the first stop. In the tree: arrows move and fold, `Home` and `End` jump, `*` opens a level, a letter jumps to the next name. A focused tile or line lights the chain of its partners as the pointer does.
- **Screen readers.** The tree uses the tree pattern (levels, position, expanded). Names of tiles, lines, buttons and tabs start with their visible text. The page is no longer one big live region; one polite status region speaks the important changes (a device stopped talking or is back, overall grade, live connection, change of the view), throttled: one announcement every few seconds, three items at most, a device again after a minute at the earliest, nothing for the first data. The page title follows the view.
- **Table alternatives.** The traffic plot and the availability bars of a card have a closed *Show as table* part with their numbers.
- Documentation: [Accessibility](docs/ACCESSIBILITY.md), the tree in the manual page of the Network view, the key list in the manual, screenshots of the tree (wide and phone) and of the keyboard help.

### Changed
- Calmer states (a configured connection, a past maintenance window, the switches of a quiet rule) are drawn in a quieter colour instead of being made see-through, so their text keeps the contrast of WCAG 2.2 AA in every theme.
- The marks at the edge of the board (traces that lead out of view or to the outside) are named by the words they show.

### Tests
- An automated accessibility check (axe-core) over every view in the light and the dark theme and both colour themes, at desktop and phone width, allows no serious or critical finding; plus a keyboard tour of the tree, a name check for every control, a check that nothing clickable is out of reach of the keyboard and a test of the throttled status.

## [1.34.0] – 2026-11-18

### Added
- **Update channels.** Settings › Updates has a channel: *Stable* (the default) offers the newest stable release; *Preview* also offers a pre-release from the release feed when it is newer and went through the same release path (same gate, same signed image). Only plain version tags are offered, never `:edge` or another moving tag. Without such a pre-release the page says that no preview is available.
- **Hold this version.** Administrators can keep the running version: no update notice and no update until the hold is released; the nightly report says when a newer version waits. Palette commands hold and release.
- **Back to the previous version.** A button *Back to X.Y.Z* returns to the version that ran before the last update, with a fresh confirmation and the same checks as an update (signature, self-test, trial start, backup, health). The version it goes back to is held afterwards. Versions published before images were signed (before 1.29.0) are not offered; the manual describes the way back by hand.
- **Signature check before the swap.** The updater sidecar reads the signature of an official update candidate from the image registry, checks it against the publishing workflow and the public transparency log, and pulls exactly the checked digest. A missing or wrong signature means no swap and a clear message; nothing changes. `python -m updater --verify IMAGE` checks a published image by hand. An older sidecar updates without the check until it is renewed; the page shows the command.
- **What's new?** The version number in the header (on phones at the end of the page) opens the changes of each version, read from the changelog inside the image; nothing is fetched. A dot marks versions you have not looked at yet. After an update the open page loads the new version by itself.
- Notifications and the nightly report know a failed update or rollback; the nightly report names a version that was gone back to.
- Manual page [Updating](docs/manual/updating.md).

### Changed
- The heartbeat of the updater sidecar names its features and the version it keeps as the previous one. Older apps ignore the new fields, and the new app works with older sidecars.

## [1.33.0] – 2026-11-18

### Added
- **Where does it talk to?** on every device card: the countries the device talks to on the internet (with EU or outside, own networks and tunnels and traffic without a country as their own lines) and the devices of your network it talks to, with the bytes in each direction, for 24 hours, 7 days or 30 days. The card of the **Internet** tile lists the devices that talk to the internet, with their sums and the number of countries. Routes `GET /api/paths/device/{id}` (`internet` for the tile) and `GET /api/paths/lan`, both for every role.
- **Who talks to whom** on the map and the network board (first chip, `#/map?talk=1`, also in the command palette): dashed lines in the air between devices that talk to each other in the last 24 hours, width by bytes, the lines of the open card light up. Conversations come from the flows of your router (NetFlow / IPFIX) whose two ends are both known devices; they are not data paths and are not counted in the internet figures or the EU share. The board engine got `setTalk(pairs)`.
- Demo network: nine conversations with a month of history, so the lines, the card section and the Internet tile show real figures.

### Changed
- The NetFlow receiver books flows between two local devices as conversations (two device ids and the bytes per direction, hourly and daily, with the retention of the data paths) instead of dropping them; the receiver status counts them. They are part of the storage area *Data paths*, the clean-up, forgetting a device and the backup of the history.
- Docs: what the controller adapters' statistics can and cannot do for the data paths (byte totals per client, no destination or country; the gateway's NetFlow / IPFIX is the source), the manual pages *Data paths* and *Map*, README, command palette list.

### Notes
- Devices that talk inside one switch never reach the router, so no flow exists for them and they do not show as a line.

## [1.32.2] – 2026-11-17

### Fixed
- Device list: the card is placed where the list is scrolled to only when it opens; it no longer moves along with every scroll, which could pull a button away from under the pointer.
- 1.32.0 and 1.32.1 were not released on their own; 1.32.2 contains all of it.

## [1.32.1] – 2026-11-17

### Changed
- Texts about repeaters say "wireless repeater".
- 1.32.0 was not released on its own; 1.32.1 contains all of it.

## [1.32.0] – 2026-11-17

### Added
- **Forget device** on the card of a hidden or offline device (operators): removes the entry, its history and what you entered for it, after a confirmation in the app's own dialog. This host and the gateway cannot be forgotten; a device that still answers is found again by the next scan, as a new entry. The function existed on the server, now the card offers it.
- **Devices behind a wireless repeater that rewrites addresses**: when one of two entries has a private hardware address and both end in the same three bytes, the card offers *Same device* if a second fact fits: the same IP address, or the other address inside the device's host or mDNS name. At most 50 %, so it is only ever a suggestion, never an automatic merge; *Different devices* keeps them apart.
- Maker behind such a repeater: if a device with a private address carries its real, registered address in its own host or mDNS name (same last three bytes), the maker of that address is shown, marked *address in its name, register*.
- Classification: the DNS-SD service type announced by a common family of smart plugs and relays counts as a smart-home device.

### Fixed
- The card of a **hidden device** opens again. It said "This element is no longer on the map", so a hidden device could not be shown again from its card. Hidden devices and second interfaces now open their card without connections.
- A hidden entry never becomes the main entry of a joined group, so joining an old hidden entry with the live device no longer hides both from the map.
- Device list: a card opened from a row far down the list opens in view (it opened at the top of the list, partly outside the window, on the desktop and on the phone).
- A card that is closed or replaced by a new view stops asking the server for its data.

### Changed
- The buttons at the foot of a card have a gap and wrap on narrow screens.
- Docs: FAQ *A device appears twice behind a wireless repeater*, DISCOVERY.md (repeater evidence, maker from the name), manual page *Devices* (hidden devices, Forget device), TROUBLESHOOTING.md, README.
- CHANGELOG: the 1.31.0 section stands in its place above 1.30.1.

## [1.31.0] – 2026-11-17

### Added
- **Manual with one page per view** under `docs/manual/` (overview, map, network, data paths, devices, inventory, firewall, nightly reports, automations, settings, AI), every page built the same way: purpose, what you see, how to use it, limits, privacy, see also. `docs/manual/README.md` is the index; `views.md` keeps the rails, keys, live state and deep links. The *About this view* rail now links to the page of the open view instead of one long page. The Automations tab now has its *About this view* text (English and German) as well.
- **Troubleshooting** (`docs/TROUBLESHOOTING.md`): how to read the state of a source, a table of every reason with its usual cause and fix, one section for each source (this host, SNMP, MQTT, switch controller, home-automation hub), a shared table for the device-family adapters (each guide keeps its own product table), AI services, data paths and NetFlow, scanning and devices, sign-in, install, update and backup.
- **Diagnostic export** (*Settings > General*, administrators): one JSON file with the version, the kind of installation, counts, the state and reason key of every connection and the last scans, for attaching to an issue. It holds no addresses, names, credentials or notes (connections are numbered, not named); a second pass replaces anything that still looks like a hardware address, IP address, mail address or web address, and the number of replacements is in the file. Each download is written to the audit log. Route `POST /api/diagnostics` (admin).
- **Compatibility matrix** in `docs/COMPATIBILITY.md`: family by stage (read, write) by checked firmware, with how each version was checked and the "no affiliation or endorsement" line.
- **Issue forms** (`.github/ISSUE_TEMPLATE/`): bug, wish, adapter request (which data, which firmware) and test report; each starts with the notice never to post secrets; blank issues are off and no foreign channel is linked.
- FAQ: answers for stale or failing connections, reporting a problem, an empty scan, missing devices, supported firmware, read-only accounts, reverse proxies and removing devices.
- Tests: a link checker over every Markdown file (relative links, images, anchors), checks that every view has its manual page and that the rail points to it, that every adapter family has its matrix row and troubleshooting section, and that the issue forms are complete; tests of the diagnostic export against every value of the demo inventory.

## [1.30.1] – 2026-11-17

### Changed
- Day plan: the German texts speak of the rise and set of the sun in other words; the plan's data calls the time ranges of conditions `spans`.
- 1.30.0 was not released on its own; 1.30.1 contains all of it.

## [1.30.0] – 2026-11-17

### Added
- **Automations tab** (with a home-automation hub connected, also on the phone): every automation and script of the hub, read only. Guide: [docs/AUTOMATIONS.md](docs/AUTOMATIONS.md).
  - **List** with five tiles (automations on/off, with a finding, conflicts in 24 hours, hub health, scripts), search over names, rooms and every entity an automation uses, filters for room, state and finding.
  - **In plain words**: each automation as one sentence plus *When* (one of them is enough), *Only if* (all must hold) and *Then*, with nested choices, waits and repeats - written by fixed rules from the configuration, without AI, in every language of the app.
  - **Flow** in three columns (When → Only if → Then) with the action called and the live state of every entity, **findings**, runs per hour over 24 hours and, in admin mode, the last runs from the hub.
  - **Findings** from Lanloom's own rules: a missing entity (renamed or removed), an unavailable entity, a runaway (60 runs within one hour), a conflict (two automations setting one entity to opposite states within 60 seconds), a script loop, an automation that switches what starts it, a `single` automation that drops starts while it waits, one that has not run for 30 days, a paused lookup.
  - **Dependency board** of any entity: sources on the left (automations and scripts with the verb they use, by hand, by itself), consumers on the right; for an automation what starts and checks it and what it switches. A dot travels along the traces whenever an automation runs (live frame `autoruns`; a flash with reduced motion).
  - **Who switches what**: per entity the causes of the last 24 hours (an automation or script, a person - never who - or the device itself) and the automations configured to switch it; conflicts on top.
  - **Timeline** of the last 24 hours (filters for automations, people, devices), **day plan** from 00:00 to 24:00 with a moving now line (time triggers, time helpers, sun triggers with their offset placed with the hub's next sunrise and sunset, time spans of time and sun conditions, night shaded, runs as ticks; an agenda on the phone), **rooms** with the devices and their live state, and **hub health**: integrations that cannot start or keep retrying, unavailable entities per domain and per integration, silent radio devices - bundled, never healed.
- Nightly report section **Automations** (one per hub connection, only when there is something to judge): missing entities, conflicts of the night, integrations with errors and unavailable entities per domain as points; self-starts, dropped starts and long silence as notes. The AI features see it only as its summary.
- Command palette: *Go to Automations*, typed *Who switches what*, *Timeline*, *Day plan*, *Rooms*, *Hub health*, *Show automations with findings*; *Open in Automations* on an automation hit, *Show dependencies* on automation and entity hits.
- Routes `GET /api/hub/{id}/auto`, `…/auto/item/{entity_id}`, `…/auto/board/{entity_id}`, `…/auto/who`, `…/auto/timeline`, `…/auto/plan`, `…/auto/rooms`, `…/auto/health` (all read only, viewer role).
- Demo network: 17 automations and 3 scripts on the sample hub that show every part (a conflict on one plug, a runaway that starts itself, missing and unavailable entities, a script loop, choices, waits, time, helper, sun and rhythm triggers), two integrations with errors and a day of switching with causes.

### Changed
- The bridge keeps the **structure of each flow** besides the entity ids per role: per step its kind, entity ids (never private ones), state words from a fixed list (anything else becomes "some value"), times of day, thresholds, durations, weekdays, sun events with offset and the name of the action called. Aliases, descriptions, trigger ids, templates, service data, message targets, event data and variables are still dropped before anything is stored; a trigger on a person becomes "someone arrives or leaves" without an id.
- The bridge counts the integration entries per domain and state (titles are not kept) and keeps the sun entity's next rise and set; the sun times never leave Lanloom (export, diagnostics and AI drop them).
- Header with a hub connected (ten tabs): labels only up to 2000 px, icons only up to 1640 px; the phone's bottom bar shows icons only instead of labels cut to a few letters.
- More hub states read in plain words (paused, standby, heating, cooling, above/below the horizon, opening, closing, jammed, detected, clear).
- Performance budget: `automations_ms` (list, who switches what, timeline and day plan with as many automations as devices and 20,000 state changes).

## [1.29.1] – 2026-11-17

### Fixed
- Asking for the availability of something that is not tracked (a hidden device, a map tile that is not a device) is no longer a 404 error in the browser console: the route answers `{"known": false}` and the card or hover window simply leaves the part out.
- 1.28.0 (availability over time, Stability list, traffic plots, card sections) was not released on its own; 1.29.1 contains all of it together with 1.29.0.

## [1.29.0] – 2026-11-17

### Security
- **Signed images without a key**: every published image is signed keyless with Sigstore in the project's CI (OIDC identity of the publishing workflow on the main branch, recorded in the public transparency log; no signing key exists anywhere). `:latest` and `:1` carry the same signature because they point at the same digest. How to verify: [SECURITY.md](SECURITY.md#verifying-an-image).
- **SBOM per image**: one SPDX document per platform, attached to the image as a signed attestation and to the release page as files with a checksum file.
- **Dependency scan**: the pinned Python packages (OSV database) and the image's operating-system and Python packages (grype) are scanned in CI before an image is built for publishing, again on the published image, and in the release gate. A critical finding stops the release unless an exception with a reason and a review date covers it (`security/vulnerability-policy.json`); a high finding is listed with its reason. A self-check proves the scanner still reports a known critical package; a scan that cannot run is never green.
- **No telemetry, checked**: a static check (`scripts/egress_check.py`) lists every place in the shipped code that can open a connection and every fixed public host against an allow-list with purposes (`security/egress.json`); anything new without an entry fails the tests, CI and the release gate. The web framework's built-in telemetry hooks are switched off, and no telemetry library is installed (tested).
- **Secret scanner** over every tracked file and the whole git history (CI); reviewed fakes in the history are kept as hashes only.
- **Container principles as tests**: unprivileged numeric user, read-only root file system, all capabilities dropped, `no-new-privileges`, nothing privileged - checked against the Dockerfile, both compose files, documentation snippets and the containers the updater creates. The updater's self-test and trial containers now drop all capabilities and set `no-new-privileges` too.
- **Headers on every answer**, refusals of the guard (401/403/429) included: wider Permissions-Policy (camera, microphone, location, USB, serial, HID, MIDI, payment, screen capture, motion sensors off), Cross-Origin-Opener-Policy and Cross-Origin-Resource-Policy `same-origin`, `object-src 'none'` in the Content Security Policy, and HSTS when the request arrived over HTTPS (directly or from a trusted proxy; never over plain HTTP).
- **Flood guard** for state-changing requests: 120 per minute per client address on the routes without a session, 600 per minute per account on the others, on top of the failure lock-outs. Open passkey sign-in ceremonies are capped, so the sign-in options route cannot grow memory without bound.
- **Updated dependencies with fixed advisories**: the web framework (FastAPI 0.163, Starlette 1.10; fixes among others a slow Range header parse for file responses), cryptography 50.0.2 and pyOpenSSL 26.4.0.
- **Base image**: the current stable release of the base distribution instead of the previous one, with the distribution's security updates applied in every build (no critical findings left in the image).
- The CI actions of the build and test workflows are pinned to commit hashes; the scanner, SBOM and signing tools are pinned by version and SHA-256 (`security/tools.json`).
- Threat model: [docs/SECURITY-MODEL.md](docs/SECURITY-MODEL.md) (attacker in the local network, stolen session, malicious counterpart, supply chain, with what is left over), including the review of all writing endpoints.

## [1.28.0] – 2026-11-17

### Added
- **Availability over time**: once a minute Lanloom's watcher books whether each device and each connection to a hub, broker, controller or adapter answered into **5-minute slots**, kept for 35 days (Settings › Storage › *Availability and events*: 35 to 365 days). A slot without a look is *unknown*, never "down": nothing is booked while Lanloom is not running or still settling in after a start, and not when none of three or more devices answers at once (Lanloom's own network is the likelier cause). A *gap* is a run of slots with a failed look (two runs one good slot apart are one flapping gap); the *typical repair time* is the mean length of the gaps that ended; three or more gaps in 7 days make a device *wobbly*.
- **Stability list** (*Devices › List | Stability*, `#/devices?view=stability`, command *Open Stability*): five key figures, the wobbly candidates, and one row per device and connection - the worst first - with 35 daily bars, availability over 24 hours and 7 days, gaps and repair time; the search box filters, a click opens the card; a phone layout.
- **Traffic plot per node**: the card has *Live* plus **1 h, 6 h, 24 h and 7 days** (bytes per minute per connection of the map, kept 8 days), a full-screen view (`Esc` leaves) and exact values for the minute under the pointer; an empty range says so instead of drawing a flat line.
- **Card of a device, extended**: an *Availability* section (24 hours as 288 blocks, shares over 24 hours / 7 / 35 days, gaps of the last week, longest gap, 35 daily bars, the last gaps), *Connections* by name with the kind and the live rate in both directions (a device at the other end links to its card), and **Simulate maintenance** - what would lose its way if the device were switched off, read from the known topology; nothing is switched and nothing is sent. Every section folds, and the choice survives the live updates and other cards.
- **Hover window on the map**: resting on a tile shows the traffic of the last hour and the availability of the last 24 hours (mouse and pen only).
- Command palette: *Open Stability*, and the device actions *Show availability*, *Show traffic history* and *Simulate maintenance* (each opens the card at that section).
- Nightly report section **Availability**: devices and connections without a gap over 7 days, the gaps in all, the typical repair time and every wobbly device as a point to look at.
- Routes `GET /api/stability`, `/api/availability/{id}`, `/api/traffic/{id}` and `/api/maintenance/{id}` (all read-only, viewer role). Demo network: 35 days of availability with a wobbly tablet, a camera with a long night, a connection that dropped and a time Lanloom itself was not running, and 8 days of traffic with a day rhythm. Guide: [docs/AVAILABILITY.md](docs/AVAILABILITY.md).

### Changed
- The card's traffic section is titled *Traffic* (it holds the live chart and the history); the component card's "Connections" list shows names and rates.
- The availability and the minute traffic count in Settings › Storage under *Availability and events*, and are removed with a device when it is forgotten.

## [1.27.0] – 2026-11-17

### Added
- **Change guests of a hypervisor** (stage B, executor only): start a guest, shut it down cleanly, move a network card to another bridge or VLAN, switch its firewall flag, switch the guest's own firewall on or off, and change, switch, add or remove its firewall rules. The Firewall tab gets a **Guests** card in *Change* mode with a sheet for the network card (bridge of the guest's node or a virtual network, VLAN tag, firewall flag) and one for rules; everything goes into the draft, the preview shows every field old → new, and start, shutdown and the firewall switch need their own tick. Guide: [docs/integrations/proxmox.md](docs/integrations/proxmox.md#changing-guests-stage-b). Product names are used only to identify compatible products; no affiliation or endorsement.
- **Guests that keep the network running stay as they are**: Lanloom does not stop a guest, move its network card, switch its firewall on or change its rules when the guest runs Lanloom or the executor, is the network's name server or gateway, a hub, controller or broker Lanloom reads, carries the tag `lanloom-protect` or is listed in the executor's options (`protect_guests`, `protect_addresses`). The app checks this in the preview with what it knows (its own address, gateway, name servers, connections, the hardware addresses of the inventory), and the executor checks it again right before writing with what it sees on its own (its addresses, the app's address, its name servers and gateway, its neighbour table). Templates, guests locked or protected on the host and guests of the cluster's high-availability manager are never changed; the card shows a lock and the reason.
- Write half of the hypervisor family: one send path with a field-exact allow-list (only network card values plus the config digest, start, shutdown with `forceStop=0`, the guest firewall switch, guest rules - a new rule must carry the Lanloom mark), the host's digest against changes made meanwhile, host tasks followed to their end (a shutdown that does not finish in time leaves the guest running and rolls the plan back), a card change the running guest could only take after a restart is reverted at once, a fresh read before every write, and the way back puts back only what a step reached. The superuser's token is refused; a token that could change much more gets a warning. Rights template (`LanloomOperator` on a pool) in the guide.
- Night report of the hypervisor: a guest's firewall switched off (a look) or on, network cards moved to another bridge or VLAN (before → now), guest rules changed (count before → now) - whoever made the change.
- Command palette: *Change a guest (start, shut down, network card, firewall) …* opens the Guests card.
- Simulation: a sample hypervisor (one node, four guests and a template, bridges, a virtual network, guest firewall) next to the sample network, with a name server and a broker that are protected, so guest changes can be rehearsed end to end.

### Changed
- Plan steps: the network card step also carries the firewall flag; new steps for the guest firewall switch and for adding and removing a guest rule. The executor pipeline asks a family for rules over the whole plan (`plan_lockout`).
- A guest whose firewall options are all at their defaults counts as *firewall off* (it showed as unknown).
- The read half of the hypervisor family publishes no write keys; the executor brings them.
- Performance budget: like the API times, the growth from 250 to 1000 devices is measured once more when a busy test machine puts a key over its limit; it fails only when both runs are over (limits unchanged).

## [1.26.1] – 2026-11-17

### Changed
- The bundled end-of-updates table carries identifiers, patterns and dates only, no display names; the entry sheet says "From the table: updates end on <date>". An own table may still give its entries a name.
- 1.26.0 was not released on its own; 1.26.1 contains all of it.

## [1.26.0] – 2026-11-17

### Added
- **Inventory and life cycle** (Devices | Inventory, `#/inventory`): every device carries what only a person knows - purpose, room, purchase date, warranty until, shop and note, serial number, the responsible person (one of the accounts), own firmware and an own end-of-updates date - next to what Lanloom found (maker, model, firmware with its source, serial number where the device announces one). Filters (needs attention, missing, probably gone, warranty ending or ended, updates ending or ended, unconfirmed, decommissioned), free-text search over every field, sorting, deep links, and editing many devices at once (own fields only, never name, type or serial number). The table becomes cards on a phone; the device card has an Inventory block. Guide: [docs/INVENTORY.md](docs/INVENTORY.md).
- **States over a device's life**: *active*, *missing* (no sign of life for N days, default 7), *probably gone* (missing, and reasons add up: long absence, a successor of the same kind and maker appeared, its switch port is used by another device, it normally stays on - shown in plain words, with *Decommission* and *Still here*) and *decommissioned* (date, replaced by, note; hidden from the map, kept as history; a note when it answers again). Signs of life are remembered across restarts, and nothing is judged while Lanloom has not looked at the network for two days.
- **Provisional entries**: an entry Lanloom made on its own is provisional until you confirm it (button, or by touching it: name, type, own fields, manual connection, hiding). Without a sign of life for 7 days (setting, 0 = never) it leaves the list once a day; the gateway, this computer, devices a connected family or hub knows and everything confirmed are never removed.
- **Warranty and end of updates**: chips for warranty (ok, ends in N days, expired) and for the end of a device's updates, from an offline table in the image (`lanloom/data/eol.json`, renewed with each release, never downloaded; advisory) or from your own date; an own table can be added in the data directory. Firmware comes from your own entry, a device-family adapter's equipment list, the hub's device registry or what the device announced.
- Nightly report section **Inventory**: devices that became missing or probably gone, retired devices that are back, warranties and end-of-updates dates that crossed a threshold (once, in the night it happened), provisional entries taken off the list.
- Roles: everyone reads; operators write the own fields, confirm, decommission and edit in bulk; admins change the thresholds. Every change is in the audit log with field names, never values. Command palette: *Open Inventory* and four filtered views; the device search finds a device by room, purpose, person or shop. Sample network: purposes and rooms, a missing device, one that is probably gone, one decommissioned, warranties and an end of updates.
- The UPnP description's serial number is kept (shown beside your own, hidden from AI texts together with your own serial numbers).

### Changed
- The Devices page uses the same width as the Inventory page, so the switch stays where it is.
- Performance budget: the inventory list is measured as `inventory_ms`.

## [1.25.0] – 2026-11-17

### Added
- Read adapter for Sophos Firewall (local XML API, see [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md) and the guide [docs/integrations/sophos.md](docs/integrations/sophos.md)). Product names are used only to identify compatible products; no affiliation or endorsement.
- **Zone firewall, read only**: zones with the management services they allow, interfaces, VLANs and aliases as networks, firewall rules in their order (network and user rules, one row per source and destination zone, addresses and services in plain words, schedules), rule groups, port forwarding from NAT rules, source NAT, DHCP servers with fixed addresses, static routes, IPsec and SSL VPN. The Firewall tab shows the zone matrix (traffic no rule allows is dropped), the rules, port forwarding, a new **Checks** card and a table of internet connections, VPN connections and other objects; rules for every zone are grouped under *any zone*.
- **Checks** in plain words: management open on the internet side, a rule that lets everything in from the internet side, an enabled any-to-any rule, rules that are switched off.
- **Nightly report section** of the firewall (only with such a connection): rules added, removed, switched on or off or acting differently since the last report, port forwarding added or removed, and the checks. The report keeps one short fingerprint per rule instead of the rule list.
- Command **Firewall checks** in the search (`Ctrl K`): opens the Firewall tab on the firewall source with the checks in view.
- Setup assistant: suggests the family for a device whose admin console answers on its default port with a matching page title (never a sign-in).
- Demo: a *Sample firewall* with zones, rules, forwarding, VPN and a rule that arrived overnight.
- Transport: a read allow-list may hold one *query* rule for devices whose read API takes a query document by POST - form-encoded, one path, and a mandatory check per field that proves the document only reads; anything else is refused before a byte is sent. The adapter's check allows exactly an account and a `<Get>` of known objects.

### Security
- The adapter never asks for users, certificates or the administrator list; secrets that a reply may carry (pre-shared key of an IPsec connection, PPPoE password of an interface) are dropped in the same step and never stored, logged or shown; after a refused sign-in it waits 15 minutes so a wrong password cannot lock the account; reply documents with type or entity declarations are refused unread.

## [1.24.0] – 2026-11-17

### Added
- **Networks and VLANs.** *Settings → Network* lists every network Lanloom knows – the networks of this host's interfaces, the networks and VLANs a controller adapter publishes (name, VLAN number, address service, isolation) and private networks behind a router – and how far it may look into each: *scanned directly*, *scan allowed across router*, *adapter data only* or *never scanned* (with the reason). Behind a router nothing is sent into a network unless an administrator agrees to a gentle scan across it (per range, revocable, audit entry `zone.consent`); automatic rescans include only on-link networks and agreed ranges. The network map titles every network and VLAN zone with its name, VLAN number and range.
- **Devices only an adapter knows.** Clients of a controller (also in other VLANs), the address table of a switch (SNMP) and LLDP neighbours join the inventory without a scan (*Controller or switch data* on the card). A switch in *Settings → Network* turns this off; the first booking is not reported as "new devices" in the nightly report.
- **Devices without an IP address.** A hardware address no IP address is known for is kept under its hardware address, drawn with the address as its subtitle, and folded into the device it belongs to when the evidence is strong: same registered block, same switch port and first seen within ten minutes while the other device has an address; an LLDP neighbour's chassis and port addresses; several addresses of one device in the hub's device registry. Grouping stays undoable.
- **Scan protection.** Three fixed classes: *printer* (never touched on 9100–9102 and 515, not even by a connection that closes right away), *industrial* (gentle scan: web ports 80 and 443 only, no name requests) and *passive only* (no packet at all; medical and payment systems and everything you mark). The class comes from what a device announced or an earlier scan saw and stays until you set another one on the device card (*No protection* switches the automatic class off); the presence check and the sweep of routed ranges obey it. The industrial and medical ports (102, 104, 502, 2575, 11112, 20000, 44818, 47808) are probed only by a deep scan with consent, never on a protected device. Audit entry `device.protect`.
- **What can be connected.** A built-in catalog of device classes (hub, MQTT broker, SNMP devices, controllers, hypervisors, storage devices, mobile-network routers; planned: UPS, printers, cameras, container hosts, DNS filters) with a read-only-account guide for each. The device card has a *Can be connected* section (the *Connect* button opens the usual dialog, pre-filled with the address only) and *Settings → Network* lists everything, best first. Planned classes say so and offer no button. Nothing is sent to a device to build a suggestion; no new outgoing connection.
- API: `GET /api/zones`, `POST /api/zones/consent` (administrator), `GET /api/protect`, `POST /api/devices/{id}/protect` (operator), `GET /api/integrate`, `GET /api/devices/{id}/integrate`; setting `adapter_inventory`.
- Demo: three adapter-only networks (smart home, cameras, guests), a second network card without an IP address, a protected printer, planned catalog entries.
- Guide: [docs/DISCOVERY.md](docs/DISCOVERY.md); README section with screenshots.

### Fixed
- The devices list: a row without an IP address shows its hardware address, and the row of a second interface opens the card of the device it belongs to (it has no card of its own on the map).

### Changed
- The scan result carries a `protect` field per host; port 20000 is listed as an industrial port in the deep scan.

## [1.23.0] – 2026-11-17

### Added
- **Change clients through the executor** for UniFi Network controllers (stage B; product names are used only to identify compatible products, no affiliation or endorsement): move a wireless client to another network (network override plus a fixed address there), give a client a fixed address, change or remove it, and rename it. The write half runs only in the executor service with a site-administrator account of its own that the app never sees; client settings exist only in the classic API. Everything else is refused by a field-exact allow-list below the adapter. Guide: [docs/integrations/unifi.md](docs/integrations/unifi.md#changing-clients-stage-b).
- **Device sheet in the firewall editor**: tap or click a device in Change mode (on a phone too) to move it, rename it or give it a fixed address - only what the connected controller can change is offered. The draft bar collects moves and changes per device; the preview shows every field old → new, and a device that is moved and renamed in one draft becomes one step.
- **Checks before anything is written**: a new or fixed address must lie inside its network, must not be the network's own address or its gateway, must not belong to another device and must not be used twice in one plan - in the preview, again in the executor's gate against a fresh read, and once more in the write half (controller software stores some wrong combinations without a word). After writing, every client is read back; a value that did not take rolls the change back.
- **Connection guard in the executor**: the executor process can connect only to the app and to its controller; anything else is refused before a connection is made. `LANLOOM_EXECUTOR_DENY_HOSTS` names addresses that are always refused, for example the real controller while the executor rehearses against a test controller.
- Write half sessions: at most four sign-ins an hour, counted across executor restarts, a 15-minute pause after a refused session, one new sign-in after HTTP 401 and none after 403; the connection can be bound to the controller's certificate (`cert_sha256`). An account that cannot write is refused, an owner-level account gives a warning.
- Known clients that are offline but carry settings of their own (a name, a fixed address, a network override) appear in the Firewall tab with their last network, so they can be renamed or get their address before they return.
- Command palette: *Change a device (network, name, fixed address) …*, and the action *Move to … / change* on a device hit; deep links `#/firewall/device/<address>` and `#/firewall/pick`.
- Nightly report section **Changes written**: what the executor changed since the last report (done, undone, refused), with a point for each change that was put back on its own or could not be put back. Rehearsals on the sample network never appear. The demo shows one of each.
- The sample network (simulation and demo) can rename devices and change fixed addresses too.
- Notification event **Controller change put back** (Settings › Notifications, group *Changes on the controller*): a change on a real controller that was put back on its own (warning) or could not be put back (critical). Finished changes are not announced; they are in the nightly report.

### Changed
- A device whose network follows its switch port (connected by cable) and a device whose network is not known while it is offline are no move target any more; the preview says why instead of the executor refusing the plan later.
- The plan fingerprint accepts measured values with decimals in the controller state (for example a port's power draw) instead of failing.
- Live configurations read by a device-family adapter never offer write controls, whatever the family could write through the executor.

## [1.22.1] – 2026-11-17

### Changed
- The service worker of the notifications is registered only where it is needed – on the notifications page, in the installed app and in a browser that already receives push – and no longer takes over a page that is already open. A plain browser tab has nothing between it and the server; a page reload under heavy load in one browser engine waited for the worker in the release check.
- 1.22.0 was not released on its own; 1.22.1 contains all of it.

## [1.22.0] – 2026-11-17

### Added
- **Notifications – calm by default.** Every event still goes into the nightly report. Under *Settings → Notifications* each person (any role) chooses per event *Immediately*, *Bundled every hour*, *Nightly report only* (default) or *Off*, from which severity on, and on which channels. Two presets: *All in the nightly report* and *Important sooner*.
- **Events**: new device, new device in a **protected network** (administrators choose the networks; critical), device offline (network equipment and servers as a warning), internet down, connection not answering, sign-in refused by a connection, certificate expires within 14 days, backup too old, Lanloom update available, and security notices of the own account (only to that person). *Incident* and *Vulnerability* are registered for the features that will report them; later features add their own events with `lanloom.notify.events.register` and `core.notify.emit`.
- **Channels**: **web push** on the person's own devices – VAPID key created on first use and kept in the encrypted secret store, messages encrypted for each browser (RFC 8291) and signed (RFC 8292) without any extra package, one subscription per browser, listed with its last message and removable from any device; subscriptions the browser ended are forgotten. Plus the shared channels of the nightly report delivery (e-mail, webhook, push topic, chat bot) once they are set up, with an optional own e-mail address per person and a *Send test* per channel. Webhook notifications are JSON with `type`, `event`, `severity`, `title`, `text`, `link`, `time`.
- **Quiet hours** per person (for example 22:00–07:00): only *Immediately* + *critical* gets through; the rest waits for the nightly report.
- **Maintenance window** (planned by operators and administrators): one-off or every week (also across midnight), for all or for some devices, *Maintenance for one hour from now* with one click or from the search (`Ctrl K`). Nothing is announced while a window is active, occurrences are marked as maintenance (`maintenance_at` for incident handling) and no all-clear follows; the start page shows an active window.
- **Flap protection**: an outage must last three minutes (one to fifteen) before it is announced; a 12-hour cool-down per subject (1 to 24); an all-clear only after an announced outage and only to the people who were told; a **daily limit** per person (default 20) with one note when it is reached.
- **Heartbeat to the outside** (administrators, optional): Lanloom calls an address of yours every 1 to 60 minutes so an outside service notices when Lanloom itself is down; stored encrypted, *Call now* to test.
- **History** of the last 30 days with what the rules did (sent, bundled, failed, nightly report, quiet hours, maintenance, flap, cool-down, daily limit, no channel); administrators see the outcome per person.
- **Nightly report section "Notifications"**: messages sent, held back by quiet hours, during maintenance, flaps, repeats, over the daily limit; failed deliveries and a failing heartbeat need a look.
- **Service worker**: web push and the offline shell of the installed app (network first, the API is never cached), registered only on the notifications page, in the installed app or once push is allowed.
- Demo: rules, a weekly and a past maintenance window, a day of history with every outcome, a heartbeat.
- API: `GET /api/notify`, `PUT /api/notify/prefs`, `GET /api/notify/history`, `POST /api/notify/push`, `POST /api/notify/push/forget`, `DELETE /api/notify/push/{id}`, `POST /api/notify/test` (any role, own data), `POST`/`DELETE /api/notify/maintenance` (operator), `PUT /api/notify/settings`, `PUT /api/notify/heartbeat`, `POST /api/notify/heartbeat/test` (admin); every change is written to the audit log.
- Guide: [docs/NOTIFICATIONS.md](docs/NOTIFICATIONS.md); README section with screenshots; SECURITY.md lists the new opt-in outbound connections.
## [1.21.1] – 2026-11-17

1.20.0 and 1.21.0 were not released on their own; their changes are part of this version.

### Fixed
- English texts of the start page, the rails and the live grade dialog use English quotation marks.

### Changed
- Performance budget: a budget check that lands over its limit on a busy machine is measured once more with a fresh calibration before it fails; the limits are unchanged.

## [1.21.0] – 2026-11-17

### Added
- **One component, two sides**: a device the home-automation hub knows and the scan finds is drawn as one component. Matching uses the hardware address from the hub's device registry (95 %), the IP address of the device's configuration page together with a tracker of the hub (85 %) or alone (70 %); the same name on both sides is only a suggestion (45 %). Merged devices carry a **HUB** badge; their card starts with the *Automation hub side* – which evidence decided, name, model, firmware and room at the hub, integration and entities. *Show separately*, *Same device* and *Different devices* need the operator role and go into the audit log (`hub.match`). See [docs/HUB-BRIDGE.md](docs/HUB-BRIDGE.md#one-component-network-side-and-hub-side).
- **Radio networks as lanes**: the hub's radio networks (802.15.4 mesh, Thread mesh, sub-GHz mesh, BLE, IP smart-home standard; recognised from the device registry, shown with neutral names) are dashed lanes – on the map one tile per network from the hub, on the network view a zone per network with the coordinator (or the network) and its radio devices behind it, one radio mark per network, up to 36 devices drawn and a "+N more" tile.
- **Radio freshness**: a radio device is fresh while one of its entities is not `unavailable` and, when the integration reports "last seen", while that is younger than 24 hours – never by the age of the last update. Silent devices are red; a network with a silent coordinator or half of its devices silent is *disturbed*.
- **Event rings**: each state change of the hub travels as a small hollow ring along the lane of its radio network or the trace of its room – a dot shape of its own, separate from the byte dots (none with reduced motion).
- **Sensors tab** (appears with a hub connection, also in the phone's bottom bar): every sensor grouped by room with search and room filter; *On site* – batteries to change now (≤ 10 % or reported low) or soon (≤ 25 %) and silent radio devices, with battery bars; *Radio networks* – health, coordinator, devices, silent devices, low batteries, BLE receivers (radio proxies), Thread border routers, devices of the IP standard and state changes per integration.
- **Sensor page** for every entity: 1 hour from Lanloom's own live memory, 24 hours from the hub's recorder, 7 and 30 days from the hub's long-term statistics (or the recorder), thinned out at the server – numbers as a minimum-to-maximum band with the mean as a line, states as a state bar with the share of each state; hover shows the values.
- The hub bridge may ask for the history of **one entity on request** (`history/history_during_period`, `recorder/statistics_during_period`; never a private entity, at most 12 per minute, answers kept for 5 to 60 minutes) and keeps the device class of an entity (battery, timestamp, ...). Static tests check the extended allow-list.
- Search and commands (`Ctrl K`): *Go to Sensors* and, when typed, its parts *On site* and *Radio networks*; *Open the sensor page* is the first action of an entity hit.
- Nightly report section *Radio and batteries*: silent radio devices, batteries to change now, silent receivers and border routers and disturbed networks as points, batteries getting low as notes; the AI features see it only as its summary.
- API: `GET /api/hub/{id}/sensors`, `GET /api/hub/{id}/entity/{entity_id}?range=1h|24h|7d|30d` (viewer), `POST /api/hub/{id}/match` (operator); `/api/state` names the hub connections (`hubs`).
- Demo mode: matched devices (by hardware address, configuration page plus tracker, configuration page, and a name suggestion), five radio networks with a coordinator, a controller, a border router, two BLE receivers, batteries at 7 %, 18 % and 22 %, a silent contact and a silent blind, and recorded courses for every sensor.

### Fixed
- The demo's runaway automation also shows at night (the sample data quieted every automation between 1 and 6 o'clock).

## [1.20.0] – 2026-11-17

### Added
- **Overview as the start page.** After signing in Lanloom opens *Overview*: a health banner ("All good", "N things need a look", "Something is down") with the last 24 hours in five-minute steps, six key figures – devices, online, new since yesterday, fresh sources, the internet line, data paths of the day – each a link to the details, and cards for what stands out (one line and one sub line per issue), the latest nightly report, new devices (first seen, origin of the address), devices whose type is not yet certain, and every source with its last sign of life. The page redraws itself every ten seconds and keeps folded cards and "Show more" as you left them.
- **Calm states for sources**: "Fresh", "Source waiting", "No data yet", "Stale", "Connection fails", "Off" – nothing shows an error just because it has nothing yet.
- **Right now** rail (key `L` or the pulse button): noteworthy issues, active conversations with their rates, the changes of the last six hours and new devices; refreshes every five seconds while shown, rests in a background tab; shown or hidden is remembered.
- **About this view** rail (key `I` or the *i* button): a short explanation of the open view with a link to the new manual page [docs/manual/views.md](docs/manual/views.md); open by default from 1900 px. Below 1280 px both rails slide over the page, on a phone they fill the screen.
- **Live state in the header**: "Live · 14:32:05", "Updated 12 s ago", "Disconnected" with a **Reconnect** button, "Paused" while the tab is in the background (the live feed then rests). The live grade dialog also shows the **clock offset** between the browser and the server.
- **Deep links and the back key**: the address follows the open component card (`#/map/<id>`), the device card (`#/devices/<id>`), the nightly report (`#/reports/<day>`) and the map filter; the back key closes the card or returns to the report or filter shown before.
- **Map filter**: chips above the board show one area (zone) or problems only (`#/map?zone=…`, `#/map?only=problems`). The device list opens filtered from the start page (`?show=new|unsure|offline`).
- Commands in the search (`Ctrl K`): Overview, show or hide *Right now* and *About this view*, live grade and clock, reconnect.
- API: `GET /api/overview` and `GET /api/overview/now` (any signed-in role, read only). Later features add noteworthy entries with `lanloom.overview.register_note`, figures and cards with `Lanloom.registerOverviewTile` and `Lanloom.registerOverviewCard`.
- Demo: two devices that joined today, a day of health history and recent changes, so every part of the start page and the rail shows something.

### Changed
- Signing in, finishing an invitation or a second factor now lands on *Overview* instead of the map.
- The header with eight tabs: from 1401 to 1700 px the tabs show their names without icons, from 701 to 1400 px icons only (the name as a tooltip); the theme button moves into the settings and the search below 960 px. The search button keeps its place.

## [1.19.0] – 2026-11-17

### Added
- **Search and commands** (`Ctrl K`, `⌘ K`, `/` or the Search button in the top bar): one box that finds devices, virtual machines and containers, services (which device offers which service, with the port), automations and scripts, and entities of a home-automation hub, and that runs commands – every view, the settings pages, light/dark, each colour theme, the rate unit (bits or bytes) and "Check for updates". Every word has to match; typos are forgiven from four letters; "Recent" shows your last choices (kept in this browser only; "Clear recent items" empties it).
- **Value filter**: a comparison such as `> 25 °C` or `<= 40 %` lists hub entities whose current number fits (units are compared when typed), highest or lowest first; the words of the query still narrow by name.
- **Actions of a hit** as a menu (`→` or the dots on a phone): Open (the card of the device), Copy address, Show the hub card, Copy ID. An action is offered only when its view exists; features register their own with `Lanloom.registerAction`, commands with `Lanloom.registerCommand`.
- Deep links `#/map/<id>` and `#/network/<id>` open the card of a component (the page switches to the board that has it).
- API: `GET /api/search?q=&limit=` (any signed-in role, read only, not audited). The hub entities are indexed once per snapshot; a search over 3000 of them answers in well under 50 ms (typically 3 to 10 ms on a small computer).
- Keyboard and screen reader: combobox with a listbox, `aria-activedescendant`, announced result count, focus returns to where it was; on a phone the palette fills the screen. English and German texts, demo data for every group, documentation in [docs/PALETTE.md](docs/PALETTE.md), screenshots.

## [1.18.1] – 2026-11-17

1.18.0 was not released on its own; its changes are part of this version.

### Added
- **Settings › Storage** (administrators): how much space each kind of data takes (inventory, data paths, availability and events, nightly reports, audit log, scan history, accounts) with a bar and a table, the database file, free space inside it, stored backups, free disk space, the growth per day, and what Lanloom holds in memory.
- **Retention per kind of data**: live history in memory (5–60 minutes), data paths per hour (1–7 days) and per day (31 days – 1 year), availability and events (35 days – 1 year), nightly reports and the audit log (the same settings as under Reports and Security), scan history (last 50–1000). Changes are written to the audit log.
- **Nightly clean-up** after 03:00 (or at the next start after a missed night): removes what is past its retention, refreshes the query statistics and compacts the database when a sixth of it is free; skipped with a note when the disk has no room for the copy. "Clean up now" runs it by hand.
- Nightly report section **Storage**: the clean-up of the night, the database size and its growth, and a point when the data volume would be full within 30 days at the current growth.
- **Counter check**: every hour two meters that see the same traffic are compared – the router's internet uplink counter with the bytes from NetFlow/IPFIX, and this host's interface counters with its connections. A ratio outside 80–125 % (only "too much" for the host) is a finding: counted twice or not counted. Shown in the source view (the live grade button) and as a nightly report section.
- **Map animation setting** (Settings › Appearance, per browser): automatic (up to 30 frames per second), smooth (60), saver (15, fewer dots) or off (glow only).
- `scripts/benchmark.py`: server time of the main APIs, the live loop and memory for 50, 250 and 1000 generated devices; a budget test keeps them within limits relative to the machine. Measured values in [docs/PERFORMANCE.md](docs/PERFORMANCE.md) and the hardware table in the README.
- API: `GET /api/storage`, `PUT /api/storage/retention`, `POST /api/storage/cleanup` (administrators), `GET /api/selfcheck/counters`.
- Demo mode: storage history, a nightly clean-up and a counter check with one hour counted twice.

### Changed
- **Frame budget of the map**: the dot animation draws at most 30 frames per second by default (20 without graphics acceleration) and steps down on its own (to 20, 15, 10) when drawing gets slow, back up when there is room; it stops while the tab is hidden or the board is out of view, and nothing moves without a live change.
- **No polling of the map and the data paths**: the live connection carries a change number; the map is fetched only when statuses, flow traces or sources really changed, the data paths only after new hourly data (at most every 20 seconds), never for a hidden tab. An open component card stops refreshing while the tab is hidden.
- The legend over the map no longer blurs what lies behind it (a blur over the animated layers made some browsers redraw it every frame).
- Live history in memory takes 24 bytes per sample instead of about 150, and traces that went quiet are forgotten after the retention.
- Device views are built once and reused until the device changes; the network detection is read at most every 30 seconds; the open component card reuses the map for up to 5 seconds. At 250 devices the device card answers about 15 times faster on a small host.

## [1.17.2] – 2026-11-16

### Added
- NetFlow / IPFIX: **sampled exports are scaled up** by their sampling rate – from the NetFlow v5 header, the v9/IPFIX sampling interval of a record or in the exporter's options data, and the IPFIX packet interval and space – so an exporter that looks at only 1 of N packets no longer shows N times too little.
- NetFlow / IPFIX settings: while no exporter is entered, a button offers the gateway Lanloom detected (never filled in silently).
- Data paths map: keyboard zoom – Tab to the map, `+` and `-` zoom at the centre, `0` shows the whole world; the map shows a focus ring.

## [1.17.1] – 2026-11-16

### Added
- **NetFlow / IPFIX receiver for data paths**: the world map can show every device of the network, not only the Lanloom host. Your firewall or router sends NetFlow v5, NetFlow v9 or IPFIX (v9 and IPFIX with IPv6) to Lanloom, which books each flow per device and country into the same tables; only country, device id and bytes are kept, no addresses. Off by default, in *Settings › NetFlow / IPFIX from your router*: UDP port (standard 2055) and the **allowed exporter addresses**, which are required – without one the receiver cannot be switched on, and packets from any other address are dropped and counted (logged once per sender, then at most every 10 minutes). Templates are kept per exporter; records whose template has not arrived yet wait. Runs inside the app, no second container; with host networking no port mapping is needed. The settings card shows the receiver state (port, last packet, flows, booked, dropped, waiting for a template). See [docs/DATA-PATHS.md](docs/DATA-PATHS.md#setting-up-netflow--ipfix).
- The footer of the data paths view names the actual source ("connections of this host", "NetFlow from" the exporter, or both), and a note under the map explains that routers usually report a connection when it ends, so long streams appear late, and that an active timeout of about 60 s helps.
- Addresses without a known device are booked as **Unknown device**; the IPv6 addresses of known devices are recognised; extra own networks (for example an IPv6 prefix) can be added. The Lanloom host's own flows are skipped in NetFlow, because the host source counts them exactly.
- **Zooming and panning on the data paths map**: mouse wheel at the pointer (up to 16×), drag to move, pinch on a phone, double click or the reset button to see the whole world. Outside the map, or fully zoomed out, the page scrolls as usual; one finger moves the map only while it is zoomed. Lines, dots and labels keep their size on screen, labels are laid out again for every zoom level, and the zoom works in the full screen and survives the live refresh every minute. Based on a contribution from a tester.
- Label points for the territories the country data knows but the base map had no shape for (Bonaire, Bouvet Island, Christmas Island, Cocos Islands, Gibraltar, Guadeloupe, Martinique, Mayotte, Réunion, Svalbard, Tokelau, the minor outlying islands of the United States), so their traffic is shown; a test checks every country code of the country data.
- **Home-automation bridge 2**: the hub connection also follows automation and script runs, reads which integration each device belongs to and the hardware addresses of devices from the hub's registry (for matching with network devices). The hub's component card has a new *Home-automation bridge* section: what is read, what stays out for privacy, how the hub is spared, the busiest automations, script loops and paused lookups. See [docs/HUB-BRIDGE.md](docs/HUB-BRIDGE.md).
- **Admin mode** (off by default, needs an administrator token on the hub): reads which entities each automation and script uses per role (trigger, condition, action) and related items, and on request the last runs of one automation with result, last step and step path. Only entity ids are kept – never aliases, templates, values, variables or error texts.
- **Load protection**: templates are never rendered; configuration reads (30 per minute), related-item lookups (20 per minute) and run lookups (6 per minute, only on request) each have a budget; fresh answers are not asked again; scripts that call each other in a loop are never looked up (the hub would recurse); an item the hub answers with an error is paused for 24 hours, doubling up to a week; a message type an older hub does not know is not sent again.
- **Privacy filter**: people, trackers, zones, cameras, pictures, calendars, to-do lists and notifications are dropped inside the bridge by default (each group can be switched on per connection). Trackers only lend their hardware/IP address for matching. Events carry entity, state and time, plus which automation caused a change or just "user" – never service data, user ids or context ids. Hub data stays in memory (never in backups); the AI features see the home-automation report section only as its summary, and "Explain" on one of its notes hides the automation name.
- Nightly report section *Home automation*: runaway automations (60 runs or more within an hour) and script loops as points, paused lookups and the busiest automations as notes.
- API: `GET /api/hub/{id}/bridge`, `GET /api/hub/{id}/automations`, `GET|POST /api/hub/{id}/traces/{entity_id}` (asking for runs needs the operator role and is written to the audit log).
- Demo mode: sample automations and scripts with run counts, a runaway automation, a script loop, a paused lookup and sample runs.

### Fixed
- **A country lights up only with its main area**: France no longer lights up French Guiana in South America. French Guiana is now a shape of its own (its own country code); far-away parts of a country without an own code are drawn but never lit with it (the map builder measures the distance on the globe, so the two sides of the date line stay one country).
- **`latest` after a one-click update**: the updater created the new container with the version tag, so from the second one-click update on the moving tag of the compose file (`latest`) stayed on the version of the first update, and a later `docker compose up -d` or a host restart with a recreated container could start that old version again. The new container now keeps the image reference of the compose file, the tag is moved to the new version before the swap and back on a rollback, and the compose image label follows the new image. At start the updater moves a `latest` that lags behind the running version forward (never backwards, for example after a manual pull). An updater container from before this version is shown in Settings › Updates with the one-time command to renew it: `docker compose pull && docker compose --profile updater up -d`.

## [1.16.0] – 2026-11-16

### Added
- **Ask your network** (with an AI set up; operators and admins): an *Ask* button in the top bar opens a conversation panel – a sheet on wide screens, full screen on a phone. Questions about devices, availability, data paths, the firewall configuration and the nightly reports are answered from facts the Lanloom server builds from its own data for each question; the browser only sends the question and the last turns, kept for this tab. Answers name devices and views with references that become links (a device opens its card, a view its tab); references that do not exist are dropped. *Preview what is sent* shows the exact text. Registered as a command for the coming command palette. See [docs/integrations/ai.md](docs/integrations/ai.md#ask-your-network).
- **Nightly report: In plain words**: an optional AI paragraph above each report, written after the report is made. The rule-based report stays the reference; without an answer within four minutes the paragraph is missing. Operators can write it (again) for any saved report. It goes into deliveries (mail, push, chat, webhook field `plain`) only when *Put the paragraph into the delivered report* is switched on (off by default).
- **Suggestions for unknown devices**: *Ask AI what this is* on the card of a device Lanloom is unsure about returns one of Lanloom's kinds with a reason. Confirm or dismiss; a confirmed suggestion counts as a weak clue (confidence 0.3, reason "AI hint") that only fills in a kind where Lanloom has nothing better – your own choice always wins. Optional nightly suggestions for up to five unsure devices (off by default); the nightly report's AI section counts new suggestions waiting for a decision.
- **Firewall suggestions as a draft**: *AI suggestions* in the firewall editor proposes moves to other networks – only moves the editor itself allows. Asking never writes the draft; the suggestions you pick join it with *Take over as draft*, followed by the usual preview, confirmation and signature.
- Settings › AI: *What the AI may do* (paragraph, its delivery, nightly suggestions) and a cloud permission for each new feature (answering questions, the paragraph, device suggestions, firewall suggestions); all off for the cloud until allowed.
- Device deep links: `#/devices/<id>` opens the device list with that device's card.
- Audit log actions for questions (never the question itself), paragraphs on request, device suggestions and decisions, and firewall suggestions.
- Demo mode: the sample AI answers questions with links, writes the paragraph for the sample reports, has an open suggestion for an unknown device and proposes two moves in the firewall simulation.

## [1.15.0] – 2026-11-16

### Added
- **Backup in the app** (Settings › Backup, admins): one file with the whole configuration – settings, users and roles with their second factors and recovery codes, passkeys, every connection with its credentials, the inventory with every name, kind and hidden device set by hand, "connected via" entries, firewall drafts and the audit log; history (scans, event journal, nightly reports, data paths) optionally, with its size shown first. The file is encrypted with your passphrase (Argon2id, AES-256-GCM with an authenticated header); credentials are only inside the encrypted content, and the instance key never leaves the host. See [docs/BACKUP.md](docs/BACKUP.md).
- **Automatic backups**: every 6 or 12 hours, daily, every 3 days or weekly into `/data/config-backups`, keeping 1–60 files; the app keeps only a key derived from the passphrase. Stored backups can be downloaded, restored or deleted, and one can be written at once.
- **Restore** with a preview of what is replaced and what stays (accounts, connections, devices and names, connections set by hand, drafts, settings, credentials, history, audit log, sessions that end). A safety copy of the database is taken first; credentials are encrypted again with the key of the restoring instance; every session ends; the restore is written to the audit log and every admin gets a notice. An instance with its own audit log keeps it. Wrong passphrases are rate limited; a damaged or changed file and a file that is not a backup are refused with a clear message.
- **Versions**: a backup from an older version is brought up to date while restoring; one from a newer version is refused and names the version to update to first.
- **Move to another host**: on the first-start page, *Restore from a backup instead* (needs the setup code) brings accounts, second factors, connections and names to a new instance, also across architectures – tested from an arm64 board to an amd64 server and back. The new host keeps its own instance key; old sessions are not valid there.
- Nightly report: new section "Backup" (age of the newest backup, automatic backups written, a restore) with a point when automatic backups are on and the newest one is older than twice the interval, or when the last automatic backup failed.
- Audit log actions for exporting, downloading, uploading, checking, writing, deleting and restoring backups and for changed backup settings.
- Demo mode shows automatic backups with three stored files.

## [1.14.0] – 2026-11-16

### Added
- **Setup assistant 2.0: a first picture in minutes.** The networks step now shows what Lanloom found on the host without sending a packet (interfaces, routes, neighbour table, name servers, DHCP lease files): gateway, DNS and DHCP servers, and the ranges it proposes. Proposals are private and at most a /22 each; a larger interface network is narrowed to the smallest range around this host that holds every known neighbour, and routed networks behind a router are listed but never pre-ticked. Scanning still needs your explicit consent. *Start gentle scan* begins right away; *Scan options …* leads to the deep scan.
- **First picture during the scan**: after the quick phases (neighbour table, mDNS, SSDP, WS-Discovery) the devices already appear, before ports and web pages are read. *Open the map now* leaves the assistant while the scan finishes in the background. The time from the first setup screen to the first picture is measured and shown at the end; on the isolated test network the first picture is ready after about 7 seconds.
- **Adapter suggestions**: from what the gentle scan saw (open ports, web page titles, mDNS and SSDP announcements) the connect step suggests a home-automation hub, an MQTT broker, SNMP at the gateway and switches, and every device-family adapter whose manifest declares detection signs (controller and hypervisor families so far). Nothing is ever tried without your credentials. Each suggestion has a step-by-step guide for a read-only account or token, a form prefilled with address and port (never a credential) and a test button. See [docs/INSTALL.md](docs/INSTALL.md#first-start).
- **Clear test results**: a failed connection test now says what to look at – credentials refused, certificate, not reachable, or something else – with a hint for each.
- **Sample network from the assistant**: *Explore a sample network* (networks step and Settings › Setup assistant) shows a fictional network next to your own, read-only and only for this browser session, with a banner and *Leave the sample*. It lives in a separate in-memory store; your inventory is not read or changed, every change is refused there, and it ends with sign-out.
- **Run the assistant again** under Settings › Setup assistant (admins); devices, names and connections stay. *Back to the map* in the assistant header leaves it at any time.
- Adapter manifests can declare `detect` signs (port, page title, mDNS type, SSDP text); the registry validates them. See [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md).
- The gentle scan also checks the web port of hypervisors (8006), 27 ports in all.
- Demo mode: the sample controller and hypervisor answer on their usual ports, so every suggestion appears in the demo.

### Changed
- Screenshots of the assistant renewed; README section "First start", installation guide, discovery notes and FAQ updated.

## [1.13.0] – 2026-11-16

### Added
- **Maker, model and firmware on every device card**: what the device says itself (UPnP description, mDNS TXT records, SNMP system description) wins over the address register; the source of each value is shown. See [docs/DISCOVERY.md](docs/DISCOVERY.md).
- **Offline address register**: the public IEEE MA-L, MA-M and MA-S lists ship with the image as a compact, checksummed file (about 450 KB, 54,000 prefixes, longest prefix wins) and are renewed with each release. Nothing is downloaded at run time; a newer table can be dropped into the data directory. Private (random) addresses never get a maker.
- **Address origin** per device: registered maker, private or random address, unregistered address, or only an IP address known.
- **One device, several interfaces**: two addresses of one device (two network cards, cable and radio) are drawn as one component when the evidence is strong (same UPnP device id, same SNMP system name, same NetBIOS or mDNS name, neighbouring hardware addresses on the same port or first seen together). The card lists the interfaces with reasons and confidence; weaker cases are offered as suggestions (*Same device* / *Different devices*), and *Show separately* undoes a grouping. Changing it needs the operator role and is written to the audit log.
- **More ways to find devices**, all gentle and without privileges: the kernel's IPv6 neighbour cache is read (nothing is sent) and IPv6 addresses are attached to their devices; one WS-Discovery probe; one NetBIOS name request per found device; one LLMNR reverse-name request for devices without a name. A new scan step *Names and identity*.
- **Optional SNMP with the factory community** (off by default, in the wizard and in Settings › General › Network scan): reads only the system description, object id and name.
- The classifier also weighs WS-Discovery types, NetBIOS names, SNMP answers, model words in TXT records and, weakly, neutral words in the maker's name.
- Each device keeps its raw identification features (address prefix, UPnP id and model, SNMP object id and description, WS-Discovery types, NetBIOS name) for the inventory.
- Nightly report: new devices name the registered maker of their address, or say that the address is private or in no register; a second interface of a known device is no longer reported as a new device.
- Demo mode shows makers from a fictional register, a storage box with two interfaces, a grouping suggestion, IPv6 addresses, a NetBIOS name, WS-Discovery types and SNMP data.
## [1.12.1] – 2026-11-16

### Fixed
- After an update from an earlier version, the existing account went straight to the set-up page for a second factor instead of getting the 48 hours to set it up. Found by the update test before 1.12.0 was released; 1.12.1 contains everything from 1.12.0.

## [1.12.0] – 2026-11-16

### Added
- **Several users with three roles**: viewer (looks at everything, changes only the own account), operator (renames and hides devices, sets manual connections, runs scans, ticks report items, prepares firewall drafts) and admin (settings, connections and their credentials, users, sign-in security, audit log, executor approvals, AI, updates). The rights are enforced on the server for every route from one central table; a test checks every route of the app against it, and a route missing from the table is for admins only. The web page hides what a role cannot use. See [docs/ACCESS.md](docs/ACCESS.md).
- **Invitations**: Settings › Users creates a one-time link (24 hours) bound to a role; open links can be withdrawn. Users can be given another role, disabled or deleted; at least one admin always stays.
- **Two-step sign-in**: authenticator app (time-based one-time codes, each usable once) with ten recovery codes, or a passkey as the strong factor. After the password, sign-in asks for the code, a recovery code or the passkey. A second factor can be required per role (Settings › Security); by default it is required for admins, with 48 hours to set it up, after which the next sign-in leads to a set-up page.
- **Confirmation for critical actions** (users, connections with credentials, sign-in security, AI pairing, own second factors): a passkey, an app code or (without a second factor) the password, valid for 10 minutes; a fresh sign-in counts.
- **Sessions**: Settings › Account lists where the account is signed in, ends single sessions or all of them ("Sign out everywhere"); admins can end the sessions of any user. "Public or shared computer" at sign-in gives a short session without a lasting cookie.
- **Password reset by an admin** with a one-time link that can also remove a lost second factor; the emergency way for a locked-out only admin stays as described in the installation guide.
- **Security notices** in the app for a sign-in from a new address or device, a lock-out after wrong attempts (also to all admins), a used recovery code and a password reset.
- **Audit log** (Settings › Security): every change, sign-in, failed sign-in and refusal with who, when, what and from where, sealed as a chain so later edits show up; filters, CSV export, adjustable retention (365 days by default). Secrets are never written to it.
- Nightly report: new section "Access" (lock-outs, failed sign-ins, new devices, new users, changed roles, removed second factors, broken audit chain).
- Optional sign-in through a trusted authentication proxy (`LANLOOM_AUTH_HEADER`, groups to roles with `LANLOOM_AUTH_GROUP_ROLES`), only from addresses in `LANLOOM_TRUSTED_PROXIES`; off by default.
- Serving below a sub-path: every address of the web page is relative, and `LANLOOM_BASE_PATH` lets Lanloom accept the prefix itself.
- Demo mode shows two sample users, an open invitation and sample audit entries.

### Changed
- The account card moved from Settings › General to the new Settings › Account. The language is now a personal choice of each user; the language chosen at setup stays the default.
- An existing installation keeps its account; it becomes an admin.

### Security
- Recovery codes and invitation or reset tokens are stored only as keyed hashes and work once; one-time-code secrets are stored encrypted. The second sign-in step is limited per client and per account and expires after 5 minutes or 5 wrong codes.
- The audit log is an append-only chain of HMAC-sealed entries with a key derived from the instance key; editing, inserting, removing or cutting off entries is reported. A name typed into the sign-in form is logged only if such a user exists.

## [1.11.1] – 2026-11-16

### Fixed
- Tests only, no behaviour change: the checks of the new language scanner no longer write helper files into the source folder (they failed in read-only test runners), and the list of texts that may equal their English original is keyed by pattern.

## [1.11.0] – 2026-11-16

### Added
- Plural forms inside the translations (`{n, plural, one {# device} other {# devices}}`): "1 device", "3 devices", "1 Gerät", "2.000 Geräte". About 50 texts that used to say "1 devices" or picked their form in code now carry their plural forms in the language files, in the app, on the map and in delivered night reports.
- Checks that every release has to pass (they run with the unit tests, so the release gate runs them too): all languages have the same keys and placeholders, plural forms are complete, no key is missing or unused, no text equals its English original by accident, every list of languages in the code agrees with the language files, and visible text in the web files only comes from the translation files. A planted gap in any of these places fails the check.
- A short section on suggesting translations in CONTRIBUTING.md.

### Changed
- Numbers follow the language everywhere: decimal comma and thousands separator in German in sizes, rates, counters, percentages, durations, load and the live values on the map tiles; also in the plain-text night report that is delivered. Times use the 24-hour clock, dates follow the language.
- The list of languages exists once in the app (one list for both language selectors and for picking the language of the browser, which now looks at all preferred languages).
- The self-test compares every language file with English, including the placeholders.

### Removed
- Five texts nothing used any more.

### Fixed
- The text of one scan refusal (IPv6 ranges) was missing in both languages; it is there now.
- Two tests of the night report depended on the time of day and failed after a while on the day they were written; they no longer do.

## [1.10.1] – 2026-11-16

### Fixed
- Tests: the dry runs of the installer and of the AI setup script are skipped in sandboxed test runners whose temporary folder does not allow executing files (the stand-in programs could not run there, so the shell used the real ones). No change to the app; everything from 1.10.0 is included.

## [1.10.0] – 2026-11-16

### Added
- **AI, local or cloud** (Settings, new sub-tab "AI" next to "General"): let an AI explain a device, a note of the nightly report or a firewall rule in plain words. Off by default; nothing leaves the host until you set up a service and switch it on. Setup is in two cards, "Local AI" and "Cloud AI". See [docs/integrations/ai.md](docs/integrations/ai.md).
- Choice of service: a local model server, compatible local servers, five cloud services and any compatible address; the list is in [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md). Cloud services need your own key.
- "Test the connection" asks the model a real question and shows the answer and the response time. "Load models" reads the model list from the service itself and pre-selects the recommended model. The order can be "local first, cloud only if needed" or "cloud first, local as fallback"; the default is local first.
- **One-click local AI on this computer** through the updater sidecar: the app only writes a trigger file, the sidecar creates the service next to Lanloom, so the app itself still has no container rights. The model is downloaded with a progress bar, and the setup counts as done only after the model has answered a test question. Without the sidecar the card shows the command to use instead. Models stay in their own volume when the service is removed.
- `install.sh --with-ai` adds the local AI service to a new installation (written to `compose.override.yaml`, safe to delete).
- **Another computer**: if this host is small, a setup script puts the model on a stronger computer that is always on. One command per operating system for the three common desktop and server operating systems; the script installs the model server, lets it listen in your network, downloads the recommended model and pairs it with Lanloom. The one-time setup code is valid for 4 hours and works once. Suggestions come from your own inventory (servers, storage and computers that are on). Looking for a running service only asks known addresses on the AI port (this host, configured and known devices); no address ranges are swept. Lanloom itself checks that the other computer answers.
- **Hardware advice** before a local model is installed: below 4 GB of memory no local AI is offered, below 8 GB only a small model with an honest warning; slow computers get a pointer to the other ways.
- **Explain** button on the device card, a note in the nightly report and a firewall rule (hidden while no AI is set up). The answer comes in the language of the app. "Preview what is sent" shows the exact text and which values are hidden before anything leaves.
- Nightly report: new section "AI" (requests per day, daily limit reached, failed requests); it appears only when AI is set up.
- Demo mode shows a sample AI service without any product names. The self-test checks the privacy layer.

### Changed
- The text of the update-check setting no longer calls the update check the only outbound connection; report delivery and cloud AI are optional connections of their own.

### Security
- Cloud services only get placeholders instead of IP and hardware addresses, host and device names, wireless network names, serial numbers and locations. The answer is translated back on the host. A final check refuses to send when an address pattern survived (fail closed).
- Every function needs its own permission to use a cloud service, and a daily limit caps the requests. A local address that leads to the internet counts as a cloud service.
- Keys are stored encrypted like other credentials and never appear in answers, logs, exports or reports.
- The setup code is stored only as a hash, is used up after a successful pairing and the pairing endpoints are rate limited; they accept only private peer addresses.
- AI never writes configuration. It only explains; every change still goes through the executor with preview and confirmation.
- New outbound connections exist only after switching them on: a cloud service you set up, and the download of the local AI service image and of the models when you ask for them.

## [1.9.0] – 2026-11-16

### Added
- **Colour themes.** Settings > Appearance > Colour theme: **Circuit green** (the default, the look of every earlier version) and **Aurora** (turquoise, blue and violet on a cool ground). A theme colours the whole app: surfaces, text, the traces and dots on the map, the data paths arcs, the firewall views, the charts and the live grades. Each theme works in light, dark and automatic mode. The choice is remembered per device, takes effect at once without reloading, and the phone's address bar follows the theme. Previews of each theme in the settings are drawn in the mode that is showing now.
- Warning and error colours keep their meaning in every theme (amber and red stay amber and red); the colours of the live grades follow the theme.
- Tests: contrast of every text and surface pair (4.5:1) and of every graphic colour on its grounds (3:1) in each theme and mode, no dark surface in light mode and no light surface in dark mode, complete token sets per theme, distinct trace colours, and no colour literal in any component.

### Changed
- Four colours of the light theme (warning, "near real-time" grade, "periodic" grade, "unknown" grade) and the copper of the board are a little darker so that they reach 3:1 against the light board. Nothing else of the Circuit green look changed.
- The settings field that switched light, dark and automatic is now called "Light / dark" to tell it apart from the colour theme.

## [1.8.0] – 2026-11-16

### Added
- **Nightly report** (new tab "Reports", also in the phone tab bar): every morning at 06:30 a short report about the night in plain words. The headline says "All quiet" or how many things need a look, followed by one section per source: internet outages and uplink switches, new devices and devices not seen for a day or briefly offline (with times), availability of every connection, connections whose sign-in is refused, data paths of the last 24 hours with their hints, changes to firewall rules, networks, wireless networks, port forwards and zones compared with the previous report plus changed firmware versions, the sections of device families, TLS certificates of your own connections (a note under 30 days, a point under 14 days or expired), and Lanloom itself (new version, own updates and restarts shown as maintenance, sources without data, free space). A section only appears when its source exists. In English and German.
- Points that need a look can be ticked off; the marks are stored with the report. The archive keeps 30 days by default (7 to 365). An unread report shows a badge on the Reports tab, on the map and in the phone tab bar; opening it marks it read. "Preview now" shows the next report as it would look at that moment, without saving or sending it.
- Report time and time zone can be set (default: the container's `TZ`, else the browser's time zone). If Lanloom was not running at report time, the report is made at the next start and says so in one line; several missed mornings become one report.
- Optional delivery of a three-line summary with a link: e-mail (SMTP), webhook (JSON), push topic (ntfy-compatible server) or your own chat bot. Every channel is off by default, has a test button and retries quietly after a failure.
- An event journal behind the report: once a minute Lanloom compares the live state (presence, connections, the gateway's internet port) and records every change, so the report knows what happened while nobody watched.
- Sections are a register: later features add their own section without touching the rest (see [docs/NIGHTLY-REPORT.md](docs/NIGHTLY-REPORT.md)). The sections device families bring through their manifest (since 1.7.0, for example the hypervisor) appear here, one per connection, compared with the state of the previous morning.
- Demo mode shows three mornings of reports with sample names and addresses.
- The self-test builds a report.

### Changed
- The phone tab bar holds seven tabs; "Data paths" uses the short label "Paths".

### Security
- Nothing leaves the host for the report unless you switch on a channel. A delivered summary never contains device ids or other internal values. Passwords, tokens, the webhook address and the push topic are encrypted like other credentials and never logged; delivery errors are reason codes without the address.
- For the certificate section Lanloom opens one TLS handshake per morning to each address of your own connections (hub, controller, broker, adapters), nothing else.

## [1.7.0] – 2026-11-15

### Added
- Added: read adapter for Proxmox VE hosts and clusters (see [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md) and [docs/integrations/proxmox.md](docs/integrations/proxmox.md)). Product names are used only to identify compatible products; no affiliation or endorsement.
- Guests on the map: every virtual machine and container hangs below the node it runs on (link "virtual", with bridge and VLAN), matched by the hardware address of its network card or an address the guest reports. The topology has a new source "hypervisor" right after manual entries; it beats what a switch learns on the node's port and is never refined by the shared-port rules.
- Component card of a node: version, cluster, processor, memory, load, uptime, the guests on it with state, VLAN and newest backup, storage with fill level, bridges and findings. Component card of a guest: node, state, addresses, network cards, newest backup (age, verified, backup job, failed backups), traffic now and during the last hour, its firewall.
- Firewall tab: a hypervisor appears as a live, read-only source with findings, the firewall at datacenter, node and guest level (options, rules, security groups, aliases, IP sets), all guest network cards, and the bridges, bonds and software-defined network of each node.
- Findings in plain words: node offline, storage almost full, running guest without a backup, backup older than seven days, failed backup task, network card on a missing bridge, VLAN tag not allowed on a VLAN-aware bridge, guest firewall without effect, and - with a controller adapter that reads switch ports - a guest VLAN the node's switch port does not carry.
- Night report contributions: a family can register its own section (`report` in the manifest, `integrations.night_sections()`); the hypervisor section lists guests stopped, added or removed since the last report, failed backups and findings, and appears only when the connection exists. In English and German.
- Integration dialog: hypervisor form (address, API token ID, token secret, self-signed certificate) with its own description and hints. Demo mode shows a sample hypervisor.

### Changed
- The neutral configuration model knows hosts, guest network cards, firewall rules and options at every level, bridges, software-defined network, storage, backup jobs and findings.
- The source switch of the Firewall tab scrolls sideways on a phone when there are many sources.

### Security
- The hypervisor adapter only sends `GET` requests to listed endpoints through one allow-listed code path; there is no sign-in, the API token travels in a header. Before a token is used, its own permission list is checked: a token holding anything but audit privileges, and every superuser token, is refused. Guest passwords and keys, notes and storage credentials are never copied; hardware addresses of guest network cards leave the adapter only as a hash.

## [1.6.0] – 2026-11-15

### Added
- **Data paths** (new tab, also in the phone tab bar): a calm world map of where the devices send data on the internet, by country. Arcs run from the home country to every destination country, their width follows the bytes of the chosen period (24 hours, 7 days, 30 days), destinations outside the EU are amber and those in the EU teal. Key figures: data exchanged with the internet, countries, share outside the EU, devices, hints. Lists of countries and devices; clicking a country shows its devices and clicking a device shows its countries, on the map as well. In English and German.
- Full screen for the world map (button at the map): Esc, the close button and the back gesture or key close it without leaving the view; the period switch, legend and selection stay usable, the map is redrawn in the real resolution, and on a phone held upright it is wider than the screen and starts at the home country.
- Calm hints, never alarms and never a rule: a device talks to a country for the first time in 30 days (from 1 MB, after three days of history), a device uploads at least three times its typical day and at least 200 MB in 24 hours, a device in a network listed as "without internet" exchanges data with the internet.
- Settings → Data paths: home country (default from the browser), own networks and tunnels, networks that should not reach the internet.
- Offline country data: the free IP to Country Lite database by DB-IP (CC BY 4.0, attribution "IP Geolocation by DB-IP" in the app, the README and THIRD-PARTY-NOTICES.md) ships in the image in a compact form (1.5 MB, loads in about 0.1 s). No address is ever looked up online; a new month of data comes with a new release (`scripts/build_geodb.py`). The base map is built from Natural Earth (public domain) with `scripts/build_worldmap.py`.
- The self-test checks the country data and the data paths sums.

### Changed
- Own networks and tunnels (the address range used by overlay VPNs, special ranges and every network listed in the settings) are counted apart and never as "without a country"; the share outside the EU refers only to traffic with a known country and shows "no data" instead of 0 % when there is none. Without loaded country data nothing is booked at all.
- The phone tab bar holds six tabs; labels are a little smaller and long German labels use a short form.

### Security
- Only countries, device ids and byte counts per hour (49 hours) and per day (31 days) are stored, plus the first and last day a device talked to a country. No peer addresses, host names or visited sites. The data paths API needs a session like every other view.

### Known limits
- The first version counts the connections of the Lanloom host itself (host networking). Flow sources from the gateway follow in a later release.

## [1.5.0] – 2026-11-15

### Added
- Added: read adapter for UniFi Network controllers (see [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md) and [docs/integrations/unifi.md](docs/integrations/unifi.md)). Product names are used only to identify compatible products; no affiliation or endorsement.
- Firewall tab: a configuration read by a device-family adapter appears as a **live, read-only source** next to the simulation or the executor (and opens by default while the editor runs the simulation). It shows the real zones, networks and clients, a zone matrix, the firewall rules in the controller's order with their filters and hit counters, port forwarding, wireless networks, and the network equipment with every switch port (link, speed, power over Ethernet, native VLAN, uplink).
- Integration dialog: device-family adapters are offered with their own form (address, API key, optional view-only account, site), built from the adapter's manifest. In English and German.
- The physical topology takes clients and devices from a device-family adapter with the same rank as the switch controller, merged with manual entries, LLDP and the address table.
- Demo mode shows a sample controller configuration in the Firewall tab.

### Changed
- The registry of built-in families collects the family packages shipped in its own folder; nothing else can be loaded (still no plugin mechanism).
- Zone verdicts derived from rules ignore rules with a connection-state filter or a schedule, which never decide a whole zone pair.
- The generic switch controller source and the adapters share one mapping of client and device lists to topology observations.

### Security
- A read adapter only sends `GET` requests to listed endpoints, plus the sign-in and sign-out of a view-only account, through one allow-listed code path. It refuses an account whose role on the site can change settings, caps sign-ins (six per hour per controller and account) and pauses for 15 minutes after a refused sign-in. Wireless passphrases, pre-shared keys and RADIUS settings are never copied; every write capability a read adapter might report is stripped by the app.

## [1.4.1] – 2026-11-15

### Added
- Setting **Settings → Appearance → Traffic unit**: show every traffic rate in bytes per second (kB/s, MB/s) or in bits per second (kbit/s, Mbit/s, Gbit/s), including the internet and router cards and the component details. Available in English and German; the default stays bytes per second.
- The switch controller form offers the existing *Login style* option (Automatic, Console, Classic).

### Changed
- Clients behind an access point whose link type no source knows are now shown as wireless (dashed) instead of "Unknown" drawn as a cable. A link type reported by a source, and every manual entry, keeps its value; switches and routers are not assumed to be wireless.

### Fixed
- Switch controller: a self-hosted controller that answers the console sign-in with HTTP 401 is no longer reported as "Credentials were rejected". With automatic login style the classic sign-in is tried next, and the credentials count as rejected only when both ways refuse. A forced style never falls back.
- Documentation: the switch controller is added under **Settings → Connections**, not "Integrations".

## [1.4.0] – 2026-11-15

### Added
- Foundation for device-family adapters (no vendor adapter yet): a fixed registry of built-in families, each with a read half for the web app and a write half for the executor that share one translation module. Described in [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md); supported families are listed in [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md).
- Capability lists: every adapter declares what it can read and which changes it may make (stage B, or B* with its own confirmation); the executor's gate refuses everything else, and the firewall tab only shows controls the connected controller supports. `GET /api/integrations` also lists the families with their capabilities.
- Neutral configuration model version 2: network equipment, switch ports, firewall policies, wireless networks, virtualization guests and bridges, address reservations and port forwards, next to the version 1 parts, which keep their meaning.
- Plan steps version 2: client settings, networks, zones, policies (including order), switch ports, wireless networks, reservations, forwards and guests, each with exactly the fields it may change and its way back. Firmware, restarts, accounts, keys, remote access, VPN and WAN settings, port mirroring and factory resets are no step kind at all. Mass and structural changes stay unavailable.
- New lockout rules for the new kinds: uplink ports, built-in rules, the management network and objects Lanloom did not create are never changed or deleted.
- One send path per adapter with an allow-list below the adapter: read halves can only read; write halves name the exact body fields and allowed values of every request.
- Separate credentials: read-only accounts in the app (an account that reports it can write is refused where that is checkable), write credentials only in the executor's options file, which must be mode 0600, belong to the executor's user and not be a symbolic link. Secrets never appear in logs, exception texts or `repr()`.
- [CONTRIBUTING.md](CONTRIBUTING.md): ideas, bug reports and adapter requests are welcome as issues; pull requests are read but not merged, accepted ideas are re-implemented.

### Changed
- The executor loads only built-in adapters: `LANLOOM_EXECUTOR_ADAPTER` now takes a family id from the registry instead of a module path. There is no way to load adapter code from elsewhere.
- Plans keep the lowest version that can express them, so plans of moves only stay identical to earlier releases and an executor that has not been updated yet keeps taking them. A plan of a newer version is refused with a clear message instead of being half-understood; the executor logs when it is older than the app, and the executor dialog shows it.
- The executor's state report is checked against the neutral model (opaque ids, no hardware addresses as ids).
- The simulation is unchanged: same sample network, same preview, same plans.
- The setup wizard screenshots are new.

### Fixed
- Firewall editor: a change is reported as finished only once the executor is free again, so approving the next change (for example the undo) right afterwards no longer meets "another change is still running" on a busy machine.
- Setup wizard, networks step: the hint below "Add a network range" no longer overlaps the field label; it sits below the input field.

## [1.3.0] – 2026-11-15

### Added
- Physical topology in the Network view: which device hangs on which switch port, which clients use which access point, and which guests run on a virtualization host. Switches and access points get their own band below the router, guests their own zone next to their host. Cables are solid traces, wireless links dashed with a radio mark (band and network name at the device), guests dotted; the switch port number sits at the device end of the trace. Without topology data the view stays as before.
- Four read-only sources with a fixed order of precedence: a manual "connected via" entry on the component card, a switch controller, LLDP neighbours over SNMP, and the switch address table over SNMP. Within one source the more specific observation wins; agreeing sources fill in missing details, and links that would close a loop are skipped.
- Component card: a Connection section (connected via, port, link type, source and age, why a device was placed behind another one, which sources agree, what disagreeing sources report and the order of precedence), the devices on each port of a switch or access point, addresses that are not in the device list, and a "Connected via (manual)" editor with device, port and link type (cable, wireless, virtual).
- New integration "Switch controller": signs in with a local view-only account and reads the client and device lists every minute (two common API styles, detected automatically, optional self-signed certificate). One code path makes every request and refuses anything but the sign-in and the two lists; a static test checks this. The password is stored encrypted.
- The SNMP integration also reads LLDP neighbours (LLDP-MIB, with management addresses and capabilities) and the forwarding database (Q-BRIDGE-MIB, BRIDGE-MIB fallback, bridge port to interface name) about once a minute. Agents without these tables contribute nothing and the counters keep working.
- Shared switch ports are read sensibly: devices behind exactly one switch or access point (or behind a device set by hand) hang below it; virtual network cards next to exactly one ordinary device become guests of that host; a port with very many addresses and no switch is treated as a trunk and not assigned from the address table.
- This host's measured traffic travels along the physical links in the Network view (up to the switch and down to the peer, or up to the router for internet traffic).
- `GET /api/topology` (signed in) returns the resolved links for bug reports.
- The demo network has a switch, two access points (one with a wireless uplink) with wireless clients, a virtualization host with two guests and one manual entry that overrides the controller.
- Documentation: [docs/TOPOLOGY.md](docs/TOPOLOGY.md) (sources, view-only account, LLDP and SNMP, shared ports, troubleshooting).

### Changed
- Screenshots of the map, the Network view and the component card are new.

## [1.2.2] – 2026-11-14

### Changed
- Internal quality gate only, no behaviour change: the check for third-party product and vendor names now also accepts an optional private list kept outside the repository, uses word boundaries and ignores case, adds roughly seventy more common home-network, hosting and database names, treats package names in requirements files as technical identifiers, and has its own self-tests that run before the leak check. A full run over every tracked file, interface text in all languages, file names and screenshots found nothing to reword.

## [1.2.1] – 2026-11-11

### Changed
- The demo data uses a neutral UPnP device-type namespace for its sample access points, and a scrubber test fixture uses a generic printer name. No behaviour changes.
- Internal quality gate: the check for third-party names now covers every tracked file (documentation, interface texts in all languages, comments, tests, file names) against a much longer list, and exceptions need an individual written justification.

## [1.2.0] – 2026-11-10

### Added
- Firewall editor: a new Firewall tab shows zones, networks and devices, and what each zone may reach. In Change mode a device can be dragged to another network, or tapped (keyboard: Enter) to choose "Move to…", which is also the way on a phone. Moves collect in a draft that is kept on the server for 24 hours and can be taken back one by one.
- Plain-language preview: what changes (new address), what the device may do afterwards and what it may no longer do, and what to watch out for (wireless outage while access points are reconfigured, private hardware addresses, lost printer and speaker discovery, things that use the device by its address, your own device, quiet hours). Blocked moves are named with the reason.
- Simulation mode as the default: changes run through the real executor pipeline (checks, backup, change, watch, rollback) against a built-in sample network and write nothing anywhere. The sample can be reset. Recent changes are listed and can be undone for 24 hours.
- Optional executor service (`python -m lanloom.executor`, compose profile `executor`) with a generic controller adapter interface. Plans name only opaque ids, are canonical JSON and are approved with a passkey signature over their SHA-256 hash; the executor verifies the signature against keys only it holds, checks expiry, nonce and a fresh controller state, refuses more than 10 objects and moves that could lock you out, backs up every touched object, watches afterwards and rolls back on its own, also after a crash. Real writes stay off until the operator provides an adapter, sets an arming phrase and creates an arming file by hand. Documentation with warnings: [docs/FIREWALL-EDITOR.md](docs/FIREWALL-EDITOR.md).
- Tests for the gate, the signature checks, backup, partial and full rollback, crash recovery, link attacks on the backup and the complete signed path from the browser API to the executor, all against in-memory stand-ins.

### Changed
- The navigation has a fifth tab, Firewall. Screenshots are new.
- The container image prepares `/state` for the optional executor.

## [1.1.2] – 2026-11-05

### Fixed
- End marks and port marks no longer cover zone titles. A host can report areas to keep clear (`host.keepClear(rect)`); marks avoid them when placed, and a highlighted port mark only falls back onto a title while it is hovered.
- Long mark labels are shortened at a word boundary (space, middle dot, hyphen, comma) instead of in the middle of a word. If no whole word fits, the mark shows the count. The tooltip keeps the full text.

## [1.1.1] – 2026-11-04

### Fixed
- Dragging the mouse across the board or double-clicking a tile no longer selects the labels of the tiles. Text in the details panel, dialogs and forms stays selectable.

## [1.1.0] – 2026-11-03

### Added
- Bundled traces: traces that end at the same component and port share one trunk there, and their moving dots add up on it. Ports that differ stay separate.
- End marks: where a trace leaves the board towards a peer outside the local network, a label names the peer (or "3 sources" with a drop-down list and shares). When the board scrolls, marks at the top and bottom edge point to components outside the view.
- Port marks: the destination port or protocol at the end of a live trace (from observed connections, otherwise from the scan). Unknown ports are left out.
- The board engine is now a documented core with versioned interfaces (`core-manifest.json`, [docs/ARCHITECTURE-CORE.md](docs/ARCHITECTURE-CORE.md)): router, bundled traces, end marks and port marks take everything from a host object, texts from a translation callback and colours from `--ll-*` custom properties.
- `LANLOOM_TRUSTED_PROXIES`: addresses or networks of your reverse proxies. Only these may set `X-Forwarded-For`, `X-Real-IP` and `X-Forwarded-Proto`, and the sign-in rate limit then counts the real client. A new "Behind a reverse proxy" section in the installation guide explains the setup.
- Free text found on the network (page titles, server headers, discovery names and fields) no longer carries passwords from URLs or long access tokens; they are shown as "[hidden]".
- New tests prove the read-only promise from the source code, check that every route needs a session unless it is explicitly public, and check that demo data and fixtures hold no secrets.
- A hang guard for the test suite and job timeouts in CI.

### Changed
- The trace router uses the tuned costs of the newer engine: fewer bends, fewer crossings, buses that stay together. Routes are cached under a new key, so the board is routed once again after the update.
- The update check reads the list of releases and offers the highest stable version. A later bug-fix release for an older line no longer hides a newer version.
- After a failed update check, the next try comes after 15 minutes instead of 6 hours.
- The updater only trusts a candidate image whose self-test exits 0 and reports "selftest: ok" with the requested version.
- IPv6 clients are rate limited per /64.

### Fixed
- Two update requests at nearly the same time (double click, second tab) could fail with a server error. Now one is accepted, and the other is refused as "busy" while a request waits or an update runs.
- A repeated request after a successful update showed "failed: already current". Refusals now leave the finished status in place or show a notice instead of an error.
- The update dialog could stop early because it read the status of an earlier run.
- Behind a reverse proxy, one person typing wrong passwords locked everybody out. Flooding the rate limiter with many addresses could reset an active lock-out.
- A forwarded protocol header from any client could mark the session cookie `Secure`.
- The trial start of an update candidate could be made to scan the network. It now only answers the health check.
- SNMP counter jumps larger than the link speed allows are discarded instead of showing up as traffic bursts.

## [1.0.0] – 2026-11-01

First public release.

### Added
- Circuit-board map of the local network: components in zones, traces routed orthogonally and at 45° with buses and vias.
- Two views: Map (overview by kind) and Network (gateway plus one zone per subnet).
- Moving dots for measured bytes with byte conservation and an automatically chosen quantum (powers of two, default 1 dot ≈ 64 KiB); unmeasured traces are dashed.
- Live grade per source and component: realtime, near, periodic, sluggish, interrupted, unknown.
- Gentle scan (neighbour table, mDNS/DNS-SD, SSDP, TCP connect to 26 well-known ports, HTTP(S) title and header) and consent-gated deep scan (about 218 ports), both rate-limited and private-ranges only.
- Presence check every 2 minutes and automatic gentle rescan (default every 6 hours).
- Deterministic device classifier with confidence levels (sure, probable, unknown) and reasons.
- Component card with classification, open ports, announcements, recent traffic chart, rename, re-type and hide.
- Device list with search; light, dark and auto theme; phone layout with bottom tabs; English and German UI.
- Setup wizard: account, networks, scan, review, connect, done.
- Optional read-only integrations: home-automation hub (WebSocket API), MQTT broker, router or switch (SNMP v2c and v3). Credentials are encrypted at rest.
- Live byte counters for this host's TCP flows via kernel socket diagnostics.
- Mandatory sign-in with one-time setup code, argon2id passwords, optional passkeys, session cookies, login rate limiting, cross-site request protection and a strict content security policy.
- Optional one-click updater sidecar with self-test, trial start, database backup, previous-image tag, health check and automatic rollback; optional update check that can be disabled.
- One-line installer, compose file, multi-architecture images (amd64, arm64) and a built-in demo mode with a fictional network.
