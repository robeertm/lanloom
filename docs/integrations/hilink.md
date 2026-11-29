# HiLink-style XML API (local API): read adapter

## Overview

Lanloom reads a mobile router or stick whose web interface answers small XML pages in the "HiLink" style, the kind that many LTE and 5G sticks and pocket routers share. It shows what the radio link looks like: the technology (2G to 5G), the serving cell, the band and its bandwidth, the signal quality, the network name, whether the link is up, the traffic counters and the model and firmware names. Changes of the serving cell, band or technology are listed on the card, so a link that jumps between cells is visible. Nothing is changed on the device from Lanloom.

The adapter asks a handful of small pages and sends no request that could change something: the allow-list of the adapter holds those pages and, for devices that want it, the sign-in, and nothing else. A request outside that list is refused before it leaves Lanloom.

## Setup

1. Find the address of the device's web interface (usually printed on the device or its quick-start card) and make sure the Lanloom host can reach it.
2. Many sticks show their status without any sign-in. In that case leave user name and password empty.
3. If the device asks for a sign-in, use an account that may view the status (the factory administrator account is often the only one; change its password first). Enter the password in Lanloom; the user name is `admin` when left empty.

Then in Lanloom: **Settings → Connections → + HiLink-style XML API (local API)**, or accept the suggestion of the setup assistant.

| field | meaning |
|---|---|
| Address | `http://<host>` (or `https://<host>` when the web interface uses TLS; a port after the host if it is not 80/443) |
| User name | optional; `admin` when empty. Only used when the device asks for a sign-in |
| Password | optional; stored encrypted, never shown again. Empty for a device that needs no sign-in |
| Accept a self-signed certificate | needed for the device's own certificate (`https://`) |

## What Lanloom reads and never reads

One code path sends requests, through an allow-list that is checked before anything leaves the app:

* `GET` of `/api/webserver/SesTokInfo` (a session and a request token), `/api/device/signal`, `/api/monitoring/status`, `/api/net/current-plmn`, `/api/monitoring/traffic-statistics` and `/api/device/information`, and
* one `POST` to `/api/user/login` with exactly the three fields of the device's own sign-in page. The password is sent the way that page sends it (a salted hash, never in the clear). Lanloom builds the small document itself; the adapter cannot hand over anything else.

From these pages Lanloom keeps: technology, connection state, signal levels, band, bandwidth, serving cell and tracking area, physical cell id, network name and code, traffic counters, model and firmware version. From the device information page it takes the model name and the firmware version only.

Never read and never kept: text messages (their paths cannot be reached), the SIM's phone number and its subscriber and card identities, the device's equipment identity and serial number, settings, the device's own passwords. Cell identity, tracking area, physical cell id and channel number locate a router; the card shows them to an administrator only.

One reading every minute. After a refused sign-in Lanloom waits 15 minutes before it tries again, so a wrong password cannot lock the account.

## Limits

* The protocol is implemented after its documentation and the answers such devices are known to give; it has not been verified against every firmware. Devices differ in which fields they fill in; a figure the device does not tell is shown as unknown, never as a made-up number.
* Only the serving carrier and, where the device reports one, the 5G anchor are shown; the device's signal page does not list further aggregated carriers.
* The network type is read from the device's own number; a number Lanloom does not know falls back to the radio status text, and the technology stays empty when that does not tell either.
* Devices that need a different sign-in scheme than the one named above are reported as a refused sign-in; a device without any sign-in works with an empty password.
* One modem per device.

Tested versions are listed in [COMPATIBILITY.md](../COMPATIBILITY.md).

## Troubleshooting

The reasons shared by all device-family adapters are explained in [TROUBLESHOOTING.md](../TROUBLESHOOTING.md).

Product names are used only to identify compatible products. No affiliation or endorsement: Lanloom is not affiliated with, endorsed or sponsored by their owners; all trademarks belong to their owners.
