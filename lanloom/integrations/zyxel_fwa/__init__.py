"""Fixed-wireless 5G/LTE router family (local web API of Zyxel FWA devices), read half only (stage A).

Product names are used only to identify compatible products. No affiliation or endorsement: Lanloom is not
affiliated with, endorsed or sponsored by their owners; all trademarks belong to their owners.

The read half signs in once with a login of its own, reuses the session and asks three pages of the device's
data layer: the cellular status (technology, network, serving cell, carriers, signal), the home page status (model,
firmware, WAN interface names) and the traffic counters. Nothing else: no text messages, no SIM data, no settings;
no change, no command. A refused sign-in pauses the half for 15 minutes. See docs/integrations/zyxel_fwa.md.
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
    family="zyxel_fwa",
    label="Zyxel FWA (local API)",
    capabilities=capabilities_of("zyxel_fwa"),
    read="lanloom.integrations.zyxel_fwa.read:ZyxelFwaReader",
    docs="docs/integrations/zyxel_fwa.md",
    config_fields=("url", "username", "allow_self_signed"),
    secret_fields=("password",),
    form=FORM,
    detect=({"port": 443, "title": "zyxel"}, {"port": 80, "title": "zyxel"}),   # identifier: web page title
    catalog="mobile_modem",
    guide="rest",
)
