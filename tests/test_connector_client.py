"""The Control Room calls behind custom connectors (the editor's "ACF" API).

Every path and body here was observed from the Control Room UI or replayed against a real tenant (see
skills/build/references/custom-connectors.md); the fake below records what the client sends.
"""

import json
import time

import pytest

from scripts import aa_client
from scripts.aa_client import AAClient, ConnectorApiError


class Reply:
    def __init__(self, status=200, body=None):
        self.status_code, self._body = status, body if body is not None else {}
        self.text = json.dumps(self._body)

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise AssertionError("the client must read the server's message itself, not raise_for_status")


@pytest.fixture
def wire(monkeypatch, tmp_path):
    """(client, calls, queue): `calls` holds (method, path, json) per request; push replies onto `queue`."""
    calls, queue = [], []

    def fake(method, url, **kw):
        calls.append((method, url.split(".digital", 1)[1], kw.get("json")))
        assert kw.get("headers", {}).get("X-Authorization") == "tok"
        return queue.pop(0) if queue else Reply()

    monkeypatch.setattr(aa_client.requests, "request", fake)
    c = AAClient(base_url="https://example.cloud.automationanywhere.digital", username="u", api_key="k", token_cache_path=str(tmp_path / "t.json"))
    c.authenticate = lambda: "tok"
    return c, calls, queue


def test_list_connectors_posts_an_empty_filter_and_returns_the_rows(wire):
    c, calls, queue = wire
    queue.append(Reply(200, {"page": {"total": 1}, "list": [{"id": 7, "name": "X", "status": "DRAFT"}]}))
    assert c.list_connectors() == [{"id": 7, "name": "X", "status": "DRAFT"}]
    assert calls == [("POST", "/acf/v1/connector/list", {})]


def test_create_connector_sends_the_fields_the_dialog_sends(wire):
    c, calls, queue = wire
    queue.append(Reply(201, {"id": 9, "status": "DRAFT"}))
    row = c.create_connector("JSONPlaceholder", "Fake API", "https://jsonplaceholder.typicode.com")
    assert row["id"] == 9
    assert calls[0] == ("POST", "/acf/v1/connector/create",
                        {"name": "JSONPlaceholder", "description": "Fake API", "type": "REST", "baseUrl": "https://jsonplaceholder.typicode.com"})


def test_get_connector_definition_reads_the_document_the_editor_opens(wire):
    c, calls, queue = wire
    queue.append(Reply(200, {"name": "X", "actions": []}))
    assert c.get_connector_definition(9) == {"name": "X", "actions": []}
    assert calls[0][:2] == ("GET", "/acf/v1/connector/definition/9")


def test_save_connector_puts_the_whole_document(wire):
    c, calls, queue = wire
    queue.append(Reply(200, {"success": True}))
    c.save_connector(9, {"name": "X", "actions": [1]})
    assert calls[0] == ("PUT", "/acf/v1/connector/update/9", {"name": "X", "actions": [1]})


def test_save_connector_reports_a_refusal_even_on_a_200(wire):
    c, _, queue = wire
    queue.append(Reply(200, {"success": False}))
    with pytest.raises(ConnectorApiError, match="did not save"):
        c.save_connector(9, {})


def test_test_connector_action_sends_the_resolved_call_and_returns_status_and_body(wire):
    c, calls, queue = wire
    queue.append(Reply(200, {"apiResponse": "{}", "apiResponseCode": 201, "apiHeaders": []}))
    out = c.test_connector_action(9, "POST", "https://api.example.com/posts", headers={"Content-Type": "application/json"}, body='{"a":1}')
    assert out["apiResponseCode"] == 201
    assert calls[0] == ("POST", "/acf/v1/connector/test/9", {
        "method": "POST", "url": "https://api.example.com/posts",
        "headers": [{"key": "Content-Type", "value": "application/json", "type": "STRING"}],
        "request": {"type": "RAW", "raw": '{"a":1}'}})


def test_test_connector_action_without_a_body_sends_no_request_block(wire):
    c, calls, queue = wire
    c.test_connector_action(9, "GET", "https://api.example.com/posts?userId=1")
    assert calls[0][2] == {"method": "GET", "url": "https://api.example.com/posts?userId=1", "headers": []}


def test_publish_connector_sends_the_version(wire):
    c, calls, queue = wire
    queue.append(Reply(200, {"success": True}))
    c.publish_connector(9, "1.0.1")
    assert calls[0] == ("POST", "/acf/v1/connector/publish/9", {"version": "1.0.1"})


def test_publish_without_a_version_is_refused_before_calling_the_server(wire):
    c, calls, _ = wire
    with pytest.raises(ValueError, match="version"):
        c.publish_connector(9, "")
    assert calls == []


def test_a_server_message_becomes_the_error_text(wire):
    c, _, queue = wire
    queue.append(Reply(400, {"message": "Package version is blank. Provide valid package version."}))
    with pytest.raises(ConnectorApiError, match="Package version is blank"):
        c.publish_connector(9, "1.0.0")


def test_edit_published_connector_makes_a_draft_copy(wire):
    c, calls, queue = wire
    queue.append(Reply(200, {"id": 12, "status": "DRAFT", "packageVersion": "1.0.0"}))
    pkg = {"id": "100023308", "packageVersion": "1.0.0", "artifactName": "bot-command-Claude-JSONPlaceholder", "name": "Claude JSONPlaceholder"}
    assert c.edit_published_connector(pkg)["id"] == 12
    assert calls[0] == ("POST", "/acf/v1/connector/package/edit",
                        {"id": "100023308", "version": "1.0.0", "artifactName": "bot-command-Claude-JSONPlaceholder", "packageName": "Claude JSONPlaceholder"})


def test_delete_connectors_sends_the_ids(wire):
    c, calls, queue = wire
    c.delete_connectors([4, 5])
    assert calls[0] == ("DELETE", "/acf/v1/connector", {"ids": [4, 5]})


# ------------------------------------------------------------------ versions

@pytest.mark.parametrize("existing, expected", [
    ([], "1.0.0"),
    (["1.0.0"], "1.0.1"),
    (["1.0.0", "1.0.9"], "1.0.10"),
    (["1.0.1", "1.2.0", "1.0.0"], "1.2.1"),
    (["weird", "1.0.0"], "1.0.1"),
])
def test_next_connector_version_bumps_the_patch_of_the_newest(existing, expected):
    assert AAClient.next_connector_version(existing) == expected


def test_wait_for_connector_package_returns_once_the_version_is_listed(wire, monkeypatch):
    c, _, _ = wire
    seen = iter([[], [{"packageVersion": "1.0.0", "status": "DEFAULT", "id": "5"}]])
    monkeypatch.setattr(c, "list_package_versions", lambda name: next(seen))
    monkeypatch.setattr(time, "sleep", lambda s: None)
    assert c.wait_for_connector_package("X", "1.0.0", timeout=30)["id"] == "5"


def test_wait_for_connector_package_gives_up_with_a_clear_message(wire, monkeypatch):
    c, _, _ = wire
    monkeypatch.setattr(c, "list_package_versions", lambda name: [])
    t = iter(range(0, 1000, 20))
    monkeypatch.setattr(time, "time", lambda: next(t))
    monkeypatch.setattr(time, "sleep", lambda s: None)
    with pytest.raises(TimeoutError, match="1.0.0"):
        c.wait_for_connector_package("X", "1.0.0", timeout=30)


# ------------------------------------------------------------------ the logo has its own call (PUT /icon, a file upload)

def test_set_connector_icon_uploads_the_svg_as_a_file(monkeypatch, tmp_path):
    seen = {}

    def fake(method, url, **kw):
        seen.update(method=method, url=url.split(".digital", 1)[1], files=kw.get("files"), json=kw.get("json"), headers=kw.get("headers"))
        return Reply(200, {})

    monkeypatch.setattr(aa_client.requests, "request", fake)
    c = AAClient(base_url="https://example.cloud.automationanywhere.digital", username="u", api_key="k", token_cache_path=str(tmp_path / "t.json"))
    c.authenticate = lambda: "tok"
    c.set_connector_icon(9, "ebay.svg", "<svg/>")
    assert (seen["method"], seen["url"]) == ("PUT", "/acf/v1/connector/icon/9")
    assert seen["files"] == {"isSystemDefault": (None, "false"), "pkg_icon": ("ebay.svg", b"<svg/>", "image/svg+xml")} and seen["json"] is None
    assert "Content-Type" not in seen["headers"]          # requests must set the multipart boundary itself
