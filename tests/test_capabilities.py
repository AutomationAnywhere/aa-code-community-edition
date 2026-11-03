import json
import pytest

from scripts import capabilities as C


def good(**over):
    m = {"id": "demo", "name": "Demo", "version": "1.0.0", "min_core": "1.0.0", "kind": "specialist", "status": "experimental",
         "summary": "s", "triggers": ["demo thing"], "docs": ["README.md"], "maintainers": ["x"]}
    m.update(over)
    return m


def write_cap(base, cid, manifest):
    d = base / cid
    d.mkdir(parents=True)
    (d / "capability.json").write_text(manifest if isinstance(manifest, str) else json.dumps(manifest))
    return d


# ---------------------------------------------------------------- versions
def test_parse_and_compare_versions():
    assert C.parse_version("1.12.5") == (1, 12, 5)
    assert C.is_compatible("1.9.0", "1.12.5")
    assert not C.is_compatible("1.13.0", "1.12.5")
    assert C.is_compatible("1.12.5", "1.12.5")


def test_ten_is_greater_than_nine():  # string comparison would get this wrong
    assert C.is_compatible("1.9.0", "1.10.0")


@pytest.mark.parametrize("bad", ["1.2", "v1.2.3", "one", ""])
def test_bad_version_rejected(bad):
    with pytest.raises(ValueError):
        C.parse_version(bad)


# ---------------------------------------------------------------- validation
def test_valid_manifest_has_no_problems():
    assert C.validate_manifest(good()) == []


def test_missing_fields_reported():
    m = good()
    del m["summary"]
    assert any("summary" in p for p in C.validate_manifest(m))


def test_bad_id_kind_status_version():
    probs = " | ".join(C.validate_manifest(good(id="Bad_ID", kind="weird", status="beta", version="1.0")))
    assert "id" in probs and "kind" in probs and "status" in probs and "version" in probs


def test_folder_name_must_match_id(tmp_path):
    assert any("folder" in p for p in C.validate_manifest(good(id="demo"), tmp_path / "other"))


def test_missing_doc_path_reported(tmp_path):
    assert any("does not exist" in p for p in C.validate_manifest(good(docs=["nope.md"]), root=tmp_path))


def test_stable_asset_requires_tests():
    assert any("test" in p for p in C.validate_manifest(good(kind="asset", status="stable")))


# ---------------------------------------------------------------- loading
def test_load_all_marks_usable_and_isolates_failures(tmp_path):
    write_cap(tmp_path, "okay", good(id="okay"))
    write_cap(tmp_path, "broken", "{not json")
    write_cap(tmp_path, "future", good(id="future", min_core="9.0.0"))
    write_cap(tmp_path, "invalid", good(id="invalid", kind="nope"))
    by_id = {c["id"]: c for c in C.load_all(tmp_path, core="1.12.5")}
    assert by_id["okay"]["_usable"]
    assert not by_id["broken"]["_usable"] and "JSON" in by_id["broken"]["_reason"]
    assert not by_id["future"]["_usable"] and "update the plugin" in by_id["future"]["_reason"]
    assert not by_id["invalid"]["_usable"]


def test_load_all_missing_directory_is_empty(tmp_path):
    assert C.load_all(tmp_path / "nothing") == []


def test_shipped_capabilities_are_all_valid():
    caps = C.load_all()
    assert len(caps) >= 6
    assert [c["id"] for c in caps if not c["_usable"]] == []


def test_shipped_core_capabilities_present():
    ids = {c["id"] for c in C.load_all()}
    assert {"api-task", "taskbot", "ai-skill", "ai-agent", "ui-automation", "custom-package", "requirements", "tester", "scheduling"} <= ids


# ---------------------------------------------------------------- routing
def test_route_picks_best_match():
    ranked = C.route("please build an ai skill to classify tickets")
    assert ranked and ranked[0][1]["id"] == "ai-skill"


def test_route_skips_unusable():
    caps = [{"id": "a", "triggers": ["thing"], "_usable": False}, {"id": "b", "triggers": ["thing"], "_usable": True}]
    assert [c["id"] for _, c in C.route("do thing", caps)] == ["b"]


def test_route_no_match_is_empty():
    assert C.route("zzzz qqqq") == []


# ---------------------------------------------------------------- integration preference order
def test_oob_package_always_wins_and_never_asks():
    r = C.integration_options("salesforce", tenant_packages=["Salesforce", "REST"], custom_connectors=["Salesforce Conn"], user_asked_for_package=True)
    assert r["options"][0]["tier"] == "oob_package" and not r["ask"]


def test_saved_preference_beats_asking():
    r = C.integration_options("salesforce", preferences={"salesforce": "rest_python"}, custom_connectors=["Salesforce Conn"])
    assert r["options"][0]["tier"] == "rest_python" and not r["ask"]


def test_connector_ranks_before_rest_and_package_only_when_warranted():
    r = C.integration_options("acme", custom_connectors=["Acme connector"])
    assert [o["tier"] for o in r["options"]] == ["custom_connector", "rest_python"] and r["ask"]
    r2 = C.integration_options("acme", custom_connectors=["Acme connector"], repeated_use=True)
    assert [o["tier"] for o in r2["options"]] == ["custom_connector", "rest_python", "custom_package"]


def test_package_not_offered_unprompted():
    r = C.integration_options("acme")
    assert [o["tier"] for o in r["options"]] == ["rest_python"] and not r["ask"]


def test_package_offered_when_user_asks():
    r = C.integration_options("acme", user_asked_for_package=True)
    assert [o["tier"] for o in r["options"]] == ["rest_python", "custom_package"] and r["ask"]


# ---------------------------------------------------------------- connector or package
def test_rest_api_used_repeatedly_points_to_a_connector_not_a_package():
    r = C.extension_choice(rest_api="yes", local_or_non_http="no", repeated_use="yes")
    assert r["recommend"] == "custom_connector" and not r["ask"]
    assert any("API Task" in w for w in r["why"])  # a connector works in API Tasks; a package does not


def test_one_off_rest_call_needs_neither():
    r = C.extension_choice(rest_api="yes", local_or_non_http="no", repeated_use="no")
    assert r["recommend"] == "rest_python" and "connector" in " ".join(r["why"]).lower()


def test_non_http_or_local_work_needs_a_package_and_says_taskbots_only():
    r = C.extension_choice(rest_api="no", local_or_non_http="yes", repeated_use="yes")
    assert r["recommend"] == "custom_package"
    assert "TaskBot" in " ".join(r["why"])


def test_a_package_is_not_recommended_just_because_the_api_is_awkward_when_local_work_is_unknown():
    r = C.extension_choice(rest_api="yes", repeated_use="yes")
    assert r["recommend"] is None and r["ask"] == ["local_or_non_http"]


def test_unanswered_questions_are_asked_in_order_and_nothing_is_recommended():
    r = C.extension_choice()
    assert r["recommend"] is None and r["ask"] == ["rest_api", "local_or_non_http", "repeated_use"]


def test_local_work_beats_a_rest_api_because_a_connector_is_one_http_call_per_action():
    r = C.extension_choice(rest_api="yes", local_or_non_http="yes", repeated_use="yes")
    assert r["recommend"] == "custom_package"


def test_cli_extension_prints_json(capsys):
    assert C.main(["extension", "--rest", "yes", "--local", "no", "--repeated", "yes"]) == 0
    assert json.loads(capsys.readouterr().out)["recommend"] == "custom_connector"


# ---------------------------------------------------------------- CLI
def test_cli_validate_ok(capsys):
    assert C.main(["validate"]) == 0
    assert "valid" in capsys.readouterr().out


def test_cli_route(capsys):
    C.main(["route", "build an api task"])
    assert "api-task" in capsys.readouterr().out


# ---------------------------------------------------------------- parent / child
def test_child_needs_its_parent(tmp_path):
    write_cap(tmp_path, "kid", good(id="kid", parent="mom"))
    by_id = {c["id"]: c for c in C.load_all(tmp_path, core="1.12.5")}
    assert not by_id["kid"]["_usable"] and "not installed" in by_id["kid"]["_reason"]
    write_cap(tmp_path, "mom", good(id="mom"))
    by_id = {c["id"]: c for c in C.load_all(tmp_path, core="1.12.5")}
    assert by_id["kid"]["_usable"]
    assert [c["id"] for c in C.children("mom", list(by_id.values()))] == ["kid"]


def test_child_of_unusable_parent_and_grandchildren_are_unusable(tmp_path):
    write_cap(tmp_path, "mom", good(id="mom", min_core="9.0.0"))
    write_cap(tmp_path, "kid", good(id="kid", parent="mom"))
    assert not {c["id"]: c for c in C.load_all(tmp_path, core="1.12.5")}["kid"]["_usable"]
    write_cap(tmp_path / "x", "gran", good(id="gran"))
    write_cap(tmp_path / "x", "mid", good(id="mid", parent="gran"))
    write_cap(tmp_path / "x", "leaf", good(id="leaf", parent="mid"))
    assert "one level" in {c["id"]: c for c in C.load_all(tmp_path / "x", core="1.12.5")}["leaf"]["_reason"]


def test_parent_cannot_be_itself():
    assert any("parent" in p for p in C.validate_manifest(good(parent="demo")))


def test_ui_automation_is_part_of_taskbot():
    caps = {c["id"]: c for c in C.load_all()}
    assert caps["ui-automation"]["parent"] == "taskbot" and caps["ui-automation"]["_usable"]
    assert "ui-automation" in [c["id"] for c in C.children("taskbot", list(caps.values()))]


def test_a_scheduling_request_routes_to_scheduling():
    for request in ("run it every weekday at 8am", "schedule this bot for the first and third Monday", "put that on a schedule"):
        ranked = C.route(request)
        assert ranked and ranked[0][1]["id"] == "scheduling", request


# ---------------------------------------------------------------- examples ("what can you do?")
def _manifest(**extra):
    m = {"id": "demo", "name": "Demo", "version": "1.0.0", "min_core": "1.0.0", "kind": "specialist", "status": "experimental",
         "summary": "s", "triggers": ["demo"], "docs": [], "maintainers": ["x"]}
    m["docs"] = ["README.md"]
    m.update(extra)
    return m


def test_examples_must_be_a_list_of_non_empty_phrases():
    assert C.validate_manifest(_manifest(examples=["Run the close bot every weekday at 7"])) == []
    for bad in ("one string", [""], [1], []):
        assert any("examples" in p for p in C.validate_manifest(_manifest(examples=bad))), bad


def test_every_usable_asset_integration_and_scheduling_capability_has_examples():
    for c in C.load_all():
        if c["_usable"] and (c["kind"] in ("asset", "integration") or c["id"] == "scheduling"):
            assert c.get("examples"), f"{c['id']} needs examples: 'what can you do?' is answered from them"


def test_overview_lists_usable_capabilities_with_their_examples_and_status_children_after_parents():
    out = C.overview()
    ids = [o["id"] for o in out]
    assert "scheduling" in ids and ids.index("taskbot") < ids.index("ui-automation")
    sched = next(o for o in out if o["id"] == "scheduling")
    assert sched["examples"] and sched["status"] == "experimental" and sched["name"]
    assert all(o["examples"] for o in out)          # a capability with nothing to try saying is not part of the answer
