"""Fixtures for the end-to-end proof suite.

  pytest tests/e2e/test_offline_build.py        # no Control Room needed (uses ~/.aa-automation-builder/catalog)
  AA_LIVE=1 pytest tests/e2e -v                 # builds + pushes + RUNS bots in Bots\\AAClaudeSkill on the live tenant
  AA_LIVE=1 AA_MAC_RUN_AS_USER_ID=<id> pytest tests/e2e -v -m device
                                                # additionally runs the macOS TaskBot on that user's default device

Device runs execute on a real machine, so they are opt-in and ONLY ever use the run-as user id you pass
(never auto-discovered): use a user whose default device is your own.
"""

from __future__ import annotations
import os

import pytest

from scripts.build_catalog import load_catalog

LIVE = os.environ.get("AA_LIVE") == "1"


def pytest_collection_modifyitems(config, items):
    if LIVE:
        return
    skip = pytest.mark.skip(reason="live test: set AA_LIVE=1 to run against a real Control Room")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def catalog():
    try:
        cat = load_catalog()
    except Exception as e:  # no onboarding done on this machine
        pytest.skip(f"no catalog available ({e}); run the onboarding skill first")
    if not cat:
        pytest.skip("empty catalog; run the onboarding skill first")
    return cat


@pytest.fixture(scope="session")
def client():
    from scripts.aa_client import AAClient
    c = AAClient.from_config()
    c.authenticate()
    return c


@pytest.fixture(scope="session")
def folder_id(client):
    from tests.e2e.live import get_or_create_folder
    return get_or_create_folder(client)


@pytest.fixture(scope="session")
def deployed(client, catalog, folder_id):
    """name -> file id for the three proof automations, (re)built and pushed fresh for this run."""
    from tests.e2e import builders as B
    from tests.e2e.live import deploy
    ids = {}
    for name, (target, build) in B.BUILDS.items():
        ids[name] = deploy(client, folder_id, name, target, build(catalog), B.DESCRIPTIONS[name])
    return ids
