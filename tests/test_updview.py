"""The update dialog: release notes as calm text (never markup) and the update as a list of stages (js/updview.js under Node).

The notes come from the release feed. They are cut into headings, paragraphs and bullet lists and drawn with element calls and text only,
so a ``<script>`` in a note shows as letters. The stage list follows the real states of the updater sidecar (updater/engine.py) in their real order.
"""
import json
import re
from pathlib import Path

import pytest

from _board_node import run_node

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "lanloom" / "web"
LANGS = ("en", "de", "es", "fr", "it", "nl")


@pytest.fixture(scope="module")
def out():
    return run_node("updview_test.js")


def test_notes_become_headings_paragraphs_and_lists_without_marks(out):
    kinds = [b["type"] for b in out["blocks"]]
    assert kinds == ["p", "h", "ul", "h", "ul", "h", "p"]
    assert [b["key"] for b in out["blocks"] if b["type"] == "h"] == ["fixed", "security", None]
    assert out["blocks"][2]["items"] == ["Image scan: the two new advisories, CVE-2026-1 and the notes, are recorded.", "Second point continues here"]
    assert out["blocks"][6]["text"] == "A paragraph over two lines."
    joined = " ".join(out["texts"])
    assert "###" not in joined and "**" not in joined and "`" not in joined and "https://" not in joined
    assert out["tags"] == ["p", "h4", "ul", "li", "li", "h4", "ul", "li", "h4", "p"]


def test_markup_in_a_note_is_text_and_never_an_element(out):
    html = "<script>alert(1)</script> and <img src=x onerror=alert(2)>"
    assert html in out["texts"]
    assert "script" not in out["tags"] and "img" not in out["tags"]
    src = (WEB / "js" / "updview.js").read_text(encoding="utf-8")
    assert "innerHTML" not in src and "insertAdjacent" not in src and "document.write" not in src and "outerHTML" not in src


def test_the_length_is_limited(out):
    assert out["limited"]["items"] <= 40 and out["limited"]["longest"] <= 320 and out["limited"]["more"] is True
    assert out["huge"]["more"] is True and out["huge"]["chars"] <= 960
    assert out["empty"] == [[], [], []]


def test_the_stages_follow_the_real_run_in_order(out):
    s = out["steps"]
    order = "verify pull selftest probe backup swap health renew".split()
    assert [x.split(":")[0] for x in s["pending"].split()] == order
    run = {k: s[k].split() for k in ("verify", "pull", "selftest", "probe", "backup", "swap", "health")}
    for i, key in enumerate(("verify", "pull", "selftest", "probe", "backup", "swap", "health")):
        states = [x.split(":")[1] for x in run[key]]
        assert states[:i] == ["done"] * i and states[i] == "run" and set(states[i + 1:]) == {"todo"}
    assert s["verify_start"] == s["verify"]                                            # state "pulling" before the check reports: still the signature


def test_a_stage_that_is_not_part_of_the_run_is_not_listed(out):
    s = out["steps"]
    assert "verify" not in s["unsigned"] and "renew" not in s["no_renew"]               # local test image / updater that cannot renew
    assert "renew" not in s["sidecar_already_new"]                                       # an updater that already is as new as the target has nothing to renew
    assert "renew" not in s["installed_renew_skipped"] and "renew" not in s["installed_renew_gone"]


def test_a_stopped_run_marks_the_stage_it_stopped_at(out):
    s = out["steps"]
    assert "probe:fail" in s["failed_probe"] and "selftest:done" in s["failed_probe"] and "backup:todo" in s["failed_probe"]
    assert "verify:fail" in s["failed_verify"] and "pull:todo" in s["failed_verify"]
    assert "swap:done" in s["rolled_back"] and "health:fail" in s["rolled_back"]
    assert s["failed_old_updater"] is None and s["idle_nothing"] is None               # an updater without "stage": the message alone


def test_after_the_restart_the_list_shows_the_renewal(out):
    s = out["steps"]
    assert s["installed_waiting"].endswith("health:done renew:run") and s["installed_renewing"].endswith("health:done renew:run")
    assert s["installed_renewed"].endswith("health:done renew:done") and s["installed_renew_failed"].endswith("health:done renew:fail")
    assert "todo" not in s["installed_renewed"]


def test_every_stage_is_drawn_with_a_mark_and_a_word_for_the_screen_reader(out):
    li = out["rendered"]["li"]
    assert [x["state"] for x in li][:4] == ["done", "done", "done", "run"] and out["rendered"]["markHidden"] is True
    assert "[update.step.state.run]" in li[3]["text"]


def keys_used():
    src = (WEB / "js" / "updview.js").read_text(encoding="utf-8")
    order = re.search(r"const ORDER = \[([^\]]*)\]", src).group(1)
    ids = re.findall(r"'(\w+)'", order)
    heads = re.search(r"const HEADINGS = \{([^}]*)\}", src).group(1)
    names = re.findall(r"(\w+): 1", heads)
    states = ("todo", "run", "done", "fail")
    return ({"update.step." + i for i in ids} | {"update.notes.h." + n for n in names} | {"update.step.state." + s for s in states}
            | {"update.steps.label"})


def test_the_texts_exist_in_every_language():
    need = keys_used()
    assert len(need) == 19
    for lang in LANGS:
        have = json.loads((ROOT / "lanloom" / "i18n" / (lang + ".json")).read_text(encoding="utf-8"))
        assert need <= set(have), (lang, sorted(need - set(have)))


def test_the_dialog_uses_the_module_and_the_page_loads_it():
    views = (WEB / "js" / "views.js").read_text(encoding="utf-8")
    assert "UV.parseNotes(" in views and "UV.renderNotes(" in views and "UV.updateSteps(" in views
    assert "h('pre', { class: 'release-notes' }" not in views                          # no more raw notes
    index = (WEB / "index.html").read_text(encoding="utf-8")
    assert index.index("js/updview.js") < index.index("js/views.js")
    assert '"js/updview.js"' in (ROOT / "lanloom" / "main.py").read_text(encoding="utf-8")


def test_the_phone_header_controls_are_a_fingertip_wide_and_high():
    css = (WEB / "css" / "handy.css").read_text(encoding="utf-8")
    assert re.search(r"\.topbar__brand \{[^}]*min-height: 44px; min-width: 44px", css)
    assert re.search(r"\.topbar \.update-pill \{[^}]*height: 44px[^}]*min-width: 44px", css)
