"""Keep every test away from the real OS secret store and from a key in the developer's environment."""

import os
import tempfile

import pytest

# Point the whole test run at a throw-away home folder BEFORE any script module is imported: scripts/config.py resolves
# ~/.aa-code-ce at import time, and a test that resets or rewrites "the saved connection" once wiped a real one.
_FAKE_HOME = tempfile.mkdtemp(prefix="aa-test-home-")
os.environ["HOME"] = os.environ["USERPROFILE"] = _FAKE_HOME
os.environ.pop("AA_PROFILE", None)


@pytest.fixture(autouse=True)
def _no_real_secrets(monkeypatch):
    monkeypatch.setenv("AA_SECRET_BACKEND", "file")
    monkeypatch.delenv("AA_API_KEY", raising=False)
