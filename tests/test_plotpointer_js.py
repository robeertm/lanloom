"""O16: a plot's read-out stays after a tap on the phone (touch sends pointerleave right after pointerup), mouse unchanged."""
from pathlib import Path

from _board_node import run_node

WEB = Path(__file__).resolve().parents[1] / "lanloom" / "web"


def test_touch_reading_stays_five_seconds_and_ends_on_tap_elsewhere_other_plot_or_cancel():
    out = run_node("plotpointer_test.js")
    assert out["afterLift"] == 0 and out["at4900"] == 0 and out["at5100"] == 1
    assert out["tapBeside"] == 1 and out["otherPlot"] == 1 and out["cancel"] == 1
    assert out["stray"] == 0


def test_mouse_reading_follows_and_leaves_at_once():
    out = run_node("plotpointer_test.js")
    assert out["mouse"] == {"shown": 1, "hidden": 1}


def test_both_plots_use_the_shared_rule_and_it_is_served():
    for name in ("history.js", "sensors.js"):
        js = (WEB / "js" / name).read_text(encoding="utf-8")
        assert "LL.plotPointer(canvas" in js, name
        assert "'mouseleave'" not in js
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert html.index("js/plotpointer.js") < html.index("js/sensors.js")
    assert "touch-action: pan-y" in (WEB / "css" / "sensors.css").read_text(encoding="utf-8")
