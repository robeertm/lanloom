#!/usr/bin/env python3
"""Language gap report: per language, missing and orphaned keys, texts equal to English, English leftovers.

Usage: python3 scripts/i18n_gaps.py [--json]
Exit code 1 when a language has missing/orphaned keys or English leftover words (fast check, no server needed).
The same rules run as tests/test_i18n_gaps.py in the gate.
"""
import json
import re
import sys
from pathlib import Path

I18N = Path(__file__).resolve().parent.parent / "lanloom" / "i18n"
# Words that exist in English only (none of them is a word of de/fr/es/nl/it): a translated text containing one is only half translated.
ENGLISH_ONLY = re.compile(r"\b(the|your|you|which|this|these|those|from|are|have|when|will|can't|don't|doesn't|isn't|its|about|please|click|then|there|their)\b", re.I)
_STRIP = re.compile(r"\{[^{}]*\}|`[^`]*`|https?://\S+")


def load(lang):
    out = {}
    for name in ("%s.json" % lang, "board.%s.json" % lang):
        p = I18N / name
        if p.exists():
            out.update(json.loads(p.read_text("utf-8")))
    return out


def languages():
    return sorted(p.stem for p in I18N.glob("*.json") if not p.stem.startswith("board.") and p.stem != "en") + ["en"]


def english_leftovers(text):
    """Distinct English-only words in the prose part of a text (placeholders, code and links removed)."""
    prose = text
    while True:                                   # nested plural constructs: drop the braces, keep the words
        nxt = _STRIP.sub(" ", prose)
        if nxt == prose:
            break
        prose = nxt
    return sorted({w.lower() for w in ENGLISH_ONLY.findall(prose)})


def report():
    en = load("en")
    out = {}
    for lang in languages():
        if lang == "en":
            continue
        have = load(lang)
        same = [k for k, v in have.items() if k in en and v == en[k] and len(re.findall(r"[^\W\d_]{3,}", v)) >= 1]
        left = {k: english_leftovers(v) for k, v in have.items()}
        out[lang] = {
            "missing": sorted(set(en) - set(have)),
            "orphaned": sorted(set(have) - set(en)),
            "same_as_english": len(same),
            "english_leftover": {k: w for k, w in left.items() if w},
        }
    return out


def main(argv):
    data = report()
    if "--json" in argv:
        print(json.dumps(data, indent=1, ensure_ascii=False))
    else:
        print("%-4s %8s %9s %8s %9s" % ("lang", "missing", "orphaned", "same-en", "leftover"))
        for lang, d in data.items():
            print("%-4s %8d %9d %8d %9d" % (lang, len(d["missing"]), len(d["orphaned"]), d["same_as_english"], len(d["english_leftover"])))
            for k, w in list(d["english_leftover"].items())[:10]:
                print("     %s: %s" % (k, ", ".join(w)))
    return 1 if any(d["missing"] or d["orphaned"] or d["english_leftover"] for d in data.values()) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
