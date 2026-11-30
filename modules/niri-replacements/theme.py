#!/usr/bin/env python3
"""One runtime appearance authority for GNOME, Niri and application adapters.

Manual changes last until the next 07:00/20:00 boundary. No app is killed.
Known legacy CSS is backed up; unknown user files and unrelated keys survive.
"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time


MARKER = "/* Managed by precision-desktop-theme; custom CSS is never overwritten. */\n"
SETTINGS_MARKER = "# Managed by precision-desktop-theme\n"
NAMES = {"dark": "catppuccin-mocha-lavender-standard", "light": "catppuccin-latte-lavender-standard"}
CSS_RETIRED = ("/* unified-theme: legacy global theme import retired. */\n"
               "/* GTK selects the installed theme; Libadwaita uses its supported system appearance. */\n").encode()


def atomic_write(path, content, mode=0o600):
    path = Path(path)
    content = content.encode() if isinstance(content, str) else content
    if path.is_file() and not path.is_symlink() and path.read_bytes() == content:
        return
    if path.parent.is_symlink():
        raise RuntimeError(f"Refusing to replace a file in symlinked directory: {path.parent}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as output:
            output.write(content)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def backup(path, state):
    if not path.exists():
        return
    data = path.read_bytes()
    digest = hashlib.sha256(str(path).encode() + b"\0" + data).hexdigest()[:24]
    target = state / f"{path.parent.name}-{path.name}-{digest}.bak"
    if not target.exists():
        atomic_write(target, data)


def settings_text(mode):
    return f"[Settings]\ngtk-theme-name={NAMES[mode]}\ngtk-application-prefer-dark-theme={int(mode == 'dark')}\n"


def is_managed_css(data):
    if data == CSS_RETIRED:
        return True
    if re.fullmatch(re.escape(MARKER.encode()) + rb'@import url\("file:///[^"\n]+"\);\n', data):
        return True
    block = rb'@media \(prefers-color-scheme: %s\) \{\n  @import url\("file:///[^"\n]+"\);\n\}\n'
    match = re.fullmatch(re.escape(MARKER.encode())
                         + rb'/\* GTK4 automatic appearance; sha256=([0-9a-f]{64}) \*/\n'
                         + rb'(' + block % b'light' + block % b'dark' + rb')', data)
    return match is not None and hashlib.sha256(match[2]).hexdigest().encode() == match[1]


def replace_known(path, contents, known, state, owned=lambda data: False):
    if path.parent.is_symlink():
        return False
    exists = path.exists() or path.is_symlink()
    if exists and not path.is_file():
        return False
    previous = path.read_bytes() if exists else None
    if previous == contents:
        return True
    if previous is not None and previous not in known and not owned(previous):
        return False
    if previous is not None:
        backup(path, state)
    atomic_write(path, contents)
    return True


def edit_ini(path, section, changes, state):
    """Change only named INI keys, preserving all other lines and comments."""
    if path.is_symlink() or path.parent.is_symlink():
        return False
    original = path.read_text() if path.exists() else ""
    lines = original.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if line.strip() == f"[{section}]"), None)
    if start is None:
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        lines.extend([f"\n[{section}]\n"] + [f"{key}={value}\n" for key, value in changes.items()])
    else:
        end = next((i for i in range(start + 1, len(lines)) if re.match(r"\s*\[", lines[i])), len(lines))
        pending = dict(changes)
        for i in range(start + 1, end):
            match = re.match(r"\s*([^=;#]+?)\s*=", lines[i])
            if match and match[1].strip() in changes:
                key = match[1].strip()
                lines[i] = f"{key}={changes[key]}\n"
                pending.pop(key, None)
        lines[end:end] = [f"{key}={value}\n" for key, value in pending.items()]
    result = "".join(lines)
    if result != original:
        backup(path, state)
        atomic_write(path, result)
    return True


def edit_plain(path, key, value, state):
    if path.is_symlink() or path.parent.is_symlink():
        return False
    original = path.read_text() if path.exists() else ""
    expression = re.compile(rf"(?m)^\s*{re.escape(key)}\s*=.*$")
    result, count = expression.subn(lambda _: f"{key} = {value}", original)
    if not count:
        result = original.rstrip("\n") + ("\n" if original else "") + f"{key} = {value}\n"
    if result != original:
        backup(path, state)
        atomic_write(path, result)
    return True


def apply_files(mode, roots, config_root, state_root):
    """Retire only recognizable legacy global overrides, then select toolkit defaults."""
    skipped = []
    for version in ("gtk-3.0", "gtk-4.0"):
        for filename in ("gtk.css", "gtk-dark.css"):
            path = config_root / version / filename
            if not path.exists() and not path.is_symlink():
                continue
            known = [source.read_bytes() for root in roots.values()
                     if (source := root / version / filename).is_file()]
            if not replace_known(path, CSS_RETIRED, known, state_root, is_managed_css):
                skipped.append(str(path))
        if not edit_ini(config_root / version / "settings.ini", "Settings", {
            "gtk-theme-name": NAMES[mode],
            "gtk-application-prefer-dark-theme": str(int(mode == "dark")),
            "gtk-icon-theme-name": "Papirus-Dark" if mode == "dark" else "Papirus",
        }, state_root):
            skipped.append(str(config_root / version / "settings.ini"))
    return skipped


def schedule(now, light_hour=7, dark_hour=20):
    light = light_hour <= now.hour < dark_hour if light_hour < dark_hour else not dark_hour <= now.hour < light_hour
    transitions = []
    for days in (0, 1):
        day = now.date() + dt.timedelta(days=days)
        for hour in (light_hour, dark_hour):
            candidate = dt.datetime.combine(day, dt.time(hour))
            if candidate > now:
                transitions.append(candidate.timestamp())
    return ("light" if light else "dark"), min(transitions)


def decide(command, state, now):
    planned, next_boundary = schedule(now)
    current = state.get("mode", planned)
    if current not in NAMES:
        current = planned
    if command in ("light", "dark", "toggle"):
        mode = ("light" if current == "dark" else "dark") if command == "toggle" else command
        return mode, next_boundary
    if command != "reset" and float(state.get("manual_until", 0)) > now.timestamp():
        return current, state["manual_until"]
    return planned, 0


def optional_command(*args):
    try:
        result = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    return result if result.returncode == 0 else None


def get_desktop_mode():
    result = optional_command("gsettings", "get", "org.gnome.desktop.interface", "color-scheme")
    if result is None:
        return None
    return "dark" if "prefer-dark" in result.stdout else "light"


def apply_desktop(mode):
    failed = []
    for key, value in (("gtk-theme", NAMES[mode]),
                       ("color-scheme", "prefer-dark" if mode == "dark" else "prefer-light"),
                       ("icon-theme", "Papirus-Dark" if mode == "dark" else "Papirus"),
                       ("accent-color", "purple")):
        if optional_command("gsettings", "set", "org.gnome.desktop.interface", key, value) is None:
            failed.append(f"gsettings:{key}")
    optional_command("gsettings", "set", "org.gnome.Console", "theme", "auto")
    return failed


def runtime_files(mode, assets, config_root, state_root, home):
    source = assets / mode
    managed = config_root / "unified-theme"
    for name in ("starship.toml", "shell.sh", "tmux.conf", "palette.json"):
        atomic_write(managed / name, (source / name).read_bytes())
    atomic_write(config_root / "zellij/themes/unified-catppuccin.kdl", (source / "zellij.kdl").read_bytes())
    skipped = []
    gtk2 = home / ".gtkrc-2.0"
    if not gtk2.is_symlink():
        original = gtk2.read_text() if gtk2.exists() else ""
        start, end = "# BEGIN unified-theme GTK2", "# END unified-theme GTK2"
        block = f'{start}\ninclude "{source / "gtk2.rc"}"\n{end}\n'
        pattern = re.compile(rf"(?ms)^{re.escape(start)}\n.*?^{re.escape(end)}\n?")
        updated, count = pattern.subn(lambda _: block, original)
        if not count:
            updated = original.rstrip("\n") + ("\n" if original else "") + block
        if updated != original:
            backup(gtk2, state_root / "backups")
            atomic_write(gtk2, updated)
    else:
        skipped.append("GTK2 user rc symlink preserved")
    for qt in ("qt5ct", "qt6ct"):
        if not edit_ini(config_root / qt / f"{qt}.conf", "Appearance", {
            "style": "Fusion", "custom_palette": "true",
            "color_scheme_path": str(source / "qtct.conf"),
            "icon_theme": "Papirus-Dark" if mode == "dark" else "Papirus",
        }, state_root / "backups"):
            skipped.append(qt)
    atomic_write(config_root / "btop/themes/unified.theme", (source / "btop.theme").read_bytes())
    if not edit_plain(config_root / "btop/btop.conf", "color_theme", '"unified"', state_root / "backups"):
        skipped.append("btop")
    if not edit_plain(config_root / "ghostty/config", "theme",
                      "light:Unified-Catppuccin-Latte,dark:Unified-Catppuccin-Mocha", state_root / "backups"):
        skipped.append("ghostty")
    tmux = home / ".tmux.conf"
    include = f'source-file "{managed / "tmux.conf"}"'
    if not tmux.is_symlink() and not tmux.parent.is_symlink():
        original = tmux.read_text() if tmux.exists() else ""
        if include not in original.splitlines():
            backup(tmux, state_root / "backups")
            atomic_write(tmux, original.rstrip("\n") + "\n# Unified appearance only\n" + include + "\n")
    else:
        skipped.append("tmux config include; symlink preserved")
    if optional_command("tmux", "list-sessions") is not None:
        optional_command("tmux", "source-file", str(managed / "tmux.conf"))
    return skipped


def run_hooks(mode, config_root, assets, state_root):
    errors = []
    hook_dir = config_root / "unified-theme/hooks.d"
    if hook_dir.is_dir():
        env = dict(os.environ, UNIFIED_THEME_PALETTE=str(assets / mode / "palette.json"),
                   UNIFIED_THEME_STATE_DIR=str(state_root))
        for hook in sorted(hook_dir.iterdir()):
            if hook.is_file() and os.access(hook, os.X_OK):
                try:
                    result = subprocess.run([str(hook), mode], env=env, timeout=20, check=False)
                    if result.returncode:
                        errors.append("hook:" + hook.name)
                except (OSError, subprocess.TimeoutExpired):
                    errors.append("hook:" + hook.name)
    return errors


def load_state(path):
    try:
        result = json.loads(path.read_text())
        return result if isinstance(result, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def apply(command, settings, home, config_root, state_root, force=False, desktop=True):
    state_root.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (state_root / "lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        previous = load_state(state_root / "state.json")
        mode, manual_until = decide(command, previous, dt.datetime.now())
        if not force and mode == previous.get("mode") and manual_until == previous.get("manual_until"):
            return previous
        roots = {key: Path(value) for key, value in settings["gtkRoots"].items()}
        assets = Path(settings["assets"])
        skipped = apply_files(mode, roots, config_root, state_root / "backups")
        skipped += runtime_files(mode, assets, config_root, state_root, home)
        errors = apply_desktop(mode) if desktop else []
        errors += run_hooks(mode, config_root, assets, state_root)
        state = {"version": 1, "mode": mode, "flavor": "mocha" if mode == "dark" else "latte",
                 "accent": "lavender", "manual_until": manual_until,
                 "updated_at": dt.datetime.now().astimezone().isoformat(),
                 "preserved_custom_files": skipped, "adapter_errors": errors}
        atomic_write(state_root / "state.json", json.dumps(state, indent=2) + "\n")
        atomic_write(state_root / "mode", mode + "\n")
        if skipped:
            print("switch-theme: preserved custom configuration: " + ", ".join(skipped), file=sys.stderr)
        if errors:
            print("switch-theme: adapters needing attention: " + ", ".join(errors), file=sys.stderr)
        return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["light", "dark", "toggle", "auto", "reset", "watch", "status", "init"])
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Run as the desktop user, without sudo")
    home = Path.home()
    config_root = Path(os.environ.get("XDG_CONFIG_HOME", str(home / ".config")))
    state_root = Path(os.environ.get("XDG_STATE_HOME", str(home / ".local/state"))) / "unified-theme"
    if args.command == "status":
        print(json.dumps(load_state(state_root / "state.json"), indent=2))
        return 0
    settings = json.loads(Path(os.environ["UNIFIED_THEME_MANIFEST"]).read_text())
    if args.command != "watch":
        state = apply(args.command, settings, home, config_root, state_root, force=True,
                      desktop=args.command != "init")
        print(f"{state['mode']}: Catppuccin {state['flavor'].title()} / Lavender")
        return 0
    apply("auto", settings, home, config_root, state_root, force=True)
    previous_wall = time.time()
    while True:
        time.sleep(15)
        now = time.time()
        resumed = now - previous_wall > 30 or now < previous_wall
        previous_wall = now
        state = load_state(state_root / "state.json")
        actual = get_desktop_mode()
        planned, until = decide("auto", state, dt.datetime.now())
        if planned != state.get("mode") or until != state.get("manual_until") or resumed:
            apply("auto", settings, home, config_root, state_root, force=resumed)
        elif actual is not None and actual != state.get("mode"):
            apply(actual, settings, home, config_root, state_root)
        elif state.get("adapter_errors"):
            apply("auto", settings, home, config_root, state_root, force=True)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, KeyError, ValueError, RuntimeError) as error:
        print(f"switch-theme: {error}", file=sys.stderr)
        raise SystemExit(1)
