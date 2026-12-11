"""
catalog.py -- ask the command catalog questions instead of reading its files.

The catalog (~/.aa-code-ce/catalog/, one file per package) holds every action this Control Room has enabled. The files
are large (Rest alone is over 150 KB), so read them through this module, which answers at four depths:

  python3 scripts/catalog.py packages [--target api_task] [--grep excel]     every package, one line each
  python3 scripts/catalog.py search "read rows from a spreadsheet" [--target taskbot_windows]
                                                                             actions, If conditions, Loop iterators and
                                                                             triggers that match, best first
  python3 scripts/catalog.py actions Excel_MS [--target taskbot_windows]     every action of one package, one line each
  python3 scripts/catalog.py show Rest "Get method"                          one action in full: what it does, every
                                                                             field (label, type, options, default),
                                                                             what it returns, and a step to copy
  python3 scripts/catalog.py step Rest restget [--choose authenticationMode=Basic]
                                                                             only the step dict, as JSON
  python3 scripts/catalog.py conditions [String]      If conditions (what an If can test), all or one package
  python3 scripts/catalog.py iterators [Excel_MS]     Loop iterators (what a Loop can walk)
  python3 scripts/catalog.py triggers                 event triggers
  python3 scripts/catalog.py variables [System]       package variables ($System:Date$ ...)

Nothing is lost against reading the files: `show` prints everything the catalog holds for an action, and the files are
still there. Use the built-in actions first; reach for the Python package only when `search` finds nothing that fits
(`python_alternatives`). Every function returns plain data so the build code can call it too.
"""

from __future__ import annotations
import argparse
import difflib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.bot_builder import TARGET_REQUIRED_TAGS, _flatten_attribute_specs  # noqa: E402
from scripts.build_catalog import CATALOG_FORMAT, load_catalog  # noqa: E402

TARGET_NAMES = {"api_task": "API Task", "taskbot_windows": "Windows", "taskbot_macos": "macOS"}

#: Packages that run code the bot author wrote. They have their place, but a built-in action is easier to read, to maintain
#: and to hand to the next person, so they come last (see python_alternatives and the preflight check that asks why).
SCRIPT_PACKAGES = {"Python", "PythonAPITask", "PythonScript", "VBScript", "JavaScript", "DLL"}

MEMBER_KINDS = {"conditions": "conditionals", "iterators": "iterators", "triggers": "triggers"}

#: Words people use for a thing, mapped to the words packages use. Small on purpose: it widens a search, it does not rank it.
_SYNONYMS = {
    "spreadsheet": ["excel", "sheet", "workbook"], "workbook": ["excel", "spreadsheet"], "xlsx": ["excel"], "csv": ["csv", "txt"],
    "email": ["mail", "outlook", "gmail"], "mail": ["email", "outlook"], "inbox": ["mail", "email"],
    "http": ["rest"], "api": ["rest"], "webservice": ["rest", "soap"], "endpoint": ["rest"],
    "sql": ["database"], "db": ["database"], "query": ["database"],
    "folder": ["directory"], "directory": ["folder"], "zip": ["compress", "archive"],
    "wait": ["delay"], "sleep": ["delay"], "pause": ["delay"],
    "contains": ["include", "find"], "regex": ["regular", "expression"], "replace": ["replace"],
    "text": ["string"], "word": ["string"], "equals": ["equal"], "compare": ["condition", "compare"], "exists": ["exist"],
    "loop": ["iterator", "each"], "iterate": ["each"], "rows": ["row"], "files": ["file"], "number": ["number"],
    "browser": ["browser", "web"], "website": ["browser", "web"], "click": ["recorder", "click"],
    "pdf": ["pdf"], "word": ["msword", "word"], "powerpoint": ["mspowerpoint"],
    "date": ["datetime", "date"], "time": ["datetime"], "json": ["json"], "xml": ["xml"],
    "teams": ["teams"], "sharepoint": ["sharepoint"], "sap": ["sap"], "ftp": ["ftp", "sftp"],
}
#: Words that say the request is a test ("if the file exists") or a walk ("for each row"): they lift that kind of result.
_KIND_HINTS = {"condition": {"if", "whether", "check", "exists", "contains", "equals", "compare", "condition"},
               "iterator": {"each", "loop", "iterate", "every", "all"}, "trigger": {"when", "trigger", "arrives", "lands", "event", "start"}}
_STOP = {"a", "an", "the", "to", "of", "in", "on", "for", "and", "or", "with", "from", "into", "by", "it", "is", "my", "me", "i",
         "that", "this", "then", "some", "do", "how", "can", "want", "need", "use", "using", "if", "whether", "when"}


class CatalogLookupError(LookupError):
    """A package or action name that matches nothing; the message lists the nearest names."""


# ------------------------------------------------------------------ small helpers

def usable_targets(tags) -> list:
    """Which automation types can use something tagged with `tags` (api_task / taskbot_windows / taskbot_macos)."""
    tags = set(tags or [])
    return [t for t, wanted in TARGET_REQUIRED_TAGS.items() if not wanted.isdisjoint(tags)]


def _targets_text(tags) -> str:
    return ", ".join(TARGET_NAMES[t] for t in usable_targets(tags)) or "no automation type"


def _fits(tags, target) -> bool:
    return target is None or target in usable_targets(tags)


def _short(text, width: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= width else text[: width - 1].rstrip() + "…"


def is_old_format(catalog: dict) -> bool:
    """True when the catalog on disk was built before descriptions and labels were kept (see build_catalog.CATALOG_FORMAT)."""
    return any((p.get("catalogFormat") or 1) < CATALOG_FORMAT for p in catalog.values())


def resolve_package(catalog: dict, name: str) -> str:
    """The catalog's own name for a package given its name, its label or its key, in any case."""
    if name in catalog:
        return name
    wanted = name.strip().lower()
    for pkg_name, pkg in catalog.items():
        if wanted in (pkg_name.strip().lower(), (pkg.get("label") or "").strip().lower(), (pkg.get("packageKey") or "").strip().lower()):
            return pkg_name
    squeezed = re.sub(r"[^a-z0-9]", "", wanted)
    hits = [n for n, p in catalog.items()
            if squeezed and squeezed in (re.sub(r"[^a-z0-9]", "", n.lower()), re.sub(r"[^a-z0-9]", "", (p.get("label") or "").lower()))]
    if len(hits) == 1:
        return hits[0]
    near = difflib.get_close_matches(name, list(catalog), n=5, cutoff=0.5) or \
        [n for n, p in catalog.items() if wanted in n.lower() or wanted in (p.get("label") or "").lower()][:8]
    raise CatalogLookupError(f"no package named {name!r} in this Control Room's catalog."
                             + (f" Nearest: {', '.join(near)}." if near else " Try: catalog.py search <words>."))


def resolve_action(catalog: dict, package: str, action: str) -> tuple:
    """(command key, entry) for an action given its key, the part of the key after '#', its command name or its label."""
    pkg_name = resolve_package(catalog, package)
    commands = catalog[pkg_name]["commands"]
    wanted = action.strip().lower()
    for key, entry in commands.items():
        if action == key or wanted in (key.strip().lower(), key.lower().split("#", 1)[-1].strip(), entry.get("commandName", "").strip().lower(),
                                       (entry.get("label") or "").strip().lower()):
            return key, entry
    labels = {f"{e.get('label') or e.get('commandName')}": k for k, e in commands.items()}
    near = difflib.get_close_matches(action, list(labels) + [k.split("#", 1)[-1] for k in commands], n=6, cutoff=0.4)
    raise CatalogLookupError(f"{pkg_name} has no action {action!r}."
                             + (f" Nearest: {', '.join(near)}." if near else "")
                             + f" List them: catalog.py actions \"{pkg_name}\".")


# ------------------------------------------------------------------ level 1: packages

def packages(catalog: dict, target: str | None = None, grep: str | None = None) -> list:
    """One row per package: name, label, description, how many actions (usable for `target` when given), and what else it
    offers (conditions, iterators, triggers). Packages with nothing for `target` are left out."""
    rows = []
    needle = (grep or "").lower()
    for name in sorted(catalog, key=str.lower):
        pkg = catalog[name]
        cmds = [e for e in pkg["commands"].values() if not e.get("deprecated")]
        usable = [e for e in cmds if _fits(e.get("allowedAgentTargets"), target)]
        extras = {kind: len([m for m in (pkg.get(key) or {}).values() if _fits(m.get("allowedAgentTargets"), target)])
                  for kind, key in MEMBER_KINDS.items()}
        if target and not usable and not any(extras.values()):
            continue
        text = " ".join([name, pkg.get("label") or "", pkg.get("description") or ""]).lower()
        if needle and needle not in text:
            continue
        rows.append({"package": name, "label": pkg.get("label") or "", "description": pkg.get("description") or "",
                     "version": pkg.get("packageVersion"), "actions": len(usable), "script": name in SCRIPT_PACKAGES, **extras})
    return rows


# ------------------------------------------------------------------ level 2: search

def _words(query: str) -> list:
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in _STOP and len(w) > 1]
    return list(dict.fromkeys(words))


def _stem(word: str) -> str:
    for suffix in ("ing", "es", "ed", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def _variants(word: str) -> set:
    """Stems of the other words that mean `word` (its synonyms), without the word's own stem."""
    return {_stem(w) for w in _SYNONYMS.get(word, []) + _SYNONYMS.get(_stem(word), [])} - {_stem(word)}


def _stems(text: str) -> frozenset:
    """The stemmed words of a text. Whole words only, so "rest" does not match "restart" or "restore"."""
    return frozenset(_stem(w) for w in re.findall(r"[a-z0-9]+", (text or "").lower()))


def _attribute_labels(attrs) -> str:
    out = []
    for a in attrs or []:
        out.append(a.get("label") or "")
        out.append(a.get("name") or "")
        for o in a.get("options") or []:
            out.append(o.get("label") or "")
            out.append(_attribute_labels(o.get("attributes")))
        out.append(_attribute_labels(a.get("attributes")))
    return " ".join(x for x in out if x)


def _score(words: list, fields: list) -> tuple:
    """(distinct words matched, score). `fields` is [(weight, set of stems)]. A word adds the weight of EVERY field that
    holds it, so an action whose label, package and description all speak of "pdf" outranks one that only mentions it. A
    hit through a synonym counts one less than the word itself."""
    matched, total = 0, 0
    for word in words:
        stem, forms = _stem(word), _variants(word)
        gained = 0
        for weight, stems in fields:
            if stem in stems:
                gained += weight
            elif forms & stems:
                gained += max(weight - 1, 1)
        if gained:
            matched += 1
            total += gained
    return matched, total


def search(catalog: dict, query: str, target: str | None = None, limit: int = 20, include_script: bool = True) -> list:
    """Actions, If conditions, Loop iterators and triggers that match `query`, best first. A row is
    {kind, package, key, label, description, targets, returns, deprecated, score}. Script packages (Python and the like)
    are ranked below built-in actions with the same score, and left out entirely with include_script=False."""
    words = _words(query)
    if not words:
        return []
    said = set(re.findall(r"[a-z0-9]+", query.lower()))
    lift = {kind: 8 for kind, hints in _KIND_HINTS.items() if said & hints}
    rows = []
    for name, pkg in catalog.items():
        if name in SCRIPT_PACKAGES and not include_script:
            continue
        pkg_text = _stems(f"{name} {pkg.get('label') or ''}")
        pkg_desc = _stems(pkg.get("description"))
        # Naming the package itself ("rest", "pdf", "json", "database") is the strongest signal there is.
        named = 10 if _stems(name) <= {_stem(w) for w in words} | set().union(*[_variants(w) for w in words]) else 0

        def consider(kind, key, entry):
            if entry.get("deprecated") or not _fits(entry.get("allowedAgentTargets"), target):
                return
            fields = [(10, _stems(entry.get("label"))), (8, pkg_text), (4, _stems(entry.get("description"))),
                      (1, _stems(_attribute_labels(entry.get("attributes")))), (2, pkg_desc)]
            matched, total = _score(words, fields)
            if not matched:
                return
            rows.append({"kind": kind, "package": name, "key": key, "label": entry.get("label") or entry.get("commandName") or key,
                         "description": entry.get("description") or "", "targets": usable_targets(entry.get("allowedAgentTargets")),
                         "returns": entry.get("returnType") or "", "script": name in SCRIPT_PACKAGES,
                         "matched": matched, "score": total + lift.get(kind, 0) + named})

        for key, entry in pkg["commands"].items():
            consider("action", key, entry)
        for kind, store in (("condition", "conditionals"), ("iterator", "iterators"), ("trigger", "triggers")):
            for key, entry in (pkg.get(store) or {}).items():
                consider(kind, key, entry)
    rows.sort(key=lambda r: (r["script"], -r["score"], -r["matched"], r["package"].lower(), r["label"].lower()))
    return rows[:limit]


def python_alternatives(catalog: dict, need: str, target: str | None = None, limit: int = 8) -> list:
    """Built-in actions that could do `need`, so a build can say why it did or did not use the Python package."""
    return search(catalog, need, target=target, limit=limit, include_script=False)


# ------------------------------------------------------------------ level 3: one package

def _required_names(attrs, chosen: dict | None = None) -> list:
    """Names of the fields that are required with the editor's default choices (see step_skeleton)."""
    return [name for name, spec in _walk_fields(attrs, chosen or {}) if spec.get("required") and not spec.get("hidden")]


def actions(catalog: dict, package: str, target: str | None = None, include_deprecated: bool = False) -> list:
    """Every action of one package: {key, name, label, description, targets, returns, return_required, required, deprecated}."""
    pkg_name = resolve_package(catalog, package)
    rows = []
    for key, e in catalog[pkg_name]["commands"].items():
        if (e.get("deprecated") and not include_deprecated) or not _fits(e.get("allowedAgentTargets"), target):
            continue
        returns = e.get("returnType") or ""
        if returns and e.get("returnSubtype"):
            returns += f" of {e['returnSubtype']}"
        rows.append({"key": key, "name": e.get("commandName"), "label": e.get("label") or e.get("commandName"),
                     "description": e.get("description") or "", "targets": usable_targets(e.get("allowedAgentTargets")),
                     "returns": returns, "return_required": bool(e.get("returnRequired")),
                     "required": _required_names(e.get("attributes")), "deprecated": bool(e.get("deprecated"))})
    rows.sort(key=lambda r: r["label"].lower())
    return rows


def members(catalog: dict, kind: str, package: str | None = None, target: str | None = None) -> list:
    """If conditions, Loop iterators or triggers (`kind` is conditions / iterators / triggers), of one package or of all."""
    store = MEMBER_KINDS[kind]
    names = [resolve_package(catalog, package)] if package else sorted(catalog, key=str.lower)
    rows = []
    for name in names:
        for key, e in (catalog[name].get(store) or {}).items():
            if e.get("deprecated") or not _fits(e.get("allowedAgentTargets"), target):
                continue
            rows.append({"package": name, "key": key, "label": e.get("label") or key, "description": e.get("description") or "",
                         "targets": usable_targets(e.get("allowedAgentTargets")), "attributes": e.get("attributes") or []})
    return rows


def package_variables(catalog: dict, package: str | None = None) -> list:
    names = [resolve_package(catalog, package)] if package else sorted(catalog, key=str.lower)
    return [{"package": n, **v, "token": f"${n}:{v['name']}$"} for n in names for v in catalog[n].get("variables") or []]


# ------------------------------------------------------------------ level 4: one action

def _default_of(spec: dict):
    """The plain value of an attribute's editor default, or None when it has none we can read."""
    d = spec.get("default")
    if not isinstance(d, dict):
        return None
    if "boolean" in d:
        return bool(d["boolean"]) if not isinstance(d["boolean"], str) else d["boolean"].lower() == "true"
    if "number" in d and d["number"] not in (None, ""):
        try:
            f = float(d["number"])
            return int(f) if f.is_integer() else f
        except (TypeError, ValueError):
            return None
    if isinstance(d.get("string"), str):
        return d["string"]
    return None


def _choice(spec: dict, chosen: dict):
    """The option of a RADIO/SELECT to follow: what the caller chose, else the editor's default, else the first option."""
    options = spec.get("options") or []
    values = [o.get("value") for o in options]
    if spec["name"] in chosen:
        return chosen[spec["name"]]
    default = _default_of(spec)
    if default in values:
        return default
    return values[0] if values and spec.get("required") else None


def _walk_fields(attrs, chosen: dict):
    """Yield (name, spec) for every field that applies with the given choices: GROUP children (flat siblings in a saved
    bot), the chosen option's children of a RADIO/SELECT, and a ticked CHECKBOX's children. Mirrors
    bot_builder._flatten_attribute_specs, which is what compile_steps validates against."""
    for a in attrs or []:
        if a.get("type") == "GROUP":
            yield from _walk_fields(a.get("attributes"), chosen)
            continue
        yield a["name"], a
        if a.get("type") == "CHECKBOX" and a.get("attributes"):
            ticked = chosen.get(a["name"], _default_of(a))
            if ticked is True:
                yield from _walk_fields(a["attributes"], chosen)
        if a.get("options"):
            pick = _choice(a, chosen)
            for o in a["options"]:
                if o.get("value") == pick:
                    yield from _walk_fields(o.get("attributes"), chosen)
                    break


def _placeholder(spec: dict) -> str:
    return f"<{spec.get('type', 'TEXT')}: {spec.get('label') or spec['name']}>"


def step_skeleton(catalog: dict, package: str, action: str, choices: dict | None = None) -> dict:
    """A step dict for compile_steps with the fields this action needs: every required field, and every choice field at the
    editor's default (or at `choices`, e.g. {"authenticationMode": "Basic"}). Text you must supply is a "<TYPE: label>"
    placeholder. The field names are exactly the ones compile_steps accepts for those choices."""
    key, entry = resolve_action(catalog, package, action)
    pkg_name = resolve_package(catalog, package)
    chosen = dict(choices or {})
    fields = {}
    for name, spec in _walk_fields(entry.get("attributes"), chosen):
        if spec.get("hidden") and not spec.get("required"):
            continue
        kind = spec.get("type")
        if spec.get("options") and kind in ("RADIO", "SELECT"):
            pick = _choice(spec, chosen)
            if pick is not None:
                fields[name] = pick
        elif name in chosen:
            fields[name] = chosen[name]
        elif kind in ("CHECKBOX", "BOOLEAN"):
            default = _default_of(spec)
            if default is not None or spec.get("required"):
                fields[name] = bool(default)
        elif spec.get("required"):
            default = _default_of(spec)
            fields[name] = default if default not in (None, "") else _placeholder(spec)
        elif kind == "NUMBER" and _default_of(spec) is not None:
            fields[name] = _default_of(spec)
    # Keep only what compile_steps accepts for these choices, so the step always validates as it is printed.
    while True:
        valid = {spec["name"] for spec in _flatten_attribute_specs(entry.get("attributes") or [], fields)}
        extra = [name for name in fields if name not in valid]
        if not extra:
            break
        for name in extra:
            del fields[name]
    step = {"package": pkg_name, "command_key": key, "fields": fields}
    if entry.get("returnType"):
        need = "must be assigned" if entry.get("returnRequired") else "optional"
        sub = f" of {entry['returnSubtype']}" if entry.get("returnSubtype") else ""
        step["return_to"] = f"<{entry['returnType']}{sub} variable, {need}>"
    return step


def _field_lines(attrs, depth: int = 0) -> list:
    lines = []
    pad = "    " * depth
    for a in attrs or []:
        kind = a.get("type")
        label = f'  "{a["label"]}"' if a.get("label") else ""
        if kind == "GROUP":
            lines.append(f"{pad}  (group{label}; its fields are written at the same level as the others)")
            lines += _field_lines(a.get("attributes"), depth + 1)
            continue
        if kind in ("HELP", "DIVIDER"):                              # text the editor shows, not a field
            if a.get("description") or a.get("label"):
                lines.append(f"{pad}  note: {_short(a.get('description') or a.get('label'), 200)}")
            continue
        star = "*" if a.get("required") else " "
        default = _default_of(a)
        extra = "" if default in (None, "") else f"  default {json.dumps(default)}"
        hidden = "  (hidden)" if a.get("hidden") else ""
        rules = "".join(f"  [{r['name']}={r['value']}]" for r in a.get("rules") or [] if r.get("value") not in (None, ""))
        lines.append(f"{pad}{star} {a['name']}  {kind}{label}{extra}{rules}{hidden}")
        if a.get("description"):
            lines.append(f"{pad}      {_short(a['description'], 200)}")
        for o in a.get("options") or []:
            if o.get("value") in (None, "") and not o.get("attributes"):
                continue                                           # column headings of a table-like field, not choices
            lines.append(f'{pad}      = {json.dumps(o.get("value"))}  "{o.get("label") or ""}"')
            lines += _field_lines(o.get("attributes"), depth + 2)
        if kind == "CHECKBOX" and a.get("attributes"):
            lines.append(f"{pad}      when ticked:")
            lines += _field_lines(a["attributes"], depth + 2)
        elif a.get("attributes"):                                   # parts of a compound field (a table's columns, an object's properties)
            lines.append(f"{pad}      made of:")
            lines += _field_lines(a["attributes"], depth + 2)
    return lines


def describe_action(catalog: dict, package: str, action: str, choices: dict | None = None) -> str:
    """Everything the catalog holds about one action, as text: what it does, where it runs, what it returns, every field
    with its label, type, default, options and nested fields, then a step to copy."""
    key, e = resolve_action(catalog, package, action)
    pkg_name = resolve_package(catalog, package)
    pkg = catalog[pkg_name]
    lines = [f"{pkg_name} > {e.get('label') or e.get('commandName')}   [{key}]   package {pkg_name} {pkg.get('packageVersion')}"
             + (f" ({pkg['label']})" if pkg.get("label") and pkg["label"] != pkg_name else "")]
    if e.get("deprecated"):
        lines.append("  DEPRECATED: pick another action of this package.")
    if e.get("description"):
        lines.append(f"  {_short(e['description'], 400)}")
    lines.append(f"  runs in: {_targets_text(e.get('allowedAgentTargets'))}")
    if e.get("returnType"):
        sub = f" of {e['returnSubtype']}" if e.get("returnSubtype") else ""
        need = "must be assigned to a variable" if e.get("returnRequired") else "may be assigned to a variable"
        lines.append(f"  returns: {e['returnType']}{sub} ({need})" + (f" -- {_short(e.get('returnDescription'), 200)}" if e.get("returnDescription") else ""))
    else:
        lines.append("  returns: nothing")
    if e.get("documentationUrl"):
        lines.append(f"  docs: {e['documentationUrl']}")
    lines.append("  fields (* = required; = marks a choice and the fields that choice adds):")
    lines += ["  " + line for line in _field_lines(e.get("attributes"))] or ["    (none)"]
    lines.append("  step (required fields and default choices; replace each <...>):")
    lines.append("  " + json.dumps(step_skeleton(catalog, package, action, choices), ensure_ascii=False))
    if pkg_name in SCRIPT_PACKAGES:
        lines.append("  NOTE: this runs code you write. Use it only when no built-in action fits: catalog.py search \"<what you need>\".")
    return "\n".join(lines)


def describe_member(row: dict, kind: str) -> str:
    lines = [f"{row['package']} > {row['label']}   [{kind[:-1]} {row['key']}]   runs in: {', '.join(TARGET_NAMES[t] for t in row['targets']) or 'no automation type'}"]
    if row.get("description"):
        lines.append(f"  {_short(row['description'], 300)}")
    lines += ["  " + line for line in _field_lines(row.get("attributes"))]
    return "\n".join(lines)


# ------------------------------------------------------------------ command line

def _print_packages(rows: list, target) -> None:
    for r in rows:
        extras = "".join(f", {r[k]} {k}" for k in MEMBER_KINDS if r.get(k))
        label = f" ({r['label']})" if r["label"] and r["label"].lower() != r["package"].lower() else ""
        mark = "  [script: last resort]" if r["script"] else ""
        print(f"{r['package']}{label}: {r['actions']} actions{extras}{mark} -- {_short(r['description'], 110)}")
    scope = f" usable in {TARGET_NAMES[target]}" if target else ""
    print(f"\n{len(rows)} packages{scope}. Next: catalog.py actions \"<package>\"  or  catalog.py search \"<what you need>\"")


def _print_search(rows: list, query: str) -> None:
    if not rows:
        print(f"nothing in this Control Room's catalog matches {query!r}. Try other words, or: catalog.py packages")
        return
    for r in rows:
        where = ", ".join(TARGET_NAMES[t] for t in r["targets"])
        returns = f" -> {r['returns']}" if r["returns"] else ""
        mark = "  [script: last resort]" if r["script"] else ""
        print(f"{r['kind']:9} {r['package']} > {r['label']}  [{r['key']}]{returns}  ({where}){mark}")
        if r["description"]:
            print(f"          {_short(r['description'], 140)}")
    print("\nNext: catalog.py show \"<package>\" \"<action>\" for the fields and a step to copy.")


def _print_actions(catalog, package, rows: list) -> None:
    name = resolve_package(catalog, package)
    pkg = catalog[name]
    print(f"{name} {pkg.get('packageVersion')}" + (f" ({pkg['label']})" if pkg.get("label") else "") + (f": {_short(pkg.get('description'), 200)}" if pkg.get("description") else ""))
    for r in rows:
        returns = f" -> {r['returns']}{' (required)' if r['return_required'] else ''}" if r["returns"] else ""
        where = ", ".join(TARGET_NAMES[t] for t in r["targets"])
        print(f"  {r['label']}  [{r['key'].split('#', 1)[-1]}]{returns}  ({where})" + ("  DEPRECATED" if r["deprecated"] else ""))
        detail = _short(r["description"], 120)
        need = f"needs: {', '.join(r['required'])}" if r["required"] else ""
        if detail or need:
            print("      " + "  ".join(x for x in (detail, need) if x))
    for kind, store in MEMBER_KINDS.items():
        if pkg.get(store):
            print(f"  also {len(pkg[store])} {kind}: catalog.py {kind} \"{name}\"")
    if pkg.get("variables"):
        print(f"  also {len(pkg['variables'])} package variables: catalog.py variables \"{name}\"")
    if name in SCRIPT_PACKAGES:
        print("  NOTE: this package runs code you write. Use a built-in action when one fits: catalog.py search \"<what you need>\".")
    print(f"\n{len(rows)} actions. Next: catalog.py show \"{name}\" \"<action>\"")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--catalog-dir", default=None, help="read the catalog from here (default ~/.aa-code-ce/catalog)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    target = dict(choices=sorted(TARGET_REQUIRED_TAGS), default=None, help="only what this automation type can use")
    p = sub.add_parser("packages"); p.add_argument("--target", **target); p.add_argument("--grep", default=None)
    p = sub.add_parser("search"); p.add_argument("query"); p.add_argument("--target", **target)
    p.add_argument("--limit", type=int, default=20); p.add_argument("--no-script", action="store_true", help="leave Python and other script packages out")
    p = sub.add_parser("actions"); p.add_argument("package"); p.add_argument("--target", **target); p.add_argument("--deprecated", action="store_true")
    for name in ("show", "step"):
        p = sub.add_parser(name); p.add_argument("package"); p.add_argument("action")
        p.add_argument("--choose", action="append", default=[], metavar="FIELD=VALUE", help="follow this option of a choice field")
    for name in MEMBER_KINDS:
        p = sub.add_parser(name); p.add_argument("package", nargs="?"); p.add_argument("--target", **target)
    p = sub.add_parser("variables"); p.add_argument("package", nargs="?")
    a = ap.parse_args(argv)

    catalog = load_catalog(a.catalog_dir)
    if not catalog:
        print("no catalog on this machine yet: run the onboarding skill (/automation-anywhere:onboarding) first.", file=sys.stderr)
        return 2
    if is_old_format(catalog):
        print("NOTE: this catalog was built by an older plugin version, so descriptions, field labels, conditions and iterators are missing. "
              "Refresh it: python3 -c \"from scripts.aa_client import AAClient; from scripts.build_catalog import refresh_catalog; "
              "refresh_catalog(AAClient.from_config())\"\n", file=sys.stderr)
    try:
        if a.cmd == "packages":
            _print_packages(packages(catalog, a.target, a.grep), a.target)
        elif a.cmd == "search":
            _print_search(search(catalog, a.query, a.target, a.limit, include_script=not a.no_script), a.query)
        elif a.cmd == "actions":
            _print_actions(catalog, a.package, actions(catalog, a.package, a.target, a.deprecated))
        elif a.cmd in ("show", "step"):
            choices = dict(c.split("=", 1) for c in a.choose)
            if a.cmd == "show":
                print(describe_action(catalog, a.package, a.action, choices))
            else:
                print(json.dumps(step_skeleton(catalog, a.package, a.action, choices), indent=2, ensure_ascii=False))
        elif a.cmd in MEMBER_KINDS:
            rows = members(catalog, a.cmd, a.package, a.target)
            if a.package:
                print("\n\n".join(describe_member(r, a.cmd) for r in rows) or f"{a.package} has no {a.cmd}.")
            else:
                for r in rows:
                    print(f"{r['package']} > {r['label']}  [{r['key']}]  ({', '.join(TARGET_NAMES[t] for t in r['targets'])})")
                print(f"\n{len(rows)} {a.cmd}. Next: catalog.py {a.cmd} \"<package>\" for the fields.")
        elif a.cmd == "variables":
            for v in package_variables(catalog, a.package):
                print(f"{v['token']}  {v.get('type', '')}  {_short(v.get('description'), 100)}")
    except CatalogLookupError as e:
        print(str(e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
