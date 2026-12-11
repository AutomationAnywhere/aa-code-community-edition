"""
learnings_store.py -- the structured source of each shipped community-learnings.md.

Every shared `community-learnings.md` (one per capability, plus the general one) is GENERATED from a
`community-learnings.jsonl` beside it. Nobody edits the markdown by hand: a learning is added, re-filed or removed by
changing its record, and `scripts/learnings.py render` rewrites the markdown. A test fails when a shipped markdown file
differs from what its store renders, so a hand edit cannot slip into a release.

Store format (UTF-8, one JSON object per line, LF line endings):
  line 1   {"header": "<the text above the first entry>"}
  then     {"id", "area", "summary", "detail": [<bullet text>, ...], "evidence": "...", "status": "..."}
           `evidence` and `status` are left out when the entry has none. `id` is the identity of the entry (a hash of the
           normalised summary when the entry is created) and does not change if the wording is later corrected.

The markdown for an entry is:
  ### [area] summary
  - <detail bullet>            (zero or more)
  - evidence: <evidence>       (when present)
  - status: <status>           (when present: how a maintainer verified it, or what is still open)
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

STORE_SUFFIX = ".jsonl"
_HEADING = re.compile(r"^### \[(\w+)\] (.*)$")


def norm(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


def entry_id(summary: str) -> str:
    return hashlib.sha256(norm(summary).encode()).hexdigest()[:10]


def store_path(md: Path) -> Path:
    """The store that a community-learnings markdown file is generated from."""
    return Path(md).with_suffix(STORE_SUFFIX)


def parse_markdown(text: str) -> tuple:
    """(header, records) for a community-learnings.md. Lossless: `render` of the result gives the same text. A line that
    does not start a bullet is kept as a continuation of the previous bullet."""
    parts = re.split(r"(?m)^(?=### )", text)
    header, blocks = parts[0], parts[1:]
    records = []
    for block in blocks:
        lines = block.rstrip("\n").split("\n")
        m = _HEADING.match(lines[0])
        if not m:
            raise ValueError(f"a '### ' line that is not an entry heading ('### [area] summary'): {lines[0][:80]!r}")
        rec = {"id": entry_id(m.group(2)), "area": m.group(1), "summary": m.group(2), "detail": []}
        last = None                                  # where a continuation line goes: ("detail", index) or the key
        for line in lines[1:]:
            if not line.strip():
                continue
            if line.startswith("- evidence: "):
                rec["evidence"], last = line[len("- evidence: "):], "evidence"
            elif line.startswith("- status: "):
                rec["status"], last = line[len("- status: "):], "status"
            elif line.startswith("- "):
                rec["detail"].append(line[2:])
                last = "detail"
            elif last == "detail":
                rec["detail"][-1] += "\n" + line
            elif last in ("evidence", "status"):
                rec[last] += "\n" + line
            else:
                raise ValueError(f"text before the first bullet of entry {m.group(2)[:60]!r}: {line[:60]!r}")
        records.append(rec)
    return header, records


def render_block(rec: dict) -> str:
    lines = [f"### [{rec['area']}] {rec['summary']}"]
    lines += [f"- {d}" for d in rec.get("detail", [])]
    if "evidence" in rec:
        lines.append(f"- evidence: {rec['evidence']}")
    if "status" in rec:
        lines.append(f"- status: {rec['status']}")
    return "\n".join(lines) + "\n"


def render(header: str, records: list) -> str:
    head = header.rstrip("\n") + "\n\n" if header.strip() else ""
    return head + "\n".join(render_block(r) for r in records)


def read_store(md: Path):
    """(header, records) for a community-learnings.md, or None when neither the file nor its store exists. The store wins;
    a markdown file with no store yet (an older layout, or one a maintainer just created) is parsed instead."""
    sp, md = store_path(md), Path(md)
    if sp.exists():
        rows = [json.loads(line) for line in sp.read_text(encoding="utf-8").splitlines() if line.strip()]
        header = rows[0]["header"] if rows and "header" in rows[0] else ""
        return header, [r for r in rows if "header" not in r]
    if md.exists():
        return parse_markdown(md.read_text(encoding="utf-8"))
    return None


def write_store(md: Path, header: str, records: list) -> None:
    """Write the store and regenerate the markdown from it."""
    md, sp = Path(md), store_path(md)
    md.parent.mkdir(parents=True, exist_ok=True)
    rows = [{"header": header}] + records
    with open(sp, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    with open(md, "w", encoding="utf-8", newline="\n") as f:
        f.write(render(header, records))


def problems(md: Path) -> list:
    """What is wrong between a markdown file and its store: no store, or markdown that differs from what the store renders."""
    md = Path(md)
    if not store_path(md).exists():
        return [f"{md.name}: no {store_path(md).name} beside it (run `python3 scripts/learnings.py render`)"] if md.exists() else []
    header, records = read_store(md)
    if not md.exists() or md.read_text(encoding="utf-8") != render(header, records):
        return [f"{md}: differs from what {store_path(md).name} renders; it is generated, so change the record and run "
                "`python3 scripts/learnings.py render`"]
    return []


def duplicate_ids(stores: list) -> list:
    """Ids (and normalised summaries) that appear in more than one record across these markdown files' stores."""
    seen_id, seen_text, out = {}, {}, []
    for md in stores:
        got = read_store(md)
        for r in (got[1] if got else []):
            for table, key, what in ((seen_id, r["id"], "id"), (seen_text, norm(r["summary"]), "summary")):
                if key in table:
                    out.append(f"{what} {key!r} is in both {table[key]} and {Path(md).name} ({Path(md).parent.parent.name})")
                table.setdefault(key, f"{Path(md).name} ({Path(md).parent.parent.name})")
    return out
