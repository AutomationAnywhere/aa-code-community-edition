from __future__ import annotations

import hashlib
from pathlib import Path

SDK = Path(__file__).resolve().parent.parent / "package-sdk"
BINARY_SUFFIXES = (".jar", ".zip", ".png")


def _listed() -> dict:
    out = {}
    for line in (SDK / "CHECKSUMS.sha256").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            digest, _, rel = line.partition("  ")
            out[rel.strip()] = digest.strip()
    return out


def _binaries() -> set:
    return {p.relative_to(SDK).as_posix() for p in SDK.rglob("*") if p.is_file() and p.suffix.lower() in BINARY_SUFFIXES}


def test_every_binary_in_the_sdk_folder_is_listed():
    assert _binaries() - set(_listed()) == set()


def test_every_listed_file_exists_and_matches_its_checksum():
    for rel, digest in _listed().items():
        path = SDK / rel
        assert path.is_file(), f"{rel} is listed but missing"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, f"{rel} changed since the checksum was recorded"


def test_provenance_note_covers_the_jars():
    text = (SDK / "PROVENANCE.md").read_text()
    for name in ("package-compileonly-sdk-1.7.0.jar", "package-runtime-sdk-1.0.0.jar", "gradle-wrapper.jar"):
        assert name in text
