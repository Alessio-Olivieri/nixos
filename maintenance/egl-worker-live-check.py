#!/usr/bin/env python3
"""Read-only live identity/ownership witness. Not the root owner gate or qualification."""
import argparse
import json
import os
from pathlib import Path
import socket
import struct
import subprocess


def proc_gpu(pid):
    p = Path("/proc") / str(pid)
    start = (p / "stat").read_text().rsplit(")", 1)[1].split()[19]
    mappings = sorted({line.split()[-1] for line in (p / "maps").read_text().splitlines()
                       if any(x in line.lower() for x in ("libegl", "nvidia", "/dev/dri/", "iris_dri", "dmabuf"))})
    fds = {}
    for fd in (p / "fd").iterdir():
        try:
            target = os.readlink(fd)
            info = {k: v.strip() for k, v in (line.split(":", 1) for line in
                    (p / "fdinfo" / fd.name).read_text().splitlines() if ":" in line)
                    if k in ("drm-pdev", "drm-driver", "ino", "exp_name", "count")}
        except FileNotFoundError:
            continue
        if target.startswith(("/dev/dri/", "/dev/nvidia")) or "exp_name" in info or "sync_file" in target:
            fds[fd.name] = [target, info]
    return dict(pid=pid, start_ticks=start, exe=os.readlink(p / "exe"), mappings=mappings, fds=fds)


def check_outputs(outputs, refresh_mhz=None):
    if not all(outputs.get(n, {}).get("logical") for n in ("eDP-1", "HDMI-A-1")):
        raise RuntimeError("original dual-output arrangement not live")
    if refresh_mhz is None:
        return
    hdmi = outputs["HDMI-A-1"]
    index = hdmi.get("current_mode")
    modes = hdmi.get("modes", [])
    if type(index) is not int or not 0 <= index < len(modes):
        raise RuntimeError("HDMI has no active mode")
    mode = modes[index]
    if ((hdmi.get("make"), hdmi.get("model"), hdmi.get("serial")) !=
            ("LG Electronics", "LG FULL HD", "0x01010101") or
            (mode.get("width"), mode.get("height"), mode.get("refresh_rate")) !=
            (1920, 1080, refresh_mhz)):
        raise RuntimeError(f"expected the LG running 1920x1080 at {refresh_mhz} mHz")


def check(candidate, worker, refresh_mhz=None):
    candidate, worker = candidate.resolve(strict=True), worker.resolve(strict=True)
    if not all(Path(p).resolve() == candidate for p in ("/run/booted-system", "/run/current-system")):
        raise RuntimeError("not booted and current on the requested worker specialization")
    exe = (candidate / "sw/bin/niri").resolve(strict=True)
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(os.environ["NIRI_SOCKET"])
        pid, uid, _ = struct.unpack("3i", s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    main_pid = int(subprocess.check_output(["systemctl", "--user", "show", "niri.service", "-p", "MainPID", "--value"]))
    if (uid != os.getuid() or pid != main_pid or Path(f"/proc/{pid}/exe").resolve() != exe or
            "precision-egl-worker-1" not in subprocess.check_output([exe, "--version"], text=True)):
        raise RuntimeError("wrong compositor identity")
    parent = proc_gpu(pid)
    children = set()
    for f in Path(f"/proc/{pid}/task").glob("*/children"):
        try:
            children.update(map(int, f.read_text().split()))
        except FileNotFoundError:
            pass
    workers = []
    for child in children:
        try:
            args = Path(f"/proc/{child}/cmdline").read_bytes().split(b"\0")
            if b"--parent-dest" in args and any(os.fsencode(worker / "libexec") in a for a in args):
                workers.append(proc_gpu(child))
        except (FileNotFoundError, ProcessLookupError):
            continue
    outputs = json.loads(subprocess.check_output([exe, "msg", "-j", "outputs"]))
    print(json.dumps(dict(parent=parent, workers=workers, outputs=outputs), indent=2), flush=True)
    if not any("libEGL_mesa.so" in p for p in parent["mappings"]) or any(
            name in p for name in ("libEGL_nvidia.so", "libnvidia-eglcore.so") for p in parent["mappings"]):
        raise RuntimeError("compositor EGL vendor isolation failed")
    check_outputs(outputs, refresh_mhz)
    if not workers or not all(any("libEGL_nvidia.so" in p for p in w["mappings"])
                              and any("libnvidia-eglcore.so" in p for p in w["mappings"]) for w in workers):
        raise RuntimeError("no matching live NVIDIA EGL worker")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("worker", type=Path)
    parser.add_argument("--refresh-mhz", type=int, choices=(60000, 74973),
                        help="also verify this LG's active 1080p mode, not its advertised modes")
    args = parser.parse_args()
    check(args.candidate, args.worker, args.refresh_mhz)
