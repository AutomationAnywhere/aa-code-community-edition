"""Secret detection shared by the prompt/tool hooks, the pre-commit hook and CI.

Findings never carry the secret itself -- only its kind, position and a masked preview -- so
reporting a finding cannot leak the value it found.

Run as a script to scan files (used by the pre-commit hook and CI):
    python3 scripts/secret_patterns.py scan [paths...]     # default: git-tracked files
Exit status 1 if anything is found.
"""

from __future__ import annotations

import math
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Finding:
    kind: str
    start: int
    end: int
    preview: str  # masked, e.g. "9f8e****"

    def __repr__(self) -> str:
        return f"Finding({self.kind!r}, {self.start}-{self.end}, {self.preview!r})"


_KNOWN = [
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b")),
    ("slack-token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    ("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("openai-key", re.compile(r"\bsk-[A-Za-z0-9]{32,}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")),
]

_KEYWORD = r"(?:api[\s_-]?key|secret|token|passwd|password|pwd|auth[_-]?key|access[_-]?key)"
_ASSIGN = re.compile(
    rf"(?i)\b[\w.-]*{_KEYWORD}[\w.-]*\s*[:=]\s*[\"']?([A-Za-z0-9_\-+/=.]{{20,}})"
)
_PROMPT_NEAR = re.compile(
    rf"(?i)(?:{_KEYWORD}|\bkey\b)[^\n]{{1,40}}?(?<![A-Za-z0-9_\-+/=.])([A-Za-z0-9_\-+/=]{{24,}})"
)
# A lowercase snake_case name (cache_creation_input_tokens, max_retry_attempts_allowed) is an identifier, not a
# secret. Letters only: a random key has digits among its characters, and the all-lowercase test below already
# treats plain words the same way.
_IDENTIFIER = re.compile(r"[a-z]+(?:_[a-z]+)+")
_PLACEHOLDER = re.compile(r"(?i)(your|example|sample|placeholder|redacted|changeme|dummy|<|\$\{|\{\{|x{6,}|\*{4,})")


def _entropy(s: str) -> float:
    if not s:
        return 0.0
    return -sum((s.count(c) / len(s)) * math.log2(s.count(c) / len(s)) for c in set(s))


def _mask(value: str) -> str:
    return value[:4] + "****" if len(value) > 8 else "****"


def _looks_secret(value: str) -> bool:
    if _PLACEHOLDER.search(value) or value.lower() == value and value.isalpha():
        return False
    if _IDENTIFIER.fullmatch(value):
        return False
    if len(set(value)) < 8 or _entropy(value) < 3.2:
        return False
    return True


def find_secrets(text: str) -> list[Finding]:
    found: list[Finding] = []
    for kind, rx in _KNOWN:
        for m in rx.finditer(text):
            found.append(Finding(kind, m.start(), m.end(), _mask(m.group(0))))
    for m in _ASSIGN.finditer(text):
        value = m.group(1)
        if text[m.end(1):m.end(1) + 1] == "(":
            continue  # a function call, not a literal
        if _looks_secret(value):
            found.append(Finding("generic-secret", m.start(1), m.end(1), _mask(value)))
    return found


def find_secrets_in_prompt(text: str) -> list[Finding]:
    """Looser than find_secrets: a long high-entropy token within a few words of 'api key', 'password', etc."""
    found = find_secrets(text)
    for m in _PROMPT_NEAR.finditer(text):
        value = m.group(1)
        if "/" in value.strip("/") or value.startswith(("http", "www")):
            continue  # paths and URLs
        if _looks_secret(value):
            found.append(Finding("key-in-prompt", m.start(1), m.end(1), _mask(value)))
    return found


# ---------------------------------------------------------------- file scanning (pre-commit / CI)

_SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".jar", ".zip", ".class", ".pdf", ".woff", ".woff2", ".gz"}
ALLOW_MARKER = "secret-scan: allow"  # put on the same line to suppress a reviewed false positive


def scan_text(text: str) -> list[tuple[int, Finding]]:
    """Returns (line number, finding) pairs, honoring same-line allow markers."""
    results = []
    for f in find_secrets(text):
        line_no = text.count("\n", 0, f.start) + 1
        line = text.splitlines()[line_no - 1] if text else ""
        if ALLOW_MARKER not in line:
            results.append((line_no, f))
    return results


def scan_paths(paths: list[Path]) -> list[tuple[Path, int, Finding]]:
    hits = []
    for p in paths:
        if p.suffix.lower() in _SKIP_SUFFIXES or not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        hits.extend((p, n, f) for n, f in scan_text(text))
    return hits


def tracked_files(root: Path) -> list[Path]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, text=True, check=True).stdout
    return [root / name for name in out.split("\0") if name]


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] != "scan":
        print(__doc__)
        return 2
    root = Path(__file__).resolve().parent.parent
    paths = [Path(a) for a in args[1:]] or tracked_files(root)
    hits = scan_paths(paths)
    for p, line, f in hits:
        print(f"{p}:{line}: possible {f.kind} ({f.preview})")
    print(f"{len(hits)} possible secret(s) in {len(paths)} file(s)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
