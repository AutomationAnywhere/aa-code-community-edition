from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from scripts.hooks import session_hooks as H

def call(cmd):
    return json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": cmd}}]}})


def result(text):
    return json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "content": text}]}})


def transcript(*lines):
    return "\n".join(lines)


WORK = transcript(call("client.save_bot_content(x)"), call("client.run_cases(y)"))


def test_no_nudge_without_aa_work():
    assert H.decide_stop({"session_id": "s"}, "just chatting about python", {})[0] is None


def test_nudges_once_when_work_and_errors_and_nothing_recorded():
    text = WORK + "\n" + result("SelfTestExecutionError: boom")
    reason, state = H.decide_stop({"session_id": "s"}, text, {})
    assert reason and "learnings.py" in reason and "/automation-anywhere:improve" in reason
    assert H.decide_stop({"session_id": "s"}, text, state)[0] is None        # never twice per session


def test_never_loops_when_stop_hook_already_active():
    assert H.decide_stop({"session_id": "s", "stop_hook_active": True}, WORK + "\n" + result("Traceback (most recent call last)"), {})[0] is None


def test_skips_when_already_recorded():
    text = transcript(WORK, result("Traceback (most recent call last)"), call("python3 scripts/learnings.py add --area rest --summary x"))
    assert H.decide_stop({"session_id": "s"}, text, {})[0] is None


def test_clean_light_session_is_left_alone_but_heavy_clean_session_is_nudged():
    assert H.decide_stop({"session_id": "s"}, WORK, {})[0] is None
    heavy = transcript(*[call("client.run_cases(y)")] * H.MIN_WORK_CALLS_WITHOUT_ERRORS)
    assert H.decide_stop({"session_id": "s2"}, heavy, {})[0]


def test_hook_process_end_to_end(tmp_path, monkeypatch):
    """Run the real script the way Claude Code does: JSON on stdin, JSON decision on stdout, exit 0 always."""
    tr = tmp_path / "t.jsonl"
    tr.write_text(WORK + "\n" + result("RUN_FAILED"))
    script = Path(H.__file__)
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}
    p = subprocess.run([sys.executable, str(script), "stop"], input=json.dumps({"session_id": "e2e", "transcript_path": str(tr)}),
                       capture_output=True, text=True, env=env)
    assert p.returncode == 0
    assert json.loads(p.stdout)["decision"] == "block"
    p2 = subprocess.run([sys.executable, str(script), "stop"], input=json.dumps({"session_id": "e2e", "transcript_path": str(tr)}),
                        capture_output=True, text=True, env=env)
    assert p2.returncode == 0 and p2.stdout.strip() == ""                    # second stop in the same session: silent
    bad = subprocess.run([sys.executable, str(script), "stop"], input="not json", capture_output=True, text=True, env=env)
    assert bad.returncode == 0                                              # garbage in never breaks the session


def test_hooks_json_is_wired_to_existing_script():
    cfg = json.loads((Path(H.PLUGIN_ROOT) / "hooks" / "hooks.json").read_text())
    assert set(cfg["hooks"]) == {"Stop", "SessionStart", "UserPromptSubmit", "PreToolUse"}
    scripts = {"Stop": "session_hooks.py", "SessionStart": "session_hooks.py",
               "UserPromptSubmit": "secret_guard.py", "PreToolUse": "secret_guard.py"}
    wrappers = {"Stop": "stop.sh", "SessionStart": "session-start.sh",
                "UserPromptSubmit": "guard-prompt.sh", "PreToolUse": "guard-tool.sh"}
    for name, ev in cfg["hooks"].items():
        command = ev[0]["hooks"][0]["command"]
        assert command == f'"${{CLAUDE_PLUGIN_ROOT}}/hooks/{wrappers[name]}"'   # a literal path, as the directory requires
        wrapper = Path(H.PLUGIN_ROOT) / "hooks" / wrappers[name]
        assert wrapper.read_text().startswith("#!/bin/sh") and scripts[name] in wrapper.read_text()
        assert os.access(wrapper, os.X_OK)
    for script in set(scripts.values()):
        assert (Path(H.PLUGIN_ROOT) / "scripts" / "hooks" / script).exists()


def test_instructions_that_merely_mention_the_commands_do_not_count():
    """The skill text loaded into every session names save_bot_content and 'learnings.py add'; that must neither count as
    work nor as having recorded something."""
    docs = result("Use client.save_bot_content and run_cases. Record with python3 scripts/learnings.py add --area rest ... "
                  "Traceback (most recent call last)")
    a = H.analyze(docs)
    assert a["work"] == 0 and a["recorded"] is False
    # ...and the same words in an actual tool call do count
    b = H.analyze(call("python3 scripts/learnings.py add --area rest --summary x") + "\n" + call("client.save_bot_content(1)"))
    assert b["work"] == 1 and b["recorded"] is True


def test_long_documentation_reads_are_not_counted_as_errors():
    doc = result("Troubleshooting: DEPLOY_FAILED means ... RUN_FAILED means ... " + "x" * 5000)
    assert H.analyze(WORK + "\n" + doc)["errors"] == 0
    assert H.decide_stop({"session_id": "s"}, WORK + "\n" + doc, {})[0] is None


def test_onboarding_session_with_expected_errors_is_not_nudged():
    skill = json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Skill", "input": {"skill": "automation-anywhere:onboarding"}}]}})
    text = skill + "\n" + WORK + "\n" + result("HTTPError: 403 Forbidden") + "\n" + result("Traceback (most recent call last)")
    assert H.decide_stop({"session_id": "s"}, text, {})[0] is None
    many = text + "\n" + "\n".join(result("Traceback (most recent call last)") for _ in range(5))
    assert H.decide_stop({"session_id": "s2"}, many, {})[0]                 # a genuinely rough onboarding still gets the nudge


def _chat_only_transcript():
    """A real-format transcript with no tool calls whose text (injected learnings, skill wording) names every marker."""
    noisy = "RUN_FAILED HTTPError Traceback (most recent call last) save_bot_content run_cases create_bot run_and_capture_output"
    return transcript(
        json.dumps({"type": "user", "message": {"content": "what are the defaults for X?"}}),
        json.dumps({"type": "attachment", "attachment": {"type": "hook_additional_context", "content": noisy}}),
        json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": noisy}]}}))


def test_conversation_with_no_tool_calls_is_never_nudged():
    """Regression: with no tool calls the old code scanned the raw transcript, so injected learnings counted as work and errors."""
    t = _chat_only_transcript()
    a = H.analyze(t)
    assert a["work"] == 0 and a["errors"] == 0
    assert H.decide_stop({"session_id": "s"}, t, {})[0] is None


def test_a_command_that_only_names_the_markers_is_not_work():
    """Regression: a test string, grep or comment naming save_bot_content / run_cases / create_bot is not a Control Room operation."""
    cmd = call("python - <<'EOF'\nprint('save_bot_content run_cases create_bot run_and_capture_output')\nEOF") \
        + "\n" + call("grep -rn save_bot_content scripts")
    assert H.analyze(cmd)["work"] == 0
    assert H.decide_stop({"session_id": "s"}, cmd + "\n" + result("RUN_FAILED"), {})[0] is None


def test_real_calls_in_a_script_still_count():
    cmd = call("python - <<'EOF'\nc.create_bot(n)\nc.save_bot_content(i, x)\nc.run_and_capture_output(i, {})\nEOF")
    assert H.analyze(cmd)["work"] == 3


def test_plain_text_that_is_not_a_transcript_is_still_scanned():
    """The raw-text fallback stays for input that is not JSONL at all (it is how the hook was first tested)."""
    plain = "c.run_cases(1) c.save_bot_content(2) RUN_FAILED"
    assert not H._is_transcript(plain)
    a = H.analyze(plain)
    assert a["work"] == 2 and a["errors"] == 1
