"""Rows and fields a phone and a wide screen show (abnahme B8 to B10), pinned where they belong to the product.

The measure in a real browser (hit areas, cut-off fields, equal card edges, no half row) is the layout checker's job; here the
rules and texts that make it pass stay in place:
- the rows of the data-path lists and the whole row of a switch or choice are a fingertip high on a phone;
- the two cards of the data paths end on the same line;
- an odd number of review cards does not leave a half row;
- the options of the two fields that used to be cut off at 390 px are short in every language, and the raw word "unknown" is not on screen.
"""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "lanloom" / "web"
LANGS = ("en", "de", "es", "fr", "it", "nl")


def css(name):
    return (WEB / "css" / name).read_text(encoding="utf-8")


def phone_block(text):
    """The rules inside the @media (max-width: 700px) blocks of a stylesheet, joined."""
    out, pos = [], 0
    while True:
        i = text.find("@media (max-width: 700px)", pos)
        if i < 0:
            return "\n".join(out)
        j = text.index("{", i)
        depth, k = 1, j + 1
        while depth and k < len(text):
            depth += {"{": 1, "}": -1}.get(text[k], 0)
            k += 1
        out.append(text[j + 1:k - 1])
        pos = k


def test_country_and_device_rows_are_a_fingertip_high_on_a_phone():
    assert re.search(r"\.pw-row\s*\{[^}]*min-height:\s*44px", phone_block(css("paths.css")))


def test_whole_row_of_a_switch_or_choice_is_a_fingertip_high_on_a_phone():
    block = phone_block(css("app.css"))
    assert re.search(r"\.check,\s*\.choice\s*\{[^}]*min-height:\s*44px", block)


def test_cards_of_the_data_paths_end_on_the_same_line():
    grid = re.search(r"\.pw-grid\s*\{([^}]*)\}", css("paths.css")).group(1)
    assert "align-items: stretch" in grid and "align-items: start" not in grid


def test_odd_review_card_takes_the_whole_row():
    assert re.search(r"\.review-grid > \.review-card:last-child:nth-child\(odd\)\s*\{[^}]*grid-column:\s*1 / -1", css("app.css"))


def test_short_source_link_is_a_fingertip_wide_on_a_phone():
    assert re.search(r"\.pc-attr a[^{]*\{[^}]*min-width:\s*44px", phone_block(css("paths_cables.css")))


def texts(lang):
    return json.loads((ROOT / "lanloom" / "i18n" / (lang + ".json")).read_text(encoding="utf-8"))


@pytest.mark.parametrize("lang", LANGS)
def test_select_options_fit_a_phone_field(lang):
    """A native select cannot wrap: its chosen text has to fit about 260 px at 16 px (roughly 31 characters of this font)."""
    tx = texts(lang)
    for key in ("settings.motion.auto", "settings.motion.full", "settings.motion.saver", "settings.motion.off"):
        assert len(tx[key]) <= 34, (lang, key, tx[key])
    assert "{country}" in tx["settings.paths.home.auto"] and len(tx["settings.paths.home.auto"].replace("{country}", "")) <= 16


@pytest.mark.parametrize("lang", LANGS)
def test_no_raw_unknown_word_in_the_certainty_chip(lang):
    tx = texts(lang)
    assert tx["certainty.unknown"].lower() not in ("unknown", "unbekannt", "desconocido", "inconnu", "sconosciuto", "onbekend")
    assert "{unknown}" in tx["wizard.review.lead"]
