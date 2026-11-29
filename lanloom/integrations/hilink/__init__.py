"""Mobile router / stick family with an XML web interface of the "HiLink" kind (local API), read half only (stage A).

Product names are used only to identify compatible products. No affiliation or endorsement: Lanloom is not
affiliated with, endorsed or sponsored by their owners; all trademarks belong to their owners.

The read half asks a handful of small pages of the device's web interface: the radio status (serving cell, bands,
signal), the connection status and network type, the network name, the traffic counters and the model and firmware
names. Nothing else: no text messages, no SIM or equipment identities, no settings; no change, no command. Many
sticks need no sign-in; when the device asks for one, the password is optional here and the only request that is
not a plain read is that sign-in. A refused sign-in pauses the half for 15 minutes. See docs/integrations/hilink.md.
"""
from .. import IntegrationManifest
from .._mobile.reader import capabilities_of

FORM = (
    {"k": "url", "type": "url", "ph": "http://192.168.8.1", "req": True},
    {"k": "username", "ph": "admin"},
    {"k": "password", "secret": True, "type": "password"},
    {"k": "allow_self_signed", "type": "checkbox"},
)

MANIFEST = IntegrationManifest(
    family="hilink",
    label="HiLink-style XML API (local API)",
    capabilities=capabilities_of("hilink"),
    read="lanloom.integrations.hilink.read:HilinkReader",
    docs="docs/integrations/hilink.md",
    config_fields=("url", "username", "allow_self_signed"),
    secret_fields=("password",),
    form=FORM,
    detect=({"port": 80, "title": "hilink"},),   # identifier: web page title
    catalog="mobile_modem",
    guide="rest",
    prefill_scheme="http",
)
