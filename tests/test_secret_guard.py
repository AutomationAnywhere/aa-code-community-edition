from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

GUARD = str(Path(__file__).resolve().parent.parent / "scripts" / "hooks" / "secret_guard.py")
HEX = "9f8e7d6c5b4a39281706f5e4d3c2b1a0"


def run(mode, payload):
    p = subprocess.run([sys.executable, GUARD, mode], input=json.dumps(payload), capture_output=True, text=True)
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else {}), p.stderr


def test_prompt_with_key_is_blocked_without_echoing_it():
    code, out, err = run("prompt", {"prompt": f"my api key is {HEX}"})
    assert out["decision"] == "block" and out.get("suppressOriginalPrompt") is True
    assert HEX not in json.dumps(out) and HEX not in err
    assert "connect.py" in out["reason"]


def test_ordinary_prompt_passes_silently():
    code, out, _ = run("prompt", {"prompt": "build a taskbot"})
    assert code == 0 and out == {}


def test_reading_the_config_or_token_cache_is_denied():
    for tool, inp in [("Read", {"file_path": "/Users/x/.aa-automation-builder/config.json"}),
                      ("Bash", {"command": "cat ~/.aa-automation-builder/config.json"}),
                      ("Bash", {"command": "jq .api_key ~/.aa-automation-builder/token_cache.json"}),
                      ("Grep", {"path": "/Users/x/.aa-automation-builder", "pattern": "api_key"})]:
        _, out, _ = run("pretool", {"tool_name": tool, "tool_input": inp})
        assert out["hookSpecificOutput"]["permissionDecision"] == "deny", (tool, inp)


def test_metadata_only_and_unrelated_commands_are_allowed():
    for tool, inp in [("Bash", {"command": "ls -l ~/.aa-automation-builder/config.json"}),
                      ("Bash", {"command": "python3 scripts/setup.py check"}),
                      ("Read", {"file_path": "/Users/x/proj/README.md"}),
                      ("Read", {"file_path": "/Users/x/.aa-automation-builder/profile.json"})]:
        _, out, _ = run("pretool", {"tool_name": tool, "tool_input": inp})
        assert out == {}, (tool, inp)


def _bash(cmd):
    return run("pretool", {"tool_name": "Bash", "tool_input": {"command": cmd}})[1]


def test_compound_command_with_metadata_only_check_of_the_config_is_allowed():
    """Regression from a live onboarding run: the guard judged the whole line by its first word, so
    'cat <task output>; ...; ls -l ~/.aa-automation-builder/config.json' was denied."""
    assert _bash("cat /tmp/out.txt; echo ---; python3 scripts/setup.py check; ls -l ~/.aa-automation-builder/config.json") == {}
    assert _bash("python3 scripts/setup.py check && ls -l ~/.aa-automation-builder/config.json") == {}


def test_a_read_hidden_inside_a_compound_command_is_still_denied():
    for cmd in ["ls /tmp; cat ~/.aa-automation-builder/config.json",
                "echo hi && jq .api_key ~/.aa-automation-builder/config.json",
                "echo $(cat ~/.aa-automation-builder/config.json)",
                "ls -l ~/.aa-automation-builder/config.json | xargs cat",
                "cat < ~/.aa-automation-builder/config.json"]:
        assert _bash(cmd)["hookSpecificOutput"]["permissionDecision"] == "deny", cmd


def test_reading_the_key_straight_from_the_os_store_or_environment_is_denied():
    for cmd in ["security find-generic-password -s aa-automation-builder -a me@https://x -w",
                "secret-tool lookup service aa-automation-builder account me",
                "echo $AA_API_KEY",
                "printenv AA_API_KEY",
                "env | grep AA_API",
                "cat ~/.aa-automation-builder/secrets/ab12.dpapi"]:
        _, out, _ = run("pretool", {"tool_name": "Bash", "tool_input": {"command": cmd}})
        assert out["hookSpecificOutput"]["permissionDecision"] == "deny", cmd


def test_unrelated_keychain_and_env_commands_are_allowed():
    for cmd in ["security find-identity -v -p codesigning", "env | grep PATH", "echo $HOME",
                "python3 scripts/setup.py check", "python3 scripts/setup.py secure-key"]:
        _, out, _ = run("pretool", {"tool_name": "Bash", "tool_input": {"command": cmd}})
        assert out == {}, cmd
