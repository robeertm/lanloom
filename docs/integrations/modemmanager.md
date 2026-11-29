# OpenWrt with ModemManager (local API): read adapter

Lanloom shows the cellular link of an OpenWrt router whose modem is managed by ModemManager: the technology (LTE, 5G non-standalone, 5G standalone), the operator, the serving cell, the bands and the signal figures, with a short list of cell and band changes. It is **read only**: Lanloom never changes a setting, never sends a command to the modem and never touches the router's configuration.

## Overview

The adapter talks to the router's ubus JSON-RPC endpoint (`POST /ubus`, served by `uhttpd` and `rpcd`, the same endpoint the web interface uses) with a **login made only for Lanloom**. The login may run exactly one program: a small status script that you put on the router yourself (below). Lanloom does not ship the script and sends no other command. The script prints one JSON document with what `mmcli` tells about the modem, and Lanloom translates it into the shared cellular record that the control-room card and the topology read.

Why a script and not the modem's own calls: ModemManager's information is only available through its command line tool (`mmcli`) or its bus, neither of which the ubus endpoint exposes. A script of a few lines, run through the one allowed `file exec`, keeps the access list of the login as narrow as it can be.

## Account and setup

### 1. The status script

Create `/usr/bin/lanloom-modem` and make it executable (`chmod 755`). It prints the document `{"info": ..., "signal": ..., "location": ...}` for the first modem:

```sh
#!/bin/sh
# Prints what ModemManager tells about the first modem as one JSON document (read only).
M=$(mmcli -L -J 2>/dev/null | jsonfilter -e '@["modem-list"][0]' | sed 's|.*/||')
[ -n "$M" ] || exit 1
INFO=$(mmcli -m "$M" -J 2>/dev/null) || exit 1
SIGNAL=$(mmcli -m "$M" --signal-get -J 2>/dev/null); [ -n "$SIGNAL" ] || SIGNAL=null
LOCATION=$(mmcli -m "$M" --location-get -J 2>/dev/null); [ -n "$LOCATION" ] || LOCATION=null
printf '{"info":%s,"signal":%s,"location":%s}\n' "$INFO" "$SIGNAL" "$LOCATION"
```

`jsonfilter` is part of a standard OpenWrt image; `mmcli` comes with the `modemmanager` package. The signal figures and the cell location only appear after you have switched them on once on the router (these two commands are yours, Lanloom does not send them):

```sh
mmcli -m 0 --signal-setup=30        # let the modem refresh its signal figures every 30 seconds
mmcli -m 0 --location-enable-3gpp   # tell the cell identity and tracking area
```

Without them the document still works; the signal and cell figures stay unknown.

### 2. The login

The router grants rights per access list in `/usr/share/rpcd/acl.d/`. Create `/usr/share/rpcd/acl.d/lanloom-modem.json`, which allows running that one program and nothing else:

```json
{"lanloom-modem": {"description": "Lanloom: run the modem status script",
  "read": {"ubus": {"file": ["exec"]},
           "file": {"/usr/bin/lanloom-modem": ["exec"]}}}}
```

Then add the login to `/etc/config/rpcd`:

```
config login
	option username 'lanloom'
	option password '$1$...'
	list read 'lanloom-modem'
```

Create the password hash with `uhttpd -m 'your-password'` and paste its output as `password`. Apply with `/etc/init.d/rpcd restart`. Lanloom refuses a login whose access list allows more than this (any other program, any file or configuration access) when the connection asks for the scope of the account.

Then in Lanloom: **Settings -> Connections -> + OpenWrt with ModemManager (local API)**.

### Settings

| field | meaning |
|---|---|
| Address | `https://<router>` (add the port if the web interface does not run on 443) |
| User name | the login from `/etc/config/rpcd` |
| Password | its password; stored encrypted, never shown again |
| Accept a self-signed certificate | needed unless the router has a certificate your system trusts |

## What Lanloom reads

Exactly two kinds of call go through the transport's allow-list, checked before anything leaves the app (`lanloom/integrations/modemmanager/read.py`, `READ_CALLS`): the sign-in (`session login`), and `file exec` of `/usr/bin/lanloom-modem` with an **empty** argument list. Any other program, any argument, any other object or method is refused before a byte is sent.

From the script's document Lanloom reads only these fields:

- the modem state, the access technologies (`lte`, `5gnr`), the current bands, the model and the firmware revision;
- the 3GPP operator name and code and the registration state (home or roaming);
- the signal figures for LTE and 5G: RSRP, RSRQ, RSSI and SNR (shown as SINR);
- the 3GPP cell location: cell identity and tracking area (written as hexadecimal text), mobile country and network code.

How the technology is told: LTE and 5G together is *5G NSA* (non-standalone), 5G alone is *5G SA*, LTE alone is *LTE*; older technologies are shown as 3G or 2G. The first band is the primary carrier, the others secondary carriers; a 5G band next to LTE bands is the 5G anchor.

**Never read, kept or shown:** the equipment identity (IMEI), the subscriber identity (IMSI), SIM card identifiers, phone numbers, text messages, device identifiers, and everything else the `mmcli` output contains. Lanloom picks the fields it names and ignores the rest of the document. Note that the identities are part of the raw `mmcli` output, so they travel from the router to Lanloom inside the reply (they are never read or stored there): use HTTPS for the connection.

## Limits

- **One modem per connection.** The script reports the first modem; a router with several modems needs one connection per script (a second script and login).
- `current-bands` is what the modem reports as in use. Depending on the modem and its driver this can be the set of bands the modem is allowed to use rather than the carriers it is serving, so the list of bands is only as exact as that report. The first band is taken as the primary carrier.
- ModemManager gives no physical cell id, channel number, bandwidth or traffic counters, so these stay unknown. The overall quality percentage is not used.
- For 5G standalone the cell identity is wider than the LTE one and is not shown.
- Figures a modem does not tell (written as `--`) are shown as unknown, never as a number.
- One poll every minute; at most four sign-ins an hour. A session lasts 15 minutes and is reused. A refused sign-in (or a login that may not run the script) pauses the connection for 15 minutes, so a wrong setting does not flood the router's log.
- The cell and band changes are kept in memory only; a restart starts a new list.

## Troubleshooting

- **"The sign-in was refused" / paused:** user name or password differ from `/etc/config/rpcd`, or the login has no `read` entry. Fix the setting; the connection tries again after the pause of 15 minutes.
- **"Not allowed to run the script":** the access list does not name `file exec` and the exact path `/usr/bin/lanloom-modem`, or `rpcd` was not restarted after you created it.
- **"Reply is not understood" with a working login:** the script is missing, not executable, prints no JSON, or finds no modem (`mmcli -L` on the router must list one). Run `/usr/bin/lanloom-modem` by hand on the router: it must print one line that starts with `{"info":`.
- **Level or cell figures stay empty:** switch the signal refresh and the 3GPP location on once (see above); some modems do not report either.
- **The address is not reachable / certificate error:** check the address and port, and tick *Accept a self-signed certificate* if the router uses its own certificate. See [Troubleshooting](../TROUBLESHOOTING.md) for the reasons every adapter shares.

Product names are used only to identify compatible products. No affiliation or endorsement: Lanloom is not affiliated with, endorsed or sponsored by their owners; all trademarks belong to their owners.
