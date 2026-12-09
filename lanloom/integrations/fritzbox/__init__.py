"""FRITZ!Box family (home router, TR-064 and mesh topology): read half only (stage A).

Product names are used only to identify compatible products. No affiliation or endorsement: Lanloom is not
affiliated with, endorsed or sponsored by their owners; all trademarks belong to their owners.

The read half talks to the box over TR-064 (``http://<box>:49000``, or ``https`` on port ``49443`` with the box's own
certificate) with an account made for Lanloom. TR-064 asks for HTTP digest authentication on every call; the transport
answers the challenge. The adapter can send exactly one kind of POST - a SOAP call that is a row of a fixed table of
``Get`` actions (see ``read.CALLS``) - and ``GET`` of the two documents those calls hand out: the host list (XML) and the
mesh topology (JSON). Anything else is refused before a byte leaves Lanloom: no ``Set``, no ``Add``, no ``Delete``, no
reconnect, no reboot, no change of any setting.

It reads which devices the box knows (name, address, wired or wireless, active now), where they hang in the mesh (which
repeater, which LAN port, which radio band), the box and its mesh devices with model, firmware and state, the home
network with its DHCP range, the wireless networks (band, channel, standard, guest access with client isolation and timer), the
wireless clients (signal, rate, channel) and the state of the internet connection, and turns them into the neutral model
(equipment, end devices, a network, plain checks) plus the topology observation the core merges with its other sources.

Without an account (stage 0, user name and password left empty) it reads only what the UPnP gateway hands out to anyone
in the home network when the box was told to transmit status information over UPnP: link properties and the two byte
counters. That is a separate, plainly named kind of reading (``anon.READING``); the external address is not asked.
``anon.probe`` is the setup assistant's look at a recognised box (model, FRITZ!OS, TR-064 on or off) - never a sign-in.

Data paths of the whole network (``capture``, off by default, needs an explicit tick and the right for the box settings):
the box's own packet capture, read header by header in memory (see ``capture.py``) - per device and per destination.
"""
from .. import IntegrationManifest

READ_AREAS = ["inventory", "clients", "topology", "networks", "ssids", "wans", "stats"]

CAPABILITIES = {
    "family": "fritzbox",
    "api": {"kind": "official-local", "version": ""},
    "read": list(READ_AREAS),
    "write": {},                       # reading only; port forwards and the guest network come after a test bench of their own
    "rollback": {"device_native": False, "object_snapshot": True},
    "limits": {"objects_per_plan": 10, "logins_per_hour": 60},
    "lockout": ["mgmt_network", "gateway_uplink", "self_path"],
}

# Plain settings and credentials of the read half (the integration dialog builds its form from these).
FORM = (
    {"k": "url", "type": "url", "ph": "http://192.168.178.1", "req": True},
    {"k": "username", "ph": "lanloom"},                  # both empty = the reading without an account (UPnP gateway counters only)
    {"k": "password", "secret": True, "type": "password"},
    {"k": "allow_self_signed", "type": "checkbox"},
    # data paths of the whole network: the box's packet capture, only after an explicit tick (and a confirmation)
    {"k": "capture", "type": "checkbox", "confirm": True},
)

MANIFEST = IntegrationManifest(
    family="fritzbox",
    label="FRITZ!Box (local API)",
    capabilities=CAPABILITIES,
    read="lanloom.integrations.fritzbox.read:FritzboxReader",
    docs="docs/integrations/fritzbox.md",
    config_fields=("url", "username", "allow_self_signed", "capture"),
    secret_fields=("password",),
    form=FORM,
    report="lanloom.integrations.fritzbox.report:night_section",
    # identifiers: the web page title and the SSDP server/product string of the box
    # identifiers: the web page title, the SSDP server/product string, the name the box gives itself in its own name
    # service, and the manufacturer of its network card; the gateway is asked anonymously once per scan as well
    detect=({"title": "fritz!box"}, {"ssdp": "fritz!box"}, {"ssdp": "avm fritz"}, {"name": "fritz.box"}, {"vendor": "avm"}),
    probe_gateway=True,
    prefill_scheme="http",
    guide="tr064",
    probe="lanloom.integrations.fritzbox.anon:assistant_probe",
)
