"""Reversible Niri GPU release through a watched, controller-owned include."""
import json
import os
from pathlib import Path
import runpy
import socket
import struct
import subprocess
import tempfile
import time

NIRI = "@niri@"
NIRI_CONFIG = "@niri_config@"
SYSTEMCTL = "@systemctl@"
GUARD = runpy.run_path(str(Path(__file__).with_name("compositor_guard.py")))
RUNTIME_INCLUDE = Path("/home/lexyo/.config/niri-trial/windows-gpu.kdl")
INCLUDE_TEXT = 'include optional=true "~/.config/niri-trial/windows-gpu.kdl"'
BYPATH_RENDER_NODE = "/dev/dri/by-path/pci-0000:01:00.0-render"
EMPTY = "// Managed by precision-windows; empty while Linux owns the NVIDIA GPU.\n"
IGNORED = EMPTY + f'debug {{\n    ignore-drm-device "{BYPATH_RENDER_NODE}"\n}}\n'


def service_properties():
    return GUARD["niri_service_properties"](SYSTEMCTL)


def active():
    properties = service_properties()
    return properties["ActiveState"] == "active"


def process_identity(pid, proc=Path("/proc")):
    try:
        pid = int(pid)
        properties = service_properties()
        if properties["ActiveState"] != "active" or int(properties["MainPID"]) != pid:
            raise RuntimeError("The Niri service changed during the operation")
        expected = {"required_niri": NIRI, "required_niri_config": NIRI_CONFIG}
        GUARD["verify_niri"](expected, pid, proc)
        shells, niris = GUARD["compositor_processes"](expected, proc)
        if shells or niris != [pid]:
            raise RuntimeError("Ambiguous GNOME/Niri sessions; refusing display changes")
        entry = proc / str(pid)
        start = (entry / "stat").read_text().rsplit(")", 1)[1].split()[19]
        environment = dict(item.split("=", 1) for item in (entry / "environ").read_bytes().decode(
            errors="replace").split("\0") if "=" in item)
        ipc = os.environ.get("NIRI_SOCKET", "")
        if not ipc or not Path(ipc).is_absolute():
            raise RuntimeError("The Niri IPC socket is missing; start Gaming from the configured Niri session")
        return {
            "bootId": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
            "startTime": start,
            "niriPid": pid,
            "niriConfig": environment["NIRI_CONFIG"],
            "niriInvocation": properties["InvocationID"],
            "niriSocket": ipc,
        }
    except (KeyError, OSError, ValueError, IndexError) as error:
        raise RuntimeError("Cannot verify the active Niri session") from error


def outputs(identity):
    environment = os.environ.copy()
    ipc = identity["niriSocket"]
    # Niri IPC uses NIRI_SOCKET, not WAYLAND_DISPLAY. Reject a stale socket or
    # another session instead of accepting its outputs as those of this PID.
    with socket.socket(socket.AF_UNIX) as connection:
        connection.settimeout(8)
        connection.connect(ipc)
        pid, uid, _ = struct.unpack("3i", connection.getsockopt(
            socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
        if pid != identity["niriPid"] or uid != 1001:
            raise RuntimeError("Niri IPC belongs to a different process or user")
    environment["NIRI_SOCKET"] = ipc
    result = subprocess.run([NIRI, "msg", "-j", "outputs"], text=True, capture_output=True,
                            timeout=8, env=environment)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Cannot read Niri outputs")
    value = json.loads(result.stdout)
    internal = {path.name.split("-", 1)[1] for path in
                Path("/sys/bus/pci/devices/0000:00:02.0").glob("drm/card*/card*-eDP-*")}
    if not isinstance(value, dict) or not any(
            name in internal and isinstance(output, dict)
            and output.get("current_mode") is not None and output.get("logical")
            for name, output in value.items()):
        raise RuntimeError("The Intel internal panel must remain available during NVIDIA handoff")
    return value


def nvidia_outputs(sys=Path("/sys/bus/pci/devices/0000:01:00.0")):
    return sorted({path.name.split("-", 1)[1]
                   for path in sys.glob("drm/card*/card*-HDMI-A-*")
                   if (path / "status").is_file()
                   and (path / "status").read_text().strip() == "connected"})


def read_runtime():
    try:
        content = RUNTIME_INCLUDE.read_text()
    except FileNotFoundError:
        return EMPTY
    if content not in {"", EMPTY, IGNORED}:
        raise RuntimeError("Refusing to overwrite an unknown Niri GPU include")
    return content or EMPTY


def write_runtime(content):
    if content not in {EMPTY, IGNORED}:
        raise RuntimeError("Refusing unknown Niri GPU include content")
    RUNTIME_INCLUDE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = RUNTIME_INCLUDE.with_name(f".{RUNTIME_INCLUDE.name}.{os.getpid()}")
    try:
        temporary.write_text(content)
        temporary.chmod(0o600)
        temporary.replace(RUNTIME_INCLUDE)
    finally:
        temporary.unlink(missing_ok=True)


def same_session(left, right):
    return all(left.get(key) and left.get(key) == right.get(key)
               for key in ("bootId", "startTime", "niriPid", "niriInvocation", "niriConfig", "niriSocket"))


def validate_runtime(content, identity):
    """Parse the complete candidate before replacing the watched include."""
    source = Path(identity["niriConfig"]).read_text()
    if source.count(INCLUDE_TEXT) != 1 or content not in {EMPTY, IGNORED}:
        raise RuntimeError("Cannot construct the reviewed Niri GPU configuration")
    RUNTIME_INCLUDE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Niri merges sections across included files but rejects duplicate singleton
    # nodes within one file. Preserve the GPU file boundary rather than inlining
    # its debug block beside the root's Intel render-drm-device block. The pinned
    # generated root's other includes are absolute store paths; their nested
    # relative includes keep resolving from those original files.
    with tempfile.NamedTemporaryFile(mode="w", suffix=".kdl", dir=RUNTIME_INCLUDE.parent) as candidate:
        candidate.write(content)
        candidate.flush()
        with tempfile.NamedTemporaryFile(mode="w", suffix=".kdl", dir=RUNTIME_INCLUDE.parent) as temporary:
            replacement = "include " + json.dumps(candidate.name, ensure_ascii=False)
            temporary.write(source.replace(INCLUDE_TEXT, replacement))
            temporary.flush()
            result = subprocess.run([NIRI, "validate", "--config", temporary.name],
                                    text=True, capture_output=True, timeout=8)
    if result.returncode:
        raise RuntimeError("Niri rejected the GPU configuration: " + result.stderr.strip())


def snapshot(require_empty=True):
    properties = service_properties()
    if properties.get("ActiveState") != "active":
        raise RuntimeError("Gaming requires the configured Niri session")
    identity = process_identity(properties.get("MainPID", "0"))
    runtime = read_runtime()
    if require_empty and runtime == IGNORED:
        raise RuntimeError("A previous Niri GPU release has not been restored")
    current_outputs = outputs(identity=identity)
    value = {
        "backend": "niri",
        **identity,
        "shellPid": identity["niriPid"],
        "displayOwner": "niri.service",
        "displayBusId": ":".join((identity["bootId"], identity["startTime"], identity["niriInvocation"])),
        "outputs": current_outputs,
        "nvidiaOutputs": nvidia_outputs(),
        "runtimeOriginal": runtime,
        "layoutDetached": False,
    }
    return value


def detach(original):
    current = snapshot()
    if not same_session(original, current) or original.get("outputs") != current.get("outputs"):
        raise RuntimeError("Niri changed after the preflight snapshot; refusing NVIDIA handoff")
    if not Path(BYPATH_RENDER_NODE).exists():
        raise RuntimeError("The pinned NVIDIA render node is unavailable")
    validate_runtime(IGNORED, current)
    write_runtime(IGNORED)
    print(json.dumps({"changed": True}))


def unplugged_nvidia_outputs(sys=Path("/sys/bus/pci/devices/0000:01:00.0")):
    try:
        return {
            path.name.split("-", 1)[1]
            for path in sys.glob("drm/card*/card*-HDMI-A-*")
            if (path / "status").read_text().strip() == "disconnected"
        }
    except OSError:
        return set()


def outputs_match(original, current):
    if {name: value for name, value in original["outputs"].items()
            if name not in original.get("nvidiaOutputs", [])} != {
            name: value for name, value in current.items()
            if name not in original.get("nvidiaOutputs", [])}:
        return False
    expected = original.get("nvidiaOutputs", [])
    missing = set(expected) - set(current)
    if missing:
        if not missing.issubset(unplugged_nvidia_outputs()):
            return False
    return all(current.get(name) == original["outputs"][name] for name in expected if name in current)


def restore(original):
    current = snapshot(require_empty=False)
    if not same_session(original, current):
        raise RuntimeError("Niri exited or was replaced during GPU handoff; the desktop session was not preserved")
    content = original.get("runtimeOriginal") or EMPTY
    validate_runtime(content, current)
    write_runtime(content)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        identity = process_identity(current["niriPid"])
        if not same_session(original, current | identity):
            break
        live = outputs(identity=identity)
        if outputs_match(original, live):
            print(json.dumps({"restored": True, "changed": True}))
            return
        time.sleep(0.5)
    raise RuntimeError("Niri did not restore the original Linux output layout")
