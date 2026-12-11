#!/bin/sh
# Claude Code hook: stops a tool call that would read the plugin's saved secrets.
# Uses python3 when it works (on Windows that name can be a store placeholder that does nothing), otherwise python.
if python3 -c "" >/dev/null 2>&1; then
  exec python3 "$CLAUDE_PLUGIN_ROOT/scripts/hooks/secret_guard.py" pretool
fi
exec python "$CLAUDE_PLUGIN_ROOT/scripts/hooks/secret_guard.py" pretool
