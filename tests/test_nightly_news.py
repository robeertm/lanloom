"""LT33: the nightly report starts with "New since the last report": new devices (vendor, place), new wireless
clients and new open services; nothing new gives one calm sentence. Sample data only."""
import json

from lanloom.nightly import newsection
from test_hub_bridge_core import NOW, make_core

DAY = 86400


class FakeServices:
    def __init__(self, rows):
        self.rows = rows

    def listing(self):
        return self.rows


def svc(dev, port, label, state="alive"):
    return {"key": "%s|%d" % (dev, port), "device": dev, "title": "Sample NAS", "ip": "192.0.2.20", "port": port, "proto": "tcp",
            "name": label, "label": label, "state": state}


def night(rep, n, prev):
    until = NOW + n * DAY
    return rep.assemble(until - DAY, until, prev, "2026-11-%02d" % (16 + n), [])


def news(report):
    (sec,) = [s for s in report["sections"] if s["id"] == "news"]
    return sec


def test_section_is_first_and_says_nothing_new(tmp_path):
    c, rep = make_core(tmp_path)
    assert "news" not in [s["id"] for s in night(rep, 0, None)["sections"]]        # no source, no section
    c.services = FakeServices([svc("d-nas", 22, "SSH")])
    r = night(rep, 0, None)
    assert r["sections"][0]["id"] == "news"
    sec = news(r)
    assert sec["summary"]["key"] == "report.news.none" and sec["items"] == [] and sec["level"] == "ok"
    assert r["points"] == 0


def test_new_devices_radio_clients_and_services(tmp_path):
    c, rep = make_core(tmp_path)
    c.services = FakeServices([svc("d-nas", 22, "SSH")])
    r0 = night(rep, 0, None)
    assert news(r0)["items"] == []                       # baseline: known services are no news
    j = rep.journal
    j.add("dev_new", {"id": "d-a", "title": "Cam", "ip": "192.0.2.31", "vendor": "Sample Vendor"}, NOW + DAY - 3600)
    j.add("dev_new", {"id": "d-b", "title": "Phone", "ip": "192.0.2.32", "vendor": ""}, NOW + DAY - 1800)
    c.services = FakeServices([svc("d-nas", 22, "SSH"), svc("d-nas", 8080, "Web admin"), svc("d-old", 21, "FTP", "removed")])
    c.net_tags = lambda: {"d-b": {"net": "Guests", "ssid": "Home", "band": "5 GHz"}}
    r1 = night(rep, 1, r0)
    sec = news(r1)
    by = {i["id"]: i for i in sec["items"]}
    assert set(by) == {"news:dev:d-a", "news:dev:d-b", "news:svc:d-nas|8080"}
    assert by["news:dev:d-a"]["key"] == "report.news.device" and by["news:dev:d-a"]["vars"]["detail"] == "Sample Vendor"
    assert by["news:dev:d-b"]["vars"]["kind"] == "device" and by["news:dev:d-b"]["vars"]["detail"] == "Guests"
    assert by["news:svc:d-nas|8080"]["vars"]["port"] == 8080
    assert sec["summary"]["key"] == "report.news.summary" and sec["summary"]["vars"]["n"] == 3
    assert not any(i["point"] for i in sec["items"])     # the devices section carries the points
    r2 = night(rep, 2, r1)
    assert news(r2)["items"] == []                       # told once


def test_radio_link_makes_a_radio_client(tmp_path):
    c, rep = make_core(tmp_path)
    rep.journal.add("dev_new", {"id": "d-w", "title": "Tablet", "ip": "192.0.2.40", "vendor": "Sample Vendor"}, NOW - 600)
    c.topo_obs = True
    c.topology = lambda: {"links": {"d-w": {"medium": "radio", "ssid": "Home", "band": "5 GHz", "parent": "d-ap"}}}
    sec = news(night(rep, 0, None))
    (it,) = sec["items"]
    assert it["key"] == "report.news.radio" and it["vars"]["kind"] == "radio"
    assert "Home (5 GHz)" in it["vars"]["detail"] and "Sample Vendor" in it["vars"]["detail"]


def test_all_six_languages_have_the_texts():
    import pathlib
    keys = [k for k in ("report.sec.news", "report.news.none", "report.news.summary", "report.news.device", "report.news.device_plain",
                        "report.news.radio", "report.news.radio_plain", "report.news.service", "report.news.part.device",
                        "report.news.part.radio", "report.news.part.service")]
    for lang in ("en", "de", "fr", "es", "it", "nl"):
        d = json.loads((pathlib.Path(newsection.__file__).parents[1] / "i18n" / ("%s.json" % lang)).read_text())
        assert all(k in d for k in keys), lang
