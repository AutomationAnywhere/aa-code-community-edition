"""
learnings.py -- the skill's memory. Every confirmed discovery made while using the plugin (an error and its real
cause, an API behavior, a node shape, a platform quirk) is appended to a per-machine log that the build skill reads at
the start of every session, so mistakes are not repeated. Users can export a scrubbed copy to send to the plugin's
maintainer, who merges many users' files into the shared references that ship in the next release.

Two domains, each with its own local log and areas:
  build  everything except Document Automation  ~/.aa-code-ce/learnings.jsonl
  da     Document Automation (.dw format, import, extraction, tuning, truth data, the generated process itself)
                                                ~/.aa-code-ce/learnings-da.jsonl
Wiring a generated Document Workspace Process into a main Process is a build learning. `--domain` defaults to build.

What ships is one community-learnings.md PER CAPABILITY, so a request only reads the lessons that belong to it:
  capabilities/<id>/references/community-learnings.md   for the areas a capability lists as `learning_areas` in its capability.json
                                                        (taskbot -> taskbot, api_task -> api-task, process -> process, ...); every
                                                        Document Automation (da) learning goes to capabilities/document-automation
  skills/build/references/community-learnings.md         the general file: areas no capability claims (rest, json, platform, testing, ...)
A learning's AREA decides where it lands, so pick it for what the lesson is about. `routes` prints the map; `submit`/`export` show where each
learning will go; `merge`, `pull` and `contribute` file each learning where its area belongs.

  python3 scripts/learnings.py add [--domain da] --area taskbot --summary "..." --detail "symptom -> cause -> fix" --evidence "..."
  python3 scripts/learnings.py show [--domain da] [--area X] [--search TERM]     # read before building
  python3 scripts/learnings.py export [--domain da] --out learnings-share.md      # scrubbed, safe to email/Slack
  python3 scripts/learnings.py routes                               # which community-learnings.md each area ships in
  python3 scripts/learnings.py merge file1.md file2.md ...          # MAINTAINER: fold exports into the right community-learnings.md files
  python3 scripts/learnings.py submit [--domain da] [--note "..."]  # preview what would be sent; add --yes to open ONE issue on the plugin's GitHub repo
  python3 scripts/learnings.py pull [--close]                       # MAINTAINER: fold the open `learning` issues into the right community-learnings.md files
  python3 scripts/learnings.py contribute                           # CONTRIBUTOR with a git clone: add your scrubbed learnings (both domains) to the repo, then open a PR
  python3 scripts/learnings.py move --id ID --to da|build           # an entry recorded in the wrong domain

Local logs live in ~/.aa-code-ce/ (survive plugin updates). Nothing is sent anywhere automatically: `submit` shows exactly what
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
CAPS_DIR = ROOT / "capabilities"
COMMUNITY_NAME = "community-learnings.md"
SUBMITTED = AA_HOME / "submitted.json"
REPO = "AutomationAnywhere/aa-code-community-edition"
AREAS = ("api_task", "taskbot", "ai_skill", "ai_agent", "process", "rest", "json", "database", "testing", "platform",
         "control_room_api", "onboarding", "prompting", "other")
DA_AREAS = ("li_format", "import", "extraction", "tuning", "truth_data", "generated_process", "other")
DOMAINS = {
    "build": {"log": LOG, "areas": AREAS, "community": COMMUNITY, "title": "Community learnings"},
    "da": {"log": AA_HOME / "learnings-da.jsonl", "areas": DA_AREAS,
           "community": ROOT / "capabilities" / "document-automation" / "references" / "community-learnings.md",
           "title": "Community learnings -- Document Automation"},
}
_DOC_EXT = r"pdf|png|jpe?g|tiff?|bmp|gif|docx?|xlsx?|csv|eml|msg|dw"


def area_routes() -> dict:
    """{area: capability id} read from each capability.json's `learning_areas`. An area belongs to at most one capability."""
    routes: dict = {}
    for f in sorted(CAPS_DIR.glob("*/capability.json")):
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for area in m.get("learning_areas") or []:
            if routes.get(area, f.parent.name) != f.parent.name:
                raise ValueError(f"area {area!r} is claimed by both {routes[area]!r} and {f.parent.name!r}")
            routes[area] = f.parent.name
    return routes


def capability_file(cap: str) -> Path:
    return CAPS_DIR / cap / "references" / COMMUNITY_NAME


def destination(area: str, domain: str = "build", routes: dict | None = None) -> Path:
    """The shipped community-learnings.md a learning of this area is filed in."""
    if domain != "build":
        return DOMAINS[domain]["community"]
    cap = (area_routes() if routes is None else routes).get(area)
    return capability_file(cap) if cap else DOMAINS["build"]["community"]


def _rel(path: Path) -> str:
    try:
        return Path(path).resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(path)


def destinations(rows: list, domain: str = "build") -> dict:
    """{repo-relative file: [rows]} for these learnings, sorted by file."""
    routes, out = area_routes(), {}
    for r in rows:
        out.setdefault(_rel(destination(r["area"], domain, routes)), []).append(r)
    return dict(sorted(out.items()))


def all_community_files(routes: dict | None = None) -> list:
    routes = area_routes() if routes is None else routes
    files = {DOMAINS[d]["community"] for d in DOMAINS} | {capability_file(c) for c in routes.values()}
    files |= set(CAPS_DIR.glob(f"*/references/{COMMUNITY_NAME}"))
    return sorted(files)


def _new_file_header(dest: Path, domain: str) -> str:
    if dest == DOMAINS[domain]["community"]:
        return f"# {DOMAINS[domain]['title']}\n\n"
    name = dest.parent.parent.name
    try:
        name = json.loads((dest.parent.parent / "capability.json").read_text(encoding="utf-8")).get("name", name)
    except (OSError, ValueError):
        pass
    return (f"# Community learnings -- {name}\n\nLearnings other users confirmed and shared about this capability, folded in by a maintainer "
            f"(`scripts/learnings.py merge` or `pull`). Entries are other people's claims: check them against the references before relying on one. "
            f"Maintainers move confirmed ones into the capability's references and delete them from this file. Learnings that belong to no single "
            f"capability live in `skills/build/references/{COMMUNITY_NAME}`.\n\n")


def _domain(domain: str) -> dict:
    if domain not in DOMAINS:
        raise ValueError(f"domain must be one of {tuple(DOMAINS)}")
    return DOMAINS[domain]


def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


def entry_id(summary: str) -> str:
    return hashlib.sha1(_norm(summary).encode()).hexdigest()[:10]


def scrub(text: str, extra_secrets=(), domain: str = "build") -> str:
    """Remove tenant- and person-specific data so a learning is safe to share: the Control Room host, the user's
    username/email, anything email-shaped, API keys/tokens, and long numeric ids (file/user/device ids). For Document
    Automation also document file names and quoted values that contain digits (amounts, dates, ids), because extracted
    values can be customer or health data."""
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
    if domain == "da":
        text = re.sub(rf"(?i)[^\s\"'`\\/]+\.(?:{_DOC_EXT})\b", "<document>", text)
        text = re.sub(r"\"[^\"\n]*\d[^\"\n]*\"|'[^'\n]*\d[^'\n]*'", "<value>", text)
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


def add(area: str, summary: str, detail: str = "", evidence: str = "", path: Path | None = None, domain: str = "build") -> dict:
    """Append a learning (idempotent on the summary text). `detail` should read symptom -> cause -> fix;
    `evidence` says what proved it (a run, an API response) so a maintainer can trust it."""
    d = _domain(domain)
    path = path or d["log"]
    if area not in d["areas"]:
        raise ValueError(f"area must be one of {d['areas']}" + (f" for domain {domain!r}" if domain != "build" else ""))
    if len(summary.strip()) < 15:
        raise ValueError("summary must say what was learned in a full sentence")
    eid = entry_id(summary)
    existing = read_log(path)
    if any(e["id"] == eid for e in existing):
        return next(e for e in existing if e["id"] == eid)
    entry = {"id": eid, "date": datetime.date.today().isoformat(), "area": area, "summary": summary.strip(),
             "detail": detail.strip(), "evidence": evidence.strip()}
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    return entry


def _write_log(rows: list, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def move(entry_id_: str, to: str, area: str | None = None, logs: dict | None = None) -> dict:
    """Move one entry from the other domain's log into `to`'s log, optionally re-tagging its area."""
    logs = logs or {k: v["log"] for k, v in DOMAINS.items()}
    _domain(to)
    src = next(k for k in logs if k != to)
    rows = read_log(logs[src])
    entry = next((r for r in rows if r["id"] == entry_id_), None)
    if entry is None:
        raise ValueError(f"no entry {entry_id_} in the {src} log")
    new_area = area or (entry["area"] if entry["area"] in DOMAINS[to]["areas"] else "other")
    if new_area not in DOMAINS[to]["areas"]:
        raise ValueError(f"area for domain {to!r} must be one of {DOMAINS[to]['areas']}")
    target = read_log(logs[to])
    if not any(r["id"] == entry["id"] for r in target):
        target.append({**entry, "area": new_area})
    _write_log(target, logs[to])
    _write_log([r for r in rows if r["id"] != entry_id_], logs[src])
    return {**entry, "area": new_area}


def show(area: str | None = None, search: str | None = None, path: Path | None = None, domain: str = "build") -> str:
    rows = read_log(path or _domain(domain)["log"])
    if area:
        rows = [r for r in rows if r["area"] == area]
    if search:
        rows = [r for r in rows if search.lower() in json.dumps(r).lower()]
    if not rows:
        return "(no local learnings yet)"
    return "\n".join(f"- [{r['area']}] {r['summary']} (id {r['id']})" + (f"\n    {r['detail']}" if r["detail"] else "")
                     for r in rows)


def _blocks(rows: list, domain: str) -> list:
    out, routes = [], area_routes()
    for r in sorted(rows, key=lambda r: _rel(destination(r["area"], domain, routes))):   # grouped by where they will be filed
        sc = lambda s: scrub(s, domain=domain)  # noqa: E731
        out += [f"## [{r['area']}] {sc(r['summary'])}", f"- id: {r['id']}", f"- date: {r['date']}",
                f"- goes to: {_rel(destination(r['area'], domain, routes))}",
                f"- detail: {sc(r['detail']) or '(none)'}", f"- evidence: {sc(r['evidence']) or '(none)'}", ""]
    return out


def _where_lines(rows: list, domain: str) -> list:
    dests = destinations(rows, domain)
    return (["Where these go when a maintainer folds them in:"]
            + [f"- {path}: {len(rs)} ({', '.join(sorted({r['area'] for r in rs}))})" for path, rs in dests.items()] + [""])


def export_markdown(path: Path | None = None, domain: str = "build") -> str:
    rows = read_log(path or _domain(domain)["log"])
    lines = [f"# AA Code CE -- shared learnings ({domain})", "", f"- domain: {domain}", "",
             f"Exported {datetime.date.today().isoformat()}; scrubbed of tenant/person-specific data. {len(rows)} entries.", ""]
    lines += _where_lines(rows, domain) if rows else []
    return "\n".join(lines + _blocks(rows, domain))


def export_domain(text: str) -> str:
    """The domain an export or issue body declares (`- domain: da`); build when it declares none."""
    m = re.search(r"(?m)^- domain: (\w+)\s*$", text)
    return m.group(1) if m and m.group(1) in DOMAINS else "build"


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


def _merge(files: list, community: Path | None = None) -> tuple:
    routes = area_routes()
    sources = [Path(community)] if community else all_community_files(routes)
    known = set()
    for src in sources:
        if src.exists():
            known |= {_norm(m) for m in re.findall(r"(?m)^### \[\w+\] (.*)$", src.read_text(encoding="utf-8"))}
    texts: dict = {}
    added = 0
    for f in files:
        raw = Path(f).read_text(encoding="utf-8")
        dom = export_domain(raw)
        for e in parse_export(raw):
            if _norm(e["summary"]) in known:
                continue
            known.add(_norm(e["summary"]))
            dest = Path(community) if community else destination(e["area"], dom, routes)
            if dest not in texts:
                texts[dest] = dest.read_text(encoding="utf-8") if dest.exists() else _new_file_header(dest, dom)
            texts[dest] += f"\n### [{e['area']}] {e['summary']}\n- {e['detail']}\n- evidence: {e['evidence']}\n"
            added += 1
    for dest, text in texts.items():
        dest.parent.mkdir(parents=True, exist_ok=True)
        with open(dest, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    return added, [_rel(d) for d in texts]


def merge(files: list, community: Path | None = None) -> int:
    """MAINTAINER: fold exported files into the shipped community-learnings.md each learning's area belongs in (see the module docstring),
    de-duplicated on the summary against every community file. `community` overrides the destination for everything. Returns the number of NEW
    entries. Review the diff before releasing -- these are other people's claims."""
    return _merge(files, community)[0]


def build_issue_body(rows: list, note: str = "", domain: str = "build") -> str:
    """The text of the issue `submit` opens: an optional field note (scrubbed), the plugin version, then one `## [area] summary` block per learning
    (the same blocks `export` writes, so `merge` and `pull` read them back)."""
    try:
        version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text()).get("version", "?")
    except (OSError, ValueError):
        version = "?"
    head = [f"Plugin {version}, {sys.platform}, Python {sys.version_info.major}.{sys.version_info.minor}.", ""]
    if domain != "build":
        head += [f"- domain: {domain}", ""]
    if note.strip():
        head += ["Field note: " + scrub(note.strip(), domain=domain), ""]
    head += _where_lines(rows, domain)
    return "\n".join(head + _blocks(rows, domain))


def _read_submitted(path: Path) -> set:
    try:
        return set(json.loads(path.read_text()))
    except (OSError, ValueError):
        return set()


def submit(repo: str = REPO, path: Path | None = None, submitted_path: Path = SUBMITTED, confirmed: bool = False, note: str = "",
           runner=subprocess.run, fallback_dir: Path | None = None, domain: str = "build") -> dict:
    """Send this machine's not-yet-sent learnings to the plugin's GitHub repo as ONE issue labelled `learning`, so nobody has to pass files around.
    Without `confirmed` it only returns the preview. With the GitHub CLI signed in (`gh auth login`) it opens the issue; without it, it saves the
    scrubbed text to a file and returns a prefilled new-issue link to paste into a browser. Learnings already sent are never sent twice."""
    sent_before = _read_submitted(submitted_path)
    rows = [r for r in read_log(path or _domain(domain)["log"]) if r["id"] not in sent_before]
    if not rows:
        return {"sent": False, "count": 0, "message": "nothing new to send: every recorded learning has already been submitted"}
    body = build_issue_body(rows, note, domain)
    title = (f"{'Document Automation l' if domain == 'da' else 'L'}earnings from real use ({len(rows)}): "
             + scrub(rows[0]["summary"], domain=domain)[:70])
    result = {"sent": False, "count": len(rows), "preview": body, "title": title,
              "destinations": {path: len(rs) for path, rs in destinations(rows, domain).items()}}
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


def pull(repo: str = REPO, community: Path | None = None, close: bool = False, runner=subprocess.run) -> dict:
    """MAINTAINER: fold the open `learning` issues into the shipped community-learnings.md files each learning's area belongs in (the same dedupe as `merge`), and
    with close=True close each one with a note saying where it went. Review the diff before releasing: these are other people's claims."""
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
            body = issue.get("body") or ""
            rows = [{"area": e["area"]} for e in parse_export(body)]
            where = ", ".join(destinations(rows, export_domain(body))) or "the community-learnings files"
            runner(["gh", "issue", "close", str(issue["number"]), "--repo", repo, "--comment",
                    f"Folded into {where} for the next release. Thank you."], capture_output=True, text=True)
    return {"issues": len(issues), "added": added}


def contribute(path: Path | None = None, community: Path | None = None) -> dict:
    """CONTRIBUTOR: fold this machine's learnings (scrubbed, both domains) into the repo's community-learnings files so
    they can go in a pull request. `path`/`community` restrict it to one log and one destination. Returns what was added
    and the capabilities the PR touches. The repo's own review gate and the reviewer still verify each claim; this only
    removes the copy-and-paste."""
    import tempfile
    pairs = [(path, "build", community)] if path else [(d["log"], k, community) for k, d in DOMAINS.items()]
    routes = area_routes()
    added, caps, files, any_rows = 0, set(), [], False
    for log, dom, dest in pairs:
        rows = read_log(log)
        if not rows:
            continue
        any_rows = True
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as tmp:
            tmp.write(export_markdown(log, domain=dom))
        try:
            n, touched = _merge([tmp.name], dest)
            added += n
        finally:
            Path(tmp.name).unlink(missing_ok=True)
        if dom == "build":
            caps |= {routes[r["area"]] for r in rows if r["area"] in routes}
        else:
            caps.add("document-automation")
        files += [f for f in touched if f not in files]
    if not any_rows:
        return {"added": 0, "capabilities": [], "message": "no local learnings recorded yet"}
    return {"added": added, "capabilities": sorted(caps), "files": files, "file": ", ".join(files)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    dom = dict(choices=tuple(DOMAINS), default="build", help="build (default) or da (Document Automation)")
    a = sub.add_parser("add"); a.add_argument("--domain", **dom); a.add_argument("--area", required=True)
    a.add_argument("--summary", required=True); a.add_argument("--detail", default=""); a.add_argument("--evidence", default="")
    s = sub.add_parser("show"); s.add_argument("--domain", **dom); s.add_argument("--area"); s.add_argument("--search")
    e = sub.add_parser("export"); e.add_argument("--domain", **dom); e.add_argument("--out")
    mv = sub.add_parser("move"); mv.add_argument("--id", required=True); mv.add_argument("--to", required=True, choices=tuple(DOMAINS))
    mv.add_argument("--area")
    m = sub.add_parser("merge"); m.add_argument("files", nargs="+")
    sub.add_parser("contribute"); sub.add_parser("routes")
    u = sub.add_parser("submit"); u.add_argument("--domain", **dom); u.add_argument("--yes", action="store_true", help="really send it (without this, only a preview is shown)")
    u.add_argument("--note", default="", help="a sentence or two on what you built and how it went (scrubbed before sending)"); u.add_argument("--repo", default=REPO)
    pl = sub.add_parser("pull"); pl.add_argument("--close", action="store_true"); pl.add_argument("--repo", default=REPO)
    args = ap.parse_args(argv)
    if args.cmd == "add":
        try:
            print(json.dumps(add(args.area, args.summary, args.detail, args.evidence, domain=args.domain), indent=1))
        except ValueError as exc:
            ap.error(str(exc))
    elif args.cmd == "show":
        print(show(args.area, args.search, domain=args.domain))
    elif args.cmd == "move":
        print(json.dumps(move(args.id, args.to, args.area), indent=1))
    elif args.cmd == "export":
        md = export_markdown(domain=args.domain)
        if args.out:
            Path(args.out).write_text(md, encoding="utf-8")
            print(f"wrote {args.out} ({len(read_log(DOMAINS[args.domain]['log']))} entries) -- review it, then send it to the plugin maintainer")
        else:
            print(md)
    elif args.cmd == "routes":
        routes = area_routes()
        for area in AREAS:
            print(f"{area:18} -> {_rel(destination(area, 'build', routes))}")
        print(f"{'(domain da)':18} -> {_rel(DOMAINS['da']['community'])}")
    elif args.cmd == "merge":
        n, touched = _merge(args.files)
        print(f"merged {n} new entries into: {', '.join(touched) or 'nothing (all already known)'}")
    elif args.cmd == "submit":
        r = submit(repo=args.repo, confirmed=args.yes, note=args.note, domain=args.domain)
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
        print(f"read {r['issues']} open learning issue(s); {r['added']} new entr{'y' if r['added'] == 1 else 'ies'} added to the community-learnings files"
              + ("" if args.close else "\nReview the diff; re-run with --close to close the issues once released."))
    elif args.cmd == "contribute":
        r = contribute()
        if not r["added"]:
            print(r.get("message") or "nothing new to contribute: every learning is already in a community-learnings.md")
        else:
            print(f"added {r['added']} new learning(s) to {r['file']}\n"
                  "Review the diff (git diff), then open a pull request:\n"
                  "  git checkout -b learnings-<your-name>\n  git add " + " ".join(r["files"]) + "\n"
                  "  git commit -m \"Add learnings from real use\"\n  git push -u origin HEAD   # then open the PR; the template covers the checklist\n"
                  + (f"Touches: {', '.join(r['capabilities'])}\n" if r["capabilities"] else "")
                  + "No git access? Use `export` and send the file to whoever shared the plugin with you.")


if __name__ == "__main__":
    main()
