from __future__ import annotations

import json
import zipfile

import pytest

from scripts.zip_packager import build_manifest, package_bot


def test_build_manifest_matches_observed_shape():
    manifest = build_manifest(
        bot_relpath="Automation Anywhere\\Bots\\EVScout\\Tools\\MyBot",
        description="A test bot",
    )
    assert manifest["files"][0]["path"] == "Automation Anywhere\\Bots\\EVScout\\Tools\\MyBot"
    assert manifest["files"][0]["contentType"] == "application/vnd.aa.headlessbot"
    assert manifest["files"][0]["description"] == "A test bot"
    assert manifest["packages"] == []
    assert manifest["globalValues"] == []
    # Matches the real MarketcheckListingsFetch (API Task) export.
    assert manifest["files"][0]["tags"] == [
        {"namespace": "COMPATIBLE_TARGET", "value": "MAC_OS"},
        {"namespace": "COMPATIBLE_TARGET", "value": "ONDEMAND_CLOUD"},
        {"namespace": "COMPATIBLE_TARGET", "value": "WINDOWS"},
        {"namespace": "COMPATIBLE_TARGET", "value": "REALTIME_CLOUD"},
    ]


def test_build_manifest_is_target_aware_for_taskbots():
    win = build_manifest("f\\B", target="taskbot_windows")["files"][0]
    assert win["contentType"] == "application/vnd.aa.taskbot"
    assert win["tags"] == [{"namespace": "COMPATIBLE_TARGET", "value": "WINDOWS"}]

    mac = build_manifest("f\\B", target="taskbot_macos")["files"][0]
    assert mac["contentType"] == "application/vnd.aa.taskbot"
    assert mac["tags"] == [{"namespace": "COMPATIBLE_TARGET", "value": "MAC_OS"}]


def test_build_manifest_rejects_unknown_target():
    with pytest.raises(ValueError) as exc:
        build_manifest("f\\B", target="taskbot_linux")
    assert "taskbot_linux" in str(exc.value)


def test_package_bot_writes_importable_zip(tmp_path):
    bot_json = {
        "triggers": [], "nodes": [], "variables": [], "packages": [],
        "properties": {}, "workItemTemplateName": None,
    }
    out_zip = tmp_path / "MyBot.zip"

    package_bot(
        bot_json=bot_json,
        bot_name="MyBot",
        folder_path="Automation Anywhere\\Bots\\EVScout\\Tools",
        out_zip_path=str(out_zip),
        target="taskbot_windows",
    )

    assert out_zip.exists()
    with zipfile.ZipFile(out_zip) as zf:
        names = zf.namelist()
        assert "manifest.json" in names
        bot_entry_name = "Automation Anywhere/Bots/EVScout/Tools/MyBot"
        assert bot_entry_name in names

        manifest = json.loads(zf.read("manifest.json"))
        assert manifest["files"][0]["path"] == "Automation Anywhere\\Bots\\EVScout\\Tools\\MyBot"
        assert manifest["files"][0]["contentType"] == "application/vnd.aa.taskbot"
        assert manifest["files"][0]["tags"] == [{"namespace": "COMPATIBLE_TARGET", "value": "WINDOWS"}]

        written_bot = json.loads(zf.read(bot_entry_name))
        assert written_bot == bot_json


def test_audit_flags_a_credential_stored_as_a_bot_attribute(tmp_path):
    from scripts import package_release as R
    bad = tmp_path / "bot.json"
    bad.write_text('{"attributes": [{"name": "naradaApiKey",\n "value": {"type": "STRING", "string": "AbCdEfGh1234567890AbCdEfGh1234567890"}}]}')
    ok = tmp_path / "ok.json"
    ok.write_text('{"attributes": [{"name": "naradaApiKey", "value": {"type": "STRING", "string": "REDACTED-NARADA-API-KEY"}},'
                  '{"name": "stringToType", "value": {"type": "STRING", "expression": "$sPassword$"}}]}')
    orig = R.ROOT
    R.ROOT = tmp_path
    try:
        assert any("credential attribute" in p for p in R.audit([bad]))
        assert R.audit([ok]) == []
    finally:
        R.ROOT = orig
