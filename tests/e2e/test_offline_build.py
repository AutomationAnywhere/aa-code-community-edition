"""Offline proof: each automation type is built through the skill's catalog-validated pipeline and passes the
skill's own self-checks. Needs only the local catalog (no Control Room connection)."""

from __future__ import annotations
import json

import pytest

from scripts.aa_assets import lint_interface
from tests.e2e import builders as B
from tests.e2e.live import commands_in


@pytest.mark.parametrize("name", list(B.BUILDS))
def test_builds_and_passes_self_checks(catalog, name):
    target, build = B.BUILDS[name]
    content = build(catalog)
    assert B.self_check(content) == []
    assert lint_interface(content["variables"], name) == []          # every input/output described, bSuccess/sErrorMessage present
    assert {p["name"] for p in content["packages"]} >= {p for p, _ in commands_in(content)}  # packages[] covers every node
    json.dumps(content)                                              # serializable


def test_api_task_does_get_put_and_parses(catalog):
    cmds = commands_in(B.build_api_task(catalog))
    assert {("Rest", "restGet"), ("Rest", "restPut"), ("Json", "StartSession"), ("Json", "GetNodeValue"), ("Json", "EndSession")} <= cmds


@pytest.mark.parametrize("target", ["taskbot_macos", "taskbot_windows"])
def test_taskbots_download_read_update_and_verify(catalog, target):
    cmds = commands_in(B.build_taskbot(catalog, target))
    assert {("Browser", "downloadFile"), ("TextFile", "ReadFile"), ("LogToFile", "logToFile"),
            ("Json", "GetNodeValue"), ("SystemVariablesPackage", "GetSystemVariables")} <= cmds


def test_same_logic_on_both_platforms(catalog):
    mac = commands_in(B.build_taskbot(catalog, "taskbot_macos"))
    win = commands_in(B.build_taskbot(catalog, "taskbot_windows"))
    assert mac == win


def test_target_gate_matches_platform(catalog):
    """A macOS-only command must be refused for Windows (and the reverse), proving the target check is live."""
    from scripts.bot_builder import UnsupportedForTargetError, validate_command_for_target
    mac_only = [(pk, ck) for pk, p in catalog.items() for ck, c in p["commands"].items()
                if c["allowedAgentTargets"] == ["MAC_OS"]]
    if not mac_only:
        pytest.skip("tenant catalog has no MAC_OS-only command")
    with pytest.raises(UnsupportedForTargetError):
        validate_command_for_target(catalog, *mac_only[0], "taskbot_windows")
    validate_command_for_target(catalog, *mac_only[0], "taskbot_macos")


def test_windows_taskbot_falls_back_to_system_env_var_when_system_variables_package_has_no_targets(catalog):
    """SystemVariablesPackage is a custom package whose capabilities differ per Control Room; where it has no agent targets the
    builder must use the standard System package's USERPROFILE instead (seen on a colleague's tenant)."""
    import copy
    cat = copy.deepcopy(catalog)
    for entry in cat["SystemVariablesPackage"]["commands"] if isinstance(cat["SystemVariablesPackage"].get("commands"), list) else []:
        entry["allowedAgentTargets"] = []
    for key, entry in list(cat["SystemVariablesPackage"].get("commands", {}).items() if isinstance(cat["SystemVariablesPackage"].get("commands"), dict) else []):
        entry["allowedAgentTargets"] = []
    content = B.build_taskbot(cat, "taskbot_windows")
    cmds = commands_in(content)
    assert ("System", "systemInformation") in cmds and ("SystemVariablesPackage", "GetSystemVariables") not in cmds
    assert {p["name"] for p in content["packages"]} >= {"System"}
    assert B.self_check(content) == []
