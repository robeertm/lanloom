"""OpenWrt router with ModemManager (local ubus API), read half only (stage A).

Product names are used only to identify compatible products. No affiliation or endorsement: Lanloom is not
affiliated with, endorsed or sponsored by their owners; all trademarks belong to their owners.

The read half signs in to the router's ubus JSON-RPC endpoint with a login of its own and runs exactly one program on
the router: a small status script that the administrator puts there (``/usr/bin/lanloom-modem``, described in
docs/integrations/modemmanager.md; Lanloom does not ship it). The script prints one JSON document with what
ModemManager tells about the modem: the general state, the signal figures and the 3GPP cell location. Lanloom
translates that into the shared mobile record; it reads no text messages, no SIM data, no phone number and no device
identity, and it changes nothing. A refused sign-in pauses the half for 15 minutes.
"""
from .. import IntegrationManifest
from .._mobile.reader import capabilities_of

FORM = (
    {"k": "url", "type": "url", "ph": "https://192.168.1.1", "req": True},
    {"k": "username", "ph": "lanloom", "req": True},
    {"k": "password", "secret": True, "type": "password", "req": True},
    {"k": "allow_self_signed", "type": "checkbox"},
)

MANIFEST = IntegrationManifest(
    family="modemmanager",
    label="OpenWrt with ModemManager (local API)",
    capabilities=capabilities_of("modemmanager"),
    read="lanloom.integrations.modemmanager.read:ModemManagerReader",
    docs="docs/integrations/modemmanager.md",
    config_fields=("url", "username", "allow_self_signed"),
    secret_fields=("password",),
    form=FORM,
    detect=({"port": 443, "title": "luci"}, {"port": 80, "title": "luci"}),   # the router's web page title (as the OpenWrt family)
    catalog="mobile_modem",
    guide="ubus",
)
