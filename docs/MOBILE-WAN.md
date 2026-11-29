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

## Privacy

- **Cell identity, tracking area, physical cell id and channel number** reveal where a router stands. They are in the answer for administrators only; everyone else sees technology, bands, bandwidth and signal.
- No adapter reads text messages, the SIM's phone number, subscriber or equipment identities, or the device's settings; each allow-list names its few read pages and a test proves that nothing else can be sent.
- The change list is kept in memory; a restart starts it fresh. Nothing is written to disk, and no cell, map or tower data is shipped with Lanloom.

## Adding a device class

An adapter is a family package (`lanloom/integrations/<family>/`) with `model.py` (pure translation into record parts), `read.py` (a subclass of `MobileReader` with its allow-list, sign-in and `collect()`) and a guide in `docs/integrations/`. Everything else (polling, pause after a refused sign-in, connection test, the event the core books, cell-change tracking) comes from `lanloom/integrations/_mobile/`. See [CONTRIBUTING.md](../CONTRIBUTING.md) for adapter requests.
