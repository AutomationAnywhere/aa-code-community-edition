"""Helpers for the live (real Control Room) end-to-end suite."""

from __future__ import annotations
import requests

BOTS_ROOT = "Automation Anywhere\\Bots"
FOLDER_NAME = "AAClaudeSkill"
FOLDER_PATH = f"{BOTS_ROOT}\\{FOLDER_NAME}"


def get_or_create_folder(client):
    """Bots\\AAClaudeSkill in the private workspace; created if missing. Returns its id."""
    try:
        return client.find_file_by_path(FOLDER_PATH, workspace="private")["id"]
    except ValueError:
        root = client.find_file_by_path(BOTS_ROOT, workspace="private")["id"]
        return client.create_folder(FOLDER_NAME, root)


def find_in_folder(client, name):
    from scripts.aa_client import PathNotFoundError
    try:
        return client.find_file_by_path(f"{FOLDER_PATH}\\{name}", workspace="private")
    except PathNotFoundError:              # the lookup says so by type; its wording has changed before
        return None


def deploy(client, folder_id, name, target, content, description):
    """Create the bot if it doesn't exist (else overwrite its content in place) and return its file id.
    Idempotent, so the suite can be re-run any number of times. A TaskBot whose platform (INTENDED_TARGET tag)
    is wrong -- which cannot be edited after creation -- is deleted and recreated with the right one."""
    from scripts.aa_client import _INTENDED_TARGET_BY_TARGET
    existing = find_in_folder(client, name)
    want = _INTENDED_TARGET_BY_TARGET.get(target)
    if existing and want and client.intended_target(client.get_file_info(existing["id"])) != want:
        client.delete_file(existing["id"])
        existing = None
    file_id = existing["id"] if existing else client.create_bot(name, description, folder_id, target=target)
    client.save_bot_content(file_id, content, target=target)
    return file_id


def walk(nodes):
    for n in nodes:
        yield n
        yield from walk(n.get("children") or [])
        for br in n.get("branches") or []:
            yield br
            yield from walk(br.get("children") or [])


def commands_in(content):
    return {(n["packageName"], n["commandName"]) for n in walk(content["nodes"])}
