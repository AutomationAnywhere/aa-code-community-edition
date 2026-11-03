"""Regression tests for bugs reported from real onboarding/build sessions on other machines (shared learnings)."""
from __future__ import annotations

import sys

import pytest

from scripts import _deps
from scripts.aa_client import AAClient, PathNotFoundError
from scripts.bot_builder import (
    collect_packages_used, find_lossy_number_conversions, find_unsubtyped_collections, make_node, session_ref,
)


# ---- Json session returnTo must be the nested shape
def test_session_return_to_is_nested_even_when_given_a_bare_name():
    n = make_node("StartSession", "Json", [], return_to={"type": "SESSION", "sessionName": "Post"})
    assert n["returnTo"] == session_ref("Post") == {"type": "SESSION", "sessionName": {"type": "STRING", "string": "Post"}, "sessionTarget": "LOCAL"}
    assert make_node("assign", "String", [], return_to="sOut")["returnTo"] == {"type": "VARIABLE", "variableName": "sOut"}
    already = session_ref("X")
    assert make_node("StartSession", "Json", [], return_to=already)["returnTo"] == already


# ---- a package used only inside a token method must still be in the manifest
def test_packages_used_only_in_token_methods_are_included():
    catalog = {n: {"packageVersion": "1.0"} for n in ("String", "Number", "Rest")}
    nodes = [make_node("assign", "String", [{"name": "sourceString", "value": {"type": "STRING", "expression": "lat=$nLat.Number:toString$"}}])]
    assert [p["name"] for p in collect_packages_used(nodes, catalog)] == ["Number", "String"]


def test_lossy_number_tostring_is_flagged():
    nodes = [make_node("assign", "String", [{"name": "sourceString", "value": {"type": "STRING", "expression": "$nLat.Number:toString$,$sX$"}}])]
    out = find_lossy_number_conversions(nodes)
    assert len(out) == 1 and "nLat" in out[0] and "To string" in out[0]
    assert find_lossy_number_conversions([make_node("assign", "String", [])]) == []


def test_unsubtyped_dictionary_is_flagged():
    vs = [{"name": "dResp", "type": "DICTIONARY"}, {"name": "dOk", "type": "DICTIONARY", "subtype": "STRING"}, {"name": "sX", "type": "STRING"}]
    assert len(find_unsubtyped_collections([], vs)) == 1


# ---- path lookup: a missing folder must read as "not found", never as a similarly named sibling
class _R:
    def __init__(self, items): self._i = items
    def raise_for_status(self): pass
    def json(self): return {"list": self._i}


def _client(monkeypatch, items):
    import scripts.aa_client as C
    c = AAClient("https://x.example", "u", "k")
    monkeypatch.setattr(c, "_headers", lambda: {})
    monkeypatch.setattr(C.requests, "post", lambda *a, **k: _R(items))
    return c


def test_missing_folder_with_similar_siblings_is_path_not_found(monkeypatch):
    items = [{"id": "1", "path": "Automation Anywhere\\Bots\\ClaudesLearnings"}, {"id": "2", "path": "Automation Anywhere\\Bots\\ClaudesLearnings\\X"}]
    c = _client(monkeypatch, items)
    with pytest.raises(PathNotFoundError):
        c.find_file_by_path("Bots\\Claude", workspace="private")
    assert issubclass(PathNotFoundError, ValueError)


def test_single_substring_hit_that_is_not_the_path_is_rejected(monkeypatch):
    c = _client(monkeypatch, [{"id": "1", "path": "Automation Anywhere\\Bots\\ClaudesLearnings"}])
    with pytest.raises(PathNotFoundError):
        c.find_file_by_path("Bots\\Claude")


def test_exact_and_partial_paths_still_resolve(monkeypatch):
    items = [{"id": "1", "path": "Automation Anywhere\\Bots\\Claude"}, {"id": "2", "path": "Automation Anywhere\\Bots\\Claude\\Sub"}]
    assert _client(monkeypatch, items).find_file_by_path("Bots\\Claude")["id"] == "1"
    one = [{"id": "9", "path": "Automation Anywhere\\Bots\\MyProject\\Tools\\Fetch"}]
    assert _client(monkeypatch, one).find_file_by_path("MyProject/Tools/Fetch")["id"] == "9"


def test_ensure_folder_creates_only_what_is_missing(monkeypatch):
    c = AAClient("https://x.example", "u", "k")
    existing = {"Automation Anywhere\\Bots": "11"}
    created = []

    def find(path, workspace=None):
        if path in existing:
            return {"id": existing[path]}
        raise PathNotFoundError(path)

    def create(name, parent):
        created.append((name, parent)); return f"new-{name}"

    monkeypatch.setattr(c, "find_file_by_path", find)
    monkeypatch.setattr(c, "create_folder", create)
    assert c.ensure_folder("Bots\\Claude\\Weather") == "new-Weather"
    assert created == [("Claude", "11"), ("Weather", "new-Claude")]


# ---- dependency venv built by a different Python must not poison the doctor
def test_requests_available_is_false_when_import_crashes(tmp_path, monkeypatch):
    fake = tmp_path / "requests"
    fake.mkdir()
    (fake / "__init__.py").write_text("raise TypeError('unsupported operand type(s) for |: type and type')\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    saved = sys.modules.pop("requests", None)
    try:
        assert _deps.requests_available() is False
    finally:
        sys.modules.pop("requests", None)
        if saved is not None:
            sys.modules["requests"] = saved


def test_only_the_venv_built_for_this_python_is_used(tmp_path, monkeypatch):
    mine = tmp_path / "venv" / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"
    other = tmp_path / "venv" / "lib" / "python2.7" / "site-packages"
    mine.mkdir(parents=True); other.mkdir(parents=True)
    monkeypatch.setattr(_deps, "VENV", tmp_path / "venv")
    assert [str(mine)] == _deps.venv_site_packages()
    assert _deps.venv_python_tag() in (f"python{sys.version_info.major}.{sys.version_info.minor}", "python2.7")


def test_ensure_folder_refuses_to_invent_a_top_level_folder(monkeypatch):
    c = AAClient("https://x.example", "u", "k")
    monkeypatch.setattr(c, "find_file_by_path", lambda p, workspace=None: (_ for _ in ()).throw(PathNotFoundError(p)))
    with pytest.raises(PathNotFoundError, match="Top-level"):
        c.ensure_folder("Nope\\Sub")
