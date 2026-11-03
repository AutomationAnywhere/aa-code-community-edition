"""Keep every test away from the real OS secret store and from a key in the developer's environment."""

import pytest


@pytest.fixture(autouse=True)
def _no_real_secrets(monkeypatch):
    monkeypatch.setenv("AA_SECRET_BACKEND", "file")
    monkeypatch.delenv("AA_API_KEY", raising=False)
