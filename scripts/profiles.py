"""Named Control Room profiles: list them, switch between them, name an existing single connection.

  python3 scripts/profiles.py list                 # saved nicknames, the active one marked
  python3 scripts/profiles.py use <nickname>       # every later command talks to that Control Room
  python3 scripts/profiles.py current              # the active nickname and its Control Room URL
  python3 scripts/profiles.py migrate <nickname>   # give the old single connection a nickname (run once)

To run ONE command against another profile without switching, set AA_PROFILE=<nickname> for that command.
Adding a profile is done by onboarding (it asks for a nickname). Secrets are never printed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import config as C  # noqa: E402


def _summary(name: str) -> dict:
    raw = C._read_raw(str(C.PROFILES_DIR / name / "config.json"))
    return {"nickname": name, "base_url": raw.get("base_url"), "username": raw.get("username")}


def main(argv=None) -> int:
    argv = list(argv if argv is not None else sys.argv[1:])
    cmd = argv[0] if argv else "list"
    try:
        if cmd == "list":
            active = C.active_profile_name()
            rows = [_summary(n) for n in C.list_profiles()]
            for r in rows:
                print(f"{'*' if r['nickname'] == active else ' '} {r['nickname']:<20} {r['username'] or '?'} @ {r['base_url'] or '?'}")
            if not rows:
                print("No named profiles yet." + (" An unnamed connection exists: run `profiles.py migrate <nickname>`." if (C.AA_HOME / "config.json").exists() else ""))
            print(json.dumps({"active": active, "profiles": rows}))
        elif cmd == "current":
            name = C.active_profile_name()
            print(json.dumps(_summary(name) if name else {"nickname": None}))
        elif cmd == "use" and len(argv) == 2:
            C.use_profile(argv[1])
            print(f"Now using '{argv[1]}': {_summary(argv[1])['base_url']}")
        elif cmd == "migrate" and len(argv) == 2:
            moved = C.migrate_flat_to_profile(argv[1])
            print(f"Moved {', '.join(moved)} into profile '{argv[1]}' and made it active." if moved else "Nothing to migrate.")
        else:
            print(__doc__)
            return 2
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
