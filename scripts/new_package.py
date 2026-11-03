#!/usr/bin/env python3
"""Scaffold a new Automation 360 custom package project (Gradle + AA SDK jars + a working Connect/Disconnect/GetItems example).

  python3 scripts/new_package.py Acme --out ~/GitHub/Acme-Package [--author "Your Name"]

Creates a project that builds with JDK 11 (`./gradlew clean build`), with the SDK jars already in libs/ and a tested
example action. Only build one when the user asked for it, or when no out-of-the-box package exists and the app will be
used again and again -- see skills/build/references/package-development.md.
"""
from __future__ import annotations
import argparse
import re
import shutil
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
SDK = PLUGIN / "package-sdk"


def scaffold(name: str, out: Path, author: str = "") -> Path:
    if not re.fullmatch(r"[A-Z][A-Za-z0-9]{1,30}", name):
        raise SystemExit("name must be CamelCase letters/digits, e.g. Acme or ServiceNow (it becomes the package name)")
    if name.lower() == "botcommand":
        raise SystemExit("'botcommand' clashes with the SDK's com.automationanywhere.botcommand.BotCommand interface")
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} already exists and is not empty")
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
        except UnicodeDecodeError:  # the gradle wrapper jar
            shutil.copy2(src, dest)
        shutil.copymode(src, dest)
    (out / "libs").mkdir(exist_ok=True)
    for jar in (SDK / "libs").glob("*.jar"):
        shutil.copy2(jar, out / "libs" / jar.name)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name")
    ap.add_argument("--out", required=True)
    ap.add_argument("--author", default="")
    a = ap.parse_args(argv)
    out = scaffold(a.name, Path(a.out).expanduser(), a.author)
    print(f"created {out}\nnext: cd {out} && JAVA_HOME=$(/usr/libexec/java_home -v 11) ./gradlew clean build")


if __name__ == "__main__":
    main()
