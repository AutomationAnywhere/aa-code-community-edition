"""
_deps.py -- find the one third-party dependency (`requests`) even when it can't be pip-installed system-wide.

Modern Homebrew/Debian Pythons refuse `pip install` into the system interpreter (PEP 668, "externally-managed-environment").
`scripts/setup.py install-deps` therefore falls back to a private virtual environment at ~/.aa-automation-builder/venv, and
this module makes that environment's packages importable from any script without the user activating anything.
"""

from __future__ import annotations
import glob
import importlib
import os
import re
import sys
from pathlib import Path

VENV = Path.home() / ".aa-automation-builder" / "venv"


def _tag() -> str:
    return f"python{sys.version_info.major}.{sys.version_info.minor}"


def venv_site_packages(matching_only: bool = True) -> list:
    """The private venv's site-packages. By default only the one built for THIS interpreter's major.minor: packages
    installed for Python 3.12 (urllib3 2.x uses 3.10+ syntax) crash on import under 3.9, and vice versa."""
    dirs = glob.glob(str(VENV / "lib" / "python*" / "site-packages")) + glob.glob(str(VENV / "Lib" / "site-packages"))
    return [d for d in dirs if not matching_only or f"{os.sep}{_tag()}{os.sep}" in d or d.endswith(f"Lib{os.sep}site-packages")]


def venv_python_tag() -> str | None:
    """major.minor of the existing private venv (e.g. 'python3.12'), or None."""
    for d in venv_site_packages(matching_only=False):
        m = re.search(r"python(\d+\.\d+)", d)
        if m:
            return f"python{m.group(1)}"
    return None


def use_private_site_packages() -> bool:
    """Put the private venv's site-packages (for this interpreter) on sys.path. Returns True if anything was added."""
    added = False
    for p in venv_site_packages():
        if p not in sys.path:
            sys.path.append(p)
            added = True
    return added


def requests_available() -> bool:
    """True only if `import requests` actually WORKS -- not merely if a package directory exists. A requests/urllib3 built
    for another Python version is found by find_spec but raises on import, which used to make the doctor report OK."""
    try:
        import requests  # noqa: F401
        return True
    except ImportError:
        pass
    except Exception:  # e.g. TypeError from 3.10+ syntax under 3.9 in a mismatched venv
        return False
    if not use_private_site_packages():
        return False
    importlib.invalidate_caches()
    try:
        import requests  # noqa: F401
        return True
    except Exception:
        return False
