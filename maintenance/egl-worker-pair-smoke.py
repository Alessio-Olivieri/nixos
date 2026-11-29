#!/usr/bin/env python3
"""Physical EOW2 preflight. Render nodes only; no DRM card, framebuffer or modeset."""
import array
import contextlib
import ctypes
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "egl-worker-prototype"))
from gpu import AR24, GPU, LIBS, P, I, U, L, F, witness, poll_fence

SIZE = (1920, 1080)
MOD = 0x0300000000606014
HEADER = struct.Struct("<4sHHIQ")
INT = array.array("i").itemsize
COLORS = ((255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255), (255, 255, 0, 255))


def rtx_slot(stack):
    # Same GBM usage/modifier selection as the isolated Smithay swapchain.
    lib = ctypes.CDLL(LIBS["gbm"], use_errno=True)
    def fn(name, ret, *args):
        f = getattr(lib, name)
        f.restype, f.argtypes = ret, args
        return f
    fd = os.open("/dev/dri/by-path/pci-0000:01:00.0-render", os.O_RDWR | os.O_CLOEXEC)
    stack.callback(os.close, fd)
    dev = fn("gbm_create_device", P, I)(fd)
    if not dev:
        raise RuntimeError("no RTX GBM")
    stack.callback(fn("gbm_device_destroy", None, P), dev)
    bo = fn("gbm_bo_create_with_modifiers2", P, P,U,U,U,ctypes.POINTER(L),U,U)(
        dev, *SIZE, AR24, (L*1)(MOD), 1, 5)
    if not bo:
        raise RuntimeError("no tiled RTX BO")
    stack.callback(fn("gbm_bo_destroy", None, P), bo)
    if fn("gbm_bo_get_plane_count", I, P)(bo) != 1 or fn("gbm_bo_get_modifier", L, P)(bo) != MOD:
        raise RuntimeError("unexpected RTX allocation")
    plane = fn("gbm_bo_get_fd_for_plane", I, P,I)(bo, 0)
    if plane < 0:
        raise RuntimeError("cannot export RTX BO")
    stack.callback(os.close, plane)
    pitch = fn("gbm_bo_get_stride_for_plane", U, P,I)(bo, 0)
    offset = fn("gbm_bo_get_offset", U, P,I)(bo, 0)
    return {"size": list(SIZE), "format": AR24, "modifier": MOD, "planes": [[pitch, offset]]}, plane


def layout(meta):
    return struct.pack("<IQIII", AR24, meta["modifier"], 1, *meta["planes"][0])


def exchange(s, op, reply, i, serial, body=b"", fds=(), want_fd=False):
    data = HEADER.pack(b"EOW2", 2, op, i, serial) + body
    anc = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", fds))] if fds else []
    if s.sendmsg([data], anc) != len(data):
        raise RuntimeError("short packet")
    data, anc, flags, _ = s.recvmsg(20, socket.CMSG_SPACE(INT), socket.MSG_CMSG_CLOEXEC)
    with contextlib.ExitStack() as stack:
        rights = []
        for level, typ, raw in anc:
            if (level, typ) != (socket.SOL_SOCKET, socket.SCM_RIGHTS):
                raise ValueError("unexpected control message")
            for (fd,) in struct.iter_unpack("i", raw):
                rights.append(fd)
                stack.callback(os.close, fd)
        if (flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC) or len(rights) != int(want_fd)
                or data != HEADER.pack(b"EOW2", 2, reply, i, serial)):
            raise RuntimeError(f"invalid or missing EOW2 reply to op={op}: {data!r}")
        if want_fd:
            poll_fence(rights[0])


def quiet(*args, **kwargs):
    pass


def points():
    return ((1, 1), (SIZE[0]-2, 1), (1, SIZE[1]-2), (SIZE[0]-2, SIZE[1]-2))


def observe():
    # A disposable NVIDIA context reads the destination only after DONE signaled.
    # Do not import an RTX BO into the Intel context.
    meta, fd, shift = json.loads(sys.argv[2])
    with contextlib.ExitStack() as stack:
        g = GPU("nvidia", stack, quiet)
        g.bind(g.image(stack, meta, [fd], SIZE))
        for index, (x, y) in enumerate(points()):
            pixel = (ctypes.c_ubyte*4)()
            g.fn("glReadPixels", None,I,I,I,I,U,U,P)(x,y,1,1,0x1908,0x1401,pixel)
            g.glcheck("verify EOW2")
            if tuple(pixel) != COLORS[(index + shift) % 4]:
                raise ValueError(f"{x},{y}: {tuple(pixel)} != {COLORS[(index + shift) % 4]}")


def smoke(worker):
    if Path("/sys/module/nvidia/version").read_text().strip() != "595.71.05":
        raise RuntimeError("this preflight is for the verified normal driver")
    os.environ["__EGL_VENDOR_LIBRARY_FILENAMES"] = "/run/opengl-driver/share/glvnd/egl_vendor.d/50_mesa.json"
    with contextlib.ExitStack() as intel:
        gpu = GPU("intel", intel, quiet)
        for cycle in range(2):
            with contextlib.ExitStack() as slots:
                pairs = []
                for _ in range(2):
                    src, srcfds = gpu.allocate(slots, SIZE)
                    dst, outfd = rtx_slot(slots)
                    if len(srcfds) != 1 or witness(srcfds[0])["exp_name"] != "i915" or witness(outfd)["exp_name"] != "drm":
                        raise RuntimeError("unexpected plane origins")
                    pairs.append((src, srcfds[0], gpu.image(slots, src, srcfds, SIZE), dst, outfd))
                a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
                with b, a, subprocess.Popen([worker, "--socket-fd", str(b.fileno()), "--parent-dest"],
                                            pass_fds=(b.fileno(),)) as child:
                    b.close()
                    a.settimeout(8)
                    try:
                        for k in range(1, 5):
                            i = (k-1) % 2
                            src, srcfd, fb, dst, outfd = pairs[i]
                            if k <= 2:
                                exchange(a, 2, 3, i, 0, struct.pack("<II", *SIZE)+layout(src)+layout(dst),
                                         [srcfd, outfd])
                            gpu.bind(fb)
                            gpu.fn("glEnable",None,U)(0x0c11)
                            for j in range(4):
                                w, h = SIZE[0]//2, SIZE[1]//2
                                gpu.fn("glScissor",None,I,I,I,I)((j%2)*w, (j//2)*h, w, h)
                                gpu.fn("glClearColor",None,F,F,F,F)(*(x/255 for x in COLORS[(j+k)%4]))
                                gpu.fn("glClear",None,U)(0x4000)
                            gpu.fn("glDisable",None,U)(0x0c11)
                            acquire = gpu.fence()
                            try:
                                exchange(a, 4, 5, i, k, fds=[acquire], want_fd=True)
                            finally:
                                os.close(acquire)
                            if k >= 3:
                                env = dict(os.environ, __EGL_VENDOR_LIBRARY_FILENAMES="/run/opengl-driver/share/glvnd/egl_vendor.d/10_nvidia.json")
                                subprocess.run([sys.executable, "-B", __file__, "--observe",
                                                json.dumps([dst, outfd, k])], pass_fds=(outfd,),
                                               env=env, check=True, timeout=12)
                        exchange(a, 6, 7, 0, 4)
                    finally:
                        a.close()
                    if child.wait(timeout=8):
                        raise RuntimeError("worker failed")
            print(f"cycle {cycle+1}: two reused pairs, four fences, eight corner pixels, drained/reaped", flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--observe"]:
        observe()
    else:
        smoke(str(Path(sys.argv[1]).resolve(strict=True)))
