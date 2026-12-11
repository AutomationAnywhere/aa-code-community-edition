"""Transform the captured AA command schema into a per-package catalog.

Usage:
    python scripts/build_catalog.py \
        --schema ~/.aa-code-ce/reference/aa_full_command_schema.json \
        --out ~/.aa-code-ce/catalog/
"""

from __future__ import annotations
import argparse
import json
from pathlib import Path

#: Duplicated from scripts/config.py's AA_HOME rather than imported --
#: this script is always invoked directly (`python .../build_catalog.py`),
#: never as `from scripts.build_catalog import ...`, so a `from
#: scripts.config import AA_HOME` here fails with `ModuleNotFoundError:
#: No module named 'scripts'` the moment this file's own directory (not
#: its parent) is what ends up on sys.path[0] -- confirmed by actually
#: running it standalone. Keep both definitions in sync if this ever
#: changes.
AA_HOME = Path.home() / ".aa-code-ce"


def load_schema(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


#: The per-attribute rules scripts/bot_validator.py applies (the editor's own list is longer, but the rest are UI hints or rules for field
#: types it does not validate here). Kept in the catalog so a bot can be checked offline; NOT_EMPTY is the `required` flag.
CHECKED_RULES = frozenset({
    "GREATER_THAN", "GREATER_THAN_EQUALS", "LESS_THAN", "LESS_THAN_EQUALS", "NUMBER_INTEGER", "REGEX_MATCH", "REGEX_NOT_MATCH",
    "EQUALS", "NOT_EQUALS", "EQUALS_CASE_INSENSITIVE", "NOT_EQUALS_CASE_INSENSITIVE", "CONTAINS", "CONTAINS_CASE_INSENSITIVE",
    "BEGINS_WITH", "BEGINS_WITH_CASE_INSENSITIVE", "ENDS_WITH", "ENDS_WITH_CASE_INSENSITIVE", "FILE_EXTENSION", "VARIABLE_TYPE",
})


def _prune_attribute(attr: dict) -> dict:
    required = any(r.get("name") == "NOT_EMPTY" for r in attr.get("rules", []))
    pruned = {
        "name": attr["name"],
        "type": attr["type"],
        "required": required,
        "attributes": [_prune_attribute(a) for a in attr.get("attributes", [])],
        "options": [
            {
                "value": opt.get("value"),
                "label": opt.get("label", ""),
                "attributes": [_prune_attribute(a) for a in opt.get("attributes", [])],
            }
            for opt in attr.get("options", [])
        ],
    }
    checked = [{"name": r["name"], "value": r.get("value", "")} for r in attr.get("rules", []) if r.get("name") in CHECKED_RULES]
    if checked:
        pruned["rules"] = checked
    if attr.get("hidden"):
        pruned["hidden"] = True
    # What a person reads in the editor: the field's label, its help text and the value the editor starts with. Kept so the
    # catalog can explain an action (scripts/catalog.py), not only validate one.
    for key in ("label", "description"):
        if isinstance(attr.get(key), str) and attr[key].strip():
            pruned[key] = attr[key].strip()
    if isinstance(attr.get("defaultValue"), dict) and attr["defaultValue"]:
        pruned["default"] = attr["defaultValue"]
    return pruned


#: Version of the on-disk catalog shape. 2 adds what explains a package (labels, descriptions, defaults, documentation
#: links, deprecation) and what a package offers besides actions (If conditions, Loop iterators, package variables,
#: triggers). catalog_is_stale() reports an older catalog so the next build refreshes it.
CATALOG_FORMAT = 2


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _describe(entry: dict, source: dict, keys=("description", "documentationUrl")) -> None:
    """Copy the non-empty descriptive strings of `source` onto `entry`."""
    for key in keys:
        if _text(source.get(key)):
            entry[key] = _text(source[key])


def _prune_member(item: dict) -> dict:
    """An If condition, Loop iterator or trigger of a package: what it is called, where it runs and the fields it takes."""
    out = {"label": _text(item.get("label")), "allowedAgentTargets": item.get("allowedAgentTargets") or [],
           "attributes": [_prune_attribute(a) for a in item.get("attributes") or []]}
    _describe(out, item)
    if item.get("deprecated") is True:
        out["deprecated"] = True
    out.update(_return_types(item))
    return out


def _package_extras(pkg: dict) -> dict:
    """Everything about a package beyond its actions. Absent or empty parts are left out."""
    out = {"catalogFormat": CATALOG_FORMAT}
    if _text(pkg.get("label")):
        out["label"] = _text(pkg["label"])
    _describe(out, pkg)
    for key in ("conditionals", "iterators", "triggers"):
        members = {m["name"]: _prune_member(m) for m in pkg.get(key) or [] if isinstance(m, dict) and m.get("name")}
        if members:
            out[key] = members
    variables = [{"name": v["name"], "type": v.get("type", ""), **({"description": _text(v["description"])} if _text(v.get("description")) else {}),
                  "allowedAgentTargets": v.get("allowedAgentTargets") or []}
                 for v in pkg.get("variables") or [] if isinstance(v, dict) and v.get("name") and v.get("deprecated") is not True]
    if variables:
        out["variables"] = variables
    return out


def _command_extras(cmd: dict) -> dict:
    out = {}
    _describe(out, cmd, ("description", "documentationUrl", "returnLabel", "returnDescription"))
    if cmd.get("deprecated") is True:
        out["deprecated"] = True
    return out


#: Per-machine home, same AA_HOME as scripts/config.py -- see that module's
#: comment for why this can't default to a plugin-relative or cwd-relative
#: path.
DEFAULT_METAINFO_PATH = str(AA_HOME / "reference" / "aa_package_metainfo.json")

#: Honest, clearly-visible marker for a package whose real version could not be
#: resolved from either commandGroups[] or the package metainfo dump. It is NOT
#: a placeholder to be silently accepted -- a catalog file carrying it means the
#: metainfo dump needs refreshing.
UNKNOWN_VERSION = "unknown"


def _version_sort_key(version: str) -> tuple:
    """Best-effort ordering for AA package version strings, which aren't
    always clean semver (e.g. "2.13.0-20241115-120032", "5.6.6", "0").
    Splits into numeric run vs. the raw trailing string, so "5.6.6" >
    "5.6.0" and a numeric-prefixed build-stamp suffix still sorts sanely.
    This is ONLY used as a last-resort tiebreaker -- see load_package_metainfo.
    """
    import re

    nums = tuple(int(n) for n in re.findall(r"\d+", version or ""))
    return (nums, version or "")


def load_package_metainfo(path: str | None = None) -> dict:
    """Map normalized package name -> metainfo entry, for packages that no
    commandGroups[] entry covers. Missing file is tolerated (returns {}).

    IMPORTANT -- version selection: this ONLY ever considers entries whose
    `status` is `"DEFAULT"` (AA's own marker for "the version this tenant
    currently has active/installed"). A package can, in principle, show up
    more than once in a metainfo dump (older/available-but-not-installed
    versions) -- this function is what guarantees the catalog never picks up
    one of those. Non-DEFAULT entries for a package are dropped, not chosen
    between. If more than one DEFAULT entry ever exists for the same
    normalized package name (a genuine AA data anomaly, not expected), the
    highest version by `_version_sort_key` wins and the rest are dropped --
    this is a defensive tiebreaker, not the primary selection mechanism.
    Every command's compiled bot JSON only ever references the single
    version resolved here or via commandGroups[] (see build_catalog) --
    there is no path in this tool that lets an older/non-default package
    version leak into generated output.
    """
    try:
        with open(path or DEFAULT_METAINFO_PATH, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}

    by_name: dict = {}
    for entry in data.get("list", []):
        name = entry.get("name")
        if not name or entry.get("status") != "DEFAULT":
            continue
        key = name.strip().lower()
        existing = by_name.get(key)
        if existing is None or _version_sort_key(entry.get("packageVersion", "")) > _version_sort_key(
            existing.get("packageVersion", "")
        ):
            by_name[key] = entry
    return by_name


def _package_key_of(command_key: str) -> str:
    """'  applekeynote#addslide' -> 'applekeynote'."""
    return command_key.strip().split("#", 1)[0].strip()


def _return_types(entry: dict) -> dict:
    """What a command hands back to the variable it returns to (`returnType`, `returnSubtype`, and `returnRequired` when the output must be assigned), when it says so. The editor lists only variables of a
    matching type for a command's return value; UNDEFINED means the command does not fix one."""
    out = {}
    for key in ("returnType", "returnSubtype"):
        if entry.get(key) not in (None, "", "UNDEFINED"):
            out[key] = entry[key]
    if entry.get("returnRequired") is True:      # the editor will not save the command without a variable for its output
        out["returnRequired"] = True
    return out


def build_catalog(schema: dict, metainfo_path: str | None = None) -> dict:
    """Build the catalog from commandMap (every command the Control Room knows),
    not from commandGroups[].items (only commands visible in the editor session
    the schema was captured from -- which omits every TaskBot-only package).

    ONLY THE CURRENT/ACTIVE VERSION OF EACH PACKAGE IS EVER CONSIDERED. This
    is guaranteed two ways, not assumed: (1) `commandGroups[]` is captured
    live from a real Control Room editor session, which only ever renders
    the single version currently installed for this tenant -- there is no
    "pick a version" step for the ~62 packages it covers, because the source
    data itself contains exactly one. (2) For packages `commandGroups[]`
    doesn't cover, `load_package_metainfo()` explicitly filters to
    `status == "DEFAULT"` entries only (see its docstring) -- an older or
    not-yet-installed version of a package, if AA's metainfo dump ever lists
    one, is never a candidate. Nothing in this tool builds bots against a
    stale/non-default package version; there is no code path that could.

    Package *keys* and *command* keys are stripped of surrounding whitespace,
    but a resolved package *name* is kept verbatim from its source (a couple
    of AA's own metainfo entries carry a leading space, e.g. " AppleKeynote")
    -- this is a deliberate judgment call, not an oversight: compile_bot()
    emits packageName straight into bot JSON, and there's no real TaskBot
    export in tests/fixtures/real_bots/ yet to confirm which form (with or
    without the leading space) AA's own save path actually expects. Resolve
    by capturing one real TaskBot bot using one of these packages and
    comparing its saved packageName -- don't silently strip until then.
    """
    command_map = schema["commandMap"]
    groups_by_key = {g["packageKey"]: g for g in schema.get("commandGroups", [])}
    metainfo = load_package_metainfo(metainfo_path)

    commands_by_package: dict = {}
    for command_key, entry in command_map.items():
        commands_by_package.setdefault(_package_key_of(command_key), {})[command_key.strip()] = {
            "commandName": entry["name"],
            "label": entry.get("label", ""),
            "allowedAgentTargets": entry.get("allowedAgentTargets", []),
            "attributes": [_prune_attribute(a) for a in entry.get("attributes", [])],
            **_return_types(entry),
        }

    catalog: dict = {}
    for package_key, commands in commands_by_package.items():
        group = groups_by_key.get(package_key)
        if group is not None:
            package_name = group["packageName"]
            package_version = group["packageVersion"]
        else:
            meta = metainfo.get(package_key.strip().lower())
            if meta is not None:
                package_name = meta["name"]
                package_version = meta.get("packageVersion") or UNKNOWN_VERSION
            else:
                package_name = package_key.title()
                package_version = UNKNOWN_VERSION

        catalog[package_name] = {
            "packageKey": package_key,
            "packageVersion": package_version,
            "commands": commands,
        }

    return catalog


def build_catalog_from_package_details(details_response: dict) -> dict:
    """Builds the same per-package catalog shape as build_catalog() above,
    but directly from a live POST /v3/packages/versions/details response
    (AAClient.fetch_package_details()) -- no browser-extracted schema file
    needed at all. Confirmed live against a real tenant: this endpoint
    returns the full command/attribute schema for every package requested,
    batched (151 active packages in one call, ~10.6MB, matching the
    completeness of the browser-extracted aa_full_command_schema.json),
    something previously assumed to only be obtainable client-side in an
    authenticated editor session -- nobody had actually checked whether a
    plain API call covered it before this was found.

    `packageKey`/`commandKey` derivation is confirmed against every
    existing catalog/*.json file's real values, not guessed: packageKey is
    simply the package's own "name" field lowercased (confirmed exactly,
    including a multi-word case: "Office 365 OneDrive" -> "office 365
    onedrive", matching that package's real catalog/*.json packageKey
    byte-for-byte) -- NOT derived from "artifactName" (spot-checked and
    rejected: artifactName values like "bot-command-onedrive" for "Office
    365 OneDrive" or "bot-trigger-hotkey" for other packages don't follow
    a single stripping rule that reconstructs the real packageKey).
    commandKey is `f"{packageKey}#{command['name'].lower()}"`, same
    confirmed pattern.

    The response's `package.commands[*].attributes` are the same
    NOT_EMPTY-rule/nested-options shape build_catalog()'s _prune_attribute
    already prunes correctly -- confirmed directly against a real
    Database.batchInsert entry, so no new pruning logic is needed here."""
    catalog: dict = {}
    for item in details_response.get("list", []):
        pkg = item["package"]
        package_key = pkg["name"].lower()
        commands = {
            f"{package_key}#{cmd['name'].lower()}": {
                "commandName": cmd["name"],
                "label": cmd.get("label", ""),
                "allowedAgentTargets": cmd.get("allowedAgentTargets", []),
                "attributes": [_prune_attribute(a) for a in cmd.get("attributes", [])],
                **_return_types(cmd),
                **_command_extras(cmd),
            }
            for cmd in pkg.get("commands", [])
        }
        catalog[pkg["name"]] = {
            "packageKey": package_key,
            "packageVersion": pkg["packageVersion"],
            "commands": commands,
            **_package_extras(pkg),
        }
    return catalog


def load_catalog(catalog_dir: str | None = None) -> dict:
    """Reads an already-written catalog/*.json directory (from
    write_catalog()/refresh_catalog()) back into the same {package_name:
    entry} dict shape those functions produce -- the normal way to get a
    `catalog` for compiling a bot (Step 3 of build/SKILL.md), as opposed
    to fetching fresh from the API every time (that's Step 0's job, once
    per build, not once per compile call within a build)."""
    catalog_dir = catalog_dir or str(AA_HOME / "catalog")
    catalog = {}
    for fn in Path(catalog_dir).glob("*.json"):
        entry = json.loads(fn.read_text(encoding="utf-8"))
        # File name is the safe_name write_catalog() used (Path(package_name).name),
        # not necessarily identical to the package's own "name" if it ever
        # contained a path separator -- but every real package name
        # confirmed so far round-trips cleanly, so this is the package name.
        catalog[fn.stem] = entry
    return catalog


def write_catalog(catalog: dict, out_dir: str) -> None:
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    for package_name, entry in catalog.items():
        # Package names come from schema/metainfo data; strip any path
        # separators so a hostile or malformed name can't escape out_dir.
        safe_name = Path(package_name).name
        (out_path / f"{safe_name}.json").write_text(json.dumps(entry, indent=2), encoding="utf-8")


def active_package_versions(client) -> dict:
    """{package name: current DEFAULT-status version} for every package
    this tenant has -- one cheap GET (fetch_package_metainfo). This is
    the ground truth both catalog_is_stale() and a build's own
    "is this bot using outdated packages" check compare against; never
    read a cached/local copy for this, since staleness detection is only
    meaningful against what the tenant *actually* has right now."""
    metainfo = client.fetch_package_metainfo()
    return {p["name"]: p["packageVersion"] for p in metainfo["list"] if p.get("status") == "DEFAULT"}


def catalog_is_stale(client, catalog_dir: str | None = None) -> tuple[bool, list[str]]:
    """Cheap live check (one GET, no full schema refetch) for whether the
    on-disk catalog under `catalog_dir` (default AA_HOME/catalog) is
    missing a currently-active package, or has an outdated version of one
    already captured. Returns (is_stale, reasons) -- reasons is a list of
    human-readable strings ("Excel: catalog has 6.23.15, tenant now has
    6.24.0", "NewPackage: not in catalog yet") for exactly what changed,
    so a caller can tell the user specifically what triggered a refresh
    rather than just "catalog was stale."

    Run this at the start of every build, not just once at onboarding --
    packages can be enabled or upgraded in the tenant at any time, and
    nothing else would notice."""
    catalog_dir = catalog_dir or str(AA_HOME / "catalog")
    on_disk, formats = {}, []
    for fn in Path(catalog_dir).glob("*.json"):
        try:
            entry = json.loads(fn.read_text(encoding="utf-8"))
            on_disk[fn.stem] = entry.get("packageVersion")
            formats.append(entry.get("catalogFormat") or 1)
        except (json.JSONDecodeError, OSError):
            continue

    reasons = []
    if formats and min(formats) < CATALOG_FORMAT:
        reasons.append("catalog was built by an older plugin version (no descriptions, field labels, If conditions or Loop iterators): refresh it")
    texts = [fn.read_text(encoding="utf-8") for fn in Path(catalog_dir).glob("*.json")]
    if any('"commands": {"' in x for x in texts) and not any('"returnType"' in x for x in texts):
        reasons.append("catalog has no return types (built before the return-type check): refresh it")
    for name, live_version in active_package_versions(client).items():
        cached_version = on_disk.get(name)
        if cached_version is None:
            reasons.append(f"{name}: not in catalog yet (tenant has {live_version})")
        elif cached_version != live_version:
            reasons.append(f"{name}: catalog has {cached_version}, tenant now has {live_version}")
    return (len(reasons) > 0, reasons)


def refresh_catalog(client, out_dir: str | None = None) -> dict:
    """The primary, no-browser catalog capture path: fetch_package_
    metainfo() to find every active package, fetch_package_details() to
    get all of their full schemas in one batched call, build_catalog_
    from_package_details() to shape it, write_catalog() to persist it.
    Replaces the old extract_schema.js-plus-build_catalog.py two-step
    flow for a live tenant -- see build_catalog_from_package_details()'s
    docstring for how this was confirmed to cover the same ground the
    browser extraction did. Returns the catalog dict (same shape
    write_catalog() persists), so a caller can inspect it (e.g. package/
    command counts for a confirmation message) without re-reading disk."""
    out_dir = out_dir or str(AA_HOME / "catalog")
    active = [{"name": name, "version": version} for name, version in active_package_versions(client).items()]
    details = client.fetch_package_details(active)
    catalog = build_catalog_from_package_details(details)
    write_catalog(catalog, out_dir)
    return catalog


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--metainfo", default=None, help=f"Package metainfo dump (default: {DEFAULT_METAINFO_PATH})")
    args = parser.parse_args()

    schema = load_schema(args.schema)
    catalog = build_catalog(schema, metainfo_path=args.metainfo)
    write_catalog(catalog, args.out)
    total_commands = sum(len(v["commands"]) for v in catalog.values())
    print(f"Wrote {len(catalog)} package files, {total_commands} commands total, to {args.out}")
    unknown = sorted(n for n, v in catalog.items() if v["packageVersion"] == UNKNOWN_VERSION)
    if unknown:
        print(f"WARNING: {len(unknown)} package(s) have packageVersion={UNKNOWN_VERSION!r}: {unknown}")


if __name__ == "__main__":
    main()
