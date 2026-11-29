#!/usr/bin/env python3
"""NVIDIA output worker. The only endpoint is the inherited Rust socketpair fd."""
import argparse
from contextlib import ExitStack
import os
import socket
import sys

sys.dont_write_bytecode = True
import gpu
import wire


def check_socket(sock):
    if (sock.family != socket.AF_UNIX or
            sock.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_SEQPACKET or
            sock.getsockname() not in ("", b"") or sock.getpeername() not in ("", b"")):
        raise ValueError("expected an inherited unnamed connected AF_UNIX SOCK_SEQPACKET pair")
    os.set_inheritable(sock.fileno(), False)
    sock.setblocking(True)


def check_source(layout, fds, size):
    if (layout["format"], layout["modifier"], len(fds)) != (wire.AR24, 0, 1):
        raise ValueError("expected single-plane linear AR24")
    gpu.check_layout(layout, fds, size)
    if gpu.witness(fds[0]).get("exp_name") != "i915":
        raise ValueError("source must be an actual i915 export")


def identities(fds):
    return {(st.st_dev, st.st_ino) for st in map(os.fstat, fds)}


def check_dimensions(width, height):
    if not (1 <= width <= 8192 and 1 <= height <= 8192 and width*height <= 16777216):
        raise ValueError("dimensions outside limits")


def decode_pair(body, fds, size, seen):
    dst_at = wire.DIMENSIONS.size + wire.LAYOUT.size + wire.PLANE.size
    if len(body) < dst_at + wire.LAYOUT.size:
        raise ValueError("short REGISTER")
    dims = wire.DIMENSIONS.unpack_from(body)
    check_dimensions(*dims)
    if size is not None and dims != size:
        raise ValueError("REGISTER cannot change output dimensions")
    src = wire.decode_layout(body[wire.DIMENSIONS.size:dst_at], fds[:1], dims)
    dst = wire.decode_layout(body[dst_at:], fds[1:], dims)
    check_source(src, fds[:1], dims)
    gpu.check_layout(dst, fds[1:], dims)
    if not gpu.nvidia_tiled(dst["modifier"]):
        raise ValueError("expected NVIDIA tiled destination")
    for fd in fds[1:]:
        gpu.check_local_exporter(fd)
    src_ids, dst_ids = identities(fds[:1]), identities(fds[1:])
    if src_ids & dst_ids or seen & (src_ids | dst_ids):
        raise ValueError("REGISTER aliases another BO")
    return dims, src, dst, src_ids | dst_ids


def serve(sock, gpu_factory=gpu.GPU):
    check_socket(sock)
    g, size = None, None
    slots, seen = [], set()
    serial, last_fd = 0, None
    with ExitStack() as life:
        with ExitStack() as latest:
            while True:
                with wire.packet(sock) as (op, i, k, body, fds):
                    if op == wire.REGISTER:
                        if i >= 8 or i != len(slots) or k:
                            raise ValueError("invalid REGISTER slot/serial")
                        size, src, dst, ids = decode_pair(body, fds, size, seen)
                        if g is None:
                            g = gpu_factory(life)
                        tex = g.image(life, src, fds[:1], size, external=True)
                        fb = g.image(life, dst, fds[1:], size)
                        slots.append((tex, fb))
                        seen.update(ids)
                        wire.send(sock, wire.REGISTERED, i, 0)
                        continue
                    if (op, i, k) == (wire.DRAIN, 0, serial) and not body and not fds:
                        if last_fd is not None:
                            gpu.poll_fence(last_fd)
                        break
                    if (op != wire.FRAME or i >= len(slots) or k != serial + 1 or body or
                            len(fds) != 1):
                        raise ValueError("invalid FRAME/DRAIN or serial")
                    g.wait(fds[0])
                    g.sample(*slots[i], size)
                    latest.close()
                    last_fd = g.fence()
                    latest.callback(os.close, last_fd)
                    wire.send(sock, wire.DONE, i, k, fds=[last_fd])
                    serial = k
    wire.send(sock, wire.DRAINED, 0, serial)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket-fd", type=int, required=True)
    parser.add_argument("--parent-dest", action="store_true", required=True,
                        help="EOW2: register paired parent-allocated source and local destination")
    args = parser.parse_args()
    if args.socket_fd < 3:
        parser.error("socket-fd must be >=3")
    try:
        with socket.socket(fileno=args.socket_fd) as sock:
            serve(sock)
    except Exception as e:
        print(f"egl-output-worker: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
