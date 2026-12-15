"""scripts/package_sdk.py: the SDK is downloaded on demand and used only when its SHA-256 matches the pinned value."""
from __future__ import annotations

import hashlib
import io
import zipfile

import pytest

from scripts import package_sdk


def _zip(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def _pin(monkeypatch, files: dict) -> bytes:
    """Build a fake SDK zip and pin package_sdk to it, as if it were Automation Anywhere's real download."""
    data = _zip(files)
    monkeypatch.setattr(package_sdk, "SDK_ZIP_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(package_sdk, "JARS", {rel: hashlib.sha256(files[rel]).hexdigest() for rel in files if rel.startswith("libs/")})
    w = package_sdk.WRAPPER_JAR[0]
    monkeypatch.setattr(package_sdk, "WRAPPER_JAR", (w, hashlib.sha256(files[w]).hexdigest()))
    monkeypatch.setattr(package_sdk, "WRAPPER_SCRIPTS", {rel: hashlib.sha256(files[rel]).hexdigest() for rel in package_sdk.WRAPPER_SCRIPTS})
    return data


GOOD = {"libs/package-compileonly-sdk-1.7.0.jar": b"compile", "libs/package-runtime-sdk-1.0.0.jar": b"runtime",
        "gradle/wrapper/gradle-wrapper.jar": b"wrapper", "gradlew": b"sh", "gradlew.bat": b"bat", "src/main/java/Sample.java": b"class Sample {}"}


class _Opener:
    def __init__(self, data: bytes):
        self.data, self.calls = data, []

    def __call__(self, url, timeout=None):
        self.calls.append(url)
        return io.BytesIO(self.data)


def test_downloads_verifies_unpacks_and_then_reuses_the_cache(tmp_path, monkeypatch):
    opener = _Opener(_pin(monkeypatch, GOOD))
    sdk = package_sdk.ensure_sdk(tmp_path, opener=opener)
    assert (sdk / "libs/package-runtime-sdk-1.0.0.jar").read_bytes() == b"runtime"
    assert (sdk / "src/main/java/Sample.java").is_file()
    assert opener.calls == [package_sdk.SDK_ZIP_URL]
    package_sdk.ensure_sdk(tmp_path, opener=opener)
    assert len(opener.calls) == 1, "a verified SDK in the cache must not be downloaded again"


def test_refuses_a_zip_whose_checksum_does_not_match(tmp_path, monkeypatch):
    _pin(monkeypatch, GOOD)
    tampered = _zip({**GOOD, "libs/package-runtime-sdk-1.0.0.jar": b"evil"})
    with pytest.raises(SystemExit, match="SHA-256"):
        package_sdk.ensure_sdk(tmp_path, opener=_Opener(tampered))
    assert not (tmp_path / package_sdk.SDK_VERSION / "sdk").exists()


def test_a_local_zip_is_checked_like_a_download(tmp_path, monkeypatch):
    data = _pin(monkeypatch, GOOD)
    z = tmp_path / "A360-package-sdk.zip"
    z.write_bytes(data)
    sdk = package_sdk.ensure_sdk(tmp_path / "cache", zip_path=z, opener=_Opener(b"never used"))
    assert (sdk / "gradle/wrapper/gradle-wrapper.jar").read_bytes() == b"wrapper"


def test_refuses_entries_that_escape_the_folder(tmp_path, monkeypatch):
    _pin(monkeypatch, GOOD)
    bad = _zip({**GOOD, "../outside.txt": b"x"})
    monkeypatch.setattr(package_sdk, "SDK_ZIP_SHA256", hashlib.sha256(bad).hexdigest())
    with pytest.raises(SystemExit, match="outside"):
        package_sdk.ensure_sdk(tmp_path / "cache", opener=_Opener(bad))
    assert not (tmp_path / "outside.txt").exists()


def test_a_failed_download_says_how_to_continue(tmp_path):
    def boom(url, timeout=None):
        raise OSError("no network")
    with pytest.raises(SystemExit, match="--zip"):
        package_sdk.ensure_sdk(tmp_path, opener=boom)


def test_pinned_urls_are_automation_anywhere_downloads():
    assert package_sdk.SDK_VERSION in package_sdk.SDK_ZIP_URL and package_sdk.SDK_ZIP_URL.startswith("https://aai.widen.net/")
    assert all(len(h) == 64 for h in [package_sdk.SDK_ZIP_SHA256, package_sdk.JAVADOC_ZIP_SHA256, *package_sdk.JARS.values()])
