#!/usr/bin/env python3
"""editor_check.py -- ask the Control Room editor itself whether a bot is valid.

The editor validates in the browser, from the bot's saved content, on every load and edit: no request goes to the server, and saving
through the API runs none of it. A bot can therefore run to COMPLETED and still open with red markers (a credential field stored in
a shape the editor reads as empty, say). The one authoritative check is to open the bot in the editor and read its report.

  python3 scripts/editor_check.py url 101627421          # where to open it (add `process` for a Process)
  python3 scripts/editor_check.py js                     # the snippet to run in that tab (browser pane's javascript tool)
  python3 scripts/editor_check.py summarize result.json  # the snippet's result -> one line per flagged step; exit 1 if any

How and why: skills/build/references/editor-validation.md. Needs a browser the user has signed in to (never type their password).
"""
from __future__ import annotations
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

#: Run in the editor tab. Finds the `automationReport` the editor computed for the open bot (a prop of its edit page; reading it
#: makes no request and touches no credentials) and returns {hasErrors, nodes[{uid, line, title, errors}], variables, packages, triggers}.
REPORT_JS = """(async () => {
  const root = document.getElementById('root');
  const key = root && Object.keys(root).find((k) => k.startsWith('__reactContainer$'));
  if (!key) return {error: 'not a Control Room page'};
  const find = () => {
    const queue = [root[key]], seen = new Set();
    while (queue.length && seen.size < 80000) {
      const f = queue.shift();
      if (!f || seen.has(f)) continue;
      seen.add(f);
      const r = f.memoizedProps && f.memoizedProps.automationReport;
      if (r && r.nodeReports && r.errors) return r;
      if (f.child) queue.push(f.child);
      if (f.sibling) queue.push(f.sibling);
    }
  };
  let report;
  for (let i = 0; i < 40 && !report; i++) {
    report = find();
    if (!report) await new Promise((res) => setTimeout(res, 500));
  }
  if (!report) return {error: 'the editor has not loaded a bot in this tab'};
  const nodes = report.errors.nodes.concat(report.errors.triggers || []).map((n) => {
    const r = report.nodeReports[n.uid] || {};
    return {uid: n.uid, line: r.lineNumber, title: r.nodeLabelTitle, errors: r.errors, tree: Array.from(r.treeErrors || [])};
  });
  return {title: document.title, hasErrors: !!report.hasErrors, nodes, variables: report.errors.variables || [], packages: report.errors.packages || [],
          triggers: (report.errors.triggers || []).map((t) => t.uid)};
})()"""


def editor_url(base_url: str, file_id, workspace: str = "private", kind: str = "task") -> str:
    """Where a TaskBot, API Task (kind "task") or Process (kind "process") opens in the editor ('private' = My bots, 'public' = Public)."""
    return f"{base_url.rstrip('/')}/index.html#/bots/repository/{workspace}/files/{kind}/{file_id}/edit"


#: What the editor means by the tree codes a Process node can carry (read as `treeErrors` on the node's report).
TREE_ERRORS = {
    "LEAF__NOT_LEAF": "a step is placed after an End: an end node must not have any nodes after it",
    "LEAF__INVALID_LEAF": "this End is not allowed here",
    "SPLIT__CONDITION_COUNT": "a Split needs at least 2 branches",
}


def _messages(errors: dict) -> list:
    """{"baseUrl": {"credentialPicker": "Cannot be empty"}, "_error": ...} -> ["baseUrl: Cannot be empty"]; underscore keys are bookkeeping."""
    out = []
    for field, detail in (errors or {}).items():
        if field.startswith("_"):
            continue
        texts = list(detail.values()) if isinstance(detail, dict) else [detail]
        out.append(f"{field}: " + " / ".join(str(t).split("\n")[0] for t in texts))
    return out


def summarize(result: dict) -> list:
    """One line per flagged step (and per bad variable or package); empty when the editor shows nothing."""
    if result.get("error"):
        return [f"could not read the editor: {result['error']}"]
    lines = []
    for n in result.get("nodes", []):
        texts = _messages(n.get("errors")) + [TREE_ERRORS.get(c, c) for c in n.get("tree") or []]
        lines.append(f"line {n.get('line')} {n.get('title')} -- " + "; ".join(texts or ["flagged"]))
    lines += [f"variable {v if isinstance(v, str) else v.get('name', v)} is flagged" for v in result.get("variables", [])]
    lines += [f"package {p} is flagged" for p in result.get("packages", [])]
    return lines


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["js"]:
        print(REPORT_JS)
    elif argv[:1] == ["url"] and len(argv) in (2, 3):
        from scripts.config import load_config
        print(editor_url(load_config()["base_url"], argv[1], kind="process" if argv[2:] == ["process"] else "task"))
    elif argv[:1] == ["summarize"] and len(argv) == 2:
        lines = summarize(json.load(sys.stdin if argv[1] == "-" else open(argv[1])))
        print("\n".join(lines) or "the editor shows no errors")
        return 1 if lines else 0
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
