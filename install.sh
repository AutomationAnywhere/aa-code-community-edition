#!/usr/bin/env bash
# One-command install of the AA Code CE plugin from THIS folder (no GitHub needed).
# Unzip into your home folder first (and leave it there) (e.g. ~/automation-anywhere) -- Claude Code keeps pointing at this folder.
# Run with:  bash install.sh   Re-run it with a newer unzipped version to update.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# macOS protects Downloads, Desktop and Documents: Terminal (and later Claude Code) may be refused access to files there
# ("Operation not permitted"), and a folder moved or replaced under an open Terminal window leaves it with a dead working
# directory. Catch both early with plain instructions.
if [ ! -r "$DIR/.claude-plugin/plugin.json" ]; then
  echo "Can't read the plugin files in $DIR (macOS probably blocked access). Move the folder to your home folder in Finder,"
  echo "open a NEW Terminal window, and run:  bash ~/automation-anywhere/install.sh"
  echo "If it still fails: System Settings > Privacy & Security > Files and Folders (or Full Disk Access) > enable Terminal."
  exit 1
fi
case "$DIR" in
  "$HOME/Downloads"*|"$HOME/Desktop"*|"$HOME/Documents"*)
    echo "WARNING: this folder is in a macOS-protected location ($DIR)."
    echo "  Claude Code reads the plugin from here later, and macOS may block that. Strongly recommended: move it to your home folder"
    echo "  (so it is ~/automation-anywhere), open a NEW Terminal window, and run:  bash ~/automation-anywhere/install.sh"
    echo "  Continuing anyway..."
    ;;
esac

# Find Claude Code. Installing it does not always put `claude` on the PATH of an already-open Terminal (the native installer
# puts it in ~/.local/bin and needs a PATH line + a NEW window), and the Claude DESKTOP app does not install the command at all.
find_claude() {
  local c
  for c in "$(command -v claude 2>/dev/null || true)" "$HOME/.local/bin/claude" "$HOME/.claude/local/claude" "$HOME/.claude/bin/claude" \
           /opt/homebrew/bin/claude /usr/local/bin/claude "$HOME/.npm-global/bin/claude" "$HOME/.bun/bin/claude" "$HOME/.volta/bin/claude"; do
    if [ -n "$c" ] && [ -x "$c" ]; then echo "$c"; return 0; fi
  done
  local npmbin; npmbin="$(npm prefix -g 2>/dev/null || true)/bin/claude"
  if [ -x "$npmbin" ]; then echo "$npmbin"; return 0; fi
  return 1
}
CLAUDE="$(find_claude || true)"
if [ -z "$CLAUDE" ]; then
  echo "I can't find the Claude Code command-line tool (\`claude\`)."
  echo "  * The Claude DESKTOP app is separate and does not include it. Install Claude Code by following:"
  echo "        https://code.claude.com/docs/en/setup"
  echo "    then open a NEW Terminal window, check  claude --version , and run this script again."
  echo "  * If you already installed it, open a NEW Terminal window and run:  claude --version"
  echo "    If that says 'command not found', run these two lines, then re-run this script:"
  echo "      echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.zshrc && source ~/.zshrc"
  echo "      ls ~/.local/bin/claude     # should print a path"
  exit 1
fi
if ! command -v claude >/dev/null 2>&1; then
  echo "Note: found Claude Code at $CLAUDE, but it isn't on your PATH, so typing 'claude' in Terminal won't work yet."
  echo "      Fix (once):  echo 'export PATH=\"$(dirname "$CLAUDE"):\$PATH\"' >> ~/.zshrc && source ~/.zshrc"
fi
echo "==> Using Claude Code at $CLAUDE"
# Find a Python 3.9+. Prefer plain `python3` FIRST: that is what the skills and hooks run later, and the private environment
# must be built by the same interpreter. Only if it is missing or too old, look in the usual install locations (a stale shell
# may not have seen a Python you just installed).
find_python() {
  local c p
  for c in python3 python3.13 python3.12 python3.11 python3.10 python3.9 python \
           /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/*/bin/python3 /usr/bin/python3; do
    p="$(command -v "$c" 2>/dev/null || true)"
    if [ -z "$p" ] && [ -x "$c" ]; then p="$c"; fi
    if [ -n "$p" ] && "$p" -c 'import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)' 2>/dev/null; then echo "$p"; return 0; fi
  done
  return 1
}
PY="$(find_python || true)"
[ -n "$PY" ] || { echo "Python 3.9 or newer wasn't found. Install it from https://www.python.org/downloads/ , then OPEN A NEW Terminal window and re-run this script."; exit 1; }
echo "==> Using $("$PY" -V 2>&1) at $PY"

echo "==> Installing Python dependency (requests)"
"$PY" "$DIR/scripts/setup.py" install-deps || { echo "Could not install the Python dependency; see the message above."; exit 1; }

MARKET="$("$PY" -c "import json,sys; print(json.load(open(sys.argv[1]))['name'])" "$DIR/.claude-plugin/marketplace.json")"
PLUGIN="$("$PY" -c "import json,sys; print(json.load(open(sys.argv[1]))['name'])" "$DIR/.claude-plugin/plugin.json")"

echo "==> Registering this folder with Claude Code"
"$CLAUDE" plugin marketplace add "$DIR" >/dev/null 2>&1 || true
"$CLAUDE" plugin marketplace update "$MARKET" >/dev/null 2>&1 || true
echo "==> Installing / updating the plugin"
"$CLAUDE" plugin install "$PLUGIN@$MARKET" 2>&1 | tail -2 || true
"$CLAUDE" plugin update "$PLUGIN@$MARKET" 2>&1 | tail -2 || true

echo
"$CLAUDE" plugin list 2>/dev/null | grep -A2 "$PLUGIN" || true
echo
OLD_PLUGIN="aa-automation-builder"   # the name before the rename
if "$CLAUDE" plugin list 2>/dev/null | grep -q "$OLD_PLUGIN"; then
  echo "NOTE: the old plugin ($OLD_PLUGIN) is still installed. Remove it so the two do not both run:"
  echo "  claude plugin uninstall $OLD_PLUGIN@$OLD_PLUGIN-marketplace"
  echo
fi
if "$CLAUDE" plugin list 2>/dev/null | grep -q "aa-code-ce@"; then   # the name before 3.0.0
  echo "NOTE: the plugin's previous name (aa-code-ce) is still installed. Remove it so the two do not both run:"
  echo "  claude plugin uninstall aa-code-ce@aa-code-ce-marketplace"
  echo "  claude plugin marketplace remove aa-code-ce-marketplace"
  echo "  (then you can delete the old ~/aa-code-ce folder; your settings in ~/.aa-code-ce are kept)"
  echo
fi
if [ -f "$HOME/.aa-code-ce/config.json" ] || [ -f "$HOME/.$OLD_PLUGIN/config.json" ]; then
  echo "Done. This was an UPDATE/re-install: your Control Room connection, settings and learnings were kept"
  echo "(~/.aa-code-ce; anything saved under the old name is copied over the first time the plugin runs). Just restart Claude Code -- no need to onboard again."
else
  echo "Done. Restart Claude Code, then type:  /automation-anywhere:onboarding   (one-time setup)"
fi
