# Zyxel FWA (local API): read adapter

Lanloom shows the cellular link of a Zyxel fixed-wireless 5G/LTE router: technology (LTE, 5G non-standalone, 5G standalone), operator, serving cell, aggregated carriers, 5G anchor, signal figures, traffic counters and a short list of cell, band and carrier changes. It is **read only**: Lanloom changes no setting, sends no command and never reads text messages or SIM data.

Product names are used only to identify compatible products. No affiliation or endorsement.

## Overview

The adapter signs in to the router's web interface with a login of its own, keeps the session and asks three pages of the router's data layer (`cellwan_status`, `cardpage_status`, `Traffic_Status`), once a minute. The answers are translated into the shared record `cellular/1` ([MOBILE-WAN.md](../MOBILE-WAN.md)); the control room's mobile-router card and the night report read that record.

## Account and setup

1. In the router's web interface create a **second administrator-level account for Lanloom**, or use a user that may read the status pages. The router has no read-only role on its web interface: the account can in principle change settings. That is why Lanloom only ever sends the sign-in and the three page reads (a static test checks the allow-list) and never stores the password in clear text.
2. Use HTTPS. The password is sent Base64-coded, as the router's own sign-in page does; plain HTTP exposes it on the network.
3. In Lanloom: **Settings -> Connections -> + Zyxel FWA (local API)**. Enter the address (for example `https://192.0.2.1`), the user name and the password. Tick *Accept a self-signed certificate* if the router uses its own certificate.

### Settings

| Setting | Meaning |
|---|---|
| Address | `https://<router>`; the router's management address |
| User name / Password | the account made for Lanloom (the password is stored encrypted and never shown again) |
| Accept a self-signed certificate | for the router's own certificate; the connection is still encrypted |

## What Lanloom reads

- the cellular status page: technology, operator and network code, serving cell identity, tracking area, physical cell id, channel number and band with bandwidth, secondary carriers, the 5G anchor of a non-standalone link, signal levels (RSRP, RSRQ, SINR, RSSI) and the channel quality index;
- the home page status: model name, firmware version and the name of the cellular interface;
- the traffic counters of the cellular interface: bytes received and sent, time connected.

**Never read:** text messages, the SIM's subscriber and equipment identities, phone number, the router's settings, other accounts.

A level of `-128` and a quality index of `0` mean "not available" on this router and show as unknown, never as a number.

## Limits

- Cell identity, tracking area, physical cell id and channel number are shown to administrators only.
- A standalone 5G link has a 5G cell identity (36 bits); Lanloom does not split it into base station and sector, as that split is only valid for LTE.
- A non-standalone link shows the 5G anchor without a cell identity: the router does not tell one.
- Checked against the documented fields and a stand-in router in the adapter tests; not on every firmware release.

## Troubleshooting

See [TROUBLESHOOTING.md](../TROUBLESHOOTING.md#device-family-adapters) for the shared reasons. Specific to this family:

| Reason | Cause and fix |
|---|---|
| Account was rejected | user name or password wrong; the router may also lock an account after several failed sign-ins, wait and try again |
| Sign-in paused for a while | Lanloom stops for about 15 minutes after a refused sign-in so it cannot lock the router's account |
| Unexpected answer | the address is not a Zyxel cellular router, or its web interface is on another port |
| The device reports no modem | the router has no cellular module installed or answers another page layout; open an adapter request with the firmware version |
