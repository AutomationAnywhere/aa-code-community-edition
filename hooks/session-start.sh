#!/bin/sh
# Claude Code hook: feeds your recorded learnings into a new session.
# Uses python3 when it works (on Windows that name can be a store placeholder that does nothing), otherwise python.
if python3 -c "" >/dev/null 2>&1; then
  exec python3 "$CLAUDE_PLUGIN_ROOT/scripts/hooks/session_hooks.py" session-start
fi
exec python "$CLAUDE_PLUGIN_ROOT/scripts/hooks/session_hooks.py" session-start
