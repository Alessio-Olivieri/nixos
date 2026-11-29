"""Passive, fail-closed check of the active host compositor."""
import os
from pathlib import Path
import re
import subprocess


def niri_service_properties(systemctl):
    """Unknown service state is never evidence that Niri is absent."""
    try:
        result = subprocess.run([
            systemctl, '--user', '--machine=1001@', 'show', 'niri.service',
            '--property=LoadState', '--property=ActiveState', '--property=MainPID',
            '--property=InvocationID',
        ], text=True, capture_output=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError('Cannot query the Niri service; no GPU changes') from error
    properties = {}
    for line in result.stdout.splitlines():
        if '=' not in line:
            raise RuntimeError('Malformed Niri service state; no GPU changes')
        key, value = line.split('=', 1)
        if key in properties:
            raise RuntimeError('Duplicate Niri service properties; no GPU changes')
        properties[key] = value
    try:
        pid = int(properties['MainPID'])
    except (KeyError, ValueError):
        raise RuntimeError('Niri reported an invalid service PID; no GPU changes') from None
    load, state = properties.get('LoadState'), properties.get('ActiveState')
    # A genuinely absent unit may make systemctl return nonzero. Accept only
    # its explicit, consistent not-found/inactive result, never an empty reply.
    if load == 'not-found' and state == 'inactive' and pid == 0:
        return properties
    if result.returncode or load != 'loaded':
        raise RuntimeError('Cannot establish the Niri service state; no GPU changes')
    # A completed/failed unit has no main process. The caller additionally scans
    # for surviving or untracked Niri processes before admitting GNOME, so a
    # previous Niri crash need not disable the established GNOME fallback.
    if state in {'inactive', 'failed'} and pid == 0:
        return properties
    if (state != 'active' or pid <= 0
            or not re.fullmatch('[0-9a-f]{32}', properties.get('InvocationID', ''))
            or set(properties['InvocationID']) == {'0'}):
        raise RuntimeError('Niri service is changing or incomplete; no GPU changes')
    return properties


def niri_pid(config):
    expected = config.get('required_niri')
    if not expected:
        return 0
    if not expected.startswith('/nix/store/') or not config.get('systemctl'):
        raise RuntimeError('Niri requires an explicitly pinned service binary; no GPU changes')
    return int(niri_service_properties(config['systemctl'])['MainPID'])


def verify_niri(config, pid, proc):
    expected = config['required_niri']
    entry = proc / str(pid)
    try:
        if entry.stat().st_uid != 1001 or os.readlink(entry / 'exe') != expected:
            raise RuntimeError('The Niri service is not running the configured Niri binary')
        environment = dict(item.split('=', 1) for item in (entry / 'environ').read_bytes().decode(
            errors='replace').split('\0') if '=' in item)
        config_path = environment.get('NIRI_CONFIG', '')
        required_config = config.get('required_niri_config')
        if (environment.get('XDG_CURRENT_DESKTOP') != 'niri'
                or environment.get('XDG_SESSION_TYPE') != 'wayland'
                or not config_path or not Path(config_path).is_file()):
            raise RuntimeError('The Niri service is not the configured local Wayland session')
        if not required_config or Path(config_path).resolve() != Path(required_config).resolve():
            raise RuntimeError('Niri is not running the exact reviewed configuration; start the configured session before Gaming')
        if 'include optional=true "~/.config/niri-trial/windows-gpu.kdl"' not in Path(config_path).read_text():
            raise RuntimeError('The active Niri config does not include the controlled GPU release file')
    except (KeyError, OSError, ValueError) as error:
        raise RuntimeError('Cannot verify the active Niri session; no GPU changes') from error
    return pid


def compositor_processes(config, proc):
    shells, niris = [], []
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid != 1001:
                continue
            comm = (entry / 'comm').read_text().strip()
            if comm not in {'gnome-shell', '.gnome-shell-wr', 'niri'}:
                continue
            executable = Path(os.readlink(entry / 'exe'))
            if executable.name == 'niri':
                niris.append(int(entry.name))
                continue
            if executable.name not in {'gnome-shell', '.gnome-shell-wrapped'}:
                continue
            mapped = {line.split()[-1] for line in (entry / 'maps').read_text().splitlines() if line.split()}
            shells.append((int(entry.name), config.get('required_mutter') in mapped))
        except (FileNotFoundError, ProcessLookupError):
            continue
        except PermissionError as error:
            raise RuntimeError('Cannot verify the active compositor; no GPU changes') from error
    return shells, niris


def verify(config, proc=Path('/proc')):
    niri = niri_pid(config)
    shells, niris = compositor_processes(config, proc)
    if niri:
        if shells or niris != [niri]:
            raise RuntimeError('Ambiguous GNOME/Niri sessions or untracked compositor; no GPU changes')
        if not config.get('niri_gaming_enabled', False):
            raise RuntimeError('Windows Gaming in Niri is disabled until its physical GPU handoff is qualified; use GNOME for Gaming or Windows Light.')
        return verify_niri(config, niri, proc)
    if niris:
        raise RuntimeError('Niri exists outside the verified active service; no GPU changes')
    expected = config.get('required_mutter')
    if not expected or not expected.startswith('/nix/store/'):
        raise RuntimeError('Gaming requires an explicitly pinned repaired compositor')
    if len(shells) != 1 or not shells[0][1]:
        raise RuntimeError('Gaming requires the exact repaired Mutter in the active GNOME session; rebuilding alone is insufficient. No GPU changes were made.')
    return shells[0][0]
