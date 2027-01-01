"""LG33: the one plain sentence on top of a device card - the facts (server) and the wording (browser code, every language)."""
from _board_node import run_node

from lanloom import steckbrief


class Core:
    def __init__(self, view=None, configs=()):
        self.view, self.configs = view or {}, list(configs)

    def live_configs(self):
        return self.configs

    def paths_device(self, device_id, window):
        return self.view


def _dev(**kw):
    d = {"id": "d-1", "ip": "192.168.70.5", "mac": "02:4c:4c:00:00:01", "kind": "printer", "vendor": None,
         "is_self": False, "first_seen": 1000.0}
    d.update(kw)
    return d


NETS = {"state": {"networks": [{"name": "Lab", "cidr": "192.168.0.0/16", "purpose": "lan"},
                               {"name": "Visitors", "cidr": "192.168.70.0/24", "purpose": "guest"}]}}


def test_facts_network_guest_and_only_router():
    view = {"countries": [], "lan": [{"id": "d-gw", "kind": "router", "title": "Router", "self": False}]}
    f = steckbrief.facts(Core(view, [NETS]), _dev())
    assert f["net"] == "Visitors" and f["guest"] is True                       # the narrowest network wins
    assert f["talk"] == {"internet": False, "n": 1, "only": {"kind": "router", "title": "Router", "self": False}}


def test_facts_guest_by_client_flag_and_wireless_name():
    flagged = {"state": {"devices": [{"mac": "02:4C:4C:00:00:01", "guest": True}]}}
    assert steckbrief.facts(Core({}, [flagged]), _dev())["guest"] is True
    ssid = {"state": {"ssids": [{"name": "Open", "guest": True}]}}
    assert steckbrief.facts(Core({}, [ssid]), _dev(), {"ssid": "Open"})["guest"] is True


def test_facts_nothing_measured_and_no_controller():
    f = steckbrief.facts(Core({"countries": [], "lan": []}), _dev(ip=None, mac=None))
    assert f["talk"] is None and f["net"] is None and f["guest"] is False and f["kind"] == "printer"
    assert steckbrief.facts(Core(), _dev(is_self=True))["kind"] == "self"


def test_facts_internet_and_devices():
    view = {"countries": [{"cc": "SE"}], "lan": [{"id": "a"}, {"id": "b"}]}
    assert steckbrief.facts(Core(view), _dev())["talk"] == {"internet": True, "n": 2, "only": None}


def test_sentence_for_five_kinds():
    r = run_node("steckbrief_test.js")
    router = "in the last 24 hours seen talking only to the router."
    assert r["en"] == {
        "printer": "Printer in the guest network, known since 3 Dec, " + router,
        "camera": 'Camera by Acme in the network "Cameras", known since 3 Dec, in the last 24 hours seen talking only to the internet.',
        "phone": "Phone or tablet, known since 3 Dec, in the last 24 hours seen talking to the internet and 3 devices.",
        "nas": 'Network storage in the network "Home", known since 3 Dec, in the last 24 hours seen talking only to Studio.',
        "unknown": "Unknown device, known since 3 Dec.",
    }
    for lang in ("de", "es", "fr", "it", "nl"):
        for name, text in r[lang].items():
            assert text != r["en"][name] and text.endswith(".") and "{" not in text and "sum." not in text, (lang, name, text)
