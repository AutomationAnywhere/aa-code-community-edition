"""Claude Code hooks that keep the Control Room API key out of the conversation.

  secret_guard.py prompt    UserPromptSubmit: block a prompt that contains a key-shaped token.
  secret_guard.py pretool   PreToolUse: deny reading the saved config / token cache.

Limits (be honest about them): a hook can block a prompt but cannot rewrite it, and text the user
submitted may still be kept in local transcript/history. So this catches mistakes; the real
control is that onboarding never asks for the key in chat (scripts/connect.py takes it instead).
Hook output never includes the matched value.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.secret_patterns import find_secrets_in_prompt  # noqa: E402

_SECRET_FILES = re.compile(r"(\.aa-(?:code-ce|automation-builder)[\\/](config|token_cache)\.json|\.aa_config\.json|\.aa_token_cache\.json)")
# Reading the key back out of its other homes: the OS store, the environment, the Windows blob.
_KEY_STORE_READ = re.compile(
    r"(find-(generic|internet)-password[^\n]*(\s-[wg]\b|aa-(?:code-ce|automation-builder))"
    r"|dump-keychain|secret-tool\s+lookup|\bAA_(?:API|PASSWORD)\w*|\.dpapi\b)"
)
_METADATA_ONLY = ("ls", "stat", "test", "[", "file", "wc", "chmod", "shred", "rm")

_PROMPT_REASON = (
    "This message looks like it contains an API key, so it was not sent. Keys typed into chat are kept in "
    "the conversation history. To connect to Control Room safely, run: python3 scripts/connect.py "
    "(it opens a private form on your computer). If this was a real key, generate a new one in "
    "Control Room and revoke the old one."
)


def prompt_hook(payload: dict) -> dict:
    if find_secrets_in_prompt(payload.get("prompt", "")):
        return {"decision": "block", "reason": _PROMPT_REASON, "suppressOriginalPrompt": True}
    return {}


_SEPARATORS = re.compile(r"(\|\||&&|;|\||\n|\$\(|`|\(|\))")


def _bash_reads_secret_file(cmd: str) -> bool:
    """Judge each command in a compound line on its own: a metadata-only command (ls, stat, ...) may
    name the credential files, anything else that names them is a read. A metadata-only command
    piped into another command is refused too, since the pipe could carry the path to a reader."""
    parts = _SEPARATORS.split(cmd)
    for i in range(0, len(parts), 2):
        segment = parts[i]
        if not _SECRET_FILES.search(segment):
            continue
        words = segment.split()
        if not words or words[0] not in _METADATA_ONLY or "<" in segment:
            return True
        if i + 1 < len(parts) and parts[i + 1] == "|":
            return True
    return False


def _deny(why: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": why}}


def pretool_hook(payload: dict) -> dict:
    tool = payload.get("tool_name", "")
    inp = payload.get("tool_input") or {}
    why = ("Reading the saved Control Room credentials is blocked so the API key never enters the conversation. "
           "Use scripts/setup.py check to test the connection.")
    if tool in ("Read", "Grep", "Glob", "NotebookRead"):
        target = " ".join(str(inp.get(k, "")) for k in ("file_path", "path", "pattern"))
        if _SECRET_FILES.search(target):
            return _deny(why)
        if tool == "Grep" and re.search(r"\.aa-(?:code-ce|automation-builder)[\\/]?$", str(inp.get("path", ""))):
            return _deny(why)
    elif tool == "Bash":
        command = str(inp.get("command", ""))
        if _bash_reads_secret_file(command) or _KEY_STORE_READ.search(command):
            return _deny(why)
    return {}


def main(argv=None) -> int:
    mode = (argv or sys.argv[1:] or [""])[0]
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        return 0  # never break the session on malformed hook input
    out = {"prompt": prompt_hook, "pretool": pretool_hook}.get(mode, lambda _p: {})(payload)
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
