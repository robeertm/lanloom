"""3D view as a small data centre: the pure room under Node (models, racks, tables per network, access points on the ceiling,
cables and radio arcs), the models and the palette, the assets are shipped, the modules are English-only and carry no colour of
their own, the view falls back to the flat board without graphics acceleration, the frame budget, and every key the scene answers
to is in the keyboard help and in every language."""
import json
import os
import re

from _board_node import run_node

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "lanloom", "web")
I18N = os.path.join(ROOT, "lanloom", "i18n")
_CACHE = {}


def node():
    if "r" not in _CACHE:
        _CACHE["r"] = run_node("scene3d_test.js")
    return _CACHE["r"]


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


def test_every_kind_of_device_gets_its_own_model():
    r = node()
    assert r["types"] == ["laptop", "desktop", "laptop", "desktop", "tablet", "phone", "speaker", "console", "mediabox", "tv", "plug", "bulb",
                          "sensor", "robot", "camera", "plug", "sbc", "server", "hub", "sbc", "unknown", "sensor", "printer", "camera", "container",
                          "vm", "gateway", "switch", "ap", "internet"]
    assert r["allTypesHaveModels"]


def test_the_maker_tells_a_small_board_from_a_laptop():
    """A device whose name says nothing gets the board model when its maker reads like a small board, but only where the
    board model is a choice for its kind; a word in the name still wins, a hub keeps its hub model."""
    m = node()["maker"]
    assert m["board"] == "sbc" and m["wired"] == "sbc" and m["server"] == "sbc" and m["unknown"] == "sbc"
    assert m["nameWins"] == "laptop"
    assert m["noMaker"] == "laptop" and m["otherMaker"] == "laptop" and m["inWord"] == "laptop"
    assert m["hub"] == "hub" and m["phone"] == "phone" and m["nas"] == "nas"
    room = node()["makerInRoom"]
    assert room["b1"] == "sbc" and room["b2"] == "desktop"
    src = read(ROOT, "lanloom", "mapmodel.py")
    assert 'comp["vendor"] = dev["vendor"]' in src


def test_network_gear_in_the_rack_devices_on_tables_access_points_on_the_ceiling():
    r = node()
    p = r["place"]
    assert p["net"] == "wall" and p["gw"] == "rack" and p["sw"] == "rack" and p["nas"] == "rack"
    assert p["host"] == "rack" and r["type"]["host"] == "server"                 # a device with guests is a server
    assert p["ap"] == "ceiling" and p["ap2"] == "ceiling"
    assert p["rs"] == "table" and r["type"]["rs"] == "hub"                         # a radio coordinator stands on its network's table
    assert all(p[x] == "table" for x in ("pc", "ph", "tv", "pl", "lap", "cam", "vm", "ct1", "s1", "odd"))
    assert r["type"]["ct1"] == "blade"
    assert r["rackOrder"] == ["gw", "sw", "nas", "host"] and r["rackTopDown"] and r["racks"] == 1   # gateway on top, then switches, storage, servers


def test_one_table_per_network():
    r = node()
    isl = r["islandOf"]
    assert isl["pc"] == isl["ph"] == isl["odd"] == "net:a"                       # wired and wireless devices of one network share a table
    assert isl["tv"] == isl["pl"] == isl["lap"] == isl["cam"] == "net:b"
    assert isl["ct1"] == isl["ct2"] == "containers:nas" and isl["s1"] == isl["rs"] == "radio:1:mesh"
    assert r["islandLoose"]["containers:nas"] and r["islandLoose"]["radio:1:mesh"] and not r["islandLoose"]["net:a"]
    assert r["tones"]["net:a"] != r["tones"]["net:b"] and r["tones"]["radio:1:mesh"] == "mesh"
    assert r["apAbove"]                                                           # above the table with most of its clients
    assert r["onTables"] and r["distinct"] and r["tablesApart"] and r["tablesInFront"] and r["inRoom"]


def test_cables_run_like_real_ones():
    r = node()
    assert "flow:1" not in r["linkIds"] and "ct:nas>ct1" in r["linkIds"] and "r:1:s1" in r["linkIds"]
    m = r["media"]
    assert m["u:gw"] == "cable:uplink" and m["p:sw:pc"].startswith("cable:net") and m["p:ap:ph"] == "air:b5"
    assert m["p:ap:tv"] == "air:b24" and m["p:ap:lap"] == "air:b6" and m["r:1:s1"] == "air:mesh" and m["p:host:vm"] == "virtual:virtual"
    assert r["widths"]["uplink"] > r["widths"]["cable"]
    assert r["cableStartsAtPort"] and r["cableEndsAtDevice"] and r["cableTouchesFloor"]     # from the port down to the floor, then up to the table
    assert r["patchSags"]                                                         # a patch cable between two units of a rack sags
    assert r["apCableReachesCeiling"]
    assert r["noneBelowFloor"] and r["allInRoom"] and r["lengthsMatch"] and r["alongEnds"]


def test_radio_flies_from_the_access_point_and_weak_signal_is_slower():
    r = node()
    assert r["airFromAp"]
    q = r["quality"]
    assert q["strong"] == 1 and q["none"] == 1 and q["weak"] < 0.3
    assert r["bands"] == ["b24", "b5", "b6", "b5", "b5", "b24", "b5", "b6", "b5"]


def test_paths_bend_and_hang():
    r = node()
    rp = r["roundPath"]
    assert rp["first"] == [0, 0, 0] and rp["last"] == [1, 0, 1] and rp["corner"] > 0.05   # the corner is rounded, not cut through
    assert abs(r["hang"]["mid"] - 0.7) < 1e-9 and r["hang"]["ends"] == [1, 1]
    assert abs(r["hangFloor"] - 0.022) < 1e-9                                     # a long sag lies on the floor, never below it


def test_filters_keep_the_way_up():
    r = node()
    assert r["problems"] == ["ap", "ap2", "gw", "net", "ph", "sw"]
    assert r["empty"] == 0 and r["levels"] == 4


def test_large_network_stays_square_and_quick():
    r = node()
    assert r["bigNodes"] == 258 and r["bigLinks"] == 257 and r["bigDistinct"] and r["bigInRoom"]
    assert 0.5 < r["bigAspect"] < 2.0
    assert r["bigMs"] < 1500
    assert r["bigIslands"] == 8 and r["bigRacks"] >= 1
    b = r["budget"]
    # names: any device may carry one up to 600 devices (once it is large enough on screen and there is room), so a large network
    # is named where the camera looks; only a huge one keeps the names to the network gear
    assert b["small"]["labelsAll"] and b["big"]["labelsAll"] and not b["huge"]["labelsAll"] and b["big"]["labelsMax"] == 600
    assert b["big"]["tubeSides"] < b["small"]["tubeSides"]
    assert b["soft"]["maxPackets"] <= 300 and not b["soft"]["shadows"] and b["big"]["lodFrom"] is not None


def test_models_are_small_closed_and_carry_tokens_only():
    r = node()
    assert r["normalsOk"] and r["inSpec"]
    for t, m in r["models"].items():
        assert m["tri"], t
        assert 0 < m["v1"] <= m["v0"] <= 2400, (t, m)                           # the simple model is never bigger than the full one
    without = {t for t, m in r["models"].items() if "led" not in m["toks"]}
    assert without <= {"rotor", "fantop", "beacon", "internet", "phone", "tablet"}, without   # every device has a status light (phones: the screen)
    assert "mark" in r["models"]["unknown"]["toks"] and "cardboard" in r["models"]["unknown"]["toks"]   # the box with a question mark
    assert "pcb" in r["models"]["sbc"]["toks"] and "screen" in r["models"]["laptop"]["toks"] and "lamp" in r["models"]["bulb"]["toks"]
    assert r["models"]["phone"]["scale"] > 1                                      # small things are shown a little larger than life
    assert r["switchPorts"][0] == r["switchPorts"][4]                             # port 25 of a 24-port switch wraps round
    assert r["tokenCount"] <= 48                                                  # the palette has room for every token


def test_palette_comes_from_the_design_tokens():
    r = node()
    p = r["pal"]
    assert p["finite"] and p["size"] == 48 * 4
    assert p["glow"][:6] == [0.9, 0.95, 0.55, 1, 0.85, 1] and p["glow"][6:] == [0, 0]   # lights and screens glow, shells are lit
    assert p["ringFollowsAccent"]                                                 # another accent, another light ring: no colour of its own
    assert sum(p["bodyLight"][:3]) > sum(p["bodyDark"][:3]) + 1                   # friendly light shells, dark slate at night
    assert sum(p["floorLight"][:3]) > sum(p["floorDark"][:3]) + 1


def test_cable_tube_and_helpers():
    r = node()
    assert r["tube"]["verts"] == 3 * 6 * 6 and r["tube"]["normals"] and r["tube"]["radiusOk"]
    assert r["gpu"] == [True, True, False, False, False, True]
    c = r["colors"]
    assert [round(x * 255) for x in c[0][:3]] == [12, 133, 116] and c[0][3] == 1
    assert [round(x * 255) for x in c[1][:3]] == [170, 187, 204]
    assert abs(c[2][3] - 0.14) < 1e-9 and c[3] == [1, 2, 3, 4]
    a, b, d = r["dots"]
    assert a["n"] == 3 and abs(a["carry"] - 0.5) < 1e-9 and not a["big"]
    assert b["n"] == 14 and b["big"] and b["carry"] <= 400
    assert d["n"] == 1


def test_camera_starts_close_on_the_rack_and_the_main_table():
    r = node()
    assert r["centre"] == [800, 450] and r["behind"] is None
    assert r["mainZone"] == "net:b"                                               # the network table with most devices
    assert r["focusInView"] and r["rackPx"] > 200                                 # rack and main table fill the picture
    assert r["roomInView"]                                                        # zooming out reaches the whole room
    assert r["roomInViewPhone"]


def test_containers_are_blades_in_a_tray_and_devices_are_larger_than_life():
    r = node()
    b = r["blades"]
    assert b["type"] == "blade" and b["tray"] and b["tone"] == b["hostTone"] and b["spacing"] == 0.17
    assert r["scaleOk"]                                                           # never wider or deeper than its cell
    assert r["bigger"]["phone"] > 1.5 and r["bigger"]["laptop"] > 1.2


def test_assets_are_shipped_and_loaded_in_order():
    html = read(WEB, "index.html")
    for rel in ("board/models3d.js", "board/room3d.js", "board/scene3d.js", "css/scene3d.css"):
        assert os.path.isfile(os.path.join(WEB, rel)), rel
        assert rel in html, rel
    assert html.index("board/tree.js") < html.index("board/models3d.js") < html.index("board/room3d.js") < html.index("board/scene3d.js")


def test_modules_are_english_only_without_text_for_people_or_colours():
    for name in ("scene3d.js", "room3d.js", "models3d.js"):
        src = read(WEB, "board", name)
        assert not re.search(r"[äöüÄÖÜß]", src), name
        # every text a person reads goes through t(...): el() with a text argument only gets a t() call, a title or a symbol
        for m in re.finditer(r"el\('[a-z]+', '[^']*', '([^']+)'\)", src):
            assert not re.search(r"[A-Za-z]{2}", m.group(1)), m.group(0)
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b(?!')", src.replace("'#", "")), name        # no colour literal of its own


def test_view_falls_back_to_the_board_without_acceleration():
    views = read(WEB, "js", "views.js")
    assert "LL.Scene3D.available()" in views and "s3d.fallback" in views and "s3d.try_anyway" in views
    assert "LL.Scene3D.canTry()" in views
    src = read(WEB, "board", "scene3d.js")
    assert "failIfMajorPerformanceCaveat: true" in src
    assert "webglcontextlost" in src


def test_frame_budget_follows_the_motion_setting():
    src = read(WEB, "board", "scene3d.js")
    assert "const MOTION = { auto: 30, full: 60, saver: 15, off: 0 }" in src     # the same steps as the dots of the flat board (B4)
    assert "const IDLE = { auto: 12, full: 24, saver: 6, off: 0 }" in src         # lights and fans at a calm idle rate
    assert "prefers-reduced-motion" in src and "IntersectionObserver" in src and "doc.hidden" in src
    assert "st.idleFps = reduced() || soft ? 0 : IDLE[m]" in src                  # reduced motion and software rendering: no idle animation
    assert "if (!frame.dots || reduced() || !st.fpsCap" in src                     # no packets with reduced motion or motion off
    assert "ANGLE_instanced_arrays" in src                                         # one draw per model, not per device


def test_every_key_is_in_the_keyboard_help_and_all_languages():
    a11y = read(WEB, "js", "a11y.js")
    for key in ("a11y.help.s3d_turn", "a11y.help.s3d_tilt", "a11y.help.s3d_zoom", "a11y.help.s3d_reset", "a11y.help.s3d_walk"):
        assert key in a11y
    src = read(WEB, "board", "scene3d.js")
    for k in ("'ArrowLeft'", "'ArrowUp'", "'PageDown'", "'PageUp'", "'Home'", "'End'", "'Enter'", "'0'", "'+'", "'-'"):
        assert k in src, k
    en = json.loads(read(I18N, "en.json"))
    keys = [k for k in en if k.startswith(("s3d.", "netview.3d", "netview.now_3d", "a11y.help.s3d", "cmdk.kw.network3d"))]
    assert len(keys) >= 30
    for k in ("s3d.key.cable", "s3d.key.band", "s3d.key.asleep", "s3d.key.alarm", "s3d.place.rack", "s3d.place.table", "s3d.place.ceiling"):
        assert k in en and ("'" + k + "'") in src, k
    for lang in ("de", "fr", "es", "nl", "it"):
        other = json.loads(read(I18N, lang + ".json"))
        assert all(other.get(k) for k in keys), lang
        assert "{band}" in other["s3d.key.band"] and "{n}" in other["s3d.place.rack"] and "{name}" in other["s3d.place.table"]


def test_palette_has_a_command_for_the_3d_view():
    pal = read(WEB, "js", "palette.js")
    assert "'#/network?v=3d'" in pal
    views = read(WEB, "js", "views.js")
    assert "FACES.includes(asked)" in views


def test_wireless_signal_reaches_the_view():
    """The 3D view slows and pales the packets of a weak wireless device: the map gives the signal of a radio link (memory only)."""
    mm = read(ROOT, "lanloom", "mapmodel.py")
    assert "_signal_of(signals, dev)" in mm and "roamwatch.signals(now)" in mm
    tree = read(WEB, "board", "tree.js")
    assert "signal: typeof p.signal === 'number' ? p.signal : null" in tree


def test_roamwatch_gives_signals_only_while_the_controller_delivers():
    from lanloom import portfront
    from lanloom.mapmodel import _phys_fact, _signal_of
    rw = portfront.RoamWatch()
    rw.feed([{"id": "02:4C:4C:00:00:16", "ap": "x", "band": "5ghz", "signal": -52, "name": "p"},
             {"id": "02:4c:4c:00:00:17", "ap": "x", "band": "5ghz", "signal": None, "name": "q"}], now=1000.0)
    sig = rw.signals(1000.0)
    assert sig == {"024c4c000016": -52}                                           # keys with only their hex digits, no empty readings
    assert rw.signals(1000.0 + 600) == {}                                         # a silent controller gives no signal at all
    assert _signal_of(sig, {"mac": "02-4c-4c-00-00-16"}) == -52 and _signal_of(sig, {"mac": ""}) is None
    link = {"child": "c", "port": None, "own_port": None, "medium": "radio", "band": "5ghz", "ssid": "Home", "source": "controller"}
    phys = {"infra": set(), "nodes": {}, "infra_all": set()}
    assert _phys_fact(link, phys, -52)["signal"] == -52
    assert "signal" not in _phys_fact(link, phys, None)
    assert "signal" not in _phys_fact(dict(link, medium="wired"), phys, -52)    # only radio links carry a signal


def test_streamed_buffers_hold_everything_that_is_drawn():
    """Packets and wave rings are streamed every frame: the buffer holds all of them and the draw counts what was uploaded
    (a ring buffer sized for 54 instead of 60 floats per ring made a browser refuse the draw: vertex buffer not big enough)."""
    src = read(WEB, "board", "scene3d.js")
    assert "const RING_FLOATS = 6 * 10;" in src and "st.rings.length * RING_FLOATS" in src
    assert "Math.floor(data.length / 10)" in src and "Math.floor(data.length / 9)" in src
    assert "* 54" not in src


def test_labels_stay_inside_the_picture():
    """Signs and rack cards are measured fresh for the clamp to the picture, every size again once the web font is there, and the
    rising "zzz" only shows where all three letters fit (a layout check found 5 px of labels beyond the right edge at 390)."""
    src = read(WEB, "board", "scene3d.js")
    assert "measure(s.e, true)" in src and "measure(rc.e, true)" in src
    assert "doc.fonts.ready.then" in src and "delete e2._size" in src
    assert "p.x > w - 28" in src
