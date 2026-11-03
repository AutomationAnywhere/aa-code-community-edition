"""Shapes confirmed by a macOS TaskBot that ran on a real device (tests/fixtures/live_runs/)."""

import json
from pathlib import Path

from scripts.aa_node_helpers import excel_row_iterator

FIXTURE = Path(__file__).parent / "fixtures" / "live_runs" / "ExcelDownloadLoop_macOS.json"


def _walk(nodes):
    for n in nodes:
        yield n
        yield from _walk(n.get("children", []))
        for b in n.get("branches", []):
            yield from _walk(b.get("children", []))


def _bot():
    return json.loads(FIXTURE.read_text())


def test_excel_row_iterator_matches_the_attribute_a_working_bot_ran_with():
    real = next(a for n in _walk(_bot()["nodes"]) for a in n.get("attributes", []) if a.get("name") == "iterator")
    assert excel_row_iterator("ExcelFile", "rExcelRow") == real


def test_the_open_and_the_close_use_the_session_the_loop_reads():
    nodes = list(_walk(_bot()["nodes"]))
    open_node = next(n for n in nodes if n.get("commandName") == "OpenSpreadsheet")
    close_node = next(n for n in nodes if n.get("commandName") == "CloseSpreadsheet")
    # the session is the Open node's returnTo, not a field on it
    assert open_node["returnTo"]["sessionName"]["string"] == "ExcelFile"
    assert not any(a["name"] == "session" for a in open_node["attributes"])
    close_session = next(a for a in close_node["attributes"] if a["name"] == "session")
    assert "ExcelFile" in json.dumps(close_session)


def test_the_working_bot_opened_the_workbook_for_editing_not_read_only():
    """READ_ONLY made the Excel row iterator fail on macOS with 'Unable to fetch values for range'."""
    open_node = next(n for n in _walk(_bot()["nodes"]) if n.get("commandName") == "OpenSpreadsheet")
    mode = next(a for a in open_node["attributes"] if a["name"] == "fileAccessMode")
    assert mode["value"]["string"] == "EDIT"
