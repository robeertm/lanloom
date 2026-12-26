"""Language gap report (scripts/i18n_gaps.py): no missing/orphaned keys and no English leftovers in any translation."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("i18n_gaps", Path(__file__).resolve().parent.parent / "scripts" / "i18n_gaps.py")
gaps = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gaps)


def test_detector_finds_half_translated_text():
    assert gaps.english_leftovers("Cliquez sur the button") == ["the"]
    assert gaps.english_leftovers("Klicke auf den Knopf") == []
    assert gaps.english_leftovers("{n, plural, one {# Gerät} other {# Geräte}} `from` https://x/the") == []


def test_every_language_is_complete_and_free_of_english_leftovers():
    data = gaps.report()
    assert set(data) == {"de", "fr", "es", "nl", "it"}
    for lang, d in data.items():
        assert not d["missing"], "%s misses keys: %s" % (lang, d["missing"][:10])
        assert not d["orphaned"], "%s has keys English lacks: %s" % (lang, d["orphaned"][:10])
        assert not d["english_leftover"], "%s: English words left in the text: %s" % (lang, list(d["english_leftover"].items())[:10])
