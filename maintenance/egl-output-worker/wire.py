"""EOW2 / Linux SOCK_SEQPACKET. See README.md for Rust ownership rules."""
import array
import os
import socket
import struct
from contextlib import contextmanager


MAGIC, VERSION = b"EOW2", 2
REGISTER, REGISTERED, FRAME, DONE, DRAIN, DRAINED = range(2, 8)
HEADER = struct.Struct("<4sHHIQ")
DIMENSIONS = struct.Struct("<II")
LAYOUT = struct.Struct("<IQI")
PLANE = struct.Struct("<II")
MAX_PLANES = 4
MAX_RIGHTS = 1 + MAX_PLANES
MAX_RECORD = HEADER.size + DIMENSIONS.size + 2 * LAYOUT.size + PLANE.size * MAX_RIGHTS
FD_SIZE = array.array("i").itemsize
AR24 = int.from_bytes(b"AR24", "little")


def send(sock, op, slot, serial, body=b"", fds=()):
    record = HEADER.pack(MAGIC, VERSION, op, slot, serial) + body
    rights = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", fds))] if fds else []
    if sock.sendmsg([record], rights, socket.MSG_NOSIGNAL) != len(record):
        raise OSError("short seqpacket send")


@contextmanager
def packet(sock):
    data, controls, flags, _ = sock.recvmsg(
        MAX_RECORD, socket.CMSG_SPACE(FD_SIZE * MAX_RIGHTS), socket.MSG_CMSG_CLOEXEC)
    fds = []
    try:
        bad = False
        for level, kind, raw in controls:
            if level != socket.SOL_SOCKET or kind != socket.SCM_RIGHTS:
                bad = True
                continue
            rights = array.array("i")
            n = len(raw) // FD_SIZE * FD_SIZE
            rights.frombytes(raw[:n])
            fds.extend(rights)
            bad |= n != len(raw)
        if bad or flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
            raise ValueError("unexpected/truncated control or record")
        if not data:
            raise EOFError("unexpected EOF or empty record")
        if len(data) < HEADER.size:
            raise ValueError("short record header")
        magic, actual, op, slot, serial = HEADER.unpack_from(data)
        if (magic, actual) != (MAGIC, VERSION):
            raise ValueError("bad protocol magic/version")
        yield op, slot, serial, data[HEADER.size:], fds
    finally:
        for fd in fds:
            os.close(fd)


def decode_layout(body, fds, size):
    if len(body) < LAYOUT.size:
        raise ValueError("short layout")
    fmt, mod, n = LAYOUT.unpack_from(body)
    if not (1 <= n == len(fds) <= MAX_PLANES and len(body) == LAYOUT.size + n * PLANE.size):
        raise ValueError("inconsistent layout/plane/fd count")
    return {"size": list(size), "format": fmt, "modifier": mod,
            "planes": list(PLANE.iter_unpack(body[LAYOUT.size:]))}


def encode_layout(layout):
    planes = layout["planes"]
    return (LAYOUT.pack(layout["format"], layout["modifier"], len(planes)) +
            b"".join(PLANE.pack(*plane) for plane in planes))
