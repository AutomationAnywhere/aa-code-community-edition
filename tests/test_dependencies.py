from __future__ import annotations

import re
from pathlib import Path

from scripts import setup as S

ROOT = Path(__file__).resolve().parent.parent


def _calls(monkeypatch, results):
    seen = []

    def fake_call(cmd, *a, **k):
        seen.append(list(cmd))
        return results.pop(0)

    monkeypatch.setattr(S.subprocess, "call", fake_call)
    return seen


def test_pip_install_uses_the_hash_locked_file_when_present(tmp_path, monkeypatch):
    lock = tmp_path / "requirements.lock"
    lock.write_text("requests==2.32.3 --hash=sha256:" + "0" * 64 + "\n")
    monkeypatch.setattr(S, "LOCK_FILE", lock)
    seen = _calls(monkeypatch, [0])
    assert S.pip_install("python3") == 0
    assert len(seen) == 1
    assert "--require-hashes" in seen[0] and str(lock) in seen[0]
    assert "requests>=2.31" not in seen[0]


def test_pip_install_falls_back_loudly_when_the_hashed_install_fails(tmp_path, monkeypatch, capsys):
    lock = tmp_path / "requirements.lock"
    lock.write_text("requests==2.32.3 --hash=sha256:" + "0" * 64 + "\n")
    monkeypatch.setattr(S, "LOCK_FILE", lock)
    seen = _calls(monkeypatch, [1, 0])
    assert S.pip_install("python3") == 0
    assert "--require-hashes" in seen[0]
    assert str(S.REQUIREMENTS_FILE) in seen[1] and "--require-hashes" not in seen[1]
    assert "without hash verification" in capsys.readouterr().out


def test_pip_install_without_a_lock_file_installs_plainly(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "LOCK_FILE", tmp_path / "missing.lock")
    seen = _calls(monkeypatch, [0])
    assert S.pip_install("python3") == 0
    assert len(seen) == 1 and str(S.REQUIREMENTS_FILE) in seen[0]


def _hashed_requirements(path: Path) -> dict:
    """name -> number of hashes, for every pinned requirement in a pip-compile --generate-hashes file."""
    text = re.sub(r"\\\n", " ", path.read_text())
    out = {}
    for line in text.splitlines():
        m = re.match(r"^([A-Za-z0-9_.\-]+)==[^\s;]+", line.strip())
        if m:
            out[m.group(1).lower()] = len(re.findall(r"--hash=sha256:[0-9a-f]{64}", line))
    return out


def test_runtime_lock_pins_requests_with_hashes():
    pins = _hashed_requirements(ROOT / "requirements.lock")
    assert "requests" in pins and "pytest" not in pins
    assert all(n >= 1 for n in pins.values()), pins


def test_dev_lock_adds_pytest_with_hashes():
    pins = _hashed_requirements(ROOT / "requirements-dev.lock")
    assert {"requests", "pytest"} <= set(pins)
    assert all(n >= 1 for n in pins.values()), pins


def test_runtime_requirements_do_not_ship_the_test_runner():
    assert "pytest" not in (ROOT / "requirements.txt").read_text()
    assert "pytest" in (ROOT / "requirements-dev.txt").read_text()


def test_release_zip_carries_the_runtime_lock():
    from scripts import package_release as P
    assert "requirements.lock" in P.INCLUDE


def _direct_requirements(path: Path) -> list:
    return [l.strip() for l in path.read_text().splitlines() if l.strip() and not l.startswith(("-r", "#"))]


def test_direct_requirements_are_pinned_exactly_and_match_the_locks():
    for req, lock in (("requirements.txt", "requirements.lock"), ("requirements-dev.txt", "requirements-dev.lock")):
        lock_text = (ROOT / lock).read_text()
        lines = _direct_requirements(ROOT / req)
        assert lines, req
        for line in lines:
            m = re.match(r"^([A-Za-z0-9_.\-]+)==([\w.]+)\s*;\s*python_full_version\s*(<|>=)\s*\"3\.10\"$", line)
            assert m, f"{req}: {line!r} is not an exact pin with a Python-version marker"
            name, ver, op = m.groups()
            assert re.search(rf"(?m)^{re.escape(name)}=={re.escape(ver)} ; python_full_version {op} '3\.10'", lock_text), (req, line)
        assert not any(">=" in l.split(";")[0] or "~=" in l or "<" in l.split(";")[0] for l in lines)
