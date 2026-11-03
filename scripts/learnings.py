"""
learnings.py -- the skill's memory. Every confirmed discovery made while using the plugin (an error and its real
cause, an API behavior, a node shape, a platform quirk) is appended to a per-machine log that the build skill reads at
the start of every session, so mistakes are not repeated. Users can export a scrubbed copy to send to the plugin's
maintainer, who merges many users' files into the shared references that ship in the next release.

  python3 scripts/learnings.py add --area taskbot --summary "..." --detail "symptom -> cause -> fix" --evidence "..."
  python3 scripts/learnings.py show [--area X] [--search TERM]     # read before building
  python3 scripts/learnings.py export --out learnings-share.md      # scrubbed, safe to email/Slack
  python3 scripts/learnings.py merge file1.md file2.md ...          # MAINTAINER: fold exports into community-learnings.md
  python3 scripts/learnings.py submit [--note "what you built"]     # preview what would be sent; add --yes to open ONE issue on the plugin's GitHub repo
  python3 scripts/learnings.py pull [--close]                       # MAINTAINER: fold the open `learning` issues into community-learnings.md
  python3 scripts/learnings.py contribute                           # CONTRIBUTOR with a git clone: add your scrubbed learnings to the repo, then open a PR

Local log: ~/.aa-automation-builder/learnings.jsonl (survives plugin updates). Nothing is sent anywhere automatically: `submit` shows exactly what
would go and sends only with --yes, and it never sends the same learning twice.
"""

from __future__ import annotations
import argparse
import datetime
import hashlib
import json
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.config import AA_HOME, load_config  # noqa: E402

LOG = AA_HOME / "learnings.jsonl"
COMMUNITY = ROOT / "skills" / "build" / "references" / "community-learnings.md"
SUBMITTED = AA_HOME / "submitted.json"
REPO = "AutomationAnywhere/aa-code-community-edition"
AREAS = ("api_task", "taskbot", "ai_skill", "ai_agent", "rest", "json", "database", "testing", "platform",
         "control_room_api", "onboarding", "prompting", "other")


def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


def entry_id(summary: str) -> str:
    return hashlib.sha1(_norm(summary).encode()).hexdigest()[:10]


def scrub(text: str, extra_secrets=()) -> str:
    """Remove tenant- and person-specific data so a learning is safe to share: the Control Room host, the user's
    username/email, anything email-shaped, API keys/tokens, and long numeric ids (file/user/device ids)."""
    cfg = load_config()
    for s in list(extra_secrets) + [cfg.get("api_key"), cfg.get("username")]:
        if s and len(str(s)) >= 4:
            text = text.replace(str(s), "<redacted>")
    host = re.sub(r"^https?://", "", (cfg.get("base_url") or "")).strip("/")
    if host:
        text = text.replace(host, "<control-room-host>")
    text = re.sub(r"https?://[\w.-]+\.automationanywhere\.digital\S*", "<control-room-url>", text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "<email>", text)
    text = re.sub(r"(?i)\b(bearer|token|api[_-]?key|secret|password)\b\s*[:=]\s*\S+", r"\1=<redacted>", text)
    text = re.sub(r"\b\d{8,}\b", "<id>", text)
    return text


def read_log(path: Path = LOG) -> list:
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def add(area: str, summary: str, detail: str = "", evidence: str = "", path: Path = LOG) -> dict:
    """Append a learning (idempotent on the summary text). `detail` should read symptom -> cause -> fix;
    `evidence` says what proved it (a run, an API response) so a maintainer can trust it."""
    if area not in AREAS:
        raise ValueError(f"area must be one of {AREAS}")
    if len(summary.strip()) < 15:
        raise ValueError("summary must say what was learned in a full sentence")
    eid = entry_id(summary)
    existing = read_log(path)
    if any(e["id"] == eid for e in existing):
        return next(e for e in existing if e["id"] == eid)
    entry = {"id": eid, "date": datetime.date.today().isoformat(), "area": area, "summary": summary.strip(),
             "detail": detail.strip(), "evidence": evidence.strip()}
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(entry) + "\n")
    return entry


def show(area: str | None = None, search: str | None = None, path: Path = LOG) -> str:
    rows = read_log(path)
    if area:
        rows = [r for r in rows if r["area"] == area]
    if search:
        rows = [r for r in rows if search.lower() in json.dumps(r).lower()]
    if not rows:
        return "(no local learnings yet)"
    return "\n".join(f"- [{r['area']}] {r['summary']}" + (f"\n    {r['detail']}" if r["detail"] else "") for r in rows)


def export_markdown(path: Path = LOG) -> str:
    rows = read_log(path)
    lines = ["# AA Automation Builder -- shared learnings", "",
             f"Exported {datetime.date.today().isoformat()}; scrubbed of tenant/person-specific data. {len(rows)} entries.", ""]
    for r in rows:
        lines += [f"## [{r['area']}] {scrub(r['summary'])}", f"- id: {r['id']}", f"- date: {r['date']}",
                  f"- detail: {scrub(r['detail']) or '(none)'}", f"- evidence: {scrub(r['evidence']) or '(none)'}", ""]
    return "\n".join(lines)


def parse_export(text: str) -> list:
    entries = []
    for block in re.split(r"(?m)^## ", text)[1:]:
        head, *rest = block.splitlines()
        m = re.match(r"\[(\w+)\]\s+(.*)", head)
        if not m:
            continue
        fields = {k: v for k, v in (re.match(r"- (\w+): (.*)", l).groups() for l in rest if re.match(r"- (\w+): ", l))}
        entries.append({"area": m.group(1), "summary": m.group(2), "detail": fields.get("detail", ""),
                        "evidence": fields.get("evidence", "")})
    return entries


def merge(files: list, community: Path = COMMUNITY) -> int:
    """MAINTAINER: fold exported files into the shipped community-learnings.md (deduped on summary). Returns the
    number of NEW entries. Review the diff before releasing -- these are other people's claims."""
    existing = community.read_text() if community.exists() else "# Community learnings\n\n"
    known = {_norm(m) for m in re.findall(r"(?m)^### \[\w+\] (.*)$", existing)}
    added = 0
    for f in files:
        for e in parse_export(Path(f).read_text()):
            if _norm(e["summary"]) in known:
                continue
            known.add(_norm(e["summary"]))
            existing += f"\n### [{e['area']}] {e['summary']}\n- {e['detail']}\n- evidence: {e['evidence']}\n"
            added += 1
    community.write_text(existing)
    return added


def build_issue_body(rows: list, note: str = "") -> str:
    """The text of the issue `submit` opens: an optional field note (scrubbed), the plugin version, then one `## [area] summary` block per learning
    (the same blocks `export` writes, so `merge` and `pull` read them back)."""
    try:
        version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text()).get("version", "?")
    except (OSError, ValueError):
        version = "?"
    head = [f"Plugin {version}, {sys.platform}, Python {sys.version_info.major}.{sys.version_info.minor}.", ""]
    if note.strip():
        head += ["Field note: " + scrub(note.strip()), ""]
    body = []
    for r in rows:
        body += [f"## [{r['area']}] {scrub(r['summary'])}", f"- id: {r['id']}", f"- date: {r['date']}",
                 f"- detail: {scrub(r['detail']) or '(none)'}", f"- evidence: {scrub(r['evidence']) or '(none)'}", ""]
    return "\n".join(head + body)


def _read_submitted(path: Path) -> set:
    try:
        return set(json.loads(path.read_text()))
    except (OSError, ValueError):
        return set()


def submit(repo: str = REPO, path: Path = LOG, submitted_path: Path = SUBMITTED, confirmed: bool = False, note: str = "",
           runner=subprocess.run, fallback_dir: Path | None = None) -> dict:
    """Send this machine's not-yet-sent learnings to the plugin's GitHub repo as ONE issue labelled `learning`, so nobody has to pass files around.
    Without `confirmed` it only returns the preview. With the GitHub CLI signed in (`gh auth login`) it opens the issue; without it, it saves the
    scrubbed text to a file and returns a prefilled new-issue link to paste into a browser. Learnings already sent are never sent twice."""
    sent_before = _read_submitted(submitted_path)
    rows = [r for r in read_log(path) if r["id"] not in sent_before]
    if not rows:
        return {"sent": False, "count": 0, "message": "nothing new to send: every recorded learning has already been submitted"}
    body = build_issue_body(rows, note)
    title = f"Learnings from real use ({len(rows)}): " + scrub(rows[0]["summary"])[:70]
    result = {"sent": False, "count": len(rows), "preview": body, "title": title}
    if not confirmed:
        return result
    try:
        signed_in = runner(["gh", "auth", "status"], capture_output=True, text=True).returncode == 0
    except OSError:
        signed_in = False
    if signed_in:
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as tmp:
            tmp.write(body)
        try:
            done = runner(["gh", "issue", "create", "--repo", repo, "--title", title, "--label", "learning", "--body-file", tmp.name],
                          capture_output=True, text=True)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
        if done.returncode == 0:
            submitted_path.parent.mkdir(parents=True, exist_ok=True)
            submitted_path.write_text(json.dumps(sorted(sent_before | {r["id"] for r in rows})))
            return {**result, "sent": True, "url": done.stdout.strip().splitlines()[-1] if done.stdout.strip() else ""}
        result["message"] = "GitHub refused the issue (" + (done.stderr.strip() or done.stdout.strip())[:300] + "). You may need access to the repository: ask whoever shared the plugin."
    else:
        result["message"] = "the GitHub CLI is not signed in (run `gh auth login`), so nothing was sent"
    out = (fallback_dir or Path.home() / "Desktop") / "aa-learnings.md"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(body)
        result["file"] = str(out)
    except OSError:
        pass
    result["link"] = f"https://github.com/{repo}/issues/new?" + urllib.parse.urlencode({"title": title, "labels": "learning", "body": body[:3000]})
    return result


def pull(repo: str = REPO, community: Path = COMMUNITY, close: bool = False, runner=subprocess.run) -> dict:
    """MAINTAINER: fold the open `learning` issues into the shipped community-learnings.md (the same dedupe as `merge`), and with close=True close each
    one with a note saying where it went. Review the diff before releasing: these are other people's claims."""
    import tempfile
    listed = runner(["gh", "issue", "list", "--repo", repo, "--label", "learning", "--state", "open", "--limit", "100", "--json", "number,title,body"],
                    capture_output=True, text=True)
    if listed.returncode != 0:
        raise RuntimeError("could not list issues: " + listed.stderr.strip()[:300])
    issues = json.loads(listed.stdout or "[]")
    added = 0
    for issue in issues:
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as tmp:
            tmp.write(issue.get("body") or "")
        try:
            added += merge([tmp.name], community)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
        if close:
            runner(["gh", "issue", "close", str(issue["number"]), "--repo", repo, "--comment",
                    "Folded into skills/build/references/community-learnings.md for the next release. Thank you."], capture_output=True, text=True)
    return {"issues": len(issues), "added": added}


AREA_TO_CAPABILITY = {"api_task": "api-task", "taskbot": "taskbot", "ai_skill": "ai-skill", "ai_agent": "ai-agent"}


def contribute(path: Path = LOG, community: Path = COMMUNITY) -> dict:
    """CONTRIBUTOR: fold this machine's learnings (scrubbed) into the repo's community-learnings.md so they can go in a
    pull request. Returns what was added and the capabilities the PR touches. The repo's own review gate and the
    reviewer still verify each claim; this only removes the copy-and-paste."""
    import tempfile
    rows = read_log(path)
    if not rows:
        return {"added": 0, "capabilities": [], "message": "no local learnings recorded yet"}
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as tmp:
        tmp.write(export_markdown(path))
    try:
        added = merge([tmp.name], community)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    caps = sorted({AREA_TO_CAPABILITY[r["area"]] for r in rows if r["area"] in AREA_TO_CAPABILITY})
    return {"added": added, "capabilities": caps, "file": str(community)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add"); a.add_argument("--area", required=True, choices=AREAS); a.add_argument("--summary", required=True)
    a.add_argument("--detail", default=""); a.add_argument("--evidence", default="")
    s = sub.add_parser("show"); s.add_argument("--area"); s.add_argument("--search")
    e = sub.add_parser("export"); e.add_argument("--out")
    m = sub.add_parser("merge"); m.add_argument("files", nargs="+")
    sub.add_parser("contribute")
    u = sub.add_parser("submit"); u.add_argument("--yes", action="store_true", help="really send it (without this, only a preview is shown)")
    u.add_argument("--note", default="", help="a sentence or two on what you built and how it went (scrubbed before sending)"); u.add_argument("--repo", default=REPO)
    pl = sub.add_parser("pull"); pl.add_argument("--close", action="store_true"); pl.add_argument("--repo", default=REPO)
    args = ap.parse_args(argv)
    if args.cmd == "add":
        print(json.dumps(add(args.area, args.summary, args.detail, args.evidence), indent=1))
    elif args.cmd == "show":
        print(show(args.area, args.search))
    elif args.cmd == "export":
        md = export_markdown()
        if args.out:
            Path(args.out).write_text(md); print(f"wrote {args.out} ({len(read_log())} entries) -- review it, then send it to the plugin maintainer")
        else:
            print(md)
    elif args.cmd == "merge":
        print(f"merged {merge(args.files)} new entries into {COMMUNITY}")
    elif args.cmd == "submit":
        r = submit(repo=args.repo, confirmed=args.yes, note=args.note)
        if r.get("sent"):
            print(f"sent {r['count']} learning(s): {r['url']}  (thank you)")
        elif "preview" in r and not args.yes:
            print(f"This is exactly what would be sent to github.com/{args.repo} as one issue ({r['count']} learning(s)):\n\n{r['preview']}\n"
                  "Read it. Nothing has been sent. To send it, re-run with --yes.")
        else:
            print(r.get("message", ""))
            if r.get("file"):
                print(f"saved a copy to {r['file']}")
            if r.get("link"):
                print("or open this link in a browser to post it yourself:\n" + r["link"])
    elif args.cmd == "pull":
        r = pull(repo=args.repo, close=args.close)
        print(f"read {r['issues']} open learning issue(s); {r['added']} new entr{'y' if r['added'] == 1 else 'ies'} added to {COMMUNITY}"
              + ("" if args.close else "\nReview the diff; re-run with --close to close the issues once released."))
    elif args.cmd == "contribute":
        r = contribute()
        if not r["added"]:
            print(r.get("message") or "nothing new to contribute: every learning is already in community-learnings.md")
        else:
            print(f"added {r['added']} new learning(s) to {r['file']}\n"
                  "Review the diff (git diff), then open a pull request:\n"
                  "  git checkout -b learnings-<your-name>\n  git add skills/build/references/community-learnings.md\n"
                  "  git commit -m \"Add learnings from real use\"\n  git push -u origin HEAD   # then open the PR; the template covers the checklist\n"
                  + (f"Touches: {', '.join(r['capabilities'])}\n" if r["capabilities"] else "")
                  + "No git access? Use `export` and send the file to whoever shared the plugin with you.")


if __name__ == "__main__":
    main()
