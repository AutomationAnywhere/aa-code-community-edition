"""Close what you open: a bot that opens a workbook, document, session or connection must close it itself, on every path.
The next bot on the same runner must start from a clean slate."""
import glob
import json
import os

import pytest

from scripts.bot_builder import find_unclosed_sessions


def _session(name):
    return {"type": "SESSION", "sessionName": {"type": "STRING", "string": name}, "sessionTarget": "LOCAL"}


def open_excel(name="Book"):
    return {"uid": "o" + name, "commandName": "OpenSpreadsheet", "packageName": "Excel_MS", "disabled": False,
            "attributes": [], "returnTo": _session(name)}


def close_excel(name="Book", save=True):
    return {"uid": "c" + name, "commandName": "CloseSpreadsheet", "packageName": "Excel_MS", "disabled": False,
            "attributes": [{"name": "session", "value": {"type": "SESSION", "sessionName": {"type": "STRING", "string": name}}},
                           {"name": "isSave", "value": {"type": "BOOLEAN", "boolean": save}}]}


def excel_node(command, name="Book", uid=None):
    return {"uid": uid or "x" + command, "commandName": command, "packageName": "Excel_MS", "disabled": False,
            "attributes": [{"name": "session", "value": {"type": "SESSION", "sessionName": {"type": "STRING", "string": name}}}]}


def try_node(body, catch=(), final=()):
    branches = []
    if catch:
        branches.append({"uid": "catch", "commandName": "catch", "packageName": "ErrorHandler", "children": list(catch), "attributes": []})
    if final:
        branches.append({"uid": "fin", "commandName": "finally", "packageName": "ErrorHandler", "children": list(final), "attributes": []})
    return {"uid": "try", "commandName": "try", "packageName": "ErrorHandler", "children": list(body), "branches": branches, "attributes": []}


def step(children):
    return {"uid": "s", "commandName": "step", "packageName": "Step", "children": children, "attributes": []}


def test_an_opened_workbook_that_is_never_closed_is_flagged():
    out = find_unclosed_sessions([step([open_excel("Book")])])
    assert len(out) == 1 and "Book" in out[0] and "OpenSpreadsheet" in out[0] and "close" in out[0].lower()


def test_open_then_close_is_clean():
    assert find_unclosed_sessions([step([open_excel(), close_excel()])]) == []


def test_closing_a_different_session_does_not_count():
    assert len(find_unclosed_sessions([step([open_excel("A"), close_excel("B")])])) == 1


def test_a_close_only_inside_the_try_leaves_it_open_when_a_step_fails():
    nodes = [try_node([open_excel(), close_excel()], catch=[{"uid": "x", "commandName": "assign", "packageName": "String", "attributes": []}])]
    out = find_unclosed_sessions(nodes)
    assert len(out) == 1 and "fails" in out[0]


def test_closing_in_the_catch_as_well_is_clean():
    assert find_unclosed_sessions([try_node([open_excel(), close_excel()], catch=[close_excel()])]) == []


def test_closing_in_a_finally_is_clean():
    assert find_unclosed_sessions([try_node([open_excel()], final=[close_excel()])]) == []


def test_closing_after_the_try_is_clean():
    assert find_unclosed_sessions([try_node([open_excel()]), close_excel()]) == []


def test_other_packages_are_covered():
    json_open = {"uid": "j", "commandName": "StartSession", "packageName": "Json", "attributes": [], "returnTo": _session("Post")}
    db_connect = {"uid": "d", "commandName": "connect", "packageName": "Database", "attributes": [
        {"name": "session", "value": {"type": "SESSION", "sessionName": {"type": "STRING", "string": "Default"}}}]}
    out = find_unclosed_sessions([json_open, db_connect])
    assert len(out) == 2


def test_disabled_nodes_are_ignored():
    n = open_excel(); n["disabled"] = True
    assert find_unclosed_sessions([n]) == []


FIXTURES = sorted(glob.glob(os.path.join(os.path.dirname(__file__), "fixtures", "real_bots", "*.json")))


@pytest.mark.parametrize("path", FIXTURES, ids=[os.path.basename(p) for p in FIXTURES])
def test_report_on_the_real_bots_in_the_fixtures(path):
    """Not a pass/fail on the author's bots: this prints what the rule would say so false positives are visible."""
    content = json.load(open(path))
    nodes = content.get("nodes") if isinstance(content, dict) else None
    if nodes is None:
        pytest.skip("not a bot")
    for line in find_unclosed_sessions(nodes):
        print(os.path.basename(path), "->", line)


def test_a_workbook_written_to_and_closed_without_saving_is_flagged():
    out = find_unclosed_sessions([step([open_excel(), excel_node("SetCell"), close_excel(save=False)])])
    assert len(out) == 1 and "Book" in out[0] and "save" in out[0].lower()


def test_a_workbook_written_to_and_closed_with_save_is_clean():
    assert find_unclosed_sessions([step([open_excel(), excel_node("SetCell"), close_excel(save=True)])]) == []


def test_a_workbook_saved_explicitly_before_a_no_save_close_is_clean():
    assert find_unclosed_sessions([step([open_excel(), excel_node("SetCell"), excel_node("SaveSpreadSheet"), close_excel(save=False)])]) == []


def test_a_read_only_workbook_may_close_without_saving():
    assert find_unclosed_sessions([step([open_excel(), excel_node("GetSingleCell"), close_excel(save=False)])]) == []
