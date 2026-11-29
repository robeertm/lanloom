"""Teltonika RutOS router (local REST API), read half only (stage A).

Product names are used only to identify compatible products. No affiliation or endorsement: Lanloom is not
affiliated with, endorsed or sponsored by their owners; all trademarks belong to their owners.

The read half signs in once with a login of its own (``POST /api/login``), reuses the token and asks two pages:
the status of the router's modems (state, technology, operator, serving cell, signal figures) and, when the login may
read it, the device status (model and firmware). Nothing else: no text messages, no SIM data, no phone number, no
device identity, no settings; no change, no command. A refused sign-in pauses the half for 15 minutes. The field names
follow the manufacturer's API documentation; see docs/integrations/teltonika.md for what is and is not verified.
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
    family="teltonika",
    label="Teltonika RutOS (local API)",
    capabilities=capabilities_of("teltonika"),
    read="lanloom.integrations.teltonika.read:TeltonikaReader",
    docs="docs/integrations/teltonika.md",
    config_fields=("url", "username", "allow_self_signed"),
    secret_fields=("password",),
    form=FORM,
    detect=({"port": 443, "title": "teltonika"}, {"port": 80, "title": "teltonika"}),   # identifier: web page title
    catalog="mobile_modem",
    guide="rest",
)
