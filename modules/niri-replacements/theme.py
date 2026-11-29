#!/usr/bin/env python3
"""Apply the shared GTK theme without destroying custom CSS or killing apps."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


MARKER = "/* Managed by precision-desktop-theme; custom CSS is never overwritten. */\n"
SETTINGS_MARKER = "# Managed by precision-desktop-theme\n"
NAMES = {"dark": "catppuccin-mocha-lavender-standard", "light": "catppuccin-latte-lavender-standard"}


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def settings_text(mode):
    return f"[Settings]\ngtk-theme-name={NAMES[mode]}\ngtk-application-prefer-dark-theme={int(mode == 'dark')}\n"


def is_managed_css(data):
    # Retain migration from the original single-import format.
    if re.fullmatch(
        re.escape(MARKER.encode()) + rb'@import url\("file:///[^"\n]+"\);\n', data,
    ) is not None:
        return True
    # Recognize only our exact dual-scheme layout with its original contents.
    # The checksum also protects edits to import URLs or media conditions.
    block = rb'@media \(prefers-color-scheme: %s\) \{\n  @import url\("file:///[^"\n]+"\);\n\}\n'
    match = re.fullmatch(
        re.escape(MARKER.encode())
        + rb'/\* GTK4 automatic appearance; sha256=([0-9a-f]{64}) \*/\n'
        + rb'(' + block % b'light' + block % b'dark' + rb')', data,
    )
    return match is not None and hashlib.sha256(match[2]).hexdigest().encode() == match[1]


def gtk4_css(roots):
    """Keep both schemes in the bytes cached by a running GTK4 provider."""
    body = ""
    for mode in ("light", "dark"):
        source = roots[mode] / "gtk-4.0/gtk.css"
        if not source.is_file():
            raise RuntimeError(f"The pinned {mode} theme is missing gtk-4.0/gtk.css")
        body += (f"@media (prefers-color-scheme: {mode}) {{\n"
                 f'  @import url("{source.as_uri()}");\n'
                 "}\n")
    digest = hashlib.sha256(body.encode()).hexdigest()
    return (MARKER + f"/* GTK4 automatic appearance; sha256={digest} */\n" + body).encode()


def replace_known(path, contents, known, state, owned=lambda data: False):
    """Replace absent/known generated files only; keep one backup per old content."""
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
    path.parent.mkdir(parents=True, exist_ok=True)
    if previous is not None and not owned(previous):
        state.mkdir(mode=0o700, parents=True, exist_ok=True)
        digest = hashlib.sha256(previous).hexdigest()[:16]
        backup = state / f"{path.parent.name}-{path.name}-{digest}.bak"
        try:
            fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "wb") as output:
                output.write(previous)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(contents)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return True


def apply_files(mode, roots, config_root, state_root):
    skipped = []
    automatic_gtk4 = gtk4_css(roots)
    for version in ("gtk-3.0", "gtk-4.0"):
        for filename in ("gtk.css", "gtk-dark.css"):
            sources = [root / version / filename for root in roots.values()]
            known = [source.read_bytes() for source in sources if source.is_file()]
            if version == "gtk-4.0":
                # GTK4 re-evaluates the cached stylesheet on scheme changes;
                # replacing a static import on disk cannot update those bytes.
                # Both user files select the ordinary CSS for each variant.
                data = automatic_gtk4
            else:
                selected = roots[mode] / version / filename
                if not selected.is_file():
                    raise RuntimeError(f"The pinned theme is missing {version}/{filename}")
                data = (MARKER + f'@import url("{selected.as_uri()}");\n').encode()
            path = config_root / version / filename
            if not replace_known(path, data, known, state_root, is_managed_css):
                skipped.append(str(path))
    # The previous GNOME script wrote these two exact GTK3 settings files.
    # Unknown settings.ini contents (including Home Manager customizations) stay intact.
    known_settings = [settings_text(value).encode() for value in NAMES]
    generated_settings = [(SETTINGS_MARKER + settings_text(value)).encode() for value in NAMES]
    path = config_root / "gtk-3.0/settings.ini"
    if not replace_known(path, (SETTINGS_MARKER + settings_text(mode)).encode(),
                         known_settings, state_root, lambda value: value in generated_settings):
        skipped.append(str(path))
    return skipped


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in {"dark", "light", "toggle"}:
        print("Usage: switch-theme dark|light|toggle", file=sys.stderr)
        return 2
    mode = sys.argv[1]
    if mode == "toggle":
        current = run("gsettings", "get", "org.gnome.desktop.interface", "color-scheme", text=True, stdout=subprocess.PIPE)
        mode = "light" if "prefer-dark" in current.stdout else "dark"
    roots = {
        "dark": Path(os.environ["PRECISION_THEME_MOCHA_ROOT"]),
        "light": Path(os.environ["PRECISION_THEME_LATTE_ROOT"]),
    }
    home = Path.home()
    config_root = Path(os.environ.get("XDG_CONFIG_HOME", str(home / ".config")))
    state_root = Path(os.environ.get("XDG_STATE_HOME", str(home / ".local/state"))) / "precision-desktop-theme/backups"
    skipped = apply_files(mode, roots, config_root, state_root)
    for key, value in (("gtk-theme", NAMES[mode]),
                       ("color-scheme", "prefer-dark" if mode == "dark" else "default"),
                       ("icon-theme", "Papirus-Dark")):
        run("gsettings", "set", "org.gnome.desktop.interface", key, value)
    if skipped:
        print("Preserved custom theme files: " + ", ".join(skipped), file=sys.stderr)
        subprocess.run(["notify-send", "Theme changed", "Your custom GTK files were preserved; they can override the selected theme."], check=False)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, KeyError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"switch-theme: {error}", file=sys.stderr)
        raise SystemExit(1)
