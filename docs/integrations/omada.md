# Omada Network (local API): read adapter

Lanloom reads an Omada controller (a software controller or a hardware controller) over its **Open API** with an **application made only for Lanloom, whose role only views**. Nothing is ever changed on the controller from Lanloom in this release: the adapter can send exactly one `POST` (the exchange of the application's client ID and secret for an access token) and `GET` requests on the paths listed below. A request outside that list is refused before it leaves Lanloom - no change, no restart, no firmware action, no block or disconnect of a client.

What you get:

- **Devices of the site:** gateway, switches and access points with model, firmware, address, state (connected, waiting to be adopted, offline), uplink and how many clients each carries. They feed the network view (who hangs on which device and port) and the inventory. When the controller's device list names no uplink for a device (access points often come without one), Lanloom asks the access point for its own wired uplink (the switch and port its cable ends on); failing that, it takes the switch port that reports the device behind it in the port statistics or as its one LLDP neighbour. When the wired uplink names the switch but no port (some controller releases leave it out), the port comes from the LLDP neighbour on that switch, or else from the one linked port of that switch that nothing else explains (no wired client, no other device's uplink, no LLDP neighbour, the access point's speed) while the access point is the only device on that switch without a port; otherwise the cable is drawn without a port. The device list always wins when it names an uplink; a device seen behind two ports, a gateway, and two switches that each see the other are left alone rather than guessed.
- **Clients:** wired clients with the switch (or gateway) and port, wireless clients with the access point, wireless network and band; fixed addresses become fixed-address entries; blocked and guest clients are marked.
- **Live rate of each client:** the controller's *activity* value of a client (bytes per second, read with the same client list, no extra request) lights the tile of the client and every cable from the client up to the router, wireless links included - so a download on a wireless device shows on its line, on the access point's uplink and on the switch. *Activity* covers only the traffic toward the client, so it is the download; the upload is worked out from how much the client's *Upload* byte counter (`trafficUp`) grew between two readings, divided by the time between them (the counter's growth is averaged over up to three minutes, so a counter the controller refreshes only every other reading still gives the mean; right after a reconnect or a counter that starts over, one reading has no upload). It is a reading taken once a minute and spread over the time between two readings, so a short burst is smoothed and the picture trails by up to a minute. A cable that a switch port already counts exactly is left alone. A switch cannot tell apart the devices behind one of its ports, so the figures of a wired client are those of its port: they are used only when the client is the only wired client the controller lists on that port, and never for a guest of a virtual machine host (several guests share the host's port, and each would show the traffic of all of them). Traffic between two clients below the same switch stays inside it: a cable with several clients beneath it carries only what cannot have stayed among them, so a transfer from a wireless device to a wired one on the same switch lights the access point's uplink and the wired device's line, but not the switch's cable up to the router.
- **Switch ports:** link, speed, power over Ethernet, the port profile and its native network, the device behind the port, and which port is the uplink - for the front panels of the switch cards. Switches that are offline are not asked. When a switch's port statistics do not arrive, Lanloom reads the site-wide port overview instead (or the port counters, which carry the same port state): link, speed, power over Ethernet and LLDP neighbour of each port. When neither arrives, its ports still show from the port list: a port that a wired client, a device's uplink or an LLDP neighbour shows to be in use counts as up, the others read *Not reported* instead of *No link* - unless the same switch is also connected as **Router or switch (SNMP)**: then its interface table fills these ports (*Online* is link up, *Offline* is no link, matched by the interface name such as `gigabitEthernet 1/0/4`, at most two minutes old; the controller's own word always wins). The connection test tells how many switches sent their port state and, if not all did, the controller's reply (for example `HTTP 404` or an error code). Power over Ethernet shows only where the hardware has it: the site's list of ports that can deliver power (`poe-ports`, read with the full poll) decides for each switch it names, an empty list meaning no port has power; without it the PoE flag of the port (site-wide port overview) or of the switch (port statistics) decides. The stored PoE mode of a port alone is not taken as proof, because a switch without PoE carries that setting too. When the controller names no uplink port (it does so only for an uplink to a device it manages itself, not for a switch hanging off a router or firewall of another make), the front view marks the port the network view knows as the switch's own port of its cable upwards (*Own port* on the card).
- **Networks:** LAN networks and VLANs with address range, VLAN ID and whether the controller serves DHCP.
- **Wireless networks:** name, bands, security (open, personal, enterprise, per-user key), VLAN and whether the name is hidden or the network is a guest network.
- **Access rules** (gateway, switch and access point rules): shown in order with action and state, never written. The night report notices when one is added, removed, switched on or off, or acts differently.
- **Internet connections** of the gateway with their state.
- **Checks** in plain words: a device is not connected, an internet connection is down, a wireless network has no encryption (a guest network only as a note), access rules are switched off.
- **Night report:** the family contributes its own section (devices that went offline or came back, new or removed devices, firmware changes, wireless networks that appeared, vanished or changed, access rules that changed, and the checks above); it appears only when this connection exists.

Never kept: the passphrase and the per-user key settings of a wireless network, serial numbers, account data, the client secret. Lanloom never asks for the detail of a wireless network (the only reply that carries its passphrase); the list it reads does not contain one. Hardware addresses are only used to match devices in the topology; in the configuration view every object has an opaque id.

## Create an application for Lanloom

You need an Open API application with a role that only views, and its three values. The menu names below are those of controller 5.x; newer releases use similar names.

1. In the controller, open **Settings → Platform Integration → Open API** and choose **Add New App**.
2. Name it `Lanloom`, choose **Client Mode** (client credentials), and give it a **role that only views** for the site Lanloom should read (not an administrator). Save.
3. Copy the **Client ID** and the **Client Secret** (the eye icon shows the secret), and note the **Omada ID** shown with the application.
4. Make sure the computer Lanloom runs on can reach the controller's web port (`8043` on a software controller; hardware controllers use `443`).

Then in Lanloom: **Settings → Connections → + Omada Network (local API)**.

The Open API does not tell Lanloom the role of an application, so Lanloom cannot check it the way it does for families whose API reports it - the role in step 2 is what keeps the application read only on the controller. Lanloom's own side cannot send a change in any case.

## Settings

| field | meaning |
|---|---|
| Address | `https://<controller>:8043` (a software controller) or the address of the hardware controller |
| Controller ID (Omada ID) | optional: the controller announces it by itself; enter it only if the connection test says the ID is not known |
| Client ID | of the application from step 3 |
| Client secret | its secret; stored encrypted, never shown again |
| Site | the name of the site; empty = the primary site (or the only one) |
| Accept a self-signed certificate | needed unless the controller has a certificate your system trusts (a fresh installation uses its own) |
| Poll interval (seconds) | optional; how often devices and clients are read, 30 to 300 s, empty = 60 s. The devices report to the controller only about every 30 s, so a shorter time would bring nothing; 30 s cuts the worst-case delay of the picture from about 90 s to about 60 s, at the price of twice as many requests to the controller |

## What Lanloom sends

Exactly one code path sends requests, through an allow-list that is checked before anything leaves the app:

- `POST /openapi/authorize/token?grant_type=client_credentials` with exactly the controller ID, the client ID and the client secret. The access token comes back; it lives two hours, is kept in memory only, and is renewed shortly before it ends. At most 6 exchanges per hour; after a refused exchange Lanloom waits 15 minutes, so a wrong secret cannot lock anything.
- `GET /api/info` (no sign-in; announces the controller version and ID) and `GET` on the lists of devices, clients, LAN networks, LAN profiles, wireless networks of every wireless group, the three access rule lists, the gateway's internet connections, the port list, port state and LLDP neighbours of each switch, the site's list of ports that can deliver power, the site-wide port overview or port counters (only when a switch's port state is missing), and the wired uplink of each connected access point whose device row names no uplink. Nothing else can be sent - the paths are in `lanloom/integrations/omada/read.py` (`GET_PATHS`).

Cadence: every minute the devices and clients (or at the poll interval you set, 30 to 300 s), every five minutes everything. At most 24 switches, 24 access points and 2 gateways are asked per poll.

## Releases

| release | reads |
|---|---|
| Controller 5.x with the Open API (v1) | everything above; field names and codes checked against the published API specification, not yet against a running controller |
| Controller 6.x | expected to read the same; not checked yet |
| Controllers before the Open API | not supported (the adapter needs the application login) |

An area that a release does not have, or that the role may not read, is left out and the others still show; the capability list of the connection shows which. Tested versions are listed in [COMPATIBILITY.md](../COMPATIBILITY.md).

## Troubleshooting

| status | what to do |
|---|---|
| Account was rejected | client ID or secret wrong, or the application is not in *Client Mode*; Lanloom pauses for 15 minutes |
| The controller does not know this controller ID | copy the Omada ID shown with the application into *Controller ID* (or empty it, so the controller's own announcement is used) |
| Access denied for this account | the role may not read devices; give it a view role for the site (some areas, such as access rules, may be left out on purpose) |
| Settings incomplete or invalid | site name not found, or the controller did not announce its ID and none was entered |
| Not reachable | check address and port (`8043` software controller, `443` hardware controller) |
| TLS / certificate problem | tick *Accept a self-signed certificate* |
| Sign-in paused for a while | too many failed or repeated sign-ins; fix the secret, Lanloom tries again after the pause |
| Switch ports are missing | the switch is offline, or the role may not read switch details |
| Ports read *Not reported*, an access point hangs on the gateway | neither the switch's port statistics nor the site-wide port overview arrived; the connection test shows *port state (switches)* and the reply of each source - please include both in a report. An SNMP connection to the same switch fills the port state in the meantime |

## Help us test

If you run Lanloom against a real controller, the most useful feedback is: the controller release, whether the devices, ports and wireless networks match what the controller shows, an area that is missing or looks wrong, and the status line of the connection. Before you share a screenshot or a log, black out public addresses, host names and names you consider private.

---

Product names are used only to identify compatible products. No affiliation or endorsement: Lanloom is not affiliated with, endorsed or sponsored by their owners; all trademarks belong to their owners.
