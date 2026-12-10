"""The plugin must stay installable everywhere it is distributed:

* Anthropic's plugin directory: at most 512 files, every non-image file under 256 KiB, no binaries such as .jar/.zip
  (they are held for manual review and make the security scan report findings it "couldn't confirm"), names valid on
  Windows and macOS.
* claude.ai organization plugin upload: no path more than 12 folders deep inside the zip. scripts/package_release.py adds
  one top folder, so the repo itself stays at 10 or fewer, which leaves a folder to spare.
* Windows: the install lands under C:\\Users\\<name>\\.claude\\plugins\\cache\\<marketplace>\\<plugin>\\<version>\\ (about 90
  characters), and the classic path limit is 260, so repo paths stay at or under 120 characters.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
IMAGE_OR_FONT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".woff", ".woff2", ".ttf", ".otf"}
BINARY = {".jar", ".zip", ".class", ".exe", ".dll", ".so", ".dylib", ".bin", ".ico", ".pdf", ".whl", ".gz", ".tgz", ".7z"}
WINDOWS_DEVICE_NAMES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def _tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    if out.returncode != 0:
        pytest.skip("not a git checkout")
    return [p for p in out.stdout.splitlines() if (ROOT / p).is_file()]


def test_at_most_512_files():
    assert len(_tracked()) <= 512


def test_non_image_files_are_under_256_kib():
    big = [p for p in _tracked() if Path(p).suffix.lower() not in IMAGE_OR_FONT and (ROOT / p).stat().st_size >= 256 * 1024]
    assert big == []


def test_no_binary_files():
    assert [p for p in _tracked() if Path(p).suffix.lower() in BINARY] == []


def test_folder_depth_fits_the_claude_ai_upload_limit():
    assert [p for p in _tracked() if p.count("/") > 10] == []


def test_paths_are_short_enough_for_windows():
    assert [p for p in _tracked() if len(p) > 120] == []


def test_names_are_valid_on_windows_and_macos():
    bad, seen = [], {}
    for p in _tracked():
        for part in p.split("/"):
            if ":" in part or part.endswith((".", " ")) or part.split(".")[0].lower() in WINDOWS_DEVICE_NAMES:
                bad.append(p)
        prev = seen.setdefault(p.lower(), p)
        if prev != p:
            bad.append(f"{prev} vs {p}")
    assert bad == []


def test_no_macos_junk_tracked():
    assert [p for p in _tracked() if Path(p).name in {".DS_Store", "Thumbs.db", "desktop.ini"} or "__MACOSX" in p] == []
