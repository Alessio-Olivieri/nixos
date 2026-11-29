#!/usr/bin/env python3
"""Reproduce EGL enumeration retaining GPU fds on Linux; no display or GBM."""
import argparse
import ctypes as C
import json
import os
from pathlib import Path
import time


def snapshot(stage):
    fds = {}
    for path in Path("/proc/self/fd").iterdir():
        try:
            target = os.readlink(path)
        except FileNotFoundError:
            continue
        if target.startswith(("/dev/nvidia", "/dev/dri/")):
            fds[path.name] = target
    paths = [line.split(None, 5)[-1].strip()
             for line in Path("/proc/self/maps").read_text().splitlines()
             if len(line.split(None, 5)) == 6]
    device_maps = [p for p in paths if p.startswith(("/dev/nvidia", "/dev/dri/"))
                   or "dmabuf" in p.lower()]
    vendors = sorted({p for p in paths if Path(p).name.startswith("libEGL_nvidia.so.")})
    print(json.dumps({"stage": stage, "pid": os.getpid(), "fds": fds,
                      "device_maps": device_maps, "mapped_nvidia_egl": vendors}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--egl", default="libEGL.so.1", help="GLVND dispatch library")
    args = parser.parse_args()
    egl = C.CDLL(args.egl)
    egl.eglQueryString.argtypes = [C.c_void_p, C.c_int]
    egl.eglQueryString.restype = C.c_char_p
    extensions = (egl.eglQueryString(None, 0x3055) or b"").split()
    if not {b"EGL_EXT_device_base", b"EGL_EXT_device_enumeration"}.intersection(extensions):
        raise SystemExit("Device enumeration is not advertised")
    egl.eglGetProcAddress.argtypes = [C.c_char_p]
    egl.eglGetProcAddress.restype = C.c_void_p
    address = egl.eglGetProcAddress(b"eglQueryDevicesEXT")
    if not address:
        raise SystemExit("Missing eglQueryDevicesEXT")
    query = C.CFUNCTYPE(C.c_uint, C.c_int, C.POINTER(C.c_void_p), C.POINTER(C.c_int))(address)
    count = C.c_int()
    snapshot("before-count")
    if not query(0, None, C.byref(count)):
        raise SystemExit(f"eglQueryDevicesEXT failed: {egl.eglGetError():#x}")
    print(f"EGL devices: {count.value}", flush=True)
    snapshot("after-count")
    egl.eglReleaseThread.argtypes = []
    egl.eglReleaseThread.restype = C.c_uint
    if not egl.eglReleaseThread():
        raise SystemExit(f"eglReleaseThread failed: {egl.eglGetError():#x}")
    snapshot("thread-released")
    time.sleep(32)
    snapshot("32s-later-same-process")


if __name__ == "__main__":
    main()
