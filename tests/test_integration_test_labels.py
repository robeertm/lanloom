"""Every figure a connection test reports has a label in every language.

A source's test() answers (ok, key, details); Settings > Connections shows the details as "— site: Default, devices: 2" and looks
each name up as integ.detail.<name>. A name without a text showed the raw key (integ.detail.site) on the screen. The i18n check
accepts the family integ.detail. as a whole, so this test reads the names the adapters really send and asks for each one."""
import ast
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "lanloom")
I18N = os.path.join(PKG, "i18n")
WIZARD = os.path.join(PKG, "web", "js", "wizard.js")


def _dict_keys(node):
    if isinstance(node, ast.Dict) and node.keys and all(isinstance(k, ast.Constant) and isinstance(k.value, str) for k in node.keys):
        return {k.value for k in node.keys}
    return set()


def _test_figures(func):
    """Names in the details of one test(): dicts returned (also by the inner probe), the third part of a returned tuple,
    and dicts kept in a variable called details."""
    names = set()
    for node in ast.walk(func):
        if isinstance(node, ast.Return) and node.value is not None:
            names |= _dict_keys(node.value)
            if isinstance(node.value, ast.Tuple) and len(node.value.elts) == 3:
                names |= _dict_keys(node.value.elts[2])
        elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "details" for t in node.targets):
            names |= _dict_keys(node.value)
    return names


def reported_figures():
    found = {}
    for base in ("sources", "integrations"):
        for dirpath, _dirs, files in os.walk(os.path.join(PKG, base)):
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(dirpath, name)
                with open(path, encoding="utf-8") as f:
                    tree = ast.parse(f.read(), path)
                for node in ast.walk(tree):
                    if isinstance(node, ast.AsyncFunctionDef) and node.name == "test":
                        for k in _test_figures(node):
                            found.setdefault(k, set()).add(os.path.relpath(path, ROOT))
    # the demo answers the test with its own figures
    with open(os.path.join(PKG, "demo.py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "test_details":
            for sub in ast.walk(node):
                for k in _dict_keys(sub):
                    if k not in ("hub", "mqtt", "snmp", "controller"):
                        found.setdefault(k, set()).add("lanloom/demo.py")
    return found


def load(lang):
    with open(os.path.join(I18N, "%s.json" % lang), encoding="utf-8") as f:
        return json.load(f)


def test_the_reader_finds_the_figures_of_the_adapters():
    found = reported_figures()
    # a reader that silently finds nothing would make the next test pass for nothing
    assert len(found) >= 25, sorted(found)
    for name in ("site", "ssids", "ports", "devices", "clients", "version", "port_forwards", "guests", "retained"):
        assert name in found, name


def test_every_reported_figure_has_a_label_in_every_language():
    found = reported_figures()
    langs = sorted(f[:-5] for f in os.listdir(I18N) if f.endswith(".json") and not f.startswith("board."))
    missing = []
    for lang in langs:
        strings = load(lang)
        for name, where in sorted(found.items()):
            text = strings.get("integ.detail." + name)
            if not text or text.startswith("integ."):
                missing.append("%s: integ.detail.%s (%s)" % (lang, name, ", ".join(sorted(where))))
    assert not missing, "connection test figures without a label:\n" + "\n".join(missing)


def test_the_result_line_never_shows_a_raw_key_or_true_false():
    with open(WIZARD, encoding="utf-8") as f:
        js = f.read()
    # the result line goes through the label and value helpers, not straight through t('integ.detail.' + k)
    assert re.search(r"detailLabel\(k\) \+ ': ' \+ detailValue\(v\)", js)
    assert "t('integ.detail.' + k) + ': '" not in js
    label = re.search(r"function detailLabel\(k\) \{(.+?)\n", js).group(1)
    assert "s === key" in label and "replace(/_/g, ' ')" in label, "a name without a text falls back to plain words"
    value = re.search(r"function detailValue\(v\) \{(.+?)\n  \}", js, re.S).group(1)
    assert "integ.flag.yes" in value and "integ.flag.no" in value
    for lang in ("en", "de"):
        strings = load(lang)
        assert strings["integ.flag.yes"] and strings["integ.flag.no"]
