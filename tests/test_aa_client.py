from __future__ import annotations

import json
import os
import stat
import time
from unittest.mock import MagicMock, patch

import pytest
import requests

from scripts.aa_client import AAClient, PathNotFoundError


@pytest.fixture
def client(tmp_path):
    return AAClient(
        base_url="https://example.cloud.automationanywhere.digital",
        username="example_user",
        api_key="fake-key",
        token_cache_path=str(tmp_path / "token_cache.json"),
    )


@patch("scripts.aa_client.requests.post")
def test_authenticate_posts_credentials_and_caches_token(mock_post, client):
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.json.return_value = {"token": "abc123", "ttlSeconds": 3600}
    mock_post.return_value.raise_for_status = MagicMock()

    token = client.authenticate()

    assert token == "abc123"
    mock_post.assert_called_once_with(
        "https://example.cloud.automationanywhere.digital/v2/authentication",
        json={"username": "example_user", "apiKey": "fake-key"},
        timeout=30,
    )
    cached = json.loads(open(client.token_cache_path).read())
    assert cached["token"] == "abc123"
    assert cached["expires_at"] > time.time()


@patch("scripts.aa_client.requests.post")
def test_authenticate_handles_real_ttlSeconds_shape_string_zero(mock_post, client):
    """Regression: a real /v2/authentication response returned ttlSeconds as
    the STRING "0", not an int -- confirmed live against an actual Control
    Room. This must not crash, and "0" must not be treated as "already
    expired" (that would force re-authentication on every single call)."""
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.json.return_value = {"token": "real-shape-token", "ttlSeconds": "0"}
    mock_post.return_value.raise_for_status = MagicMock()

    before = time.time()
    token = client.authenticate()

    assert token == "real-shape-token"
    assert client._expires_at > before + 60  # falls back to a real, non-zero TTL


@patch("scripts.aa_client.requests.post")
def test_authenticate_handles_missing_ttlSeconds(mock_post, client):
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.json.return_value = {"token": "no-ttl-token"}
    mock_post.return_value.raise_for_status = MagicMock()

    before = time.time()
    client.authenticate()

    assert client._expires_at > before + 60


@patch("scripts.aa_client.requests.post")
def test_authenticate_restricts_token_cache_file_permissions(mock_post, client):
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.json.return_value = {"token": "abc123", "ttlSeconds": 3600}
    mock_post.return_value.raise_for_status = MagicMock()

    client.authenticate()

    mode = stat.S_IMODE(os.stat(client.token_cache_path).st_mode)
    assert mode == 0o600, f"token cache is {oct(mode)}, expected 0o600"


def test_create_bot_rejects_unknown_target_with_clear_error(client):
    with pytest.raises(ValueError) as exc:
        client.create_bot("MyBot", "desc", "101245006", target="taskbot_linux")
    assert "taskbot_linux" in str(exc.value)
    assert "api_task" in str(exc.value)


@patch("scripts.aa_client.requests.post")
def test_authenticate_reuses_cached_unexpired_token(mock_post, client):
    with open(client.token_cache_path, "w") as f:
        json.dump({"token": "cached-token", "expires_at": time.time() + 1000, "identity": client._identity()}, f)

    token = client.authenticate()

    assert token == "cached-token"
    mock_post.assert_not_called()


@patch("scripts.aa_client.requests.post")
def test_create_folder_posts_folder_name_to_parent_id_path(mock_post, client):
    """Regression: folder creation is NOT /v2/repository/files with a
    directory contentType (that silently produces a broken, uncommitted
    stub -- confirmed live). The real endpoint, found via this Control
    Room's Swagger docs, is POST /v2/repository/folders/{parentFolderId}
    with body {"folderName": ...}."""
    mock_post.return_value = MagicMock(status_code=201)
    mock_post.return_value.json.return_value = {"id": "101527866", "folder": True}
    mock_post.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = time.time() + 1000

    folder_id = client.create_folder("ClaudesLearnings", "100107298")

    assert folder_id == "101527866"
    args, kwargs = mock_post.call_args
    assert args[0] == "https://example.cloud.automationanywhere.digital/v2/repository/folders/100107298"
    assert kwargs["json"] == {"folderName": "ClaudesLearnings"}
    assert kwargs["headers"]["X-Authorization"] == "tok"


@patch("scripts.aa_client.requests.post")
def test_create_bot_uses_headlessbot_content_type_for_api_task(mock_post, client):
    mock_post.return_value = MagicMock(status_code=201)
    mock_post.return_value.json.return_value = {"id": "999"}
    mock_post.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = time.time() + 1000

    file_id = client.create_bot("MyBot", "desc", "101245006", target="api_task")

    assert file_id == "999"
    _, kwargs = mock_post.call_args
    assert kwargs["json"]["contentType"] == "application/vnd.aa.headlessbot"
    assert kwargs["headers"]["X-Authorization"] == "tok"


@patch("scripts.aa_client.requests.post")
def test_create_bot_uses_taskbot_content_type_for_taskbot_targets(mock_post, client):
    mock_post.return_value = MagicMock(status_code=201)
    mock_post.return_value.json.return_value = {"id": "1000"}
    mock_post.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = time.time() + 1000

    client.create_bot("MyBot", "desc", "101245006", target="taskbot_windows")

    _, kwargs = mock_post.call_args
    assert kwargs["json"]["contentType"] == "application/vnd.aa.taskbot"


@patch("scripts.aa_client.requests.put")
def test_save_bot_content_sends_raw_json_with_correct_content_type(mock_put, client):
    mock_put.return_value = MagicMock(status_code=200)
    mock_put.return_value.json.return_value = {"id": "999", "size": "42"}
    mock_put.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = time.time() + 1000

    bot_json = {"triggers": [], "nodes": [], "variables": [], "packages": [], "properties": {}, "workItemTemplateName": None}
    result = client.save_bot_content("999", bot_json, target="api_task")

    assert result["id"] == "999"
    args, kwargs = mock_put.call_args
    assert args[0] == "https://example.cloud.automationanywhere.digital/v2/repository/files/999/content"
    assert kwargs["params"] == {"hasErrors": "false"}
    assert json.loads(kwargs["data"]) == bot_json
    assert kwargs["headers"]["Content-Type"] == "application/vnd.aa.headlessbot"
    assert kwargs["timeout"] == 30


@patch("scripts.aa_client.requests.put")
def test_save_bot_content_error_carries_the_servers_message(mock_put, client):
    """raise_for_status alone says only the URL; the reason ("incompatible content") is in the body."""
    body = '{"code":"repository.exception.invalid.bot.content.update","message":"Bot update failed due to incompatible content."}'
    mock_put.return_value = MagicMock(status_code=400, text=body)
    mock_put.return_value.raise_for_status.side_effect = requests.HTTPError("400 Client Error: Bad Request for url: x")
    client._token = "tok"
    client._expires_at = time.time() + 1000

    with pytest.raises(requests.HTTPError) as err:
        client.save_bot_content("999", {"nodes": []})

    assert "incompatible content" in str(err.value)


@patch("scripts.aa_client.requests.post")
def test_create_bot_error_carries_the_servers_message(mock_post, client):
    body = '{"message":"Validation failed for \'description\'. Reason: must match pattern [^<>]*."}'
    mock_post.return_value = MagicMock(status_code=400, text=body)
    mock_post.return_value.raise_for_status.side_effect = requests.HTTPError("400 Client Error: Bad Request for url: x")
    client._token = "tok"
    client._expires_at = time.time() + 1000

    with pytest.raises(requests.HTTPError) as err:
        client.create_bot("B", "USD->EUR", "1", "api_task")

    assert "must match pattern" in str(err.value)


@patch("scripts.aa_client.requests.put")
def test_save_bot_content_uses_taskbot_content_type_for_taskbot_target(mock_put, client):
    mock_put.return_value = MagicMock(status_code=200)
    mock_put.return_value.json.return_value = {"id": "999"}
    mock_put.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = time.time() + 1000

    client.save_bot_content("999", {"nodes": []}, target="taskbot_windows")

    _, kwargs = mock_put.call_args
    assert kwargs["headers"]["Content-Type"] == "application/vnd.aa.taskbot"


@patch("scripts.aa_client.requests.put")
def test_set_dependencies_sends_child_file_ids(mock_put, client):
    mock_put.return_value = MagicMock(status_code=200)
    mock_put.return_value.json.return_value = {}
    mock_put.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = time.time() + 1000

    client.set_dependencies("999", ["111", "222"])

    args, kwargs = mock_put.call_args
    assert args[0] == "https://example.cloud.automationanywhere.digital/v2/repository/files/999/dependencies"
    assert kwargs["json"] == {"childFileIds": ["111", "222"]}


@patch("scripts.aa_client.requests.get")
def test_get_bot_content_returns_parsed_json(mock_get, client):
    bot_json = {"triggers": [], "nodes": [], "variables": [], "packages": [], "properties": {}, "workItemTemplateName": None}
    mock_get.return_value = MagicMock(status_code=200)
    mock_get.return_value.json.return_value = bot_json
    mock_get.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = time.time() + 1000

    result = client.get_bot_content("999")

    assert result == bot_json
    args, _ = mock_get.call_args
    assert args[0] == "https://example.cloud.automationanywhere.digital/v2/repository/files/999/content"


@patch("scripts.aa_client.requests.get")
def test_fetch_package_metainfo_hits_correct_endpoint_and_returns_raw_shape(mock_get, client):
    metainfo = {"list": [{"name": "Excel", "packageVersion": "6.23.15", "status": "DEFAULT"}]}
    mock_get.return_value = MagicMock(status_code=200)
    mock_get.return_value.json.return_value = metainfo
    mock_get.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = time.time() + 1000

    result = client.fetch_package_metainfo()

    assert result == metainfo
    args, kwargs = mock_get.call_args
    assert args[0] == "https://example.cloud.automationanywhere.digital/v3/packages/versions/metainfo"
    assert kwargs["headers"]["X-Authorization"] == "tok"
    assert kwargs["timeout"] == 30


def test_from_config_builds_client_from_saved_config(tmp_path):
    from scripts.config import save_config

    config_path = str(tmp_path / "config.json")
    save_config(
        {"base_url": "https://example.cloud.automationanywhere.digital", "username": "example_user", "api_key": "fake-key"},
        config_path,
    )

    built = AAClient.from_config(path=config_path, token_cache_path=str(tmp_path / "token_cache.json"))

    assert built.base_url == "https://example.cloud.automationanywhere.digital"
    assert built.username == "example_user"
    assert built.api_key == "fake-key"


def test_from_config_raises_clear_error_when_config_missing(tmp_path):
    with pytest.raises(ValueError, match="onboarding"):
        AAClient.from_config(path=str(tmp_path / "does_not_exist.json"))


from scripts.aa_client import SelfTestExecutionError


@patch("scripts.aa_client.requests.post")
def test_deploy_headless_sends_botId_not_fileId(mock_post, client):
    """Regression: /v4/automations/deploy's bot-identifying field is "botId",
    NOT "fileId" (every other endpoint in this file uses "fileId") --
    confirmed live: sending "fileId" here gets a bare, unhelpful 500 with no
    hint of the real cause."""
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.json.return_value = {"deploymentId": "dep-123", "automationName": "Foo.run"}
    mock_post.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = time.time() + 1000

    deployment_id = client.deploy_headless("101523768")

    assert deployment_id == "dep-123"
    args, kwargs = mock_post.call_args
    assert args[0] == "https://example.cloud.automationanywhere.digital/v4/automations/deploy"
    assert kwargs["json"] == {"botId": "101523768", "headlessRequest": {}}
    assert "fileId" not in kwargs["json"]


@patch("scripts.aa_client.requests.post")
def test_deploy_headless_includes_bot_input_when_given(mock_post, client):
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.json.return_value = {"deploymentId": "dep-456"}
    mock_post.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = time.time() + 1000

    client.deploy_headless("101523768", bot_input={"sZipCode": "28031"})

    _, kwargs = mock_post.call_args
    assert kwargs["json"]["botInput"] == {"sZipCode": "28031"}


@patch("scripts.aa_client.requests.post")
def test_poll_activity_returns_terminal_status_record(mock_post, client):
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.json.return_value = {"list": [{"id": "act-1", "status": "COMPLETED", "deploymentId": "dep-123"}]}
    mock_post.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = time.time() + 1000

    result = client.poll_activity("dep-123", timeout=30, poll_interval=1)

    assert result["status"] == "COMPLETED"
    args, kwargs = mock_post.call_args
    assert args[0] == "https://example.cloud.automationanywhere.digital/v3/activity/list"
    assert kwargs["json"] == {"filter": {"operator": "eq", "field": "deploymentId", "value": "dep-123"}}


@patch("scripts.aa_client.time.sleep", MagicMock())
@patch("scripts.aa_client.requests.post")
def test_poll_activity_keeps_polling_through_in_progress_statuses(mock_post, client):
    """Confirmed live sequence: QUEUED -> UPDATE -> COMPLETED (the
    in-progress status while running is literally "UPDATE", not "RUNNING")."""
    responses = [
        MagicMock(status_code=200, json=lambda: {"list": [{"id": "act-1", "status": "QUEUED"}]}),
        MagicMock(status_code=200, json=lambda: {"list": [{"id": "act-1", "status": "UPDATE"}]}),
        MagicMock(status_code=200, json=lambda: {"list": [{"id": "act-1", "status": "COMPLETED"}]}),
    ]
    for r in responses:
        r.raise_for_status = MagicMock()
    mock_post.side_effect = responses
    client._token = "tok"
    client._expires_at = time.time() + 1000

    result = client.poll_activity("dep-123", timeout=30, poll_interval=1)

    assert result["status"] == "COMPLETED"
    assert mock_post.call_count == 3


@patch("scripts.aa_client.time.sleep", MagicMock())
@patch("scripts.aa_client.time.time")
@patch("scripts.aa_client.requests.post")
def test_poll_activity_raises_timeout_error_when_never_terminal(mock_post, mock_time, client):
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.json.return_value = {"list": [{"id": "act-1", "status": "UPDATE"}]}
    mock_post.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = 10**12  # far future, plain float -- avoids the mocked time.time() below
    # First call establishes the deadline, then jump straight past it.
    mock_time.side_effect = [0, 0, 1000, 1000]

    with pytest.raises(TimeoutError, match="dep-123"):
        client.poll_activity("dep-123", timeout=30, poll_interval=1)


@patch("scripts.aa_client.requests.get")
def test_get_execution_detail_returns_parsed_json(mock_get, client):
    detail = {"id": "act-1", "status": "COMPLETED", "botOutVariables": {"values": {}}}
    mock_get.return_value = MagicMock(status_code=200)
    mock_get.return_value.json.return_value = detail
    mock_get.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = time.time() + 1000

    result = client.get_execution_detail("act-1")

    assert result == detail
    args, _ = mock_get.call_args
    assert args[0] == "https://example.cloud.automationanywhere.digital/v3/activity/execution/act-1"


@patch("scripts.aa_client.requests.get")
@patch("scripts.aa_client.requests.post")
def test_run_and_capture_output_returns_unwrapped_values(mock_post, mock_get, client):
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.raise_for_status = MagicMock()
    mock_post.return_value.json.side_effect = [
        {"deploymentId": "dep-123"},
        {"list": [{"id": "act-1", "status": "COMPLETED", "deploymentId": "dep-123"}]},
    ]
    mock_get.return_value = MagicMock(status_code=200)
    mock_get.return_value.raise_for_status = MagicMock()
    mock_get.return_value.json.return_value = {
        "id": "act-1",
        "status": "COMPLETED",
        "botOutVariables": {"values": {
            "bSuccess": {"type": "BOOLEAN", "boolean": "true"},
            "sSource": {"type": "STRING", "string": "'ebay'"},
        }},
    }
    client._token = "tok"
    client._expires_at = time.time() + 1000

    result = client.run_and_capture_output("101530124", timeout=30, poll_interval=1)

    assert result == {"bSuccess": True, "sSource": "'ebay'"}


@patch("scripts.aa_client.requests.get")
@patch("scripts.aa_client.requests.post")
def test_run_and_capture_output_raises_with_activity_error_on_non_completed_status(mock_post, mock_get, client):
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.raise_for_status = MagicMock()
    mock_post.return_value.json.side_effect = [
        {"deploymentId": "dep-123"},
        {"list": [{"id": "act-1", "status": "FAILED", "deploymentId": "dep-123", "error": {"message": "PythonAPITask package does not support REALTIME_CLOUD"}}]},
    ]
    client._token = "tok"
    client._expires_at = time.time() + 1000

    with pytest.raises(SelfTestExecutionError, match="REALTIME_CLOUD"):
        client.run_and_capture_output("101526797", timeout=30, poll_interval=1)

    mock_get.assert_not_called()


@patch("scripts.aa_client.requests.get")
@patch("scripts.aa_client.requests.post")
def test_run_and_capture_output_raises_when_completed_but_error_reported(mock_post, mock_get, client):
    """A run can report status COMPLETED at the activity-list level while
    the execution detail still carries a real error -- surface that instead
    of silently returning an empty/partial output dict."""
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.raise_for_status = MagicMock()
    mock_post.return_value.json.side_effect = [
        {"deploymentId": "dep-123"},
        {"list": [{"id": "act-1", "status": "COMPLETED", "deploymentId": "dep-123"}]},
    ]
    mock_get.return_value = MagicMock(status_code=200)
    mock_get.return_value.raise_for_status = MagicMock()
    mock_get.return_value.json.return_value = {
        "id": "act-1",
        "status": "COMPLETED",
        "error": {"message": "some post-hoc error"},
        "botOutVariables": {"values": {}},
    }
    client._token = "tok"
    client._expires_at = time.time() + 1000

    with pytest.raises(SelfTestExecutionError, match="some post-hoc error"):
        client.run_and_capture_output("101526797", timeout=30, poll_interval=1)


@patch("scripts.aa_client.requests.get")
@patch("scripts.aa_client.requests.post")
def test_failed_run_error_includes_the_real_cause_from_details(mock_post, mock_get, client):
    """Regression (live macOS Excel run): Control Room reports only 'There was a problem at line 17' in
    error.message; the actual cause ('Unable to fetch values for range ...') is in error.details. Surfacing
    the message alone sent the debugging in circles."""
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.raise_for_status = MagicMock()
    mock_post.return_value.json.side_effect = [
        {"deploymentId": "dep-123"},
        {"list": [{"id": "act-1", "status": "RUN_FAILED", "deploymentId": "dep-123", "error": {
            "message": "There was a problem at line 17\n",
            "details": "This may be due to the following reason:\n\n    Unable to fetch values for range 'A1:E391'.\n\nLocation: Bot (line 17)\n\n",
            "correctiveAction": "To continue, edit the bot and fix the error. Then, try again.",
        }}]},
    ]
    client._token = "tok"
    client._expires_at = time.time() + 1000

    with pytest.raises(SelfTestExecutionError) as exc:
        client.run_and_capture_output("101526797", timeout=30, poll_interval=1)

    assert "line 17" in str(exc.value)
    assert "Unable to fetch values for range 'A1:E391'" in str(exc.value)


@patch("scripts.aa_client.requests.get")
@patch("scripts.aa_client.requests.post")
def test_completed_run_with_error_also_includes_details(mock_post, mock_get, client):
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.raise_for_status = MagicMock()
    mock_post.return_value.json.side_effect = [
        {"deploymentId": "dep-123"},
        {"list": [{"id": "act-1", "status": "COMPLETED", "deploymentId": "dep-123"}]},
    ]
    mock_get.return_value = MagicMock(status_code=200)
    mock_get.return_value.raise_for_status = MagicMock()
    mock_get.return_value.json.return_value = {
        "id": "act-1", "status": "COMPLETED", "botOutVariables": {"values": {}},
        "error": {"message": "Problem at line 3", "details": "Cause: the file is locked"},
    }
    client._token = "tok"
    client._expires_at = time.time() + 1000

    with pytest.raises(SelfTestExecutionError, match="the file is locked"):
        client.run_and_capture_output("101526797", timeout=30, poll_interval=1)


@patch("scripts.aa_client.requests.post")
def test_find_file_by_path_normalizes_forward_slashes_to_backslashes(mock_post, client):
    """Regression: confirmed live that the repository search API's
    substring filter on "path" does NOT match a forward-slash query
    against a real backslash-separated path -- zero results, not a
    partial/fuzzy match. This was the root cause of an agent giving up
    and asking the user to open Control Room to read a file ID off the
    URL bar instead of resolving "EVScout/Tools/MarketcheckListingsFetch"
    itself."""
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.json.return_value = {
        "page": {"total": 161, "totalFilter": 1},
        "list": [{"id": "101523768", "name": "MarketcheckListingsFetch", "path": "Automation Anywhere\\Bots\\EVScout\\Tools\\MarketcheckListingsFetch"}],
    }
    mock_post.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = time.time() + 1000

    result = client.find_file_by_path("EVScout/Tools/MarketcheckListingsFetch")

    assert result["id"] == "101523768"
    _, kwargs = mock_post.call_args
    assert kwargs["json"]["filter"]["value"] == "EVScout\\Tools\\MarketcheckListingsFetch"
    assert "/" not in kwargs["json"]["filter"]["value"]


@patch("scripts.aa_client.requests.post")
def test_find_file_by_path_raises_with_candidates_when_ambiguous(mock_post, client):
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.json.return_value = {
        "page": {"total": 2, "totalFilter": 2},
        "list": [
            {"id": "111", "path": "Automation Anywhere\\Bots\\A\\Foo"},
            {"id": "222", "path": "Automation Anywhere\\Bots\\B\\Foo"},
        ],
    }
    mock_post.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = time.time() + 1000

    with pytest.raises(ValueError, match="111.*222"):
        client.find_file_by_path("Foo")


@patch("scripts.aa_client.requests.post")
def test_find_file_by_path_raises_when_not_found(mock_post, client):
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.json.return_value = {"page": {"total": 161, "totalFilter": 0}, "list": []}
    mock_post.return_value.raise_for_status = MagicMock()
    client._token = "tok"
    client._expires_at = time.time() + 1000

    with pytest.raises(ValueError, match="No file at path"):      # PathNotFoundError, a ValueError subclass
        client.find_file_by_path("DoesNotExist")


def test_tag_inputs_types():
    from scripts.aa_client import AAClient
    assert AAClient.tag_inputs({"a": "x", "b": True, "c": 5, "d": 1.5}) == {
        "a": {"type": "STRING", "string": "x"}, "b": {"type": "BOOLEAN", "boolean": True},
        "c": {"type": "NUMBER", "number": "5"}, "d": {"type": "NUMBER", "number": "1.5"}}
    with pytest.raises(TypeError):
        AAClient.tag_inputs({"l": [1]})


def test_create_bot_sets_intended_target_tag_for_taskbots(monkeypatch):
    """Platform is a create-time-only tag; verify the request body carries it (and API Tasks don't)."""
    from scripts import aa_client
    sent = []

    class R:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"id": "1"}

    monkeypatch.setattr(aa_client.requests, "post", lambda url, **kw: sent.append(kw["json"]) or R())
    c = aa_client.AAClient("https://x.example", "u", "k")
    monkeypatch.setattr(c, "_headers", lambda: {})
    c.create_bot("a", "d" * 5, "9", target="taskbot_macos")
    c.create_bot("b", "d" * 5, "9", target="taskbot_windows")
    c.create_bot("c", "d" * 5, "9", target="api_task")
    assert sent[0]["tags"] == [{"namespace": "INTENDED_TARGET", "value": "MAC_OS"}]
    assert sent[1]["tags"] == [{"namespace": "INTENDED_TARGET", "value": "WINDOWS"}]
    assert "tags" not in sent[2]
    assert aa_client.AAClient.intended_target({"tags": sent[0]["tags"]}) == "MAC_OS"
    assert aa_client.AAClient.intended_target({"tags": []}) is None


# ---------------------------------------------------------------- custom packages (local HTTP server, no live calls)
def _package_server():
    import http.server
    import threading
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _read(self):
            return self.rfile.read(int(self.headers.get("Content-Length") or 0))

        def _send(self, code, body=b"", ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            body = self._read()
            seen.append(("POST", self.path, dict(self.headers), body))
            if self.path == "/v2/packages/package/version/list":
                self._send(200, json.dumps({"list": [{"id": "7", "packageVersion": "1.0.1", "status": "DEFAULT", "commandCount": 3}]}).encode())
            elif self.path == "/v2/packages/package/version":
                if b"BADJAR" in body:
                    self._send(400, b'{"message":"invalid signature"}')
                else:
                    self._send(201, json.dumps({"metaInfo": {"id": "8", "status": "DISABLED", "commandCount": 3}}).encode())
            else:
                self._send(404)

        def do_PUT(self):
            seen.append(("PUT", self.path, dict(self.headers), self._read()))
            self._send(204 if self.path == "/v2/packages/package/Demo/default/version/8" else 404)

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, seen


@pytest.fixture
def package_client(tmp_path):
    srv, seen = _package_server()
    c = AAClient(base_url=f"http://127.0.0.1:{srv.server_port}", username="u", api_key="k",
                 token_cache_path=str(tmp_path / "t.json"))
    c.authenticate = lambda: "tok"
    yield c, seen, tmp_path
    srv.shutdown()


def test_list_package_versions(package_client):
    c, seen, _ = package_client
    assert c.list_package_versions("Demo")[0]["packageVersion"] == "1.0.1"
    body = json.loads(seen[0][3])
    assert body["filter"] == {"operator": "eq", "field": "name", "value": "Demo"}
    assert seen[0][2]["X-Authorization"] == "tok"


def test_upload_package_sends_multipart_upload_part(package_client):
    c, seen, tmp = package_client
    jar = tmp / "Demo-1.0.2.jar"
    jar.write_bytes(b"PK-fake-jar")
    meta = c.upload_package(str(jar))
    assert meta == {"id": "8", "status": "DISABLED", "commandCount": 3}
    method, path, headers, body = seen[0]
    assert path == "/v2/packages/package/version" and headers["Content-Type"].startswith("multipart/form-data")
    assert b'name="upload"; filename="Demo-1.0.2.jar"' in body and b"PK-fake-jar" in body


def test_upload_package_surfaces_signature_rejection(package_client):
    c, _, tmp = package_client
    jar = tmp / "Demo-1.0.3.jar"
    jar.write_bytes(b"BADJAR")
    with pytest.raises(RuntimeError, match="invalid signature"):
        c.upload_package(str(jar))


def test_set_default_package_version(package_client):
    c, seen, _ = package_client
    c.set_default_package_version("Demo", "8")
    assert seen[0][0] == "PUT" and seen[0][3] == b""
    with pytest.raises(RuntimeError, match="HTTP 404"):
        c.set_default_package_version("Demo", "99")


def test_package_cli_upload_make_default(package_client, capsys):
    from scripts import aa_package_api
    c, seen, tmp = package_client
    jar = tmp / "Demo-1.0.2.jar"
    jar.write_bytes(b"PK")
    aa_package_api.main(["upload", str(jar), "--make-default"], client=c)
    assert "is now the default version" in capsys.readouterr().out
    assert [m for m, *_ in seen] == ["POST", "PUT"]


def test_new_package_scaffold_substitutes_names_and_copies_sdk(tmp_path):
    from scripts import package_sdk
    from scripts.new_package import scaffold
    sdk = tmp_path / "sdk"                                   # stands in for the downloaded SDK (see test_package_sdk.py)
    for rel in [*package_sdk.JARS, package_sdk.WRAPPER_JAR[0], *package_sdk.WRAPPER_SCRIPTS]:
        (sdk / rel).parent.mkdir(parents=True, exist_ok=True)
        (sdk / rel).write_bytes(b"PK" + rel.encode())
    out = scaffold("Acme", tmp_path / "Acme-Package", "Tester", sdk)
    assert (out / "settings.gradle").read_text().strip() == "rootProject.name = 'Acme'"
    java = out / "src/main/java/com/automationanywhere/botcommand/acme"
    assert {p.name for p in java.glob("*.java")} == {"Connect.java", "Disconnect.java", "GetItems.java"}
    assert "package com.automationanywhere.botcommand.acme;" in (java / "Connect.java").read_text()
    # the SDK clash rule: never the bare botcommand package
    assert "package com.automationanywhere.botcommand;" not in (java / "Connect.java").read_text()
    assert 'author = "Tester"' in (out / "build.gradle").read_text()
    assert "__PKG__" not in "".join(p.read_text() for p in out.rglob("*") if p.suffix in {".java", ".gradle", ".json", ".md"})
    assert {p.name for p in (out / "libs").glob("*.jar")} == {"package-compileonly-sdk-1.7.0.jar", "package-runtime-sdk-1.0.0.jar"}
    assert (out / "gradle/wrapper/gradle-wrapper.jar").read_bytes() == b"PKgradle/wrapper/gradle-wrapper.jar"
    assert (out / "gradlew").stat().st_mode & 0o111
    with pytest.raises(SystemExit):
        scaffold("acme", tmp_path / "x", sdk=sdk)


def _devices_response(*devices):
    resp = MagicMock(status_code=200)
    resp.raise_for_status = MagicMock()
    resp.json.return_value = {"list": list(devices)}
    return resp


def _device(id_, host, status, users, nickname=""):
    return {"id": id_, "hostName": host, "hostType": "CUSTOMER_MACOS", "nickname": nickname, "status": status,
            "defaultUsers": [{"id": u} for u in users]}


@patch("scripts.aa_client.requests.post")
def test_my_devices_can_include_disconnected_ones_so_onboarding_can_explain_a_missing_machine(mock_post, client):
    client._token, client._expires_at = ".".join(["h", "eyJzdWIiOiI3In0", "s"]), time.time() + 1000
    mock_post.return_value = _devices_response(
        _device("1", "Mac.localdomain", "DISCONNECTED", [7], nickname="my_mini"),
        _device("2", "Mac.localdomain", "CONNECTED", [7], nickname="other_mac"),
        _device("3", "Colleague-PC", "CONNECTED", [99]),
    )
    everything = client.my_devices(connected_only=False)
    assert [(d["id"], d["status"], d["nickname"]) for d in everything] == [("1", "DISCONNECTED", "my_mini"), ("2", "CONNECTED", "other_mac")]
    assert [d["id"] for d in client.my_connected_devices()] == ["2"]  # someone else's device is never listed


@patch("scripts.aa_client.requests.post")
def test_my_connected_devices_asks_the_server_only_for_connected_ones(mock_post, client):
    client._token, client._expires_at = ".".join(["h", "eyJzdWIiOiI3In0", "s"]), time.time() + 1000
    mock_post.return_value = _devices_response()
    client.my_connected_devices()
    assert mock_post.call_args.kwargs["json"]["filter"]["value"] == "CONNECTED"
    client.my_devices(connected_only=False)
    assert "filter" not in mock_post.call_args.kwargs["json"]


_LOG_RECORD = {
    "id": "x1", "executionId": "act-1", "logLevel": "INFO", "botName": "B", "botId": "9",
    "logCreatedTime": "2026-10-31T20:01:10.677862Z",
    "logMessage": {"logContent": "Opened file", "variableValues": {"sFilePath": "/tmp/a.xlsx"}},
}


@patch("scripts.aa_client.requests.post")
def test_get_server_logs_filters_by_execution_id_and_flattens_each_record(mock_post, client):
    """Found live: the Control Room UI's Logs tab calls POST /v1/customautomation/logs with an `executionId` filter
    (the activity id). `activityId` and `automationExecutionId` filters silently return nothing."""
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.raise_for_status = MagicMock()
    mock_post.return_value.json.return_value = {"page": {"offset": 0, "total": 9, "totalFilter": 1}, "list": [_LOG_RECORD]}
    client._token, client._expires_at = "tok", time.time() + 1000

    logs = client.get_server_logs("act-1")

    assert mock_post.call_args.args[0].endswith("/v1/customautomation/logs")
    assert mock_post.call_args.kwargs["json"]["filter"] == {"operator": "eq", "field": "executionId", "value": "act-1"}
    assert logs == [{"time": "2026-10-31T20:01:10.677862Z", "level": "INFO", "text": "Opened file",
                     "variables": {"sFilePath": "/tmp/a.xlsx"}, "bot": "B"}]


@patch("scripts.aa_client.requests.post")
def test_get_server_logs_pages_through_everything_and_sorts_by_time(mock_post, client):
    def rec(i, t):
        return {**_LOG_RECORD, "id": str(i), "logCreatedTime": t, "logMessage": {"logContent": f"line {i}"}}
    first = [rec(i, f"2026-10-31T21:{i // 60:02d}:{i % 60:02d}Z") for i in range(200)]
    second = [rec(200, "2026-10-31T20:00:00Z")]
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.raise_for_status = MagicMock()
    mock_post.return_value.json.side_effect = [{"list": first}, {"list": second}]
    client._token, client._expires_at = "tok", time.time() + 1000

    logs = client.get_server_logs("act-1")

    assert len(logs) == 201 and logs[0]["text"] == "line 200"  # earliest first
    assert mock_post.call_args_list[1].kwargs["json"]["page"]["offset"] == 200


@patch("scripts.aa_client.requests.post")
def test_get_server_logs_returns_nothing_for_a_run_that_logged_nothing(mock_post, client):
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.raise_for_status = MagicMock()
    mock_post.return_value.json.return_value = {"page": {}, "list": []}
    client._token, client._expires_at = "tok", time.time() + 1000
    assert client.get_server_logs("act-1") == []


def test_wait_for_server_logs_returns_once_the_expected_count_has_arrived(client, monkeypatch):
    """Logs land in Elasticsearch 20-40 s after the run ends, so a read right after the run misses lines."""
    seen = iter([[], [{"text": "a"}], [{"text": "a"}, {"text": "b"}]])
    monkeypatch.setattr(client, "get_server_logs", lambda eid: next(seen))
    monkeypatch.setattr("scripts.aa_client.time.sleep", lambda s: None)
    assert client.wait_for_server_logs("act-1", expected=2, timeout=60) == [{"text": "a"}, {"text": "b"}]


def test_wait_for_server_logs_stops_when_the_count_stops_changing(client, monkeypatch):
    calls = []
    monkeypatch.setattr(client, "get_server_logs", lambda eid: calls.append(1) or [{"text": "a"}])
    monkeypatch.setattr("scripts.aa_client.time.sleep", lambda s: None)
    clock = iter(range(0, 1000, 5))
    monkeypatch.setattr("scripts.aa_client.time.time", lambda: next(clock))
    assert client.wait_for_server_logs("act-1", timeout=300, settle=20) == [{"text": "a"}]
    assert len(calls) < 12  # gave up once settled, not at the timeout


@patch("scripts.aa_client.time.sleep", lambda *_: None)
@patch("scripts.aa_client.requests.put")
def test_check_in_polls_with_the_request_id_until_a_result_arrives(mock_post, client):
    """The UI's PUT /v3/repository/checkin answers {status:{requestId}} until done; repeating the call with
    X-Request: <requestId> returns the {result}."""
    client._token = "tok"
    client._expires_at = time.time() + 1000
    first = MagicMock(status_code=200); first.json.return_value = {"status": {"requestId": "r-1"}}
    done = MagicMock(status_code=200); done.json.return_value = {"result": {"succeeded": ["7"]}}
    mock_post.side_effect = [first, done]

    client.get_file_info = lambda i: {"path": "Automation Anywhere\\Bots\\Claude\\A"}
    client.find_file_by_path = lambda path, workspace=None: {"id": "700"}
    out = client.check_in(["7"], "test asset")

    assert out == {"7": "700"}
    (url,), kw = mock_post.call_args_list[0]
    assert url.endswith("/v3/repository/checkin")
    assert kw["json"] == {"ids": ["7"], "excludedIds": [], "comment": "test asset"}
    assert "X-Request" not in kw["headers"]
    assert mock_post.call_args_list[1][1]["headers"]["X-Request"] == "r-1"


@patch("scripts.aa_client.time.sleep", lambda *_: None)
@patch("scripts.aa_client.requests.put")
def test_check_in_gives_up_after_the_timeout(mock_post, client):
    client._token = "tok"
    client._expires_at = time.time() + 1000
    never = MagicMock(status_code=200); never.json.return_value = {"status": {"requestId": "r-1"}}
    mock_post.return_value = never
    client.get_file_info = lambda i: {"path": "Automation Anywhere\\Bots\\Claude\\A"}
    with pytest.raises(TimeoutError):
        client.check_in(["7"], "x", timeout=0)


# ------------------------------------------------------------------ Automation Co-Pilot (AARI): agents and processes

def _resp(body, status=200):
    r = MagicMock(status_code=status, text=json.dumps(body))
    r.json.return_value = body
    r.raise_for_status = MagicMock()
    return r


def _ready(client):
    client._token = "tok"
    client._expires_at = time.time() + 1000


@patch("scripts.aa_client.requests.post")
def test_find_process_returns_the_wrapper_of_a_checked_in_agent_or_process(mock_post, client):
    _ready(client)
    mock_post.return_value = _resp({"list": [{"id": 5, "name": "Other", "processType": "PROCESS"},
                                             {"id": 9, "name": "MyAgent", "processType": "AGENT"}]})
    assert client.find_process("MyAgent")["id"] == 9
    assert client.find_process("Missing") is None


@patch("scripts.aa_client.requests.put")
@patch("scripts.aa_client.requests.post")
def test_ensure_team_creates_it_with_the_user_as_sole_admin_when_missing(mock_post, mock_put, client):
    _ready(client)
    mock_post.side_effect = [_resp({"list": [{"id": 1, "name": "Other"}]}), _resp({"id": 77, "ref": "6"}, 201)]
    assert client.ensure_team("Claude Test Team", user_id=42) == 77
    (url,), kw = mock_post.call_args
    assert url.endswith("/aari/v2/teams")
    assert kw["json"]["users"] == [{"userId": 42, "teamRole": "ADMIN"}] and kw["json"]["requestVisibility"] == "PRIVATE"


@patch("scripts.aa_client.requests.post")
def test_ensure_team_reuses_an_existing_team(mock_post, client):
    _ready(client)
    mock_post.return_value = _resp({"list": [{"id": 77, "name": "Claude Test Team"}]})
    assert client.ensure_team("Claude Test Team", user_id=42) == 77
    assert mock_post.call_count == 1


@patch("scripts.aa_client.requests.put")
def test_attach_process_to_team_uses_put(mock_put, client):
    _ready(client)
    mock_put.return_value = _resp("OK")
    client.attach_process_to_team(9, 77)
    (url,), kw = mock_put.call_args
    assert url.endswith("/aari/v2/processes/9/teams/add") and kw["json"] == {"ids": [77]}


@patch("scripts.aa_client.time.sleep", lambda *_: None)
@patch("scripts.aa_client.requests.get")
@patch("scripts.aa_client.requests.post")
def test_run_process_starts_a_request_and_waits_for_a_final_status(mock_post, mock_get, client):
    _ready(client)
    mock_post.return_value = _resp({"id": 1, "ref": "17-1"}, 201)
    mock_get.side_effect = [_resp({"status": "OPENED", "steps": []}), _resp({"status": "SUCCESS", "steps": [{"name": "s"}]})]
    out = client.run_process(9, {"q": {"type": "STRING", "string": "hi"}}, team_id=77)
    assert out["status"] == "SUCCESS" and out["ref"] == "17-1"
    assert mock_post.call_args[1]["json"] == {"processId": 9, "teamId": 77, "initiatorType": "USER",
                                              "inputs": {"q": {"type": "STRING", "string": "hi"}}}


@patch("scripts.aa_client.time.sleep", lambda *_: None)
@patch("scripts.aa_client.requests.put")
def test_check_in_waits_until_the_public_copy_exists(mock_put, client):
    """The call answers at once with a request id; the public file shows up a moment later (and has a NEW id)."""
    _ready(client)
    mock_put.return_value = _resp({"result": {"requestId": "r"}})
    client.get_file_info = lambda i: {"path": "Automation Anywhere\\Bots\\Claude\\A"}
    seen = []

    def find(path, workspace=None):
        seen.append(workspace)
        if len(seen) < 3:
            raise PathNotFoundError("not yet")
        return {"id": "700"}
    client.find_file_by_path = find

    assert client.check_in(["7"], "c") == {"7": "700"}
    assert len(seen) == 3 and set(seen) == {"public"}


@patch("scripts.aa_client.time.sleep", lambda *_: None)
@patch("scripts.aa_client.requests.put")
def test_check_out_returns_the_editable_private_copy(mock_put, client):
    """Checking a public file out (what the UI's "Check out" does) leaves a private CHECKED_OUT copy with its own id. An older
    read-only CLONED copy at the same path must not be mistaken for it."""
    _ready(client)
    mock_put.return_value = _resp({"requestId": "r"}, 202)          # check-out answers 202 and a bare request id, once
    client.get_file_info = lambda i: {"path": "Automation Anywhere\\Bots\\Claude\\A"}
    seen = []

    def find(path, workspace=None):
        seen.append(workspace)
        return {"id": "55", "botStatus": "CLONED"} if len(seen) < 3 else {"id": "56", "botStatus": "CHECKED_OUT"}
    client.find_file_by_path = find

    assert client.check_out("700") == "56"
    assert mock_put.call_args[0][0].endswith("/v3/repository/checkout/700")
    assert mock_put.call_args[1]["json"] == {"files": [], "versionNumber": 0}
    assert set(seen) == {"private"} and mock_put.call_count == 1


@patch("scripts.aa_client.requests.put")
def test_move_file_puts_the_name_and_new_parent(mock_put, client):
    """Moving is `PUT /v2/repository/files/{id}` with the file's name and the new parentId (found by probing a scratch file;
    the Control Room's script has no move call). The name is required, and the id and its dependants stay the same."""
    _ready(client)
    mock_put.return_value = _resp({"id": "5", "parentId": "9", "name": "A", "path": "Automation Anywhere\\Bots\\X\\A"})
    client.get_file_info = lambda i: {"name": "A"}
    out = client.move_file("5", "9")
    assert out["path"].endswith("X\\A")
    assert mock_put.call_args[0][0].endswith("/v2/repository/files/5")
    assert mock_put.call_args[1]["json"] == {"name": "A", "parentId": "9"}


@patch("scripts.aa_client.requests.put")
def test_cancel_check_out_gives_the_private_copy_back(mock_put, client):
    """A checked-out file cannot be moved or checked out again until the check-out is cancelled (`PUT /v2/repository/checkoutCancel`
    with the PRIVATE copy's id)."""
    _ready(client)
    mock_put.return_value = MagicMock(status_code=204, text="")
    client.cancel_check_out("56")
    assert mock_put.call_args[0][0].endswith("/v2/repository/checkoutCancel")
    assert mock_put.call_args[1]["json"] == {"ids": ["56"]}


@patch("scripts.aa_client.requests.post")
def test_copy_file_posts_the_new_name_and_parent(mock_post, client):
    """`POST /v2/repository/files/{id}/copy` {name, parentId} (the editor's own Copy). Only a private file can be copied."""
    _ready(client)
    mock_post.return_value = _resp({"id": "88", "name": "A", "path": "Automation Anywhere\\Bots\\P\\A"})
    out = client.copy_file("7", "A", "9")
    assert out["id"] == "88"
    assert mock_post.call_args[0][0].endswith("/v2/repository/files/7/copy")
    assert mock_post.call_args[1]["json"] == {"name": "A", "parentId": "9"}


@patch("scripts.aa_client.requests.post")
def test_devices_for_user_finds_the_default_device_by_user_name_from_the_device_list(mock_post, client):
    """Identify a user's default device with API calls only: /v2/devices/list carries each device's defaultUsers."""
    _ready(client)
    mock_post.return_value = _resp({"list": [
        {"id": "1", "hostName": "A", "nickname": "", "hostType": "CUSTOMER_WINDOWS", "status": "DISCONNECTED", "defaultUsers": []},
        {"id": "2", "hostName": "DESKTOP-X", "nickname": "Work", "hostType": "CUSTOMER_WINDOWS", "status": "CONNECTED",
         "defaultUsers": [{"id": "77", "username": "Micah_Runner", "domain": ""}]}]})
    out = client.devices_for_user("micah_runner")
    assert out == [{"id": "2", "hostName": "DESKTOP-X", "nickname": "Work", "hostType": "CUSTOMER_WINDOWS", "status": "CONNECTED",
                    "userId": "77", "username": "Micah_Runner"}]


RUNAS = {"page": {"total": 4}, "list": [
    {"id": "11", "username": "micah_runner", "device": "DESKTOP-X", "deviceId": "200", "disabled": False, "deleted": False, "hostType": "CUSTOMER_WINDOWS"},
    {"id": "12", "username": "pool_runner", "device": "Picked at run time", "deviceId": "-1", "disabled": False, "deleted": False, "hostType": "UNKNOWN"},
    {"id": "13", "username": "old_runner", "device": "OLD", "deviceId": "201", "disabled": True, "deleted": False, "hostType": "CUSTOMER_WINDOWS"},
    {"id": "14", "username": "gone_runner", "device": "GONE", "deviceId": "202", "disabled": False, "deleted": True, "hostType": "CUSTOMER_WINDOWS"}]}
DEVICES = {"page": {"total": 1}, "list": [{"id": "200", "hostName": "DESKTOP-X", "nickname": "Work PC", "status": "CONNECTED", "hostType": "CUSTOMER_WINDOWS"}]}


@patch("scripts.aa_client.requests.post")
def test_schedulable_targets_needs_a_bot_runner_licence_and_a_machine_and_says_why_not_otherwise(mock_post, client):
    """An account is eligible when it is enabled, holds the RUNTIME (bot runner) licence and has a default device. The Control Room's own
    run-as picker (/v1/devices/runasusers/list) is the starting list; the tenant-wide device list holds every device and is not."""
    _ready(client)
    users = {"page": {"total": 2}, "list": [
        {"id": "11", "username": "micah_runner", "licenseFeatures": ["RUNTIME"], "disabled": False},
        {"id": "12", "username": "pool_runner", "licenseFeatures": ["RUNTIME"], "disabled": False}]}
    mock_post.side_effect = [_resp(RUNAS), _resp(users), _resp(DEVICES)]
    out = client.schedulable_targets()
    assert mock_post.call_args_list[0][0][0].endswith("/v1/devices/runasusers/list")
    assert mock_post.call_args_list[1][0][0].endswith("/v2/usermanagement/users/list")
    first, pooled = out
    assert [o["username"] for o in out] == ["micah_runner", "pool_runner"]      # disabled and deleted accounts are left out
    assert first == {"userId": "11", "username": "micah_runner", "deviceId": "200", "hostName": "DESKTOP-X", "nickname": "Work PC",
                     "hostType": "CUSTOMER_WINDOWS", "status": "CONNECTED", "pool": False, "licenses": ["RUNTIME"],
                     "eligible": True, "note": ""}
    assert pooled["eligible"] is False and pooled["pool"] is True and pooled["deviceId"] is None
    assert "pool" in pooled["note"].lower() and "not confirmed" in pooled["note"].lower()


@patch("scripts.aa_client.requests.post")
def test_an_account_without_the_bot_runner_licence_is_not_eligible(mock_post, client):
    _ready(client)
    users = {"page": {"total": 1}, "list": [{"id": "11", "username": "micah_runner", "licenseFeatures": ["ATTENDEDRUNTIME"], "disabled": False}]}
    mock_post.side_effect = [_resp({"list": [RUNAS["list"][0]]}), _resp(users), _resp(DEVICES)]
    (row,) = client.schedulable_targets()
    assert row["eligible"] is False and "RUNTIME" in row["note"]


@patch("scripts.aa_client.requests.post")
def test_when_the_user_list_is_denied_the_licence_is_reported_as_unchecked_not_assumed(mock_post, client):
    _ready(client)
    mock_post.side_effect = [_resp({"list": [RUNAS["list"][0]]}), _resp({"code": "access.is.denied"}, status=403), _resp(DEVICES)]
    (row,) = client.schedulable_targets()
    assert row["licenses"] is None and row["eligible"] is True and "licence not checked" in row["note"]


@patch("scripts.aa_client.requests.get")
def test_can_create_schedules_reads_the_users_own_role_permissions(mock_get, client):
    _ready(client)
    with patch.object(client, "current_user_id", return_value="5"):
        mock_get.return_value = _resp({"permissions": [{"action": "addschedule", "resourceType": "taskscheduling"}]})
        assert client.can_create_schedules() is True
        assert mock_get.call_args[0][0].endswith("/v2/usermanagement/users/5")
        mock_get.return_value = _resp({"permissions": [{"action": "view", "resourceType": "taskscheduling"}]})
        assert client.can_create_schedules() is False
        mock_get.return_value = _resp({"code": "access.is.denied"}, status=403)
        assert client.can_create_schedules() is None


@patch("scripts.aa_client.requests.put")
@patch("scripts.aa_client.requests.get")
def test_update_file_info_sends_name_description_and_parent_and_keeps_what_is_not_changed(mock_get, mock_put, client):
    """Editing a bot's description in the Control Room editor is `PUT /v2/repository/files/{id}` with name, description AND parentId
    (without parentId the server answers 404 "folder wasn't found"). Recorded from the editor, then replayed."""
    _ready(client)
    mock_get.return_value = _resp({"id": "9", "name": "Bot", "description": "old", "parentId": "5"})
    mock_put.return_value = _resp({"id": "9", "name": "Bot", "description": "new", "parentId": "5"})
    out = client.update_file_info(9, description="new")
    assert mock_put.call_args[0][0].endswith("/v2/repository/files/9")
    assert mock_put.call_args[1]["json"] == {"name": "Bot", "description": "new", "parentId": "5"}
    assert out["description"] == "new"
    client.update_file_info(9, name="Renamed")
    assert mock_put.call_args[1]["json"] == {"name": "Renamed", "description": "old", "parentId": "5"}


def test_update_file_info_refuses_a_description_over_the_limit_before_calling_the_server(client):
    with pytest.raises(ValueError, match="255"):
        client.update_file_info(9, description="x" * 256)


@patch("scripts.aa_client.requests.post")
def test_publish_private_process_makes_a_runnable_wrapper_from_a_private_file(mock_post, client):
    """The editor's Run does `POST /aari/v2/processes/publish` with the file's own URI (workspace PRIVATE) and gets back the ids of a wrapper
    that `requests/create` can start, with no check-in. The wrapper's id is `processInfoId`, not `processId`."""
    _ready(client)
    uri = "repository:///Automation%20Anywhere/Bots/X/P?fileId=7&workspace=PRIVATE&version=0&label="
    client.get_file_info = lambda i: {"id": "7", "uri": uri, "type": "application/vnd.aa.workflow", "workspaceType": "PRIVATE"}
    mock_post.return_value = _resp({"processId": 100036102, "processInfoId": 100024838})
    assert client.publish_private_process(7) == 100024838
    assert mock_post.call_args[0][0].endswith("/aari/v2/processes/publish")
    assert mock_post.call_args[1]["json"] == {"sourceUri": uri, "workspace": "PRIVATE"}


def test_publish_private_process_refuses_a_file_that_is_already_checked_in(client):
    client.get_file_info = lambda i: {"id": "7", "uri": "u", "workspaceType": "PUBLIC"}
    with pytest.raises(ValueError, match="private"):
        client.publish_private_process(7)


@patch("scripts.aa_client.requests.post")
def test_create_schedule_posts_the_request_and_returns_the_new_schedule(mock_post, client):
    _ready(client)
    mock_post.return_value = _resp({"id": 41, "schedulerResponse": {"zonedNextRunDateTime": "2026-11-01T13:20:00-05:00"}})
    out = client.create_schedule({"schedule": {"scheduleType": "NONE"}, "deployment": {"botId": 1}})
    assert out["id"] == 41
    assert mock_post.call_args[0][0].endswith("/v2/schedule/automations")
    assert mock_post.call_args[1]["json"]["deployment"]["botId"] == 1


@patch("scripts.aa_client.requests.post")
def test_list_schedules_pages_through_all_of_them(mock_post, client):
    _ready(client)
    first = {"page": {"total": 3}, "list": [{"id": i} for i in range(1, 3)]}
    mock_post.side_effect = [_resp(first), _resp({"page": {"total": 3}, "list": [{"id": 3}]})]
    out = client.list_schedules(page_size=2)
    assert [s["id"] for s in out] == [1, 2, 3]
    assert mock_post.call_args_list[1][1]["json"]["page"] == {"offset": 2, "length": 2}


@patch("scripts.aa_client.requests.delete")
def test_delete_schedule_deletes_by_id(mock_del, client):
    _ready(client)
    mock_del.return_value = MagicMock(status_code=204, text="")
    client.delete_schedule(41)
    assert mock_del.call_args[0][0].endswith("/v2/schedule/automations/41")


@patch("scripts.aa_client.requests.put")
def test_schedules_are_paused_and_resumed_in_a_batch(mock_put, client):
    _ready(client)
    mock_put.return_value = MagicMock(status_code=200, text="")
    client.set_schedules_active([1, 2], active=False)
    assert mock_put.call_args[0][0].endswith("/v2/schedule/automations/deactivate") and mock_put.call_args[1]["json"] == [1, 2]
    client.set_schedules_active([1], active=True)
    assert mock_put.call_args[0][0].endswith("/v2/schedule/automations/activate")


def _request(status, steps):
    return {"status": status, "steps": steps}


FORM_PENDING = {"id": 55, "type": "FORM", "name": "Decide on the supplier", "stepSubState": "HUMAN_PENDING", "taskUuid": "t-1"}
FORM_DONE = dict(FORM_PENDING, stepSubState="HUMAN_SUBMITTED")


@patch("scripts.aa_client.requests.post")
def test_start_request_returns_the_ref_without_waiting(mock_post, client):
    _ready(client)
    mock_post.return_value = _resp({"id": 1, "ref": "17-1"}, 201)
    assert client.start_request(9, {"q": {"type": "STRING", "string": "hi"}}, team_id=77) == "17-1"
    assert mock_post.call_args[1]["json"] == {"processId": 9, "teamId": 77, "initiatorType": "USER", "inputs": {"q": {"type": "STRING", "string": "hi"}}}


@patch("scripts.aa_client.requests.get")
def test_pending_form_is_the_form_step_waiting_for_a_person(mock_get, client):
    _ready(client)
    mock_get.return_value = _resp(_request("OPENED", [{"id": 1, "type": "API_TASK", "stepSubState": "BOT_SUCCESS"}, FORM_PENDING]))
    assert client.pending_form("17-1")["id"] == 55
    mock_get.return_value = _resp(_request("OPENED", [FORM_DONE]))
    assert client.pending_form("17-1") is None


@patch("scripts.aa_client.requests.post")
def test_submit_form_posts_the_button_and_the_typed_inputs(mock_post, client):
    _ready(client)
    mock_post.return_value = _resp("OK")
    client.submit_form(55, "Approve", {"TextArea1": "fine"})
    (url,), kw = mock_post.call_args
    body = kw["json"]
    assert url.endswith("/aari/v2/tasks/humans/submit")
    assert (body["caseId"], body["stepId"], body["button"], body["inputs"]) == (None, "55", "Approve", {"TextArea1": {"string": "fine"}})
    assert body["openedOn"].endswith("Z")


@patch("scripts.aa_client.time.sleep", lambda *_: None)
@patch("scripts.aa_client.requests.get")
@patch("scripts.aa_client.requests.post")
def test_run_process_answering_forms_answers_each_form_by_its_name_and_returns_the_final_request(mock_post, mock_get, client):
    _ready(client)
    mock_post.side_effect = [_resp({"ref": "17-1"}, 201), _resp("OK")]
    mock_get.side_effect = [_resp(_request("OPENED", [FORM_PENDING])), _resp(_request("OPENED", [FORM_PENDING])),   # polled until seen, answered once
                            _resp(_request("SUCCESS", [FORM_DONE]))]
    out = client.run_process_answering_forms(9, {}, answers={"Decide on the supplier": {"button": "Approve", "inputs": {"TextArea1": "ok"}}})
    assert out["status"] == "SUCCESS" and out["ref"] == "17-1"
    submits = [c for c in mock_post.call_args_list if c[0][0].endswith("/humans/submit")]
    assert len(submits) == 1 and submits[0][1]["json"]["button"] == "Approve"


@patch("scripts.aa_client.time.sleep", lambda *_: None)
@patch("scripts.aa_client.requests.get")
@patch("scripts.aa_client.requests.post")
def test_run_process_answering_forms_says_which_form_has_no_answer(mock_post, mock_get, client):
    _ready(client)
    mock_post.return_value = _resp({"ref": "17-1"}, 201)
    mock_get.return_value = _resp(_request("OPENED", [FORM_PENDING]))
    with pytest.raises(LookupError, match="Decide on the supplier"):
        client.run_process_answering_forms(9, {}, answers={"Another form": {"button": "x"}})


@patch("scripts.aa_client.requests.get")
@patch("scripts.aa_client.requests.post")
def test_step_outputs_counts_one_files_runs_in_one_request_and_never_reads_other_files(mock_post, mock_get, client):
    _ready(client)
    mock_post.return_value = _resp({"list": [
        {"id": "a1", "fileId": "42", "automationName": "AARI requestId-5, ref-17-1, deployOwnerId-9"},
        {"id": "a2", "fileId": "42", "automationName": "AARI requestId-6, ref-17-10, deployOwnerId-9"},
        {"id": "a3", "fileId": "42", "automationName": "AARI requestId-7, ref-17-1, deployOwnerId-9"}]})
    mock_get.side_effect = lambda url, **kw: _resp({"botOutVariables": {"values": {"sRecordId": {"type": "STRING", "string": "SUP-" + url[-2:]},
                                                                                   "bSuccess": {"type": "BOOLEAN", "boolean": "true"}}}})
    runs = client.step_outputs("17-1", 42)
    assert [r["id"] for r in runs] == ["a1", "a3"]                       # ref-17-1, not ref-17-10
    assert runs[0]["outputs"] == {"sRecordId": "SUP-a1", "bSuccess": "true"}
    assert mock_post.call_args[1]["json"]["filter"] == {"operator": "eq", "field": "fileId", "value": "42"}


def _find_into_boolean_bot():
    return {"variables": [{"name": "bFound", "type": "BOOLEAN"}], "nodes": [{
        "uid": "u", "packageName": "String", "commandName": "find", "disabled": False, "returnTo": {"type": "VARIABLE", "variableName": "bFound"},
        "attributes": [{"name": "sourceString", "value": {"type": "STRING", "string": "a"}}, {"name": "find", "value": {"type": "STRING", "string": "a"}}]}]}


def test_run_cases_stops_before_running_when_a_return_value_goes_to_the_wrong_type(client):
    catalog = {"String": {"packageKey": "string", "packageVersion": "1", "commands": {"string#find": {
        "commandName": "find", "label": "Find", "attributes": [], "returnType": "NUMBER"}}}}
    client.get_bot_content = MagicMock(return_value=_find_into_boolean_bot())
    client.run_and_capture_output = MagicMock()
    with patch("scripts.build_catalog.load_catalog", return_value=catalog):
        results = client.run_cases("1", [{"name": "one", "inputs": {}}, {"name": "two", "inputs": {}}])
    assert [r["passed"] for r in results] == [False, False]
    assert "NUMBER" in results[0]["problem"] and "BOOLEAN" in results[0]["problem"] and "not run" in results[0]["problem"]
    client.run_and_capture_output.assert_not_called()


def test_run_cases_still_runs_when_the_bot_cannot_be_checked(client):
    client.get_bot_content = MagicMock(side_effect=RuntimeError("offline"))
    client.run_and_capture_output = MagicMock(return_value={"x": 1})
    results = client.run_cases("1", [{"name": "one", "inputs": {}}])
    assert results[0]["passed"] and client.run_and_capture_output.call_count == 1


@pytest.mark.parametrize("url", ["http://cr.example.com", "cr.example.com", "ftp://cr.example.com"])
def test_client_refuses_a_control_room_url_that_is_not_https(url):
    with pytest.raises(ValueError, match="https"):
        AAClient(url, "me", "key")


@pytest.mark.parametrize("url", ["https://cr.example.com/", "http://localhost:8080", "http://127.0.0.1:9000", "http://[::1]:9000"])
def test_client_accepts_https_and_local_test_servers(url):
    assert AAClient(url, "me", "key").base_url == url.rstrip("/")


# ------------------------------------------------------------------ request(): the one call scripts without a named method use
def _signed_in(client, token="tok1"):
    client._token, client._expires_at = token, time.time() + 3600
    return client


@patch("scripts.aa_client.requests.get")
def test_request_adds_the_auth_header_a_timeout_and_expands_a_path(mock_get, client):
    mock_get.return_value = MagicMock(status_code=200)
    _signed_in(client).request("get", "/cognitive/v3/domains")
    url = mock_get.call_args[0][0]
    assert url == client.base_url + "/cognitive/v3/domains"
    assert mock_get.call_args[1]["headers"]["X-Authorization"] == "tok1" and mock_get.call_args[1]["timeout"] == 30


@patch("scripts.aa_client.requests.post")
def test_request_keeps_a_full_url_and_the_callers_own_timeout_and_headers(mock_post, client):
    mock_post.return_value = MagicMock(status_code=200)
    _signed_in(client).request("POST", "https://other.example/x", json={"a": 1}, timeout=99, headers={"X-Extra": "1"})
    kw = mock_post.call_args[1]
    assert mock_post.call_args[0][0] == "https://other.example/x" and kw["timeout"] == 99 and kw["json"] == {"a": 1}
    assert kw["headers"]["X-Extra"] == "1" and kw["headers"]["X-Authorization"] == "tok1"


@patch("scripts.aa_client.requests.post")
@patch("scripts.aa_client.requests.get")
def test_request_signs_in_again_once_after_a_401_and_retries(mock_get, mock_post, client):
    mock_get.side_effect = [MagicMock(status_code=401), MagicMock(status_code=200)]
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.json.return_value = {"token": "tok2", "ttlSeconds": 3600}
    resp = _signed_in(client).request("get", "/v2/x")
    assert resp.status_code == 200 and mock_get.call_count == 2
    assert mock_get.call_args_list[1][1]["headers"]["X-Authorization"] == "tok2"


@patch("scripts.aa_client.requests.post")
@patch("scripts.aa_client.requests.get")
def test_request_gives_up_after_one_retry(mock_get, mock_post, client):
    mock_get.return_value = MagicMock(status_code=401)
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.json.return_value = {"token": "tok2", "ttlSeconds": 3600}
    assert _signed_in(client).request("get", "/v2/x").status_code == 401 and mock_get.call_count == 2


@patch("scripts.aa_client.requests.post")
def test_request_does_not_retry_an_upload_because_the_file_was_already_read(mock_post, client):
    mock_post.return_value = MagicMock(status_code=401)
    _signed_in(client).request("post", "/v2/x", files={"f": b"data"})
    assert mock_post.call_count == 1


@patch("scripts.aa_client.requests.post")
@patch("scripts.aa_client.requests.get")
def test_request_after_a_401_does_not_reuse_the_stale_token_saved_in_the_cache_file(mock_get, mock_post, client):
    with open(client.token_cache_path, "w") as f:
        json.dump({"token": "stale", "expires_at": time.time() + 3600}, f)
    client._load_cached_token()
    mock_get.side_effect = [MagicMock(status_code=401), MagicMock(status_code=200)]
    mock_post.return_value = MagicMock(status_code=200)
    mock_post.return_value.json.return_value = {"token": "fresh", "ttlSeconds": 3600}
    client.request("get", "/v2/x")
    assert mock_get.call_args_list[1][1]["headers"]["X-Authorization"] == "fresh"
    assert json.load(open(client.token_cache_path))["token"] == "fresh"

@patch("scripts.aa_client.requests.post")
def test_find_file_by_path_unscoped_miss_falls_back_to_private_workspace(mock_post, client):
    """Field report: the unscoped /file/list can miss a file that only the private-workspace list returns."""
    def fake_post(url, **kwargs):
        resp = MagicMock(status_code=200)
        resp.raise_for_status = MagicMock()
        hit = "/workspaces/private/files/list" in url
        resp.json.return_value = {"list": [{"id": "555", "path": "Automation Anywhere\Bots\A\Foo"}] if hit else []}
        return resp
    mock_post.side_effect = fake_post
    client._token = "tok"
    client._expires_at = time.time() + 1000
    assert client.find_file_by_path("Bots/A/Foo")["id"] == "555"
    with pytest.raises(PathNotFoundError, match="No file at path"):     # an explicit public scope does not fall back
        client.find_file_by_path("Bots/A/Foo", workspace="public")


@patch("scripts.aa_client.requests.get")
@patch("scripts.aa_client.requests.post")
def test_step_outputs_finds_taskbot_runs_whose_name_ends_with_the_ref(mock_post, mock_get, client):
    """Seen live 2026-11-05: a TaskBot's activity name ends with the ref (no comma after it), an API Task's does not."""
    _ready(client)
    mock_post.return_value = _resp({"list": [
        {"id": "b1", "fileId": "42", "automationName": "AARI private requestId-5, ref-17-1"},
        {"id": "b2", "fileId": "42", "automationName": "AARI private requestId-6, ref-17-10"}]})
    mock_get.side_effect = lambda url, **kw: _resp({"botOutVariables": {"values": {}}})
    assert [r["id"] for r in client.step_outputs("17-1", 42)] == ["b1"]


# ---- a cached login token belongs to one user: switching the saved connection must not keep acting as the previous user
def test_a_token_cached_for_another_user_is_not_reused(tmp_path):
    cache = str(tmp_path / "token_cache.json")
    a = AAClient("https://x.example.automationanywhere.digital", "alice", "key-a", token_cache_path=cache)
    with patch("scripts.aa_client.requests.post") as post:
        post.return_value.json.return_value = {"token": "alice-token", "ttlSeconds": 3600}
        assert a.authenticate() == "alice-token"
    b = AAClient("https://x.example.automationanywhere.digital", "bob", "key-b", token_cache_path=cache)
    with patch("scripts.aa_client.requests.post") as post:
        post.return_value.json.return_value = {"token": "bob-token", "ttlSeconds": 3600}
        assert b.authenticate() == "bob-token"                       # signed in again as bob, not alice's cached token
        assert post.call_count == 1
    again = AAClient("https://x.example.automationanywhere.digital", "bob", "key-b", token_cache_path=cache)
    with patch("scripts.aa_client.requests.post") as post:
        assert again.authenticate() == "bob-token" and post.call_count == 0     # the same user still reuses it


def test_an_old_cache_that_does_not_say_whose_token_it_is_is_ignored(tmp_path):
    cache = tmp_path / "token_cache.json"
    cache.write_text(json.dumps({"token": "legacy", "expires_at": 9999999999}))
    c = AAClient("https://x.example.automationanywhere.digital", "bob", "key-b", token_cache_path=str(cache))
    with patch("scripts.aa_client.requests.post") as post:
        post.return_value.json.return_value = {"token": "fresh", "ttlSeconds": 3600}
        assert c.authenticate() == "fresh"


def test_control_room_url_errors_never_echo_credentials_or_query():
    from scripts.aa_client import check_control_room_url
    for bad in ("http://user:s3cret@cr.example.com/?apiKey=TOPSECRET", "ftp://user:s3cret@cr.example.com?token=TOPSECRET",
                "user:s3cret@cr.example.com?token=TOPSECRET", "http://user:s3cret@localhost.evil.com/?k=TOPSECRET"):
        with pytest.raises(ValueError) as e:
            check_control_room_url(bad)
        assert "s3cret" not in str(e.value) and "TOPSECRET" not in str(e.value) and "user" not in str(e.value).lower().replace("username", "")
