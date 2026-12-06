# Physical topology

The **Network** view can show the real cabling: which device hangs on which switch port, which clients use which access point, and which guests run on a virtualization host. Cables are drawn as solid traces, wireless links as dashed traces with a radio mark, and guests on a host as dotted traces. The port number (or the wireless band and network name) sits at the device end of the trace.

![Network view with switch ports, access points and guests](screenshots/network-light.png)

![Switch card with the devices on its ports](screenshots/connection-switch-light.png)

Everything here is **read-only**. Lanloom asks the devices that already know the answer and never changes anything on them.

## Where the data comes from

| Source | What it knows | What you need |
|---|---|---|
| **Manual entry** | anything you set on the component card | nothing |
| **Hypervisor** | guest (virtual machine or container) → the node it runs on, with bridge and VLAN | a hypervisor adapter with a read-only token (see [COMPATIBILITY.md](COMPATIBILITY.md)) |
| **Switch controller** | client → switch port or access point (with band and network name), switch and access point uplinks | a local controller application with a view-only account |
| **LLDP over SNMP** | which switch, access point or router is on which port of a device | SNMP read access, LLDP switched on |
| **Address table over SNMP** | which hardware address was learned on which switch port | SNMP read access to a managed switch |

When two sources disagree, a **fixed order of precedence** decides: manual entry, hypervisor, switch controller, LLDP, switch address table. The component card shows the winner, which sources agree, and what the others say ("Switch controller says Core switch · Port 10. Manual entry has priority."). Unknown values stay empty; nothing is guessed.

Without any of these sources the Network view looks as before: the gateway and one zone per subnet.

## Manual entry ("connected via")

Open a device on the map and scroll to **Connected via (manual)**. Choose the device it is plugged into, optionally the port, and the link type (cable, wireless, or virtual for a guest on a host). Save. A manual entry always wins over the other sources, so it is also the way to correct a wrong automatic result. **Remove** goes back to the automatic sources.

Use it for devices that no source can see, for example a consumer access point in access-point mode, an unmanaged switch, or a printer behind a wall socket. Setting the access point once is enough: every device that a switch reports on the same port is then shown behind that access point.

## Switch controller

Many switch and access point product lines are managed by a local controller application. Lanloom reads two lists from it every minute: the clients (with switch port or access point) and the devices (with their uplinks).

1. In the controller, create a **local** account with **view-only** (read-only) rights. Do not use an owner or administrator account, and do not use a cloud account that needs two-factor sign-in.
2. In Lanloom open **Settings → Connections → + Switch controller** (or the *Connect* step of the setup wizard).
3. Enter the address of the controller, for example `https://192.168.1.2` or `https://192.168.1.2:8443`, the user name and the password. Leave *Site* empty unless your controller manages several sites. Tick *Accept a self-signed certificate* if the controller uses its own certificate.
4. Leave *Login style* on **Automatic**. Lanloom tries the console login first and the classic one when that is refused (HTTP 401, 404 or 405), so a self-hosted controller works without any setting; the credentials count as rejected only when both ways refuse. Pick **Console** or **Classic** only to force one way.
5. **Test connection** shows how many clients and devices the controller reported. **Save**.

A device the controller still lists but reports as disconnected (or whose heartbeat is missing) keeps its place in the
topology, but it is no sign of life: Lanloom does not count it as online because of that list, so a dead access point
shows as down and the [outage automatic](manual/failure-chain.md) can see it.

What Lanloom sends: one sign-in request with the user name and password, then only `GET` requests to the two list endpoints (`…/api/s/<site>/stat/sta` and `…/stat/device`; on a console the same paths below `/proxy/network`). One code path performs all requests and refuses everything else; a test checks this. The password is stored encrypted and never shown or logged again.

### Device-family adapters

A device-family adapter that reads a controller (see [COMPATIBILITY.md](COMPATIBILITY.md)) reports clients and devices in exactly the same form and with the same rank as the switch controller above. Its observations merge with manual entries, LLDP and the address table by the same rules. When the adapter only has an API key and no view-only account, it knows the access point or switch a client uses but not the port number; the card then shows the device without a port.

A home router that runs behind another router (as access point and phone system) reports itself as an access point, never as the network's router, so it is never taken for the gateway. When a controller of the other router's side lists that box on a switch port, the controller decides the port (the box's own idea of its uplink is only a fallback and marked *weak*), and the box's wireless clients - which the switch only sees on the box's port - hang below the box with their band: of two controller readings that disagree, the one whose parent itself hangs on the other one's parent (on the same port) is the more specific one and wins. A box without mesh data that hangs every device on itself only as a guess gives way to any other controller reading of the device in the same way.

A controller that does not manage your gateway (a router or firewall of another make) often lists it as a wired client of the switch port it is plugged into. Lanloom does not hang the gateway below that switch: the gateway is the root of the tree, so the switch hangs on the gateway and that port is the switch's own uplink port. There is one cable line between the two (measured by that port's counters), and no "behind the gateway" guess.

A controller does not always put every client into every reading. When one reading leaves out the cable of a network device (switch, access point or router) that the readings before it had, Lanloom keeps that cable for up to ten minutes: the board, the front view and the failure chain stay as they were instead of falling back to the "behind the gateway" guess for a minute. The log notes it once per gap (*the cable of … is missing from the latest reading*). Ordinary wired devices (a server, a desktop, a small board computer) are held the same way, but only while they still answer: a device that was really unplugged stops answering within a few minutes and then leaves its old port. Their gaps share one log line per reading (*the latest reading left out the cables of … wired device(s) that still answer*). When the switch is also read over SNMP, its address table fills such a gap first; the device then stays on its port with the address table named as the source until the controller lists it again. An ordinary device is only held when a source said its link is a cable: the address table cannot tell cable from radio (a wireless client of an access point is learned on the access point's switch port), so a link it alone reports is not held, though it keeps a cable a controller reported on the same switch. A cable the sources now see somewhere else, a manual "connected via" entry and wireless links are never held; a removed connection drops its cables at once.

A controller observation may also carry the **line rate** of a link (`link_kbps`: kbit/s toward the device, from it, and the most either direction could run at) and further addresses of one device (`macs`, for example the LLDP chassis ID of a switch next to its base address, so the same device is never two). The resolved link carries the rate as `rate` and the connection section of the device card shows it; the rate is information only and never changes which link wins or the signature of the views.

### Hypervisors

A hypervisor adapter reads the nodes and the network cards of every guest from the hypervisor's own API. A guest found in the device list (by the hardware address of a network card, or by an address the guest reports) hangs below its node with the link type *virtual*; the card says which bridge and VLAN it uses. This beats what a switch learns on the node's port (all guests share that port), and it is never "refined" by the shared-port rules below. A node that is not in the device list gets a server tile of its own in the Network view. Together with a controller adapter that reads switch-port settings, a guest VLAN that the node's switch port does not carry becomes a finding.

## LLDP and the address table over SNMP

If your switches, access points or router speak SNMP, the existing **Router or switch (SNMP)** integration reads the topology as well, about once a minute, in addition to the interface counters:

- **LLDP neighbours** (LLDP-MIB): which device is on which local port, with the remote port name. Lanloom works out which end is nearer to the gateway and draws that one as the parent.
- **Address table** (BRIDGE-MIB and Q-BRIDGE-MIB): which hardware addresses were learned on which port. A port with exactly one address is a direct connection. The port that leads to the gateway is the switch's own uplink. Ports with an LLDP neighbour belong to that neighbour.

Steps:

1. Switch on SNMP (v3 with authentication and encryption if possible, otherwise v2c with a read-only community) and LLDP on the device. Many managed switches have LLDP on by default.
2. Add one **Router or switch (SNMP)** integration per device. An agent without these tables simply contributes nothing; the interface counters keep working.

Only Get, GetNext and GetBulk requests are used.

## How shared ports are read

A switch port often has more than one device behind it:

- **Exactly one of them is a switch or access point** (or has devices of its own): the others are shown **behind** it. This is how wireless clients end up under a consumer access point that only the switch can see.
- **Clients behind an access point** are shown as **wireless** (dashed) when no source knows the link type, because an access point has no cable ports for clients. A link type that a source reported, and every manual entry, keeps its value; switches and routers are never assumed to be wireless. The component card says why.
- **Guests of a virtualization host**: hardware addresses that hypervisors and container engines give to virtual network cards are recognised. If they share a port with exactly one ordinary device, they are shown as **guests on that host**, in their own zone next to it, with dotted traces.
- **Very many addresses and no switch among them** (12 or more, address table only): this is a trunk to somewhere else. Nothing is assigned from it.
- Otherwise every device on the port is kept there, with a note that the port is shared.

## Devices behind a wireless repeater

Many wireless repeaters replace the first three bytes of each client's hardware address with a locally administered prefix of their own and keep the last three. A switch controller then only sees the rewritten address and reports the device as a direct wireless client of the access point the repeater is attached to.

Lanloom puts such a device under the repeater on its own when both halves are known:

- the device's card groups the rewritten address with its real, registered one (same last three bytes; see *One device, several interfaces* in [DISCOVERY.md](DISCOVERY.md#one-device-several-interfaces)), and
- exactly one access point, switch or router in the network owns that prefix: one of its own addresses with the locally administered bit set starts with it (a repeater that answers with several private addresses of its own counts with all of them, once they are grouped).

The link is then shown as **wireless** to the repeater, and the card says why. The access point the controller reports never counts as the repeater, the gateway neither; with two possible repeaters nothing changes. A manual entry always keeps priority. A repeater counts as infrastructure when its type is access point (set it on its card if the scan did not) or a manual entry points at it. When the rewritten address belongs to the second entry inside a grouped device and the device itself has no link, the link moves to the device.

## Live traffic along the cabling

This host's measured traffic now also travels along the physical links in the Network view: traffic to the storage server, for example, runs up from this host to the switch and down to the storage server, and internet traffic runs up to the router. Where no cabling is known, the old direct traces stay. Where a switch controller reports the counters of its ports and exactly one device sits behind a port, the cable to that device is **measured exactly**: its dots follow the port counters (what the switch sent leaves towards the device) and this host's own flows are no longer added to that link.

## Troubleshooting

- **A device is in the wrong place.** Open its card: *Source* says who placed it there and the warning box lists what other sources say. Set a manual entry to override.
- **Nothing changes after adding the controller.** The first lists arrive within a minute. Check the integration status in Settings; *Credentials were rejected* usually means the account is not local or lacks view rights.
- **Devices the controller reports are missing.** Only devices that are also in Lanloom's device list are placed (run a scan); the card of a switch counts the other addresses per port.
- **Raw data for a bug report.** `GET /api/topology` (signed in) returns the resolved links, virtual nodes, trunks and unknown addresses as JSON. It contains hardware and IP addresses of your network, so check it before you share it.

## Not yet

- A three-dimensional look of the board.
- Guest lists read directly from a virtualization host's API.
