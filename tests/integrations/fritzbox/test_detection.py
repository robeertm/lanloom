"""Recognising the home router in every way the scan can see it, and saying what is missing instead of failing silently.

One test per picture seen in the field: a box without a web title (https only) and with UPnP off, a box in IP-client mode
that only shows its network card maker, a gateway that hides everything, a box whose interface is switched off or that
sits behind another router, a mesh repeater, and the fix texts the connection test shows for every result of the reader.
"""
import json
import os

import pytest

from lanloom import integrations, setup_assist
from lanloom.integrations.fritzbox import anon

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
FAM = integrations.get("fritzbox")


def dev(ip, **kw):
    d = {"id": "d-" + ip, "ip": ip, "hidden": False, "ports": [], "mdns": [], "ssdp": [], "hostnames": [], "vendor": None,
         "is_gateway": False, "kind": "unknown", "sources": ["arp"], "title": ""}
    d.update(kw)
    return d


class FakeCore:
    demo = False

    def __init__(self, devices, scan=1):
        self._devices = devices
        self.scan_state = {"id": scan, "finished": float(scan)}

    def devices(self):
        return list(self._devices)

    def integrations(self):
        return []


@pytest.fixture()
def answers(monkeypatch):
    """The anonymous look answers from a table (address -> probe result) instead of the network; records who was asked."""
    table, asked = {}, []

    def fake(ip, timeout=4.0):
        asked.append(ip)
        return dict(table.get(ip) or {"seen": False, "reach": "closed"})

    monkeypatch.setattr(anon, "probe", fake)
    setup_assist.reset_probes()
    yield table, asked
    setup_assist.reset_probes()


BOX = {"seen": True, "model": "HR-1 Sample", "os": "7.57", "tr064": True, "igd": True, "security_port": 49443, "upnp_status": True}


def suggestion(core):
    got = [s for s in setup_assist.suggestions(core, [FAM]) if s["kind"] == "fritzbox"]
    return got[0] if got else None


def keys(sug):
    return [r["key"] for r in sug["reasons"]]


def test_box_without_title_and_announcements_is_found_by_its_own_name(answers):
    table, asked = answers
    table["192.168.178.1"] = BOX
    core = FakeCore([dev("192.168.178.1", hostnames=["fritz.box"])])
    assert setup_assist.probe_boxes(core, [FAM]) == 1 and asked == ["192.168.178.1"]
    sug = suggestion(core)
    assert sug["certainty"] == "sure" and "setup.reason.name" in keys(sug) and "setup.reason.probe_box" in keys(sug)


def test_name_sign_matches_whole_labels_only():
    assert setup_assist._sign_matches({"name": "fritz.box"}, dev("10.0.0.1", hostnames=["fritz.box."]))
    assert setup_assist._sign_matches({"name": "fritz.box"}, dev("10.0.0.1", hostnames=["a.fritz.box"]))
    assert not setup_assist._sign_matches({"name": "fritz.box"}, dev("10.0.0.1", hostnames=["myfritz.box"]))


def test_box_in_ip_client_mode_is_found_by_its_network_card_maker(answers):
    table, asked = answers
    table["192.168.1.236"] = BOX
    core = FakeCore([dev("192.168.1.236", vendor="AVM GmbH")])                    # not the gateway, no title, no SSDP
    assert setup_assist.probe_boxes(core, [FAM]) == 1
    sug = suggestion(core)
    assert sug and "setup.reason.vendor" in keys(sug) and sug["certainty"] == "sure"
    # the maker as part of another word is no sign
    assert not setup_assist._sign_matches({"vendor": "avm"}, dev("10.0.0.2", vendor="Savmatic Ltd"))


def test_gateway_that_hides_everything_is_asked_once_per_scan(answers):
    table, asked = answers
    table["192.168.178.1"] = BOX
    core = FakeCore([dev("192.168.178.1", is_gateway=True), dev("192.168.178.20")])
    assert setup_assist.probe_boxes(core, [FAM]) == 1 and asked == ["192.168.178.1"]       # the other device is never asked
    assert setup_assist.probe_boxes(core, [FAM]) == 0                                   # same scan: not again
    sug = suggestion(core)
    assert sug["certainty"] == "sure" and keys(sug)[0] == "setup.reason.gateway"
    assert sug["prefill"] == {"url": "http://192.168.178.1"}


def test_gateway_of_another_maker_gives_no_suggestion(answers):
    table, asked = answers
    table["192.168.1.1"] = {"seen": False, "reach": "closed"}
    core = FakeCore([dev("192.168.1.1", is_gateway=True)])
    assert setup_assist.probe_boxes(core, [FAM]) == 1
    assert suggestion(core) is None


@pytest.mark.parametrize("reach, key", [("closed", "setup.reason.probe_closed"), ("silent", "setup.reason.probe_silent"),
                                        ("no_description", "setup.reason.probe_no_description")])
def test_recognised_box_that_does_not_answer_says_what_to_switch_on(answers, reach, key):
    table, _ = answers
    table["192.168.178.1"] = {"seen": False, "reach": reach}
    core = FakeCore([dev("192.168.178.1", ports=[{"port": 80, "banner": {"title": "FRITZ!Box"}}])])
    setup_assist.probe_boxes(core, [FAM])
    sug = suggestion(core)
    assert sug and key in keys(sug) and sug["facts"]["reach"] == reach


def test_interface_off_and_upnp_off_are_named():
    lines = [r["key"] for r in anon.reasons_of(dict(BOX, tr064=False, upnp_status=False))]
    assert "setup.reason.probe_remote_off" in lines and "setup.reason.probe_upnp_off" in lines
    assert "setup.reason.probe_tls" in lines


def test_repeater_points_to_the_main_box(answers):
    table, _ = answers
    table["192.168.178.30"] = dict(BOX, model="Sample Repeater 2400")
    core = FakeCore([dev("192.168.178.30", hostnames=["fritz.repeater"], vendor="AVM")])
    setup_assist.probe_boxes(core, [FAM])
    sug = suggestion(core)
    assert "setup.reason.probe_mesh_device" in keys(sug) and sug["facts"]["role"] == "mesh_device"


@pytest.mark.parametrize("detail, reach", [("ConnectionRefusedError", "closed"), ("ConnectionResetError", "closed"),
                                           ("TimeoutError", "silent"), ("timeout", "silent"), ("gaierror", "unreachable")])
def test_reach_of_transport_errors(detail, reach):
    assert anon._reach_of(detail) == reach


def test_new_signs_and_flags_are_validated():
    caps = dict(FAM.capabilities, family="x_test")
    ok = integrations.IntegrationManifest(family="x_test", label="X", capabilities=caps, detect=({"name": "box.example"}, {"vendor": "maker"}))
    assert ok.validate()
    with pytest.raises(integrations.ManifestError):
        integrations.IntegrationManifest(family="x_test", label="X", capabilities=caps, detect=({"vendor": "Maker"},)).validate()
    with pytest.raises(integrations.ManifestError):
        integrations.IntegrationManifest(family="x_test", label="X", capabilities=caps, detect=({"name": "a"},), probe_gateway=True).validate()
    with pytest.raises(integrations.ManifestError):           # only a tick can ask for a confirmation
        integrations.IntegrationManifest(family="x_test", label="X", capabilities=caps, config_fields=("url",),
                                         form=({"k": "url", "type": "url", "confirm": True},)).validate()
    assert FAM.validate() and FAM.probe_gateway and FAM.public()["guide"] == "tr064"
    assert any(f.get("k") == "capture" and f.get("confirm") is True and f.get("type") == "checkbox" for f in FAM.form)


def _lang(lang):
    with open(os.path.join(ROOT, "lanloom", "i18n", lang + ".json"), encoding="utf-8") as fh:
        return json.load(fh)


def test_every_result_of_the_reader_has_a_fix_with_the_clicks():
    """The connection test and the connection card show ``setup.fix.tr064.<result>``: one for each failure the reader
    and the transport can give."""
    en = _lang("en")
    for tail in ("auth_failed", "forbidden", "unreachable", "refused", "timeout", "tls", "upnp_off", "paused", "protocol"):
        assert "setup.fix.tr064." + tail in en, tail
    for key in anon.SILENT_REASONS.values():
        assert key in en
    for state in ("starting", "login_failed", "no_right", "blocked", "unreachable", "no_capture", "stopped"):
        assert "paths.src.fix." + state in en and "paths.src.state." + state in en
