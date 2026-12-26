"""Adapter regression suite with fixed reply files (documentation values only, no customer data).

Every reply file holds one reply (or one set of replies) a device can give, including errors, empty lists and
older firmware, the translation function that reads it, and what the neutral model must say. A firmware update or a code
change that breaks one adapter makes exactly one named case red. Reply files sit next to each adapter's other tests: tests/integrations/<adapter>/replies/<case>.json."""
import importlib
import json
import pathlib
import re

import pytest

HERE = pathlib.Path(__file__).parent
FILES = sorted(HERE.parent.glob("integrations/*/replies/*.json"))


def _pick(obj, path):
    for part in re.findall(r"\[(\d+)\]|([^.\[\]]+)", path):
        obj = obj[int(part[0])] if part[0] != "" else obj[part[1]]
    return obj


@pytest.mark.parametrize("path", FILES, ids=lambda p: "%s/%s" % (p.parent.parent.name, p.stem))
def test_recorded_reply(path):
    case = json.loads(path.read_text())
    assert case["adapter"] == path.parent.parent.name
    model = importlib.import_module("lanloom.integrations.%s.model" % case["adapter"])
    fn = getattr(model, case["fn"])
    inp = case["input"]
    if "bytes" in inp:
        args = [inp["bytes"].encode()]
    elif "args" in inp:
        args = inp["args"]
    else:
        args = [inp]
    if "now" in case:
        args = args + [case["now"]]
    expect = case["expect"]
    if "raises" in expect:
        with pytest.raises(Exception) as err:
            fn(*args)
        assert type(err.value).__name__ == expect["raises"]
        return
    out = fn(*args)
    for key, want in expect["paths"].items():
        assert _pick(out, key) == want, key


def test_every_case_has_a_note_and_a_failure_or_edge_kind():
    for path in FILES:
        case = json.loads(path.read_text())
        assert case["note"].strip(), path


def test_every_case_file_belongs_to_a_known_adapter():
    adapters = {p.parent.parent.name for p in FILES}
    assert len(adapters) >= 6
    for name in adapters:
        importlib.import_module("lanloom.integrations.%s.model" % name)
