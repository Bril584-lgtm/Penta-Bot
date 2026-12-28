"""Shared location for persistent state files.

Where state lives, in order:
1. STATE_DIR, if set explicitly.
2. RAILWAY_VOLUME_MOUNT_PATH, which Railway sets by itself once a volume is
   attached to the service, so attaching one is the only setup needed.
3. The code directory. Fine locally, but wiped on every Railway deploy.
"""

import json
import os
import time

STATE_DIR = (os.getenv("STATE_DIR")
             or os.getenv("RAILWAY_VOLUME_MOUNT_PATH")
             or os.path.dirname(os.path.abspath(__file__)))
os.makedirs(STATE_DIR, exist_ok=True)

print(f"[state] saving bot data in {STATE_DIR}")
if os.getenv("RAILWAY_ENVIRONMENT_NAME") and not (
        os.getenv("STATE_DIR") or os.getenv("RAILWAY_VOLUME_MOUNT_PATH")):
    print("[state] WARNING: no Railway volume attached - MMR and settings "
          "will be wiped on the next deploy")


def state_file(name: str) -> str:
    return os.path.join(STATE_DIR, name)


def save_json(path: str, data) -> None:
    """Write JSON so a crash or redeploy mid-write can't leave a broken file."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def set_aside(path: str) -> str:
    """Move an unreadable state file out of the way instead of overwriting it."""
    kept = f"{path}.unreadable-{int(time.time())}"
    os.replace(path, kept)
    return kept
