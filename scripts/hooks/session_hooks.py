"""
session_hooks.py -- Claude Code hooks that make the plugin learn.

  stop          Runs when Claude is about to finish a turn. If this session did real Control Room build/test work, hit
                friction (or did a lot of work), and nothing was recorded yet, it asks Claude -- ONCE per session -- to
                capture verified discoveries with scripts/learnings.py before stopping. Never loops (honors
                stop_hook_active), never blocks twice, never fails loudly (always exits 0).
  session-start Injects this machine's recorded learnings (and a one-line pointer to the playbook) into the new session
                so they are applied even before the build skill is invoked. Every 14 days, when 3 or more learnings are unshared,
                it also tells Claude to ASK the user once whether to look at sharing them (ask mode; nothing is ever sent without a yes).

Wired up in hooks/hooks.json. Pure decision logic lives in decide_stop() so it is unit-tested.
"""

from __future__ import annotations
import json
import re
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from scripts.config import AA_HOME  # noqa: E402

STATE = AA_HOME / "hook_state.json"
WORK_MARKERS = ("save_bot_content", "run_and_capture_output", "run_cases", "run_on_device_and_capture_output", "create_bot")
ERROR_MARKERS = ("Traceback (most recent call last)", "SelfTestExecutionError", "RUN_FAILED", "DEPLOY_FAILED",
                 "HTTPError", "FileCloneReadOnlyError", "UnsupportedForTargetError", "UnknownFieldError",
                 "MissingRequiredFieldError", "repository.exception", "restricted.tags")
#: Work counts only where a marker is CALLED (`client.run_cases(`), so a command that names it (a grep, a test string, a comment) does not.
WORK_CALL = re.compile(r"\b(?:" + "|".join(WORK_MARKERS) + r")\s*\(")
RECORDED = re.compile(r"learnings\.py\"?\s+add\b")
#: Document Automation work (scripts/doc_automation.py commands); its learnings go to the separate "da" domain.
DA_COMMAND = re.compile(r'doc_automation\.py"?\s+(?:import|build-li|create|update|extractor-bot|process|compare)')
MIN_WORK_CALLS_WITHOUT_ERRORS = 10
MIN_ERRORS_TO_NUDGE_DURING_ONBOARDING = 5
MAX_ERROR_RESULT_CHARS = 3000


def _blocks(transcript_text: str):
    """Yield (role, block) for each content block of a Claude Code JSONL transcript."""
    for line in transcript_text.splitlines():
        try:
            e = json.loads(line)
        except Exception:
            continue
        msg = e.get("message") if isinstance(e, dict) else None
        content = msg.get("content") if isinstance(msg, dict) else None
        if isinstance(content, list):
            for b in content:
                if isinstance(b, dict):
                    yield e.get("type"), b


def _is_transcript(text: str) -> bool:
    """True when the text is a Claude Code JSONL transcript (some line is a JSON object), as opposed to plain text."""
    for line in text.splitlines():
        try:
            if isinstance(json.loads(line), dict):
                return True
        except Exception:
            continue
    return False


def _result_text(block: dict) -> str:
    c = block.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return " ".join(x.get("text", "") for x in c if isinstance(x, dict))
    return ""


def analyze(transcript_text: str) -> dict:
    """Judge ACTIONS, not words: the skill's own instructions (which mention these function names and the learnings
    command) appear in every transcript, so counting raw text would make 'already recorded' always true. Work and the
    record command are counted only in tool CALLS Claude made; errors only in tool RESULTS."""
    calls, results = [], []
    onboarding = False
    for role, b in _blocks(transcript_text):
        if b.get("type") == "tool_use":
            onboarding = onboarding or (b.get("name") == "Skill" and "onboarding" in json.dumps(b.get("input", {})))
            calls.append(json.dumps(b.get("input", {})).replace("\\\"", '"'))
        elif b.get("type") == "tool_result":
            text = _result_text(b)
            if len(text) < MAX_ERROR_RESULT_CHARS:     # long results are file reads (docs full of error keywords), not failures
                results.append(text)
    if not calls and not results and not _is_transcript(transcript_text):
        calls, results = [transcript_text], [transcript_text]   # plain text, not a transcript: scan it as is
    # A real transcript with no tool calls is a conversation: its text (skill instructions, injected learnings) names every
    # marker and must not be scanned.
    call_text = "\n".join(calls)
    da = len(DA_COMMAND.findall(call_text))
    return {"work": len(WORK_CALL.findall(call_text)) + da, "da_work": da,
            "errors": sum("\n".join(results).count(m) for m in ERROR_MARKERS),
            "recorded": bool(RECORDED.search(call_text)), "onboarding": onboarding}


def decide_stop(hook_input: dict, transcript_text: str, state: dict):
    """Return (reason_or_None, new_state). Reason is non-None only when Claude should continue once to capture learnings."""
    sid = hook_input.get("session_id") or "unknown"
    if hook_input.get("stop_hook_active") or state.get(sid, {}).get("reminded"):
        return None, state
    a = analyze(transcript_text)
    if a["recorded"] or a["work"] < 2:
        return None, state
    if a["onboarding"] and a["errors"] < MIN_ERRORS_TO_NUDGE_DURING_ONBOARDING:
        return None, state       # onboarding's own self-test and expected permission 403s are not discoveries worth interrupting for
    if a["errors"] < 1 and a["work"] < MIN_WORK_CALLS_WITHOUT_ERRORS:
        return None, state
    state = {**state, sid: {"reminded": True}}
    reason = (
        f"Before you finish: this session did Automation Anywhere build/test work ({a['work']} Control Room operations, "
        f"{a['errors']} error signals) and nothing has been recorded to the plugin's learnings yet. Take a moment to capture "
        "anything you VERIFIED by running it that the references did not already say -- an error and its real cause, an API "
        "behavior, a node/field shape, a platform quirk, a better way to do a step. For each, run:\n"
        f"python3 \"{PLUGIN_ROOT / 'scripts' / 'learnings.py'}\" add --area <api_task|taskbot|ai_skill|ai_agent|rest|json|database|testing|platform|control_room_api|onboarding|prompting|other> "
        "--summary \"<one standalone sentence>\" --detail \"symptom -> cause -> fix\" --evidence \"<the run or response that proved it>\"\n"
        + ("For Document Automation learnings (the learning instance, create/update, the .dw format and import, extraction, tuning, truth data) add "
           "--domain da with --area <li_format|import|extraction|tuning|truth_data|generated_process|other>, and never include "
           "document values or file names.\n" if a.get("da_work") else "")
        + "Skip anything unverified, guessed, or specific to this user's data. If there is genuinely nothing new, say so in one "
        "line. Then tell the user in one sentence that /automation-anywhere:improve lets them review and share these. "
        "Do not redo any work or start anything new."
    )
    return reason, state


def _load_state() -> dict:
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {}


def _save_state(state: dict) -> None:
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(dict(list(state.items())[-200:])))
    except Exception:
        pass


def stop() -> None:
    try:
        hook_input = json.load(sys.stdin)
    except Exception:
        return
    path = hook_input.get("transcript_path")
    try:
        text = Path(path).read_text(errors="ignore") if path else ""
    except Exception:
        return
    reason, state = decide_stop(hook_input, text, _load_state())
    if reason:
        _save_state(state)
        print(json.dumps({"decision": "block", "reason": reason}))


def share_prompt() -> str:
    """The once-every-14-days reminder (ask mode). It only tells Claude to ASK the user; nothing is sent without their yes. Marks itself
    asked, so resuming or clearing a session does not repeat it."""
    from scripts import learnings as L

    due = L.share_due()
    if not due["due"]:
        return ""
    L.mark_asked()
    cli = f'python3 "{PLUGIN_ROOT}/scripts/learnings.py"'
    return (f"AA Code CE sharing reminder: this machine has {due['unsent']} learnings from earlier work that have not been shared. Sharing is optional "
            "and NOTHING is sent without the user's yes. Do not interrupt what the user asked for. After you have answered their first request, "
            "say ONCE, in a sentence or two: the plugin learned some things from their work, and you can show them exactly what would be shared "
            "(already scrubbed of their tenant and personal details) so it improves for everyone; do they want to look (yes / not now / never)? "
            f"YES: follow section 2 of the improve skill (and its GitHub setup steps if `{cli} share --github` says GitHub is not ready). "
            f"NOT NOW: do nothing; it asks again in {L.ASK_EVERY_DAYS} days. NEVER: run `{cli} share --off`. Never share on your own.")


def session_start() -> None:
    from scripts import learnings as L

    parts = []
    rows = L.read_log(L.DOMAINS["build"]["log"])  # general build learnings only; DA ones are read by the document-automation capability
    if rows:
        lines = [f"- [{r['area']}] {r['summary']}" + (f" ({r['detail']})" if r.get("detail") else "") for r in rows[-25:]]
        parts.append(("AA Code CE: this machine has recorded learnings from earlier sessions -- apply them when building "
                      "Automation Anywhere assets (details: scripts/learnings.py show; Document Automation learnings: "
                      "scripts/learnings.py show --domain da):\n" + "\n".join(lines))[:6000])
    try:
        ask = share_prompt()
    except Exception:
        ask = ""                                  # the reminder must never break a session
    if ask:
        parts.append(ask)
    if parts:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "\n\n".join(parts)}}))


if __name__ == "__main__":
    try:
        {"stop": stop, "session-start": session_start}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: None)()
    except Exception:
        pass  # a hook must never break the user's session
    sys.exit(0)
