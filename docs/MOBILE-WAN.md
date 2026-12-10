# Mobile-WAN adapters (cellular/1)

Routers and modems with a mobile connection tell what they are connected to in very different ways. Lanloom reads four device classes **read only** and turns what they tell into one shared record, `cellular/1`. The control room's mobile-router card, the reserve-line logic and later views read only that record, never a vendor's own format.

| Device class | How it is read | Guide |
|---|---|---|
| fixed-wireless 5G/LTE router | the data layer of its web interface | [COMPATIBILITY.md](COMPATIBILITY.md#device-family-adapters) lists the guide |
| router with a modem manager | ubus, one status script you install on the router | listed there too |
| industrial mobile router | REST API | listed there too |
| mobile stick or router with an XML web interface | XML API | listed there too |

The adapters are ordinary device families ([INTEGRATIONS.md](INTEGRATIONS.md)): they appear in *Settings -> Connections* and in the setup assistant's suggestions under the class *Mobile modem router*. Product names are used only to identify compatible products and stand in the compatibility list and the guides.

## The record

One record per modem. Every key is always there; a figure the device does not tell is `null` (never an invented number), lists are empty.

| Key | Content |
|---|---|
| `schema` | `cellular/1` |
| `id`, `name` | opaque stable id, text (no serial number, no hardware address) |
| `state` | `connected`, `registered`, `searching`, `disconnected` or `unknown` |
| `tech`, `roaming` | `LTE`, `5G NSA`, `5G SA`, `3G`, `2G`; roaming or not |
| `operator` | `name`, `mcc`, `mnc`, `plmn` |
| `cell` | serving cell: `eci`, `enb`, `sector`, `tac`, `pci`, `earfcn`, `band`, `bw_dl_mhz`, `bw_ul_mhz` |
| `signal` | `rsrp`, `rsrq`, `sinr`, `rssi` (dBm / dB), `cqi` (0 to 15) |
| `carriers` | aggregated carriers: `role` (`PCC`, `SCC`, `NR`), `band`, `earfcn`, `pci`, signal figures, bandwidth |
| `nr` | the 5G anchor of a non-standalone link (band, channel, physical cell id, signal, bandwidth) |
| `traffic` | `rx_bytes`, `tx_bytes`, `rx_bps`, `tx_bps`, `uptime_s` |
| `device` | `model`, `firmware` |
| `changes` | cell, band, technology, carrier and state changes since Lanloom started (kept in memory only, at most 50) |

`eci` is the 28-bit LTE cell identity: base station `enb = eci >> 8`, sector `eci & 255`. Placeholders (`-128`, `0` for a missing index) and values outside a real range are cleaned to `null`.

## The cellular card

The record is shown by the control room (under the mobile-router card) and by the card of the device the modem is read from (`GET /api/cellular?device=<id>`; the section removes itself when the device has no modem). It has four parts:

- **Carriers.** The primary carrier, the secondary carriers of the aggregation and the 5G anchor of a non-standalone link, each with band, bandwidth, physical cell id, channel and the grade of its worst measure (one threshold table, as for the router card). A word stands next to every colour.
- **Plot of the signal level.** Signal strength, quality or interference ratio over the last hours, one measure at a time, with the thresholds as bands and the cell changes marked on the line. A gap in the readings is drawn as a gap. The line is kept in memory only (at most twelve hours, one reading every twenty seconds at most).
- **Change timeline.** The cell, band, technology, carrier and state changes of the record, newest first.
- **Sketch relative to the router.** North up, the router in the middle, the serving base station at its bearing (and distance when known), earlier stations dimmer. Administrators only, and only for stations whose bearing was typed in (`PUT /api/cellular/mast {id, bearing, distance_m?}`), or whose coordinates were typed in together with the router's (`{id, router:{lat,lon}, mast:{lat,lon}}`): the server computes bearing and distance, stores only these two numbers (setting `cellular_masts`, at most 24 stations, keyed by base station or by physical cell id and band) and forgets the coordinates. Without an entry the card shows no position at all.

## The map (optional)

Under the sketch, administrators find a collapsed part **Map**. It is opt-in and does nothing until you bring something of your own. Lanloom ships **no map data and no cell data**, and the page loads nothing from a map service (the content security policy keeps `connect-src 'self'`). The map library, the tile reader, the fonts and the symbols are files of Lanloom itself (`lanloom/web/vendor/`, licences in [THIRD-PARTY-NOTICES.md](../THIRD-PARTY-NOTICES.md)); they are fetched by the browser only when the part is opened.

| You bring | What you get |
|---|---|
| nothing | the part explains the two options below; the sketch keeps working |
| a **tile file** | a base map under the markers |
| a **cell list** | the serving mast, the masts around it and the range of the serving mast, on a plain background or on your tile file |
| both | the full picture; the router is drawn at the bearing and distance you entered for the mast |

**Tile file.** A vector base map in the PMTiles format (version 3) with the layer scheme of the Protomaps basemap (any regional extract works). Upload it in the part (the upload is checked: header, tile type, size; at most 4096 MB, `LANLOOM_CELLMAP_MAX_MB` changes the cap) or, better for large files, put it into the data folder as `cellmap/tiles.pmtiles`. The browser reads it in small pieces with HTTP range requests from Lanloom itself (`GET /api/cellmap/tiles.pmtiles`, administrators only). The attribution text on the map is the one the file carries in its own metadata, shown as plain text; the map never shows a text you did not supply except the notice about the cell data.

**Cell list.** A local copy of the public cell database of one country, which gives the positions of base stations. Two ways, both administrators only:

1. Put the provider's CSV files (plain or gzip, columns `radio, mcc, net, area, cell, unit, lon, lat, range, samples, …`) into `cellmap/cells/` in the data folder and press *Import files*. Lanloom reads them into a local SQLite file (`cellmap/cells.sqlite`); nothing leaves the host.
2. Store **your own token** of the provider (*Save token*; encrypted at rest like every secret of Lanloom, never shown again, never in an audit line) and press *Download country list* with the three-digit country code (MCC). This is the **only connection the feature can make**: one HTTPS download of one file from the provider's host, size capped, no redirect to anywhere else, and only on that button. The provider's own daily limits apply. Lanloom has no token of its own and uses none for you.

*Remove cell list* deletes the SQLite file and the CSV files. Positions come from the list only: the serving cell is found by its cell identity (or by its base station for LTE), the masts around it within about six kilometres are grouped per base station. A serving cell that is not in the list gives no picture (the part says so).

**Licences, always visible.** Beside every map that shows cell positions the part names the data and its licence: *Cell positions: OpenCelliD, CC BY-SA 4.0*; the line also carries the attribution text of your tile file (extracts of community-mapped data are usually under the Open Database License and require it). Cell data under a share-alike licence never enters this repository or the image, and Lanloom does not redistribute what you download.

**The router's place.** Lanloom still stores no coordinates. When a mast has been placed with a bearing (and a distance) in the sketch, the map draws the router at that bearing and distance from the mast's listed position - an estimate, labelled as one, computed for the answer and not kept.

### Sectors, carriers on masts, best mast, hints

**Sectors (an estimate).** Every LTE mast in the cell list is drawn with one wedge per direction its cells point to: the direction is the bearing from the mast to the mean of the sector's cells (cells closer than 40 m to the mast carry no direction; cells whose bearings lie within 35 degrees of each other make one wedge, so all bands of one sector share it), the opening follows the number of wedges (three: 120 degrees, four or more: 90, otherwise 65), the reach is the largest listed range of the sector's cells and at least 1.5 times the farthest cell, capped to 250 m - 6 km. Every wedge says how sure it is: **confirmed** (at least two cells of the sector point the same way and have five measurements each), **estimated** (anything less) or **set by hand**. The serving sector is drawn stronger; estimated wedges have a dashed edge, so colour is never the only sign. The physical cell id (`unit` column of the cell list) is kept per cell; a list imported before this feature has none, draws masts and wedges all the same and assigns no carriers until it is imported again.

**Router in the wedge.** Only when a bearing is entered for the serving mast (the sketch), the part says whether the router lies *inside*, *at the edge of* (up to 15 degrees beyond the half opening) or *outside* the serving wedge, with the angle from its centre line. Without a bearing there is no statement.

**Carriers on masts.** Every carrier of carrier aggregation and the 5G anchor is looked up by its physical cell id: a cell of the serving mast with that id means *same mast* (**sure** when exactly one sector has it, otherwise **likely**); otherwise masts within the reach plausible for the band (low bands carry further than high ones; 12 / 8 / 4 km) with a cell of that id give *another mast* (**likely** when only one sector qualifies, **possible** when several do, the nearest first). A 5G anchor is looked up among 5G cells only. A carrier of another mast is joined to the router (or the serving mast when no bearing is entered) by a dotted line. A carrier without a hit says so; nothing is guessed.

**Corrections (administrators).** *Corrections* under the map lets you overrule a mast's position or one sector's direction (and opening) by hand. A value set by hand is marked, is never overwritten by a new import and is kept in the setting `cellmap_overrides` (the mast's coordinates, never the router's). The audit line says that a correction was made and of which kind, never the position. Wedges are worked out again from a moved mast.

**Masts over time and the best mast.** For administrators the cellular card gets a strip per mast on the plot's time axis, one line style per mast in the signal plot (colour and dash), and per mast: measuring time, median SINR, median ping (from the line's probe, where the device reports a line) and median throughput **under load** (readings above 50 kbit/s only; idle time says nothing). The **best mast** is named only when at least two masts have 30 minutes of measuring time each, by the highest median SINR. Everything lives in memory; a restart starts empty. A hole in the line is no measuring time.

**No silent empty box.** While the map library loads, the area says *Map is loading ...*. When tiles of your tile file cannot be loaded, a note appears above the map; masts and wedges stay on the plain background. Without WebGL 2, or when the library cannot be started, the same masts, wedges, router and carrier lines are shown as a sketch (north up).

**My phone (optional, off by default).** A switch in *Corrections* adds a button *Open My phone* (administrators only, secure page only) that opens the page `cellphone.html`, the only page whose permissions policy allows `geolocation` (everywhere else it stays `geolocation=()`). On a press of its button the browser is asked for the place of the device once; the place goes in one request (at most 2 KB, `POST /api/cellmap/phone`) to a route that computes the masts around it and the probable sector as an **estimate** (the nearest mast whose wedge points at the place; with a cell identity from the phone's field test it names that mast and sector) and forgets it. The answer is `no-store` and does not repeat the place; the route writes no audit line and no log line, and nothing is stored (tests check the data folder, the settings, the audit log and the log).

**Sample network.** The demo shows invented positions at an invented place in open water, on a plain background (no tile file ships). The sample is generated in code; no real cell, place or coordinate of any network is in the repository.

## Privacy

- **Cell identity, tracking area, physical cell id and channel number** reveal where a router stands. They are in the answer for administrators only; everyone else sees technology, bands, bandwidth and signal.
- No adapter reads text messages, the SIM's phone number, subscriber or equipment identities, or the device's settings; each allow-list names its few read pages and a test proves that nothing else can be sent.
- The signal line and the change list are kept in memory; a restart starts it fresh. Nothing is written to disk, and no cell, map or tower data is shipped with Lanloom. A position exists only as a bearing and a distance an administrator typed in; typed coordinates are never stored or logged.
- The optional map ([above](#the-map-optional)) is the exception that you switch on yourself: the tile file and the cell list you supply sit in the data folder, readable by administrators only (every route refuses everybody else). The router's own place is never stored, only drawn from the mast's listed place and the bearing and distance you entered.

## Adding a device class

An adapter is a family package (`lanloom/integrations/<family>/`) with `model.py` (pure translation into record parts), `read.py` (a subclass of `MobileReader` with its allow-list, sign-in and `collect()`) and a guide in `docs/integrations/`. Everything else (polling, pause after a refused sign-in, connection test, the event the core books, cell-change tracking) comes from `lanloom/integrations/_mobile/`. See [CONTRIBUTING.md](../CONTRIBUTING.md) for adapter requests.
