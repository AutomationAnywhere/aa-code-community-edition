#!/usr/bin/env python3
"""Upload / list / promote custom A360 packages through the Control Room API (wraps AAClient).

  python3 scripts/aa_package_api.py list Twilio
  python3 scripts/aa_package_api.py upload build/libs/Twilio-1.0.7.jar [--make-default]
  python3 scripts/aa_package_api.py default Twilio 1.0.6        # also rolls back

Uses the connection saved by onboarding (~/.aa-automation-builder/config.json); no secret is handled here.
"""
from __future__ import annotations
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.aa_client import AAClient  # noqa: E402


def main(argv=None, client=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("list"); s.add_argument("name")
    s = sub.add_parser("upload"); s.add_argument("jar"); s.add_argument("--make-default", action="store_true")
    s = sub.add_parser("default"); s.add_argument("name"); s.add_argument("version")
    a = ap.parse_args(argv)
    client = client or AAClient.from_config()
    if a.cmd == "list":
        for v in client.list_package_versions(a.name):
            print(f"{v['packageVersion']:<10} {v['status']:<9} id={v['id']} commands={v['commandCount']}")
    elif a.cmd == "upload":
        meta = client.upload_package(a.jar)
        print(f"uploaded: id={meta['id']} status={meta['status']} commands={meta['commandCount']}")
        if a.make_default:
            name = os.path.basename(a.jar).rsplit("-", 1)[0]
            client.set_default_package_version(name, meta["id"])
            print(f"{name} id={meta['id']} is now the default version")
    elif a.cmd == "default":
        match = [v for v in client.list_package_versions(a.name) if v.get("packageVersion") == a.version]
        if not match:
            raise SystemExit(f"{a.name} {a.version} not found")
        client.set_default_package_version(a.name, match[0]["id"])
        print(f"{a.name} {a.version} (id={match[0]['id']}) is now the default version")


if __name__ == "__main__":
    main()
