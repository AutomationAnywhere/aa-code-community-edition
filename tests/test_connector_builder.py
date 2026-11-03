"""Turning an OpenAPI file into a Control Room custom connector, the way the UI's own import does -- plus the clean-ups
a connector needs before many people reuse it (found by importing the same file through the Control Room UI and
saving it: see tests/fixtures/connectors/).
"""

import copy
import json
import os

import pytest

from scripts import connector_builder as cb

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "connectors")


def _json(name):
    with open(os.path.join(FIXTURES, name)) as f:
        return json.load(f)


@pytest.fixture
def spec():
    return _json("jsonplaceholder.openapi.json")


@pytest.fixture
def doc(spec):
    return cb.connector_from_openapi(spec)


def action(doc, name):
    return next(a for a in doc["actions"] if a["name"] == name)


def attrs(act, kind):
    for p in act.get("params", []):
        if p["type"] == kind:
            return {a["name"]: a for a in p["attribute"]}
    return {}


def body_vars(act):
    return {v["attribute"]["name"]: v for v in act["request"]["raw"]["variables"]}


def response_vars(act):
    return {v["attribute"]["name"]: v for v in act["response"]["variables"]}


# ------------------------------------------------------------------ same actions Control Room's own import makes

def test_same_actions_methods_and_paths_as_the_control_room_import(doc):
    ui = _json("jsonplaceholder_ui_import.json")
    assert [(a["name"], a["method"], a["uri"]) for a in doc["actions"]] == [(a["name"], a["method"], a["uri"]) for a in ui["actions"]]


def test_same_inputs_per_action_as_the_control_room_import(doc):
    ui = _json("jsonplaceholder_ui_import.json")
    for mine, theirs in zip(doc["actions"], ui["actions"]):
        for kind in ("QUERY_PARAM", "PATH_PARAM"):
            assert set(attrs(mine, kind)) == set(attrs(theirs, kind)), (mine["name"], kind)
        if "request" in theirs:
            assert set(body_vars(mine)) == set(body_vars(theirs)), mine["name"]
            assert mine["request"]["raw"]["body"] == theirs["request"]["raw"]["body"]
            assert {k: v["path"] for k, v in body_vars(mine).items()} == {k: v["path"] for k, v in body_vars(theirs).items()}


def test_document_carries_the_top_level_fields_the_editor_saves(doc):
    assert doc["apiType"] == "REST" and doc["connectorVersion"] == 1
    assert doc["name"] == "JSONPlaceholder" and doc["description"].startswith("Free fake REST API")


# ------------------------------------------------------------------ base URL, name, description

def test_base_url_has_no_trailing_slash_so_urls_do_not_double_up(doc, spec):
    spec["servers"][0]["url"] = "https://jsonplaceholder.typicode.com/"
    assert cb.connector_from_openapi(spec)["baseUrl"]["raw"] == "https://jsonplaceholder.typicode.com"
    assert doc["baseUrl"]["raw"] == "https://jsonplaceholder.typicode.com"


def test_base_url_can_be_given_when_the_spec_has_none(spec):
    del spec["servers"]
    with pytest.raises(cb.ConnectorError, match="base URL"):
        cb.connector_from_openapi(spec)
    assert cb.connector_from_openapi(spec, base_url="https://api.example.com/v1/")["baseUrl"]["raw"] == "https://api.example.com/v1"


def test_name_and_description_are_cut_to_the_editor_limits(spec):
    d = cb.connector_from_openapi(spec, name="N" * 80, description="D" * 400)
    assert len(d["name"]) == 50 and len(d["description"]) == 255


# ------------------------------------------------------------------ fixed headers are hard coded

def test_accept_and_content_type_are_hard_coded_not_inputs_for_every_bot_author(doc):
    create = action(doc, "Create a post")
    for name, value in (("Content-Type", "application/json"), ("Accept", "application/json")):
        h = attrs(create, "HEADERS")[name]
        assert h["requiredInput"] is False and h["optional"] is False
        assert h["value"] == {"type": "STRING", "string": value}
        assert h["label"] is None and h["description"] is None   # exactly what the editor saves for "Hard coded"


def test_a_get_without_a_body_sends_accept_but_no_content_type(doc):
    assert set(attrs(action(doc, "Get a post"), "HEADERS")) == {"Accept"}


def test_an_action_with_no_response_body_sends_no_accept(doc):
    assert attrs(action(doc, "Delete a post"), "HEADERS") == {}


def test_a_header_the_spec_declares_stays_an_input(spec):
    spec["paths"]["/posts"]["get"]["parameters"].append(
        {"name": "X-Request-Id", "in": "header", "required": False, "description": "Trace id.", "schema": {"type": "string"}})
    h = attrs(action(cb.connector_from_openapi(spec), "List posts"), "HEADERS")["X-Request-Id"]
    assert h["requiredInput"] is True and h["optional"] is True and h["description"] == "Trace id."


# ------------------------------------------------------------------ mandatory vs optional, labels and descriptions

def test_path_parameters_are_mandatory_and_query_parameters_follow_the_spec(doc):
    assert attrs(action(doc, "Get a post"), "PATH_PARAM")["id"]["optional"] is False
    user_id = attrs(action(doc, "List posts"), "QUERY_PARAM")["userId"]
    assert user_id["optional"] is True and user_id["requiredInput"] is True


def test_a_required_query_parameter_is_mandatory(spec):
    spec["paths"]["/posts"]["get"]["parameters"][0]["required"] = True
    assert attrs(action(cb.connector_from_openapi(spec), "List posts"), "QUERY_PARAM")["userId"]["optional"] is False


def test_body_fields_the_spec_requires_are_mandatory(doc):
    # The editor's import marks every body field optional, even though the spec lists all three as required.
    for name, v in body_vars(action(doc, "Create a post")).items():
        assert v["attribute"]["optional"] is False, name


def test_body_fields_the_spec_does_not_require_stay_optional(spec):
    spec["components"]["schemas"]["NewPost"]["required"] = ["title"]
    v = body_vars(action(cb.connector_from_openapi(spec), "Create a post"))
    assert v["title"]["attribute"]["optional"] is False
    assert v["userId"]["attribute"]["optional"] is True and v["body"]["attribute"]["optional"] is True


def test_every_input_has_a_label_and_a_description(doc):
    for a in doc["actions"]:
        inputs = list(attrs(a, "QUERY_PARAM").values()) + list(attrs(a, "PATH_PARAM").values())
        if "request" in a:
            inputs += [v["attribute"] for v in body_vars(a).values()]
        for attr in inputs:
            assert attr["label"] and attr["description"], (a["name"], attr["name"])


def test_the_spec_description_wins_over_a_generated_one(doc):
    assert attrs(action(doc, "Get a post"), "PATH_PARAM")["id"]["description"] == "The post id (1-100)."


def test_body_field_types_follow_the_schema(doc):
    v = body_vars(action(doc, "Create a post"))
    assert v["userId"]["attribute"]["value"]["type"] == "NUMBER"
    assert v["title"]["attribute"]["value"]["type"] == "STRING"
    assert v["title"]["path"] == '$["title"]'


# ------------------------------------------------------------------ response mapping (the import leaves it empty)

def test_object_responses_map_each_field_so_later_steps_can_pick_them_up(doc):
    r = response_vars(action(doc, "Get a post"))
    assert set(r) == {"id", "userId", "title", "body"}
    assert r["id"]["attribute"]["value"]["type"] == "NUMBER" and r["id"]["path"] == '$["id"]'
    assert r["title"]["attribute"]["value"]["type"] == "STRING"


def test_object_response_matches_what_the_editor_stores_after_importing_a_sample(doc):
    ui = _json("jsonplaceholder_ui_response_mapped.json")
    theirs = {v["attribute"]["name"]: (v["path"], v["attribute"]["value"]["type"]) for v in action(ui, "Get a post")["response"]["variables"]}
    mine = {k: (v["path"], v["attribute"]["value"]["type"]) for k, v in response_vars(action(doc, "Get a post")).items()}
    assert mine == theirs


def test_array_responses_become_one_list_attribute(doc):
    r = response_vars(action(doc, "List posts"))
    assert list(r) == ["list"] and r["list"]["attribute"]["value"]["type"] == "LIST" and r["list"]["path"] == ""
    ui = _json("jsonplaceholder_ui_response_mapped.json")
    assert action(ui, "List posts")["response"]["variables"][0]["attribute"]["value"]["type"] == "LIST"


def test_the_stored_sample_body_is_valid_json_shaped_like_the_schema(doc):
    sample = json.loads(action(doc, "Get a post")["response"]["body"])
    assert set(sample) == {"id", "userId", "title", "body"} and isinstance(sample["id"], int)
    assert isinstance(json.loads(action(doc, "List posts")["response"]["body"]), list)


def test_an_action_with_no_response_schema_has_no_response_mapping(doc):
    assert "response" not in action(doc, "Delete a post")


def test_an_example_in_the_spec_is_used_for_the_sample(spec):
    spec["components"]["schemas"]["User"]["properties"]["name"]["example"] = "Leanne Graham"
    sample = json.loads(action(cb.connector_from_openapi(spec), "Get a user")["response"]["body"])
    assert sample["name"] == "Leanne Graham"


# ------------------------------------------------------------------ $ref handling

def test_nested_objects_are_flattened_the_way_the_editor_does_it(spec):
    # Found live: the editor names a nested leaf by its last key and keeps the full JSON path.
    spec["components"]["schemas"]["User"]["properties"]["address"] = {
        "type": "object", "properties": {"city": {"type": "string"}, "geo": {"type": "object", "properties": {"lat": {"type": "string"}}}}}
    r = response_vars(action(cb.connector_from_openapi(spec), "Get a user"))
    assert r["city"]["path"] == '$["address"]["city"]'
    assert r["lat"]["path"] == '$["address"]["geo"]["lat"]'


def test_two_nested_fields_with_the_same_name_are_told_apart(spec):
    # The editor would give both the name "city" and one would shadow the other.
    props = spec["components"]["schemas"]["User"]["properties"]
    props["address"] = {"type": "object", "properties": {"city": {"type": "string"}}}
    props["company"] = {"type": "object", "properties": {"city": {"type": "string"}}}
    r = response_vars(action(cb.connector_from_openapi(spec), "Get a user"))
    assert r["address_city"]["path"] == '$["address"]["city"]' and r["company_city"]["path"] == '$["company"]["city"]'
    assert "city" not in r


def test_arrays_inside_objects_become_list_attributes(spec):
    spec["components"]["schemas"]["User"]["properties"]["tags"] = {"type": "array", "items": {"type": "string"}}
    r = response_vars(action(cb.connector_from_openapi(spec), "Get a user"))
    assert r["tags"]["attribute"]["value"]["type"] == "LIST" and r["tags"]["path"] == '$["tags"]'


def test_boolean_fields_are_boolean_attributes(spec):
    spec["components"]["schemas"]["User"]["properties"]["active"] = {"type": "boolean"}
    assert response_vars(action(cb.connector_from_openapi(spec), "Get a user"))["active"]["attribute"]["value"]["type"] == "BOOLEAN"


def test_patch_is_built_but_flagged_as_unverified(spec):
    spec["paths"]["/posts/{id}"]["patch"] = {"summary": "Patch a post", "responses": {"200": {"description": "ok"}},
                                             "parameters": [{"name": "id", "in": "path", "required": True, "schema": {"type": "integer"}}]}
    assert action(cb.connector_from_openapi(spec), "Patch a post")["method"] == "PATCH"
    assert any("PATCH" in n for n in cb.spec_notes(spec))


def test_a_schema_that_refers_to_itself_does_not_loop_forever(spec):
    spec["components"]["schemas"]["User"]["properties"]["manager"] = {"$ref": "#/components/schemas/User"}
    cb.connector_from_openapi(spec)   # terminates


def test_a_ref_that_points_nowhere_is_a_clear_error(spec):
    spec["paths"]["/users/{id}"]["get"]["responses"]["200"]["content"]["application/json"]["schema"] = {"$ref": "#/components/schemas/Nope"}
    with pytest.raises(cb.ConnectorError, match="Nope"):
        cb.connector_from_openapi(spec)


def test_parameters_declared_once_on_the_path_apply_to_every_operation(spec):
    path = spec["paths"]["/posts/{id}"]
    path["parameters"] = [path["get"]["parameters"][0]]
    for method in ("get", "put", "delete"):
        del path[method]["parameters"]
    d = cb.connector_from_openapi(spec)
    for name in ("Get a post", "Update a post", "Delete a post"):
        assert "id" in attrs(action(d, name), "PATH_PARAM"), name


def test_a_parameter_that_is_a_ref_to_components_is_followed(spec):
    spec["components"]["parameters"] = {"PostId": spec["paths"]["/posts/{id}"]["get"]["parameters"][0]}
    spec["paths"]["/posts/{id}"]["get"]["parameters"] = [{"$ref": "#/components/parameters/PostId"}]
    assert attrs(action(cb.connector_from_openapi(spec), "Get a post"), "PATH_PARAM")["id"]["description"] == "The post id (1-100)."


# ------------------------------------------------------------------ action names

def test_action_names_come_from_the_summary_and_stay_unique(spec):
    spec["paths"]["/posts"]["post"]["summary"] = "Get a post"   # clashes with another action
    names = [a["name"] for a in cb.connector_from_openapi(spec)["actions"]]
    assert len(names) == len(set(names)) == 6


def test_action_name_falls_back_to_the_operation_id_in_words(spec):
    del spec["paths"]["/posts"]["get"]["summary"]
    assert action(cb.connector_from_openapi(spec), "List posts") is not None   # listPosts -> "List posts"


def test_action_name_falls_back_to_method_and_path_without_either(spec):
    for k in ("summary", "operationId"):
        del spec["paths"]["/users/{id}"]["get"][k]
    names = [a["name"] for a in cb.connector_from_openapi(spec)["actions"]]
    assert "Get users id" in names


def test_methods_the_connector_cannot_express_are_skipped(spec):
    spec["paths"]["/posts"]["options"] = {"summary": "CORS preflight"}
    assert len(cb.connector_from_openapi(spec)["actions"]) == 6


# ------------------------------------------------------------------ loading specs

def test_json_spec_text_loads(spec):
    assert cb.load_spec(json.dumps(spec))["info"]["title"] == "JSONPlaceholder"


def test_json_spec_file_loads():
    assert cb.load_spec(os.path.join(FIXTURES, "jsonplaceholder.openapi.json"))["openapi"].startswith("3.")


def test_yaml_spec_file_loads_and_builds_the_same_connector(spec):
    pytest.importorskip("yaml")
    from_yaml = cb.load_spec(os.path.join(FIXTURES, "jsonplaceholder.openapi.yaml"))
    assert cb.connector_from_openapi(from_yaml) == cb.connector_from_openapi(spec)


def test_yaml_without_pyyaml_says_what_to_do(monkeypatch):
    monkeypatch.setattr(cb, "_yaml", lambda: None)
    with pytest.raises(cb.ConnectorError, match="PyYAML"):
        cb.load_spec("openapi: 3.0.3\ninfo: {}\n")


def test_swagger_2_is_refused_with_a_pointer_to_convert_it(spec):
    spec.pop("openapi")
    spec["swagger"] = "2.0"
    with pytest.raises(cb.ConnectorError, match="OpenAPI 3"):
        cb.connector_from_openapi(spec)


def test_a_spec_with_no_paths_is_refused(spec):
    spec["paths"] = {}
    with pytest.raises(cb.ConnectorError, match="no operations"):
        cb.connector_from_openapi(spec)


# ------------------------------------------------------------------ authentication is reported, not silently dropped

def test_a_spec_that_needs_auth_is_reported_so_it_gets_set_up_by_hand(spec):
    # an API key in the query string is not generated (an API key in a header is: see test_connector_auth_icon.py)
    spec["components"]["securitySchemes"] = {"key": {"type": "apiKey", "in": "query", "name": "X-API-Key"}}
    spec["security"] = [{"key": []}]
    notes = cb.spec_notes(spec)
    assert any("X-API-Key" in n and "Authentication" in n for n in notes)


def test_a_spec_with_no_auth_has_no_notes(spec):
    assert cb.spec_notes(spec) == []


# ------------------------------------------------------------------ review of any connector document (also hand-edited ones)

def test_a_generated_connector_passes_review(doc):
    assert cb.review_connector(doc) == []


def test_review_flags_a_trailing_slash_on_the_base_url(doc):
    doc = copy.deepcopy(doc)
    doc["baseUrl"]["raw"] += "/"
    assert any("trailing slash" in p for p in cb.review_connector(doc))


def test_review_flags_the_editors_raw_import(doc):
    problems = cb.review_connector(_json("jsonplaceholder_ui_import.json"))
    text = " | ".join(problems)
    assert "trailing slash" in text
    assert "Accept" in text and "hard coded" in text
    assert "no response mapping" in text


def test_review_flags_a_path_placeholder_with_no_parameter(doc):
    doc = copy.deepcopy(doc)
    action(doc, "Get a post")["params"] = [p for p in action(doc, "Get a post")["params"] if p["type"] != "PATH_PARAM"]
    assert any("{id}" in p and "Get a post" in p for p in cb.review_connector(doc))


def test_review_flags_inputs_without_a_description(doc):
    doc = copy.deepcopy(doc)
    attrs(action(doc, "Get a post"), "PATH_PARAM")["id"]["description"] = ""
    assert any("description" in p and "id" in p for p in cb.review_connector(doc))


def test_review_flags_a_name_with_a_hyphen(doc):
    doc = copy.deepcopy(doc)
    doc["name"] = "Claude Open-Meteo"
    problems = cb.review_connector(doc)
    assert any("Open-Meteo" in p and "letters" in p for p in problems)


def test_review_accepts_a_name_of_letters_digits_and_spaces(doc):
    doc = copy.deepcopy(doc)
    doc["name"] = "Claude OpenMeteo 2"
    assert cb.review_connector(doc) == []


def test_review_flags_names_over_the_limit(doc):
    doc = copy.deepcopy(doc)
    doc["name"] = "N" * 51
    assert any("50" in p for p in cb.review_connector(doc))
