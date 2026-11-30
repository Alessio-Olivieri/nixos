#!/usr/bin/env python3
"""One-time merge of Obsidian appearance, with a managed dual-flavor snippet."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile

SNIPPET = 'unified-catppuccin'
MARKER = '.unified-catppuccin-appearance.json'


def is_running(proc=Path('/proc')):
    for process in proc.iterdir():
        if not process.name.isdecimal() or int(process.name) == os.getpid():
            continue
        try:
            if process.stat().st_uid != os.getuid():
                continue
            executable = Path(os.readlink(process / 'exe')).name.lower()
            name = (process / 'comm').read_text().strip().lower()
            argv = (process / 'cmdline').read_bytes().split(b'\0')
        except (OSError, ProcessLookupError):
            continue
        if ('obsidian' in executable or name == 'obsidian'
                or any(arg.endswith(b'.asar') and b'obsidian' in arg.lower() for arg in argv)):
            return True
    return False


def atomic_write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink():
        raise ValueError(f'Refusing to replace a symlinked {path.name}')
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as output:
            os.fchmod(output.fileno(), 0o600)
            output.write(payload)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def make_css(palettes):
    lines = ['/* Managed Catppuccin palette. Personal snippets remain enabled separately. */']
    for mode, flavor in [('light', 'latte'), ('dark', 'mocha')]:
        palette = palettes[flavor]
        # Pinned Catppuccin uses RGB triplets; inherit semantic hues individually.
        lines.append(f'body.theme-{mode}.theme-{mode} {{')
        for key, raw in sorted(palette.items()):
            value = raw.lstrip('#')
            if len(value) != 6 or any(ch not in '0123456789abcdefABCDEF' for ch in value):
                raise ValueError('Invalid Catppuccin palette')
            rgb = ', '.join(str(int(value[i:i + 2], 16)) for i in (0, 2, 4))
            lines.append(f'  --ctp-{key}: {rgb} !important;')
            lines.append(f'  --hex-{key}: #{value} !important;')
        lines.extend([
            '  --ctp-accent: var(--ctp-lavender) !important;',
            '  --color-accent: rgb(var(--ctp-lavender)) !important;',
            '  --color-accent-1: rgb(var(--ctp-lavender)) !important;',
            '  --color-accent-2: rgb(var(--ctp-lavender)) !important;',
            '  --interactive-accent: rgb(var(--ctp-lavender)) !important;',
            '  --interactive-accent-hover: rgb(var(--ctp-lavender)) !important;',
            '  --text-accent: rgb(var(--ctp-lavender)) !important;',
            '  --text-accent-hover: rgb(var(--ctp-lavender)) !important;',
            '}'])
    return ('\n'.join(lines) + '\n').encode()


def configure(folder: Path, palettes, running=is_running):
    if running():
        print('Obsidian appearance deferred: close Obsidian normally, then run obsidian-theme-setup.')
        return 'deferred'
    if folder.is_symlink():
        raise ValueError('Refusing a symlinked Obsidian configuration directory')
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    appearance = folder / 'appearance.json'
    marker = folder / MARKER
    old = appearance.read_bytes() if appearance.exists() else None
    snippet = folder / 'snippets' / (SNIPPET + '.css')
    css = make_css(palettes)
    if not marker.exists():
        data = json.loads(old) if old else {}
        if not isinstance(data, dict):
            raise ValueError('Obsidian appearance.json must be an object')
        snippets = data.get('enabledCssSnippets', [])
        if not isinstance(snippets, list) or any(not isinstance(s, str) for s in snippets):
            raise ValueError('Unexpected Obsidian enabledCssSnippets schema')
        merged = data.copy()
        merged['theme'] = 'system'
        merged['cssTheme'] = 'Catppuccin'
        # Remove the obsolete fixed-dark value introduced by the old module.
        merged.pop('baseColorScheme', None)
        merged['enabledCssSnippets'] = snippets + ([] if SNIPPET in snippets else [SNIPPET])
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        if old is not None:
            atomic_write(folder / ('appearance.before-unified-' + stamp + '.json'), old)
        if snippet.exists() and snippet.read_bytes() != css:
            atomic_write(folder / ('snippet.before-unified-' + stamp + '.css'), snippet.read_bytes())
        if running() or (appearance.read_bytes() if appearance.exists() else None) != old:
            raise ValueError('Obsidian appearance changed during preparation; retry after closing Obsidian')
        atomic_write(snippet, css)
        atomic_write(appearance, (json.dumps(merged, indent=2, ensure_ascii=False) + '\n').encode())
        atomic_write(marker, b'{"schema": 1}\n')
        print('Obsidian initial system appearance merged; other settings and snippets preserved.')
        return 'configured'
    # Do not reset any user preference after initial provisioning. Update only the
    # reserved generated snippet, and only while the application is closed.
    if not snippet.exists() or snippet.read_bytes() != css:
        if running():
            return 'deferred'
        atomic_write(snippet, css)
    print('Obsidian user appearance settings preserved; managed palette is current.')
    return 'preserved'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-idle', action='store_true')
    parser.add_argument('--config-dir', type=Path)
    parser.add_argument('--palettes', type=Path)
    args = parser.parse_args()
    if args.check_idle:
        if is_running():
            print('Obsidian configuration deferred while running; close it normally and activate again.')
            return 1
        return 0
    if args.config_dir is None or args.palettes is None:
        parser.error('--config-dir and --palettes are required')
    if os.geteuid() == 0:
        raise ValueError('Run Obsidian appearance setup as your desktop user, without sudo')
    configure(args.config_dir, json.loads(args.palettes.read_text()))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, OSError) as exc:
        print('Obsidian appearance unchanged: ' + (str(exc) if isinstance(exc, ValueError) else type(exc).__name__), file=sys.stderr)
        raise SystemExit(1)
