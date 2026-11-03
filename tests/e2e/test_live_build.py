"""Live proof, against a real Control Room, that the skill can build and run each kind of automation it claims to.

Everything lands in Bots\\AAClaudeSkill (created on first run, re-used after). The bots are overwritten in place on
every run, so the suite is repeatable.

  * ApiRestRoundTrip     API Task   built, pushed, RUN headlessly, parsed outputs asserted (incl. a failure path)
  * FileRoundTrip_macOS  TaskBot    built, pushed, saved content re-read; RUN on a real Mac only with AA_MAC_RUN_AS_USER_ID
  * FileRoundTrip_Windows TaskBot   built, pushed, saved content re-read; run only with AA_WIN_RUN_AS_USER_ID
                                    (TaskBots have no headless path, so a device run is the only way to execute them)
"""

from __future__ import annotations
import os

import pytest

from tests.e2e import builders as B
from tests.e2e.live import FOLDER_PATH, commands_in

pytestmark = pytest.mark.live

EXPECTED_TYPE = {"api_task": "application/vnd.aa.headlessbot", "taskbot_macos": "application/vnd.aa.taskbot",
                 "taskbot_windows": "application/vnd.aa.taskbot"}


def test_folder_is_at_the_root_of_bots(client, folder_id):
    info = client.get_file_info(folder_id)
    assert info["path"] == FOLDER_PATH
    assert info["folder"] is True
    assert client.find_file_by_path("Automation Anywhere\\Bots", workspace="private")["id"] == info["parentId"]


@pytest.mark.parametrize("name", list(B.BUILDS))
def test_bot_was_created_in_the_folder_with_the_right_type(client, deployed, folder_id, name):
    info = client.get_file_info(deployed[name])
    assert info["path"] == f"{FOLDER_PATH}\\{name}"
    assert info["parentId"] == folder_id
    assert info["type"] == EXPECTED_TYPE[B.BUILDS[name][0]]
    assert info["botStatus"] in ("NEW", "CHECKED_OUT", "DRAFT")      # editable by the API


@pytest.mark.parametrize("name,platform", [("FileRoundTrip_macOS", "MAC_OS"), ("FileRoundTrip_Windows", "WINDOWS")])
def test_taskbot_platform_is_set_correctly(client, deployed, name, platform):
    """The platform shown in Control Room is the file's INTENDED_TARGET tag (set at creation only). A macOS bot
    created without it silently shows up as a Windows bot."""
    assert client.intended_target(client.get_file_info(deployed[name])) == platform


def test_api_task_has_no_platform_tag(client, deployed):
    assert client.intended_target(client.get_file_info(deployed["ApiRestRoundTrip"])) is None


@pytest.mark.parametrize("name", list(B.BUILDS))
def test_saved_content_reads_back_intact(client, catalog, deployed, name):
    saved = client.get_bot_content(deployed[name])
    built = B.BUILDS[name][1](catalog)
    assert commands_in(saved) == commands_in(built)
    assert [v["name"] for v in saved["variables"]] == [v["name"] for v in built["variables"]]
    assert {p["name"] for p in saved["packages"]} == {p["name"] for p in built["packages"]}
    assert B.self_check(saved) == []                                  # still passes the skill's checks after the round trip


# ---------------------------------------------------------------------------- API Task: really run it
def test_api_task_runs_and_returns_the_parsed_values(client, deployed):
    cases = [
        {"name": "GET post 3, PUT an edited title, parse both", "inputs": {"nPostId": 3},
         "check": lambda o: None if (
             o["bSuccess"] is True and o["sErrorMessage"] == ""
             and o["sOriginalTitle"] and isinstance(o["nUserId"], (int, float)) and o["nUserId"] >= 1
             and "200" in o["sGetStatus"] and "200" in o["sPutStatus"]
             and o["sUpdatedTitle"] == o["sOriginalTitle"] + " [edited by AAClaudeSkill]"
             and o["bTitleRoundTripped"] is True) else f"unexpected outputs {o}"},
        {"name": "a custom suffix is honored end to end", "inputs": {"nPostId": 7, "sTitleSuffix": " <suite>"},
         "check": lambda o: None if (o["bSuccess"] and o["sUpdatedTitle"].endswith(" <suite>") and o["bTitleRoundTripped"]) else f"unexpected {o}"},
        {"name": "a post that does not exist fails cleanly (bSuccess false, message set, no crash)", "inputs": {"nPostId": 999999},
         "check": lambda o: None if (o["bSuccess"] is False and o["sErrorMessage"]) else f"expected a clean failure, got {o}"},
    ]
    results = client.run_cases(deployed["ApiRestRoundTrip"], cases, timeout=120)
    failed = [r for r in results if not r["passed"]]
    assert not failed, failed


# ---------------------------------------------------------------------------- TaskBots: run on a real device
def _taskbot_checks(o):
    return None if (o["bSuccess"] is True and o["bUpdateVerified"] is True and o["sTitle"] and o["sErrorMessage"] == "") else f"unexpected outputs {o}"


@pytest.mark.device
def test_macos_taskbot_runs_on_a_real_mac(client, deployed):
    user = os.environ.get("AA_MAC_RUN_AS_USER_ID")
    if not user:
        pytest.skip("set AA_MAC_RUN_AS_USER_ID to a user whose default device is your own Mac")
    out = client.run_on_device_and_capture_output(deployed["FileRoundTrip_macOS"], user, timeout=300)
    assert _taskbot_checks(out) is None, out
    assert out["sTitle"] == "delectus aut autem"                      # jsonplaceholder todo #1, parsed from the downloaded file


@pytest.mark.device
def test_windows_taskbot_runs_on_a_real_windows_pc(client, deployed):
    user = os.environ.get("AA_WIN_RUN_AS_USER_ID")
    if not user:
        pytest.skip("set AA_WIN_RUN_AS_USER_ID to a user whose default device is your own Windows PC")
    out = client.run_on_device_and_capture_output(deployed["FileRoundTrip_Windows"], user, timeout=300)
    assert _taskbot_checks(out) is None, out
