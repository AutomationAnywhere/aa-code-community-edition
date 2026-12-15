#!/usr/bin/env python3
"""Get the Automation 360 Package SDK on demand, instead of shipping its jars inside the plugin.

  python3 scripts/package_sdk.py fetch              # download + verify the SDK, print where it is
  python3 scripts/package_sdk.py fetch --javadoc    # also the javadoc (grep it for @Pkg, AttributeType, DataType...)
  python3 scripts/package_sdk.py fetch --zip ~/Downloads/A360-package-sdk-2.13.0.zip   # use a copy you downloaded yourself

What it does, so nothing is hidden: it downloads Automation Anywhere's own SDK zip from the link on
https://docs.automationanywhere.com/r/automation-360/cloud-create-package-overview, refuses it unless its SHA-256 equals the
value pinned below, and unpacks it into ~/.aa-code-ce/package-sdk/<version>/. Nothing is executed. The zip holds the
compile-time and runtime SDK jars, the Gradle 7.6.2 wrapper (jar and start scripts) and Automation Anywhere's sample actions. Only
scripts/new_package.py calls this, when the user asks for a custom package.

To move to a newer SDK: change SDK_VERSION, the two URLs and the pinned hashes (shasum -a 256 on the new zips), and the jar
names in JARS if they changed.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

SDK_VERSION = "2.13.0"
DOCS_PAGE = "https://docs.automationanywhere.com/r/automation-360/cloud-create-package-overview"
SDK_ZIP_URL = "https://aai.widen.net/content/l73qmay0p3/original/A360-package-sdk-2.13.0.zip"
SDK_ZIP_SHA256 = "b3c381a137a2ce5cb73f50682921c58bf39477f812817b4ca9644e493d0094e0"
JAVADOC_ZIP_URL = "https://aai.widen.net/content/5zopldbex3/original/A360-package-sdk-2.13.0-javadoc.zip"
JAVADOC_ZIP_SHA256 = "5bbcf8c6a0151b1b7a3aeb8e7473ba37540ec714cb205c1df6e2ba57f06c8d63"

#: Files a package project needs from the SDK zip, with their SHA-256 (checked again after unpacking).
JARS = {
    "libs/package-compileonly-sdk-1.7.0.jar": "fc19bc9fb284b24af19457182f70db5aba3a168688bd4cd48f640762d77bffc8",
    "libs/package-runtime-sdk-1.0.0.jar": "53e6c28f2d5d7e342ca1e2e4ec7a91c2c03c4a3160261dd5474ed96654f08850",
}
#: The standard Gradle 7.6.2 wrapper; equals https://services.gradle.org/distributions/gradle-7.6.2-wrapper.jar.sha256
WRAPPER_JAR = ("gradle/wrapper/gradle-wrapper.jar", "14dfa961b6704bb3decdea06502781edaa796a82e6da41cd2e1962b14fbe21a3")
#: The wrapper's start scripts (`./gradlew`), from the same zip; the plugin ships no copy of its own.
WRAPPER_SCRIPTS = {
    "gradlew": "929621eb733dd908f10a8b4c145b61e987f191199b3b32dfbb9b14fcf8c16894",
    "gradlew.bat": "a76c938190faab954e0d925472baf98b45bf942ea514e265ddf8455ae485aa73",
}

#: Automation Anywhere's sample actions inside the unpacked SDK: one *TypeDemo.java per input type, plus sessions,
#: hierarchy, conditionals, iterators, triggers and variables. Read the matching one before writing an action.
SAMPLES = "src/main/java/com/automationanywhere/botcommand/samples"

CACHE = Path.home() / ".aa-code-ce" / "package-sdk"


class SdkError(SystemExit):
    pass


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _download(url: str, dest: Path, opener=urllib.request.urlopen) -> None:
    print(f"downloading {url}", file=sys.stderr)
    try:
        with opener(url, timeout=120) as resp, dest.open("wb") as out:
            shutil.copyfileobj(resp, out)
    except OSError as e:
        raise SdkError(f"could not download the package SDK ({e}). Download it yourself from {DOCS_PAGE} and run "
                       f"`python3 scripts/package_sdk.py fetch --zip <the zip>`.") from e


def _safe_extract(zf: zipfile.ZipFile, dest: Path) -> None:
    root = dest.resolve()
    for info in zf.infolist():
        target = (dest / info.filename).resolve()
        if target != root and root not in target.parents:
            raise SdkError(f"refusing to unpack {info.filename!r}: it points outside {dest}")
    zf.extractall(dest)


def _install(zip_path: Path, expected: str, dest: Path, label: str) -> Path:
    got = _sha256(zip_path)
    if got != expected:
        raise SdkError(f"the {label} zip's SHA-256 is {got}, expected {expected}. It is not the file this plugin was "
                       f"checked against; not using it. If Automation Anywhere published a new SDK, update the pins in "
                       f"scripts/package_sdk.py.")
    tmp = Path(tempfile.mkdtemp(prefix=dest.name + ".", dir=dest.parent))
    try:
        with zipfile.ZipFile(zip_path) as zf:
            _safe_extract(zf, tmp)
        if dest.exists():
            shutil.rmtree(dest)
        tmp.rename(dest)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)
    return dest


def _sdk_ok(sdk: Path) -> bool:
    return all((sdk / rel).is_file() and _sha256(sdk / rel) == digest for rel, digest in [*JARS.items(), WRAPPER_JAR, *WRAPPER_SCRIPTS.items()])


def ensure_sdk(cache: Path | None = None, zip_path: Path | None = None, javadoc: bool = False,
               opener=urllib.request.urlopen) -> Path:
    """The folder holding the unpacked, verified SDK (downloaded the first time). Raises SdkError on any mismatch."""
    base = (cache or CACHE) / SDK_VERSION
    base.mkdir(parents=True, exist_ok=True)
    sdk = base / "sdk"
    if not _sdk_ok(sdk):
        with tempfile.TemporaryDirectory(dir=base) as td:
            z = Path(zip_path) if zip_path else Path(td) / "sdk.zip"
            if not zip_path:
                _download(SDK_ZIP_URL, z, opener)
            _install(z, SDK_ZIP_SHA256, sdk, "package SDK")
        if not _sdk_ok(sdk):
            raise SdkError(f"the package SDK in {sdk} is missing a file or a file's checksum is wrong")
    if javadoc and not (base / "javadoc" / "index.html").is_file():
        with tempfile.TemporaryDirectory(dir=base) as td:
            z = Path(td) / "javadoc.zip"
            _download(JAVADOC_ZIP_URL, z, opener)
            _install(z, JAVADOC_ZIP_SHA256, base / "javadoc", "SDK javadoc")
    return sdk


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="download (if needed) and verify the SDK, then print its folder")
    f.add_argument("--zip", type=Path, help="a copy of the SDK zip you downloaded yourself (still checksum-verified)")
    f.add_argument("--javadoc", action="store_true", help="also get the SDK javadoc")
    f.add_argument("--cache", type=Path, help=f"where to keep it (default {CACHE})")
    a = ap.parse_args(argv)
    sdk = ensure_sdk(a.cache, a.zip, a.javadoc)
    print(f"package SDK {SDK_VERSION}: {sdk}")
    print(f"  samples: {sdk / SAMPLES}  (read the matching one before writing an action)")
    if a.javadoc:
        print(f"  javadoc: {sdk.parent / 'javadoc' / 'index.html'}")


if __name__ == "__main__":
    main()
