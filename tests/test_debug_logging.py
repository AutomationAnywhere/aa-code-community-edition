"""Logging as a debugging tool: Log to Server (TaskBots and API Tasks) and Log text to file (TaskBots only).

Shapes are checked against a bot the user built in Control Room that ran on a device
(tests/fixtures/live_runs/ExcelDownloadLoop_macOS_logging.json).
"""

import json
from pathlib import Path

import pytest

from scripts.aa_node_helpers import debug_log, logging_variable, make_log_to_file_node
from scripts.bot_builder import compile_steps, make_log_to_server_node
from scripts.build_catalog import load_catalog

FIXTURE = Path(__file__).parent / "fixtures" / "live_runs" / "ExcelDownloadLoop_macOS_logging.json"


def _walk(nodes):
    for n in nodes:
        yield n
        yield from _walk(n.get("children", []))
        for b in n.get("branches", []):
            yield from _walk(b.get("children", []))


def _live(command):
    return [n for n in _walk(json.loads(FIXTURE.read_text())["nodes"]) if n.get("commandName") == command]


def _attrs(node):
    return {a["name"]: a["value"] for a in node["attributes"]}


def test_log_to_server_with_a_variable_token_uses_an_expression_like_the_live_bot():
    live = next(n for n in _live("logToServer") if "expression" in _attrs(n)["textToLog"])
    built = make_log_to_server_node("$sMessage$", variable_names=["sDownloadUrl", "bSuccess"])
    assert _attrs(built)["textToLog"] == _attrs(live)["textToLog"]
    assert _attrs(built)["logLevel"] == _attrs(live)["logLevel"] == {"type": "STRING", "string": "Info"}
    assert _attrs(built)["variables"] == {"type": "VARIABLEMAP", "variableMapNames": ["sdownloadurl", "bsuccess"]}


def test_log_to_server_with_plain_text_stays_a_literal():
    live = next(n for n in _live("logToServer") if "string" in _attrs(n)["textToLog"])
    built = make_log_to_server_node("Opened file", variable_names=["sFilePath"])
    assert _attrs(built)["textToLog"] == _attrs(live)["textToLog"]
    assert _attrs(built)["variables"] == _attrs(live)["variables"]


def test_log_to_file_matches_the_live_node():
    live = _attrs(_live("logToFile")[0])
    built = make_log_to_file_node("$sDownloadsDir$/ExcelDownloadLoop_macOS.txt", "$sMessage$",
                                  append=False, timestamp=False, encoding="ANSI")
    assert _attrs(built) == live


def test_log_to_file_appends_with_a_timestamp_by_default():
    a = _attrs(make_log_to_file_node("/tmp/x.log", "hi"))
    assert a["logOption"]["string"] == "APPEND_FILE" and a["appendTimestamp"]["boolean"] is True
    assert a["filePath"] == {"type": "FILE", "string": "file:///tmp/x.log"}


def test_the_step_compiler_accepts_a_variable_map_for_log_to_server():
    catalog = load_catalog()
    if "LogToFile" not in catalog:
        pytest.skip("needs a catalog with the Log to file package (onboarding)")
    node = compile_steps("taskbot_macos", catalog, [
        {"package": "LogToFile", "command_key": "logtofile#logtoserver",
         "fields": {"textToLog": "x", "logLevel": "Info", "variables": ["sFilePath", "nRowCount"]}}])[0]
    assert _attrs(node)["variables"] == {"type": "VARIABLEMAP", "variableMapNames": ["sfilepath", "nrowcount"]}


def test_logging_variable_is_an_input_that_defaults_to_off():
    v = logging_variable()
    assert v["name"] == "bLogging" and v["type"] == "BOOLEAN" and v["input"] is True
    assert v["defaultValue"]["boolean"] == "false"


def test_debug_log_only_runs_when_the_logging_flag_is_on():
    node = debug_log("Opened file", variables=["sFilePath"], file_path="$sDownloadsDir$/debug.log")
    assert node["commandName"] == "if" and node["packageName"] == "If"
    cond = {a["name"]: a["value"] for a in node["attributes"][0]["attributes"]}
    assert cond["variable"]["expression"] == "$bLogging$" and cond["value"]["boolean"] is True
    inner = [(c["packageName"], c["commandName"]) for c in node["children"]]
    assert inner == [("LogToFile", "logToServer"), ("LogToFile", "logToFile")]


def test_debug_log_for_an_api_task_logs_to_the_server_only():
    node = debug_log("Reached step 3")
    assert [c["commandName"] for c in node["children"]] == ["logToServer"]


def test_debug_log_file_lines_start_with_the_step_text_so_they_are_greppable():
    node = debug_log("Opened file", file_path="/tmp/d.log")
    file_node = node["children"][1]
    assert _attrs(file_node)["logContent"]["string"].startswith("Opened file")


# ------------------------------------------------------------------ size limit (found live, API Task probe)

def test_literal_log_text_over_the_server_limit_is_flagged():
    from scripts.bot_builder import LOG_SIZE_LIMIT, find_oversized_log_text
    ok = make_log_to_server_node("short")
    big = make_log_to_server_node("x" * (LOG_SIZE_LIMIT + 1))
    issues = find_oversized_log_text([{"uid": "s", "commandName": "step", "packageName": "Step", "children": [ok, big]}])
    assert len(issues) == 1 and "silently" in issues[0] and str(LOG_SIZE_LIMIT) in issues[0]


def test_a_log_that_maps_many_variables_with_a_variable_text_gets_a_warning():
    """The user's dropped log had a multi-line text variable AND ten mapped variables (their combined size passed ~1000 chars)."""
    from scripts.bot_builder import find_oversized_log_text
    risky = make_log_to_server_node("$sMessage$", variable_names=[f"v{i}" for i in range(10)])
    issues = find_oversized_log_text([risky])
    assert len(issues) == 1 and "combined" in issues[0]


def test_small_logs_are_not_flagged():
    from scripts.bot_builder import find_oversized_log_text
    assert find_oversized_log_text([make_log_to_server_node("Opened file", variable_names=["sFilePath"])]) == []
