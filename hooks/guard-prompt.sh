#!/bin/sh
# Claude Code hook: stops a message that contains your Control Room key before it is sent.
# Uses python3 when it works (on Windows that name can be a store placeholder that does nothing), otherwise python.
if python3 -c "" >/dev/null 2>&1; then
  exec python3 "$CLAUDE_PLUGIN_ROOT/scripts/hooks/secret_guard.py" prompt
fi
exec python "$CLAUDE_PLUGIN_ROOT/scripts/hooks/secret_guard.py" prompt
