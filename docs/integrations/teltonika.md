# Teltonika RutOS (local API): read adapter

Lanloom shows the cellular link of a Teltonika router: for every modem the state, technology, operator, serving cell, bands and signal figures, with a short list of cell and band changes. It is **read only**: Lanloom never changes a setting, never sends a command and never reads text messages.

> **What is verified.** No real router was available while this adapter was written. The field names follow the manufacturer's API documentation as far as it is known and are looked up under short lists of alternative names; the tests use invented sample values. The adapter is therefore checked against the documentation, **not against every firmware release**. Fields that a firmware names differently simply stay unknown (never a made-up number). If a figure is missing on your router, please report the model and firmware version.

## Overview

The adapter talks to the router's REST API over HTTPS (`/api/...`), signs in once with a **login made only for Lanloom**, reuses the token and asks for the modem status. A router with several modems gives one record per modem.

## Account and setup

1. In the router's web interface create a user for Lanloom (**System -> Administration -> Users**, or the user list of your firmware) with a long random password. Give it the most limited role that may read the modem status (a read-only or monitoring role where your firmware has one); Lanloom sends no change.
2. Make sure the API is reachable at the address you will enter (the web interface's HTTPS address; the REST API has to be enabled on your firmware).
3. In Lanloom: **Settings -> Connections -> + Teltonika RutOS (local API)**.

### Settings

| field | meaning |
|---|---|
| Address | `https://<router>` (add the port if the web interface does not run on 443) |
| User name | the user made for Lanloom |
| Password | its password; stored encrypted, never shown again |
| Accept a self-signed certificate | needed unless the router has a certificate your system trusts (a fresh router uses its own) |

## What Lanloom reads

Exactly these requests go through the transport's allow-list, checked before anything leaves the app (`lanloom/integrations/teltonika/read.py`): `POST /api/login` with the fields `username` and `password` and nothing else, then `GET /api/modems/status` and `GET /api/system/device/status`. No other path, no other method.

- **Modem status** (every poll): state, connection type (LTE, 5G non-standalone, 5G standalone, 3G, 2G), operator name, mobile country and network code, serving cell identity and tracking area, physical cell id, channel number, band, bandwidth, the signal figures RSRP, RSRQ, SINR, RSSI and CQI. Values may carry a unit (`-90 dBm`) and are read as numbers; placeholders (`N/A`, `-`) and impossible values are shown as unknown. Bandwidth and carrier aggregation entries are used only when the firmware reports them.
- **Device status** (about once an hour, optional): the router model and the firmware version. A router or login that does not offer this page (403 or 404) simply leaves it out.

**Never read, kept or shown:** the equipment identity (IMEI), the subscriber identity (IMSI), the SIM card number (ICCID), the SIM's phone number, text messages, serial numbers and hardware addresses. Some replies carry these; Lanloom picks the fields it names and ignores the rest.

How the cell identity is read: a number is taken as decimal, text with letters or a `0x` prefix as hexadecimal. A text that has only digits is therefore read as decimal; if your firmware writes the cell id or tracking area as hexadecimal digits without prefix, the shown number is wrong - report the model and firmware.

## Limits

- Checked against the documentation, not against every firmware (see above). Field names that differ show as unknown figures.
- One poll every minute. The token a sign-in returns is reused until the router refuses it (it runs out after a few minutes); then Lanloom signs in once more. At most 20 sign-ins an hour; a refused sign-in pauses the connection for 15 minutes, so a wrong password does not flood the router's log or lock the account.
- The router does not give traffic counters through this page; they stay unknown.
- For 5G standalone the cell identity is wider than the LTE one and is not shown.
- The cell and band changes are kept in memory only; a restart starts a new list.

## Troubleshooting

- **"The sign-in was refused" / paused:** user name or password are wrong, or the user may not use the API. Fix the setting; the connection tries again after the pause of 15 minutes.
- **"Not allowed to read the modem status":** the user's role does not include the modem status. Use a role that may read the modem pages.
- **"Reply is not understood":** the address is not the router's API (check the port), the API is switched off, or the firmware answers in a shape this adapter does not know. Open `https://<router>/api/modems/status` after signing in with a tool of your choice and compare; report the firmware version.
- **A figure is missing:** the firmware may name it differently or not report it (see the note at the top). Placeholders such as `N/A` are shown as unknown on purpose.
- **The address is not reachable / certificate error:** check the address and port, and tick *Accept a self-signed certificate* if the router uses its own certificate. See [Troubleshooting](../TROUBLESHOOTING.md) for the reasons every adapter shares.

Product names are used only to identify compatible products. No affiliation or endorsement: Lanloom is not affiliated with, endorsed or sponsored by their owners; all trademarks belong to their owners.
