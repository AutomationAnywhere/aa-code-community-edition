"""End-to-end integration test: recompile a real bot's core logic.

This does not try to byte-for-byte reproduce UpsertListings.json (uids and
some formatting will legitimately differ) — it recompiles a single
representative step (the "Database: Insert/Update/Delete" node) using
compile_bot against the real captured schema, and asserts the compiled
node's attribute values are byte-identical to what the real, human-built
bot actually saved for that node.

Step 1 (see task-10-report.md) printed the real insertUpdateDelete node from
tests/fixtures/real_bots/UpsertListings.json. It has exactly two attributes:

    - "query": {"type": "STRING", "expression": "<full literal SQL text
      containing an embedded $valuesClause$ placeholder>"} — note this is
      saved under the "expression" key, not "string", even though the value
      is mostly literal text: AA's editor uses "expression" for any STRING
      value that embeds a $...$ placeholder anywhere, not only for a value
      that is a bare variable reference.
    - "session": {"type": "SESSION", "sessionName": {"type": "STRING",
      "string": "Default"}}

There is no "timeOut" attribute on the real node at all, so this test does
not assert one.
"""

from __future__ import annotations
import json
from pathlib import Path

from scripts.build_catalog import build_catalog, load_schema
from scripts.bot_builder import compile_bot

SCHEMA_PATH = Path(__file__).parent.parent / "reference" / "aa_full_command_schema.json"
REAL_BOT_PATH = Path(__file__).parent / "fixtures" / "real_bots" / "UpsertListings.json"


def _find_node(nodes, command_name):
    for n in nodes:
        if n.get("commandName") == command_name:
            return n
        found = _find_node(n.get("children", []), command_name)
        if found:
            return found
    return None


def test_recompiled_insert_update_delete_node_matches_real_bot_attributes():
    if not SCHEMA_PATH.exists():
        import pytest
        pytest.skip(
            f"{SCHEMA_PATH} not present -- this test validates the catalog against "
            "real bots and MUST be run with a real schema file before trusting the "
            "pipeline; see SKILL.md Step 0. A SKIP here is NOT a pass."
        )

    real_bot = json.loads(REAL_BOT_PATH.read_text())
    real_node = _find_node(real_bot["nodes"], "insertUpdateDelete")
    assert real_node is not None, "fixture must contain an insertUpdateDelete node"

    real_attrs = {a["name"]: a["value"] for a in real_node["attributes"]}

    # The real node's "query" attribute is a STRING value saved under the
    # "expression" key (it embeds a $valuesClause$ placeholder in otherwise
    # literal SQL text) — pass the raw literal text through as a plain
    # Python string field value; make_attribute_value is responsible for
    # choosing the "expression" vs "string" key to match AA's real
    # serialization.
    real_query_text = real_attrs["query"]["expression"]
    # The real "session" attribute is a nested SESSION value; the literal
    # session name lives at session.sessionName.string.
    real_session_name = real_attrs["session"]["sessionName"]["string"]

    catalog = build_catalog(load_schema(str(SCHEMA_PATH)))
    steps = [
        {
            "package": "Database",
            "command_key": "database#insertupdatedelete",
            "fields": {
                "query": real_query_text,
                "session": real_session_name,
            },
        }
    ]
    compiled = compile_bot("api_task", catalog, steps)
    compiled_attrs = {a["name"]: a["value"] for a in compiled["nodes"][0]["attributes"]}

    assert compiled_attrs["query"] == real_attrs["query"]
    assert compiled_attrs["session"] == real_attrs["session"]
