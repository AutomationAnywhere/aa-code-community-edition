from __future__ import annotations

import json
from pathlib import Path

from scripts.build_catalog import build_catalog, load_schema

SCHEMA_PATH = Path(__file__).parent.parent / "reference" / "aa_full_command_schema.json"
REAL_BOTS_DIR = Path(__file__).parent / "fixtures" / "real_bots"


def _all_known_attribute_names(attrs: list) -> set:
    names = set()
    for a in attrs:
        names.add(a["name"])
        names |= _all_known_attribute_names(a.get("attributes", []))
        for opt in a.get("options", []):
            names |= _all_known_attribute_names(opt.get("attributes", []))
    return names


def _walk_nodes(nodes: list):
    for node in nodes:
        yield node
        yield from _walk_nodes(node.get("children", []))
        for branch in node.get("branches", []):
            yield from _walk_nodes(branch.get("children", []))


def _catalog_by_command_name(catalog: dict) -> dict:
    """Map bot-JSON commandName -> (packageName, command entry)."""
    index = {}
    for package_name, pkg in catalog.items():
        for cmd in pkg["commands"].values():
            index.setdefault(cmd["commandName"], []).append((package_name, cmd))
    return index


def test_every_real_bot_command_and_attribute_is_in_the_catalog():
    if not SCHEMA_PATH.exists():
        import pytest
        pytest.skip(
            f"{SCHEMA_PATH} not present -- this test validates the catalog against "
            "real bots and MUST be run with a real schema file before trusting the "
            "pipeline; see SKILL.md Step 0. A SKIP here is NOT a pass."
        )

    schema = load_schema(str(SCHEMA_PATH))
    catalog = build_catalog(schema)
    by_command_name = _catalog_by_command_name(catalog)

    missing_commands = []
    missing_attributes = []

    for bot_file in REAL_BOTS_DIR.glob("*.json"):
        bot = json.loads(bot_file.read_text())
        for node in _walk_nodes(bot["nodes"]):
            command_name = node.get("commandName")
            package_name = node.get("packageName")
            if package_name in ("Step", "Comment"):
                continue  # structural, not in commandGroups as leaf commands
            candidates = by_command_name.get(command_name, [])
            match = next((c for pn, c in candidates if pn == package_name), None)
            if match is None:
                missing_commands.append((bot_file.name, package_name, command_name))
                continue

            known_names = _all_known_attribute_names(match["attributes"])
            for attr in node.get("attributes", []):
                attr_name = attr.get("name")
                if attr_name and attr_name not in known_names:
                    missing_attributes.append(
                        (bot_file.name, package_name, command_name, attr_name)
                    )

    assert missing_commands == [], f"Commands used in real bots but absent from catalog: {missing_commands}"
    assert missing_attributes == [], f"Attributes used in real bots but absent from catalog: {missing_attributes}"
