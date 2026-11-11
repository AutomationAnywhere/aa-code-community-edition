from __future__ import annotations

import json
from pathlib import Path

from scripts.build_catalog import UNKNOWN_VERSION, build_catalog, load_package_metainfo, load_schema, write_catalog

FIXTURE = Path(__file__).parent / "fixtures" / "mini_schema.json"
METAINFO = Path(__file__).parent / "fixtures" / "mini_package_metainfo.json"
MULTIVERSION_METAINFO = Path(__file__).parent / "fixtures" / "mini_package_metainfo_multiversion.json"


def _catalog():
    return build_catalog(load_schema(str(FIXTURE)), metainfo_path=str(METAINFO))


def test_build_catalog_produces_one_entry_per_package():
    catalog = _catalog()

    assert set(catalog.keys()) == {"Database", "Excel", "Mysterypkg"}
    db = catalog["Database"]
    assert db["packageKey"] == "database"
    # commandGroups[] wins over the metainfo dump for the packages it covers.
    assert db["packageVersion"] == "5.6.6"
    assert set(db["commands"].keys()) == {"database#insertupdatedelete"}


def test_command_absent_from_command_groups_is_still_catalogued():
    """Regression: commandGroups[].items only lists commands visible in the
    editor session the schema was captured from, and omits every TaskBot-only
    package. The catalog must come from commandMap instead."""
    catalog = _catalog()
    schema = load_schema(str(FIXTURE))
    grouped_items = {k for g in schema["commandGroups"] for k in g["items"]}
    assert "excel#closespreadsheet" not in grouped_items

    excel = catalog["Excel"]
    assert excel["packageKey"] == "excel"
    # Name/version resolved from the package metainfo dump.
    assert excel["packageVersion"] == "6.23.15"
    assert excel["commands"]["excel#closespreadsheet"]["commandName"] == "closeSpreadsheet"
    assert excel["commands"]["excel#closespreadsheet"]["allowedAgentTargets"] == ["WINDOWS", "MAC_OS"]


def test_unresolvable_package_gets_visible_unknown_version_and_key_is_stripped():
    catalog = _catalog()
    mystery = catalog["Mysterypkg"]
    # The raw commandMap key is " mysterypkg#dosomething" -- leading whitespace
    # must be stripped from both the package key and the command key.
    assert mystery["packageKey"] == "mysterypkg"
    assert mystery["packageVersion"] == UNKNOWN_VERSION
    assert set(mystery["commands"].keys()) == {"mysterypkg#dosomething"}


def test_build_catalog_command_shape_and_required_derivation():
    catalog = _catalog()
    cmd = catalog["Database"]["commands"]["database#insertupdatedelete"]

    assert cmd["commandName"] == "insertUpdateDelete"
    assert cmd["allowedAgentTargets"] == ["HEADLESS", "MAC_OS"]

    by_name = {a["name"]: a for a in cmd["attributes"]}
    assert by_name["query"]["type"] == "TEXTAREA"
    assert by_name["query"]["required"] is True
    assert by_name["timeOut"]["required"] is False
    assert by_name["session"]["type"] == "SESSION"


def test_write_catalog_creates_one_file_per_package(tmp_path):
    catalog = _catalog()
    write_catalog(catalog, str(tmp_path))

    out_file = tmp_path / "Database.json"
    assert out_file.exists()
    written = json.loads(out_file.read_text())
    assert written == catalog["Database"]
    assert (tmp_path / "Excel.json").exists()


def test_write_catalog_sanitizes_package_name_path_separators(tmp_path):
    write_catalog({"../evil/Pwned": {"packageKey": "x", "packageVersion": "1", "commands": {}}}, str(tmp_path))

    assert not (tmp_path.parent / "evil").exists()
    assert (tmp_path / "Pwned.json").exists()


def test_load_package_metainfo_only_ever_picks_the_DEFAULT_status_version():
    """Never the newest-numbered version, never the first one in the list --
    only the entry AA itself marks as this tenant's active/installed one.
    Excel here has a DEFAULT 6.23.15 plus two non-DEFAULT entries, one of
    which (7.0.0-beta) is numerically higher -- it must still lose."""
    metainfo = load_package_metainfo(str(MULTIVERSION_METAINFO))

    assert metainfo["excel"]["packageVersion"] == "6.23.15"
    assert metainfo["excel"]["status"] == "DEFAULT"


def test_load_package_metainfo_tiebreaks_multiple_DEFAULT_entries_by_highest_version():
    """Anomalous input (two entries both marked DEFAULT for the same package,
    which AA should never actually produce) must not crash or pick
    arbitrarily -- the higher version wins, deterministically."""
    metainfo = load_package_metainfo(str(MULTIVERSION_METAINFO))

    assert metainfo["sap"]["packageVersion"] == "3.13.0"


def test_build_catalog_never_uses_a_non_default_package_version(tmp_path):
    """End-to-end: even when the metainfo dump lists multiple versions of a
    package the catalog needs, the generated catalog entry carries only the
    DEFAULT one."""
    schema = load_schema(str(FIXTURE))
    catalog = build_catalog(schema, metainfo_path=str(MULTIVERSION_METAINFO))

    assert catalog["Excel"]["packageVersion"] == "6.23.15"


from unittest.mock import MagicMock

from scripts.build_catalog import active_package_versions, build_catalog_from_package_details, catalog_is_stale, refresh_catalog


def _sample_details_response():
    """Shape confirmed live against a real tenant's POST /v3/packages/
    versions/details response (see AAClient.fetch_package_details's
    docstring) -- trimmed to the fields build_catalog_from_package_details
    actually reads."""
    return {"list": [{"package": {
        "name": "Office 365 OneDrive",
        "packageVersion": "2.25.2",
        "commands": [
            {
                "name": "assignFileToVariable",
                "label": "Assign file to variable",
                "allowedAgentTargets": ["HEADLESS"],
                "attributes": [
                    {"name": "session", "type": "SESSION", "rules": [{"name": "NOT_EMPTY", "value": ""}], "attributes": [], "options": []},
                ],
            },
        ],
    }}]}


def test_build_catalog_from_package_details_matches_confirmed_key_format():
    """Regression: packageKey is package["name"].lower() (confirmed against
    every real catalog/*.json file's actual value, including the
    multi-word "Office 365 OneDrive" -> "office 365 onedrive" case) --
    NOT derived from "artifactName", which doesn't follow a single
    stripping rule across packages (spot-checked and rejected live)."""
    catalog = build_catalog_from_package_details(_sample_details_response())

    assert set(catalog.keys()) == {"Office 365 OneDrive"}
    entry = catalog["Office 365 OneDrive"]
    assert entry["packageKey"] == "office 365 onedrive"
    assert entry["packageVersion"] == "2.25.2"
    assert set(entry["commands"].keys()) == {"office 365 onedrive#assignfiletovariable"}
    cmd = entry["commands"]["office 365 onedrive#assignfiletovariable"]
    assert cmd["commandName"] == "assignFileToVariable"
    assert cmd["allowedAgentTargets"] == ["HEADLESS"]
    assert cmd["attributes"][0]["required"] is True  # pruned via the shared _prune_attribute


def test_active_package_versions_filters_to_default_status():
    client = MagicMock()
    client.fetch_package_metainfo.return_value = {"list": [
        {"name": "Database", "packageVersion": "5.6.6", "status": "DEFAULT"},
        {"name": "OldPkg", "packageVersion": "1.0.0", "status": "DEPRECATED"},
    ]}
    result = active_package_versions(client)
    assert result == {"Database": "5.6.6"}


def test_catalog_is_stale_flags_missing_and_outdated_packages(tmp_path):
    (tmp_path / "Database.json").write_text(json.dumps({"packageKey": "database", "packageVersion": "5.6.6", "commands": {}}))

    client = MagicMock()
    client.fetch_package_metainfo.return_value = {"list": [
        {"name": "Database", "packageVersion": "5.7.0", "status": "DEFAULT"},  # version bumped since capture
        {"name": "NewPackage", "packageVersion": "1.0.0", "status": "DEFAULT"},  # never captured
    ]}

    is_stale, reasons = catalog_is_stale(client, catalog_dir=str(tmp_path))

    assert is_stale is True
    assert any("Database" in r and "5.6.6" in r and "5.7.0" in r for r in reasons)
    assert any("NewPackage" in r for r in reasons)


def test_catalog_is_stale_false_when_up_to_date(tmp_path):
    (tmp_path / "Database.json").write_text(json.dumps({"packageKey": "database", "packageVersion": "5.6.6", "commands": {}, "catalogFormat": 2}))
    client = MagicMock()
    client.fetch_package_metainfo.return_value = {"list": [{"name": "Database", "packageVersion": "5.6.6", "status": "DEFAULT"}]}

    is_stale, reasons = catalog_is_stale(client, catalog_dir=str(tmp_path))

    assert is_stale is False
    assert reasons == []


def test_catalog_built_before_descriptions_were_kept_is_stale(tmp_path):
    """A catalog from an older plugin has no labels, descriptions, conditions or iterators: the next build must refresh it."""
    (tmp_path / "Database.json").write_text(json.dumps({"packageKey": "database", "packageVersion": "5.6.6", "commands": {}}))
    client = MagicMock()
    client.fetch_package_metainfo.return_value = {"list": [{"name": "Database", "packageVersion": "5.6.6", "status": "DEFAULT"}]}

    is_stale, reasons = catalog_is_stale(client, catalog_dir=str(tmp_path))

    assert is_stale is True
    assert len(reasons) == 1 and "older plugin version" in reasons[0]


def test_refresh_catalog_fetches_details_for_active_packages_and_writes(tmp_path):
    client = MagicMock()
    client.fetch_package_metainfo.return_value = {"list": [{"name": "Office 365 OneDrive", "packageVersion": "2.25.2", "status": "DEFAULT"}]}
    client.fetch_package_details.return_value = _sample_details_response()

    catalog = refresh_catalog(client, out_dir=str(tmp_path))

    client.fetch_package_details.assert_called_once_with([{"name": "Office 365 OneDrive", "version": "2.25.2"}])
    assert "Office 365 OneDrive" in catalog
    assert (tmp_path / "Office 365 OneDrive.json").exists()


from scripts.build_catalog import load_catalog


def test_load_catalog_round_trips_write_catalog(tmp_path):
    original = {"Database": {"packageKey": "database", "packageVersion": "5.6.6", "commands": {}}}
    write_catalog(original, str(tmp_path))

    loaded = load_catalog(str(tmp_path))

    assert loaded == original


def test_catalog_keeps_the_rules_the_offline_validator_applies_and_the_hidden_flag():
    from scripts.build_catalog import _prune_attribute
    attr = {"name": "n", "type": "NUMBER", "hidden": True, "rules": [
        {"name": "NOT_EMPTY", "value": ""}, {"name": "GREATER_THAN_EQUALS", "value": "1"}, {"name": "ENTRYLIST_ADD_LABEL", "value": "Add"}]}
    out = _prune_attribute(attr)
    assert out["required"] is True and out["hidden"] is True
    assert out["rules"] == [{"name": "GREATER_THAN_EQUALS", "value": "1"}]      # NOT_EMPTY is `required`; UI labels are dropped
    assert "rules" not in _prune_attribute({"name": "t", "type": "TEXT", "rules": [{"name": "NOT_EMPTY", "value": ""}]})


def test_the_catalog_keeps_the_return_type_a_command_fixes_and_leaves_out_undefined_ones():
    details = {"list": [{"package": {"name": "String", "packageVersion": "1.0.0", "commands": [
        {"name": "find", "label": "Find", "returnType": "NUMBER", "returnSubtype": "UNDEFINED", "attributes": []},
        {"name": "toList", "label": "To list", "returnType": "LIST", "returnSubtype": "STRING", "attributes": []},
        {"name": "assign", "label": "Assign", "returnType": "UNDEFINED", "attributes": []}]}}]}
    commands = build_catalog_from_package_details(details)["String"]["commands"]
    assert commands["string#find"]["returnType"] == "NUMBER" and "returnSubtype" not in commands["string#find"]
    assert (commands["string#tolist"]["returnType"], commands["string#tolist"]["returnSubtype"]) == ("LIST", "STRING")
    assert "returnType" not in commands["string#assign"]


def test_a_catalog_built_before_return_types_is_called_stale(tmp_path):
    (tmp_path / "String.json").write_text(json.dumps({"packageKey": "string", "packageVersion": "1.0.0", "commands": {"string#find": {"commandName": "find"}}}))
    client = MagicMock()
    client.fetch_package_metainfo.return_value = {"list": [{"name": "String", "packageVersion": "1.0.0", "status": "DEFAULT"}]}
    is_stale, reasons = catalog_is_stale(client, catalog_dir=str(tmp_path))
    assert is_stale and any("return types" in r for r in reasons)
