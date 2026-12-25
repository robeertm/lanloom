"""Free text from the LAN (page titles, Server headers, SSDP and mDNS fields) never carries credentials onward."""
import pytest

from lanloom.scan import banners, mdns, ssdp
from lanloom.scan.scrub import HIDDEN, scrub

# bait: shaped like real secrets, built at run time so the repository holds no secret-looking literal
TOKEN = "x9Kq3TzW8vB1nRf5" + "Lh0YpCd7MsAe2GjUo4"          # 34 chars, letters and digits
URL_PW = "http://admin:" + "s3cret-pw" + "@192.0.2.10:8080/cam"


def test_bait_is_removed():
    assert scrub("stream " + URL_PW) == "stream http://admin:" + HIDDEN + "@192.0.2.10:8080/cam"
    assert "s3cret" not in scrub(URL_PW)
    assert TOKEN not in scrub("Camera token=" + TOKEN + " ready")
    assert scrub("Camera token=" + TOKEN + " ready") == "Camera token=" + HIDDEN + " ready"
    assert scrub("rtsp://u:" + "p@cam.lan/live") == "rtsp://u:" + HIDDEN + "@cam.lan/live"


@pytest.mark.parametrize("text", [
    "Living-Room-TV-4K", "Router 7590 AX!", "webserver/1.25.3", "httpd/2.4.58 (Unix) OpenSSL/3.0.11",
    "uuid:2f402f80-da50-11e1-9b23-001788102201", "urn:schemas-upnp-org:device:MediaRenderer:1",
    "esp32-a4cf12b3", "Laser Printer LP-2350DW series", "http://192.0.2.1:49000/igddesc.xml", "user@example.org",
    "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "1234567890123456789012345678901234567890",
    "TV 7 Series (55) XE55RU7179UXZG", "https://example.org/a/b?c=d",
    "kitchen_light_2024_ceiling_lamp_left_side", "shelf-sensor-01-living-room-window-2",
])
def test_harmless_device_text_is_kept(text):
    assert scrub(text) == text


def test_none_and_empty():
    assert scrub(None) is None and scrub("") == ""


def test_scan_text_paths_use_the_filter():
    assert TOKEN not in (banners.clean_text("Admin " + TOKEN) or "")
    head = {"server": "Generic UPnP/1.0 key=" + TOKEN}
    assert TOKEN not in ssdp._clean(head["server"])
    desc = ("<root xmlns='urn:schemas-upnp-org:device-1-0'><device><friendlyName>Cam " + URL_PW +
            "</friendlyName></device></root>").encode()
    assert "s3cret" not in ssdp.parse_description(desc)["friendly_name"]


def test_mdns_names_and_txt_are_filtered():
    b = mdns.MdnsCollector()
    inst = "Printer " + TOKEN + "._ipp._tcp.local"
    b._record({"name": "_ipp._tcp.local", "type": mdns.T_PTR, "data": inst}, "192.168.1.5")
    b._record({"name": inst, "type": mdns.T_TXT, "data": {"adminurl": URL_PW, "ty": "Office printer"}}, "192.168.1.5")
    res = b.results()
    svc = res["192.168.1.5"]["services"][0]
    assert TOKEN not in svc["name"] and "s3cret" not in svc["txt"]["adminurl"]
    assert svc["txt"]["ty"] == "Office printer"


# --- B12: long URL and file paths stay readable, only random-looking strings go -------------------------------------
from lanloom.agent import scrub as agent_scrub   # noqa: E402
from lanloom.scan import wsd                     # noqa: E402

BENIGN = [
    "http://hub/api/v2/devices/livingroomlight3/state",
    "https://example.org/docs/networking/configuration/guide2026",
    "http://192.168.50.50/onvif/services/v20/devicemanagement/frontdoorcamera/configuration",
    "http://192.168.50.40:3911/wsd/printservice/officelaserprinter/secondfloor/jobs2026",
    "http://192.0.2.7:5357/2f402f80-da50-11e1-9b23-001788102201/onvif/device_service",
    "/upnp/control/ContentDirectory1/MediaRenderer2Description",
    "/firmware/releases/LP2350DW-series/fw_v2_3_17_build20261201",
    "/var/lib/lanloom/backups/2026/12/24/nightly-snapshot-0300",
    "/mnt/media/Photos2026/HolidayTripMountains/IMG_20261224_120000",
    "commit 3cee4ec on branch release/2026-12-networking-configuration",
]


@pytest.mark.parametrize("text", BENIGN)
def test_long_paths_are_kept(text):
    assert scrub(text) == text


def _b64(n, seed):
    import base64
    import random
    return base64.b64encode(random.Random(seed).randbytes(n)).decode()


def test_random_piece_in_a_path_is_hidden_alone():
    assert scrub("http://cam/MediaServer1/api/" + TOKEN + "/live") == "http://cam/MediaServer1/api/" + HIDDEN + "/live"
    hexkey = "0123456789abcdef" * 2 + "fedc"
    assert scrub("http://cam/media/streams/" + hexkey + "/live") == "http://cam/media/streams/" + HIDDEN + "/live"
    low = "k7f2m9q4x1z8w3v6" + "b5n0p2r7t4y9u1e3"
    assert low not in scrub("http://cam/streams/" + low + "/live")


@pytest.mark.parametrize("seed", range(40))
def test_base64_keys_are_hidden_whole(seed):
    key = _b64(33 if seed % 2 else 32, seed)          # with and without padding, "/" and "+" inside
    out = scrub("key " + key)
    assert out == "key " + HIDDEN, out


def test_secret_forms_keep_their_names():
    jwt = "eyJ" + "hbGciOiJIUzI1NiJ9" + ".eyJ" + "zdWIiOiIxMjM0NTY3ODkwIn0" + ".abc123def456"
    assert scrub("auth " + jwt) == "auth " + HIDDEN
    assert scrub("Authorization: Bearer " + "abcdEFGH" + "1234") == "Authorization: Bearer " + HIDDEN
    url = "http://192.0.2.5/snapshot.cgi?user=view&password=" + "pw42" + "&sig=" + "ab12" + "&size=large"
    assert scrub(url) == "http://192.0.2.5/snapshot.cgi?user=view&password=" + HIDDEN + "&sig=" + HIDDEN + "&size=large"
    assert scrub("x?access_token=" + "t0k" + "#top") == "x?access_token=" + HIDDEN + "#top"
    assert scrub("hub token=" + "short1") == "hub token=" + HIDDEN


def test_wsd_addresses_survive_the_scan_path():
    addr = "http://192.168.50.50/onvif/services/v20/devicemanagement/frontdoorcamera/configuration"
    body = ("<s:Envelope xmlns:s='http://www.w3.org/2003/05/soap-envelope' "
            "xmlns:d='http://schemas.xmlsoap.org/ws/2005/04/discovery'><s:Body><d:ProbeMatches><d:ProbeMatch>"
            "<d:Types>dn:NetworkVideoTransmitter</d:Types><d:XAddrs>" + addr + "</d:XAddrs>"
            "</d:ProbeMatch></d:ProbeMatches></s:Body></s:Envelope>").encode()
    res = wsd.parse_probe_match(body)
    assert res and res["xaddrs"] == [addr]


def test_agent_filter_is_not_laxer():
    # the host agent keeps the strict rule: a long run is never split at "/" there
    assert agent_scrub.text("http://hub/api/v2/devices/livingroomlight3/state") == "http:" + HIDDEN
    assert TOKEN not in agent_scrub.text("path /srv/" + TOKEN)
    assert agent_scrub.text("x?sig=" + "ab12") == "x?sig=" + HIDDEN
    assert agent_scrub.text("kitchen_light_2024_ceiling_lamp_left_side") == "kitchen_light_2024_ceiling_lamp_left_side"
