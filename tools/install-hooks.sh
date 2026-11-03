#!/bin/sh
# One-time: install the secret-scanning pre-commit hook into this clone.
set -e
root="$(git rev-parse --show-toplevel)"
cp "$root/tools/pre-commit" "$root/.git/hooks/pre-commit"
chmod +x "$root/.git/hooks/pre-commit"
echo "Installed pre-commit secret scan."
