"""Package a compiled bot JSON into an importable AA zip (manifest.json + bot file)."""

from __future__ import annotations
import json
import zipfile

from scripts.aa_client import content_type_for_target

# COMPATIBLE_TARGET tags as they appear in real Control Room exports -- the
# api_task set matches the real MarketcheckListingsFetch export's manifest.json.
_COMPATIBLE_TARGETS_BY_TARGET = {
    "api_task": ["MAC_OS", "ONDEMAND_CLOUD", "WINDOWS", "REALTIME_CLOUD"],
    "taskbot_windows": ["WINDOWS"],
    "taskbot_macos": ["MAC_OS"],
}


def compatible_target_tags(target: str) -> list:
    try:
        values = _COMPATIBLE_TARGETS_BY_TARGET[target]
    except KeyError:
        raise ValueError(
            f"Unknown target {target!r}; must be one of {sorted(_COMPATIBLE_TARGETS_BY_TARGET)}"
        ) from None
    return [{"namespace": "COMPATIBLE_TARGET", "value": v} for v in values]


def build_manifest(bot_relpath: str, description: str = "", target: str = "api_task") -> dict:
    return {
        "files": [
            {
                "path": bot_relpath,
                "newPath": None,
                "contentType": content_type_for_target(target),
                "metadataForFile": None,
                "manualDependencies": [],
                "scannedDependencies": [],
                "manualDependenciesNewPaths": [],
                "scannedDependenciesNewPaths": [],
                "description": description,
                "author": "",
                "tags": compatible_target_tags(target),
                "sourceVersionDetails": None,
                "excluded": False,
            }
        ],
        "packages": [],
        "globalValues": [],
    }


def package_bot(bot_json: dict, bot_name: str, folder_path: str, out_zip_path: str, description: str = "", target: str = "api_task") -> None:
    bot_relpath = f"{folder_path}\\{bot_name}"
    manifest = build_manifest(bot_relpath, description=description, target=target)

    zip_entry_path = bot_relpath.replace("\\", "/")

    with zipfile.ZipFile(out_zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest))
        zf.writestr(zip_entry_path, json.dumps(bot_json))
