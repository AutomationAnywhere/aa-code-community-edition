#!/usr/bin/env python3
"""Scaffold a new Automation 360 custom package project (Gradle + AA SDK jars + a working Connect/Disconnect/GetItems example).

  python3 scripts/new_package.py Acme --out ~/GitHub/Acme-Package [--author "Your Name"]

Creates a project that builds with JDK 11 (`./gradlew clean build`), with the SDK jars in libs/ and a tested example
action. The SDK jars and the Gradle wrapper are not shipped with the plugin: the first run downloads Automation
Anywhere's SDK zip and checks its SHA-256 (scripts/package_sdk.py), then reuses it from ~/.aa-code-ce/package-sdk/.
Pass --sdk-zip to use a copy you downloaded yourself. Only build one when the user asked for it, or when no out-of-the-box package exists and the app will be
used again and again -- see skills/build/references/package-development.md.
"""
from __future__ import annotations
import argparse
import re
import shutil
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts import package_sdk  # noqa: E402

PLUGIN = Path(__file__).resolve().parent.parent
SDK = PLUGIN / "package-sdk"


def scaffold(name: str, out: Path, author: str = "", sdk: Path | None = None) -> Path:
    """`sdk` is the unpacked SDK folder; None fetches it (package_sdk.ensure_sdk)."""
    if not re.fullmatch(r"[A-Z][A-Za-z0-9]{1,30}", name):
        raise SystemExit("name must be CamelCase letters/digits, e.g. Acme or ServiceNow (it becomes the package name)")
    if name.lower() == "botcommand":
        raise SystemExit("'botcommand' clashes with the SDK's com.automationanywhere.botcommand.BotCommand interface")
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} already exists and is not empty")
    sdk = sdk or package_sdk.ensure_sdk()
    sub = {"__PKG__": name, "__pkg__": name.lower(), "__AUTHOR__": author or "Package author"}
    template = SDK / "template"
    for src in template.rglob("*"):
        if src.is_dir():
            continue
        rel = str(src.relative_to(template))
        for k, v in sub.items():
            rel = rel.replace(k, v)
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            text = src.read_text()
            for k, v in sub.items():
                text = text.replace(k, v)
            dest.write_text(text)
        except UnicodeDecodeError:
            shutil.copy2(src, dest)
        shutil.copymode(src, dest)
    wrapper = out / package_sdk.WRAPPER_JAR[0]
    wrapper.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(sdk / package_sdk.WRAPPER_JAR[0], wrapper)
    for rel in package_sdk.WRAPPER_SCRIPTS:
        shutil.copy2(sdk / rel, out / rel)
        (out / rel).chmod(0o755)          # the SDK zip does not keep the executable bit
    (out / "libs").mkdir(exist_ok=True)
    for rel in package_sdk.JARS:
        shutil.copy2(sdk / rel, out / "libs" / Path(rel).name)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name")
    ap.add_argument("--out", required=True)
    ap.add_argument("--author", default="")
    ap.add_argument("--sdk-zip", type=Path, help="a copy of the A360 package SDK zip you downloaded yourself (checksum-verified)")
    a = ap.parse_args(argv)
    sdk = package_sdk.ensure_sdk(zip_path=a.sdk_zip.expanduser() if a.sdk_zip else None)
    out = scaffold(a.name, Path(a.out).expanduser(), a.author, sdk)
    print(f"created {out}\nnext: cd {out} && JAVA_HOME=$(/usr/libexec/java_home -v 11) ./gradlew clean build")
    print(f"before writing each action, read the matching Automation Anywhere sample in {sdk / package_sdk.SAMPLES}"
          f" (commands/basic/types/<Type>TypeDemo.java for each input type; see package-development.md section 1c)")


if __name__ == "__main__":
    main()
