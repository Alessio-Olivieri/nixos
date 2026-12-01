#!/usr/bin/env python3
"""Install only generated appearance files, then ask Mako to reload in place."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def install(sources, destination):
    destination.mkdir(parents=True, exist_ok=True, mode=0o700)
    changed = False
    for name, source in sources.items():
        if name not in {"appearance.kdl", "waybar.css", "fuzzel.ini", "mako.conf", "swaylock.conf"}:
            raise ValueError("unexpected appearance file")
        data = Path(source).read_bytes()
        target = destination / name
        if target.is_symlink():
            raise RuntimeError(f"Refusing a custom symlink: {target.name}")
        if target.exists():
            old = target.read_bytes()
            if old == data:
                continue
            if b"Managed by unified-theme" not in old.split(b"\n", 1)[0]:
                raise RuntimeError(f"Preserving custom appearance file: {target.name}")
        fd, temporary = tempfile.mkstemp(prefix=".appearance-", dir=destination)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
            os.replace(temporary, target)
        finally:
            Path(temporary).unlink(missing_ok=True)
        changed = True
    return changed


def main():
    mode, manifest = sys.argv[1:]
    if mode not in {"dark", "light"}:
        raise ValueError("expected light or dark")
    config = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))
    install(json.loads(Path(manifest).read_text())[mode], config / "unified-theme/niri")
    # Niri watches its include; Waybar watches its CSS. A locker already running
    # is never replaced, stopped or signalled; the next lock uses the new colors.
    # Retry a previously failed reload even when the on-disk bytes are current.
    if os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        active = subprocess.run(["systemctl", "--user", "is-active", "--quiet",
                                 "niri-trial-notifications.service"], check=False)
        if active.returncode == 0:
            subprocess.run(["makoctl", "reload"], check=True, timeout=8)


if __name__ == "__main__":
    main()
