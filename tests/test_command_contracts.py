"""Catalog-driven contract tests for validate_step_fields.

Rather than hand-writing a test per command, walk every command in a catalog and
assert the validator enforces what the catalog declares: required attributes,
and the required children of a checked CHECKBOX. New packages are covered
automatically. Runs on the committed mini schema in CI, and additionally on the
tenant catalog under ~/.aa-automation-builder/catalog when one is present.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.build_catalog import build_catalog, load_schema
from scripts.bot_builder import (
    MissingRequiredFieldError,
    _flatten_attribute_specs,
    validate_step_fields,
)

_MINI = Path(__file__).parent / "fixtures" / "mini_schema.json"
_LOCAL = Path.home() / ".aa-automation-builder" / "catalog"


def _mini_entries():
    for pkg, pkg_entry in build_catalog(load_schema(str(_MINI))).items():
        for entry in pkg_entry["commands"].values():
            yield pkg, entry


def _local_entries():
    for f in sorted(_LOCAL.glob("*.json")):
        c = json.loads(f.read_text())
        for entry in c["commands"].values():
            yield c["packageKey"], entry


def _minimal_fields(entry) -> dict:
    """Smallest field set that satisfies every required attribute, resolving
    RADIO/SELECT choices to their first option."""
    fields: dict = {}
    for _ in range(10):
        changed = False
        for a in _flatten_attribute_specs(entry["attributes"], fields):
            if not a.get("required") or a["name"] in fields:
                continue
            options = a.get("options") or []
            fields[a["name"]] = options[0].get("value") if options else ("x" if a["type"] != "CHECKBOX" else False)
            changed = True
        if not changed:
            return fields
    return fields


def _checkbox_cases(entry):
    for a in entry["attributes"]:
        if a.get("type") == "CHECKBOX" and a.get("attributes"):
            required = [c["name"] for c in a["attributes"] if c.get("required")]
            if required:
                yield a["name"], required


def _sources():
    yield "mini", list(_mini_entries())
    if _LOCAL.is_dir() and any(_LOCAL.glob("*.json")):
        yield "tenant", list(_local_entries())


@pytest.mark.parametrize("label,entries", list(_sources()), ids=lambda v: v if isinstance(v, str) else "")
def test_every_command_enforces_its_required_attributes(label, entries):
    failures = []
    for pkg, entry in entries:
        fields = _minimal_fields(entry)
        try:
            validate_step_fields(entry, pkg, fields)
        except Exception as exc:  # the minimal set must itself validate
            failures.append(f"{pkg}:{entry['commandName']} minimal set rejected: {exc}")
            continue
        for a in _flatten_attribute_specs(entry["attributes"], fields):
            if a.get("required") and a["name"] in fields:
                without = {k: v for k, v in fields.items() if k != a["name"]}
                try:
                    validate_step_fields(entry, pkg, without)
                except MissingRequiredFieldError:
                    continue
                except Exception:
                    continue  # removing a RADIO can change branches; only silent passes are bugs
                failures.append(f"{pkg}:{entry['commandName']} accepted a missing required field {a['name']!r}")
    assert not failures, "\n".join(failures[:25])


@pytest.mark.parametrize("label,entries", list(_sources()), ids=lambda v: v if isinstance(v, str) else "")
def test_checked_checkbox_children_are_required_when_catalog_says_so(label, entries):
    failures = []
    for pkg, entry in entries:
        base = _minimal_fields(entry)
        for name, required in _checkbox_cases(entry):
            checked = {**base, name: True}
            try:
                validate_step_fields(entry, pkg, checked)
                failures.append(f"{pkg}:{entry['commandName']}.{name}=True passed without {required}")
            except MissingRequiredFieldError:
                pass
            complete = {**checked, **{r: "1" for r in required}}
            try:
                validate_step_fields(entry, pkg, complete)
            except Exception as exc:
                failures.append(f"{pkg}:{entry['commandName']}.{name}=True with {required} rejected: {exc}")
    assert not failures, "\n".join(failures[:25])
