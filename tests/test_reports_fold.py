"""Reports view: folded sections and the top findings are wired in the page script and styled, in all languages."""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent / "lanloom"


def test_reports_view_folds_sections_and_lists_top_findings():
    js = (ROOT / "web/js/reports.js").read_text()
    css = (ROOT / "web/css/reports.css").read_text()
    assert "h('details', { class: 'rp-sec'" in js and "h('summary'" in js
    assert "ll-rp-folded" in js and "topFindings" in js and "slice(0, 3)" in js
    assert ".rp-top__btn" in css and ".rp-sec__chev" in css and "min-height: 44px" in css


def test_top_findings_title_in_every_language():
    for lang in ("de", "en", "es", "fr", "it", "nl"):
        data = json.loads((ROOT / f"i18n/{lang}.json").read_text())
        assert data.get("reports.top")
