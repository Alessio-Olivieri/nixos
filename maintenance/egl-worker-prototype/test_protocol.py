import os
import socket
import unittest
from unittest.mock import patch

from gpu import AR24, check_layout
from run import packet, send


class Protocol(unittest.TestCase):
    def test_rights_are_cloexec_and_scoped(self):
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with a, b, open("/dev/null", "rb") as f:
            send(a, "test", [f.fileno()], seq=42)
            with packet(b, "test", 1) as (msg, (fd,)):
                self.assertEqual(msg["seq"], 42)
                self.assertFalse(os.get_inheritable(fd))
                self.assertEqual(os.fstat(fd).st_rdev, os.fstat(f.fileno()).st_rdev)
            with self.assertRaises(OSError):
                os.fstat(fd)

    def test_refuse_unexpected_rights(self):
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with a, b, open("/dev/null", "rb") as f:
            send(a, "drained", [f.fileno()])
            with self.assertRaises(ValueError), packet(b, "drained", 0):
                self.fail("accepted unexpected fd")

    @patch("gpu.witness", return_value={"exp_name": "i915", "size": "20"})
    def test_layout_bounds(self, _witness):
        meta = {"format": AR24, "size": [2, 2], "modifier": 0, "planes": [[8, 4]]}
        check_layout(meta, [9], (2, 2))
        for planes in ([], [[0, 0]], [[7, 0]], [[8, 5]], [[8, 0], [8, 0]]):
            with self.subTest(planes=planes), self.assertRaises(ValueError):
                check_layout(dict(meta, planes=planes), [9], (2, 2))
