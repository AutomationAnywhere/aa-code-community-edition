"""The spec-to-published-connector flow, with a stand-in for the Control Room client (calls recorded, nothing sent)."""

import json
import os

import pytest

from scripts import connector_builder as cb
from scripts import connectors
from scripts.aa_client import AAClient

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "connectors")
SPEC = os.path.join(FIXTURES, "jsonplaceholder.openapi.json")


class FakeClient:
    """Keeps drafts and packages in memory the way Control Room does (a published draft leaves the drafts list)."""

    next_connector_version = staticmethod(AAClient.next_connector_version)

    def __init__(self, packages=None):
        self.calls, self.drafts, self.packages, self._id = [], {}, packages or {}, 100

    def create_connector(self, name, description, base_url):
        self._id += 1
        self.drafts[self._id] = {"name": name, "description": description, "baseUrl": {"raw": base_url}, "actions": []}
        self.calls.append(("create", name, base_url))
        return {"id": self._id, "name": name, "status": "DRAFT"}

    def save_connector(self, cid, doc):
        self.drafts[cid] = json.loads(json.dumps(doc))
        self.calls.append(("save", cid))

    def get_connector_definition(self, cid):
        return self.drafts[cid]

    def list_connectors(self):
        return [{"id": i, "name": d["name"], "status": "DRAFT", "actions": len(d["actions"])} for i, d in self.drafts.items()]

    def list_package_versions(self, name):
        return self.packages.get(name, [])

    def edit_published_connector(self, package):
        self._id += 1
        self.drafts[self._id] = {"name": package["name"], "description": "old", "baseUrl": {"raw": "https://old"}, "actions": [],
                                 "icon": {"name": "old.svg", "format": "svg", "data": "b2xk", "isSystemDefault": False}}
        self.calls.append(("edit_published", package["packageVersion"]))
        return {"id": self._id, "name": package["name"]}

    def publish_connector(self, cid, version):
        d = self.drafts.pop(cid)
        self.packages.setdefault(d["name"], []).append({"id": "p" + version, "packageVersion": version, "status": "DEFAULT",
                                                         "artifactName": "bot-command-x", "name": d["name"]})
        self.calls.append(("publish", cid, version))

    def wait_for_connector_package(self, name, version, timeout=120, poll_interval=3):
        self.calls.append(("wait", name, version))
        return next(p for p in self.packages[name] if p["packageVersion"] == version)

    def set_connector_icon(self, cid, file_name, svg):
        self.calls.append(("icon", cid, file_name, svg))

    def delete_connectors(self, ids):
        for i in ids:
            self.drafts.pop(i, None)
        self.calls.append(("delete", list(ids)))

    def test_connector_action(self, cid, method, url, headers=None, body=None):
        self.calls.append(("test", cid, method, url, headers, body))
        return {"apiResponse": '{"id": 1}', "apiResponseCode": 200, "apiHeaders": []}


# ------------------------------------------------------------------ create

def test_create_saves_the_generated_document_into_a_new_draft():
    c = FakeClient()
    out = connectors.create_from_spec(c, SPEC)
    assert out["id"] == 101 and out["problems"] == [] and out["actions"] == 6
    assert c.drafts[101] == cb.connector_from_openapi(cb.load_spec(SPEC))
    assert c.calls[0] == ("create", "JSONPlaceholder", "https://jsonplaceholder.typicode.com")


def test_create_accepts_a_name_a_description_and_a_base_url():
    c = FakeClient()
    connectors.create_from_spec(c, SPEC, name="My API", description="Mine", base_url="https://api.example.com/v2/")
    d = c.drafts[101]
    assert (d["name"], d["description"], d["baseUrl"]["raw"]) == ("My API", "Mine", "https://api.example.com/v2")


def test_create_reviews_what_was_stored_not_what_was_sent(monkeypatch):
    c = FakeClient()
    real = c.get_connector_definition
    c.get_connector_definition = lambda cid: {**real(cid), "baseUrl": {"raw": "https://x.example/"}}   # the server changed it
    assert any("trailing slash" in p for p in connectors.create_from_spec(c, SPEC)["problems"])


def test_create_passes_on_the_spec_notes(tmp_path):
    spec = cb.load_spec(SPEC)
    spec["components"]["securitySchemes"] = {"k": {"type": "apiKey", "in": "query", "name": "X-Key"}}
    spec["security"] = [{"k": []}]
    p = tmp_path / "spec.json"
    p.write_text(json.dumps(spec))
    assert any("X-Key" in n for n in connectors.create_from_spec(FakeClient(), str(p))["notes"])


# ------------------------------------------------------------------ publish

def test_first_publish_is_1_0_0_and_waits_for_the_package():
    c = FakeClient()
    cid = connectors.create_from_spec(c, SPEC)["id"]
    out = connectors.publish(c, cid)
    assert out == {"name": "JSONPlaceholder", "version": "1.0.0"}
    assert ("publish", cid, "1.0.0") in c.calls and ("wait", "JSONPlaceholder", "1.0.0") in c.calls


def test_a_later_publish_bumps_the_newest_version():
    c = FakeClient(packages={"JSONPlaceholder": [{"id": "a", "packageVersion": "1.0.0"}, {"id": "b", "packageVersion": "1.0.4"}]})
    cid = connectors.create_from_spec(c, SPEC)["id"]
    assert connectors.publish(c, cid)["version"] == "1.0.5"


def test_publish_refuses_a_draft_that_still_has_review_problems():
    c = FakeClient()
    cid = connectors.create_from_spec(c, SPEC)["id"]
    c.drafts[cid]["baseUrl"]["raw"] += "/"
    with pytest.raises(connectors.ConnectorFlowError, match="trailing slash"):
        connectors.publish(c, cid)
    assert not any(call[0] == "publish" for call in c.calls)
    connectors.publish(c, cid, force=True)   # the author may still choose to publish
    assert any(call[0] == "publish" for call in c.calls)


# ------------------------------------------------------------------ update a published connector

def test_update_makes_a_draft_of_the_newest_version_and_replaces_its_content():
    pkgs = {"JSONPlaceholder": [{"id": "a", "packageVersion": "1.0.0", "artifactName": "x", "name": "JSONPlaceholder"},
                                {"id": "b", "packageVersion": "1.0.3", "artifactName": "x", "name": "JSONPlaceholder"}]}
    c = FakeClient(packages=pkgs)
    out = connectors.update_from_spec(c, "JSONPlaceholder", SPEC)
    assert ("edit_published", "1.0.3") in c.calls
    assert c.drafts[out["id"]]["name"] == "JSONPlaceholder" and len(c.drafts[out["id"]]["actions"]) == 6
    assert out["next_version"] == "1.0.4"


def test_update_keeps_the_published_name_even_if_the_spec_title_differs():
    pkgs = {"My name": [{"id": "a", "packageVersion": "1.0.0", "artifactName": "x", "name": "My name"}]}
    c = FakeClient(packages=pkgs)
    out = connectors.update_from_spec(c, "My name", SPEC)
    assert c.drafts[out["id"]]["name"] == "My name"


def test_update_of_an_unknown_package_says_so():
    with pytest.raises(connectors.ConnectorFlowError, match="not a published"):
        connectors.update_from_spec(FakeClient(), "Nope", SPEC)


# ------------------------------------------------------------------ testing an action before publishing

def definition():
    return cb.connector_from_openapi(cb.load_spec(SPEC))


def test_the_test_call_fills_path_and_query_values_into_the_url():
    call = connectors.build_test_call(definition(), "Get a post", {"id": 3})
    assert (call["method"], call["url"]) == ("GET", "https://jsonplaceholder.typicode.com/posts/3")
    call = connectors.build_test_call(definition(), "List posts", {"userId": 2})
    assert call["url"] == "https://jsonplaceholder.typicode.com/posts?userId=2"


def test_an_optional_query_value_that_is_not_given_is_left_out():
    assert connectors.build_test_call(definition(), "List posts", {})["url"] == "https://jsonplaceholder.typicode.com/posts"


def test_the_test_call_sends_the_hard_coded_headers():
    assert connectors.build_test_call(definition(), "Create a post", {"userId": 1, "title": "t", "body": "b"})["headers"] == {
        "Content-Type": "application/json", "Accept": "application/json"}


def test_the_test_call_puts_body_values_into_the_json_body():
    call = connectors.build_test_call(definition(), "Create a post", {"userId": 7, "title": "Hi", "body": "There"})
    assert json.loads(call["body"]) == {"userId": 7, "title": "Hi", "body": "There"}


def test_nested_body_values_go_where_their_json_path_says():
    d = definition()
    act = next(a for a in d["actions"] if a["name"] == "Create a post")
    act["request"]["raw"]["body"] = '{"a":{"b":""}}'
    act["request"]["raw"]["variables"] = [{"path": '$["a"]["b"]', "attribute": {"name": "b", "optional": False, "value": {"type": "STRING"}}}]
    assert json.loads(connectors.build_test_call(d, "Create a post", {"b": "x"})["body"]) == {"a": {"b": "x"}}


def test_a_missing_mandatory_value_is_named():
    with pytest.raises(connectors.ConnectorFlowError, match="'id'"):
        connectors.build_test_call(definition(), "Get a post", {})


def test_an_unknown_action_lists_the_actions():
    with pytest.raises(connectors.ConnectorFlowError, match="List posts"):
        connectors.build_test_call(definition(), "Nope", {})


def test_run_test_reads_the_stored_draft_and_returns_status_and_body():
    c = FakeClient()
    cid = connectors.create_from_spec(c, SPEC)["id"]
    out = connectors.run_test(c, cid, "Get a post", {"id": 1})
    assert out["apiResponseCode"] == 200
    assert c.calls[-1][:4] == ("test", cid, "GET", "https://jsonplaceholder.typicode.com/posts/1")


# ------------------------------------------------------------------ logo and authentication pass through

LOGO = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/></svg>'


def test_create_sends_the_logo_and_the_authentication_the_spec_asks_for(tmp_path):
    spec = cb.load_spec(SPEC)
    spec["components"]["securitySchemes"] = {"k": {"type": "apiKey", "in": "header", "name": "X-Key"}}
    spec["security"] = [{"k": []}]
    p = tmp_path / "spec.json"
    p.write_text(json.dumps(spec))
    logo = tmp_path / "logo.svg"
    logo.write_text(LOGO)
    c = FakeClient()
    out = connectors.create_from_spec(c, str(p), icon=str(logo))
    saved = c.drafts[out["id"]]
    assert saved["authAction"]["authType"] == "API_KEY" and out["notes"] == []
    # the logo goes up through its own call (saving the document keeps the default icon), after the document is saved
    kinds = [call[0] for call in c.calls]
    assert kinds.index("icon") > kinds.index("save")
    icon = next(call for call in c.calls if call[0] == "icon")
    assert icon[1:3] == (out["id"], "logo.svg") and "<circle" in icon[3]


def test_the_command_line_accepts_icon_and_auth(tmp_path, capsys):
    logo = tmp_path / "l.svg"
    logo.write_text(LOGO)
    c = FakeClient()
    assert connectors.main(["create", SPEC, "--icon", str(logo), "--auth", "none"], client=c) == 0
    assert any(call[0] == "icon" for call in c.calls) and "authAction" not in c.drafts[101]


def test_a_draft_that_cannot_be_saved_is_not_left_behind():
    class Refusing(FakeClient):
        def save_connector(self, cid, doc):
            raise RuntimeError("400: Invalid request payload found.")

    c = Refusing()
    with pytest.raises(RuntimeError, match="Invalid request payload"):
        connectors.create_from_spec(c, SPEC)
    assert c.drafts == {} and ("delete", [101]) in c.calls


def test_update_keeps_the_published_logo_when_no_new_one_is_given():
    pkgs = {"JSONPlaceholder": [{"id": "a", "packageVersion": "1.0.0", "artifactName": "x", "name": "JSONPlaceholder"}]}
    c = FakeClient(packages=pkgs)
    out = connectors.update_from_spec(c, "JSONPlaceholder", SPEC)
    assert not any(call[0] == "icon" for call in c.calls)              # nothing uploaded...
    assert c.drafts[out["id"]]["icon"] == {"name": "old.svg", "format": "svg", "data": "b2xk", "isSystemDefault": False}   # ...and the old one stays in the saved document


def test_update_with_a_new_logo_uploads_it(tmp_path):
    pkgs = {"JSONPlaceholder": [{"id": "a", "packageVersion": "1.0.0", "artifactName": "x", "name": "JSONPlaceholder"}]}
    logo = tmp_path / "new.svg"
    logo.write_text(LOGO)
    c = FakeClient(packages=pkgs)
    out = connectors.update_from_spec(c, "JSONPlaceholder", SPEC, icon=str(logo))
    assert ("icon", out["id"], "new.svg", LOGO) in c.calls
