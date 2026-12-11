#!/bin/sh
# Claude Code hook: asks once, at the end of a build session, to record what was verified.
# Uses python3 when it works (on Windows that name can be a store placeholder that does nothing), otherwise python.
if python3 -c "" >/dev/null 2>&1; then
  exec python3 "$CLAUDE_PLUGIN_ROOT/scripts/hooks/session_hooks.py" stop
fi
exec python "$CLAUDE_PLUGIN_ROOT/scripts/hooks/session_hooks.py" stop
