"""Software only. No driver loading, real DMA-BUF, DRM device or KMS access."""
import array
from contextlib import contextmanager, ExitStack
import os
from pathlib import Path
import socket
import subprocess
import threading
import unittest
from unittest.mock import Mock, patch

import gpu
import native
import wire
import worker

ROOT = Path(__file__).resolve().parent
SIZE = (5, 3)  # odd and non-square
PITCH = SIZE[0] * 4
BLOCK = 0x0300000000606014  # archived prototype BO


def layout(mod=0, fmt=wire.AR24, planes=((PITCH, 0),)):
    return {"size": list(SIZE), "format": fmt, "modifier": mod, "planes": planes}


def memfd(stack, name, size=60):
    fd = os.memfd_create(name)
    stack.callback(os.close, fd)
    os.ftruncate(fd, size)
    return fd


class Software:
    def __init__(self, stack, events):
        self.events = events
        self.frame = 0
        self.next_image = 1
        events.append("context")
        stack.callback(events.append, "destroy context")

    def image(self, stack, m, fds, size, external=False):
        assert size == SIZE
        assert m["modifier"] == (0 if external else BLOCK)
        i = self.next_image
        self.next_image += 1
        self.events.append(("image", i, external))
        stack.callback(self.events.append, ("destroy image", i))
        return i

    def wait(self, fd):
        assert not os.get_inheritable(fd)
        if os.pread(fd, 7, 0) != b"acquire":
            raise ValueError("not a mock fence")
        self.events.append("wait")

    def sample(self, tex, fb, size):
        self.events.append(("sample", tex, fb, size))

    def fence(self):
        self.frame += 1
        fd = os.memfd_create("done")
        os.write(fd, bytes([self.frame]))
        self.events.append("fence")
        return fd


class Session:
    def __init__(self, sock):
        self.sock = sock
        self.events = []
        self.errors = []

    def register(self, i, src, dst, src_layout=None, dst_layout=None, size=SIZE):
        body = (wire.DIMENSIONS.pack(*size) + wire.encode_layout(src_layout or layout()) +
                wire.encode_layout(dst_layout or layout(BLOCK)))
        wire.send(self.sock, wire.REGISTER, i, 0, body, [src, dst])

    def ready(self):
        with ExitStack() as stack:
            for i in range(2):
                self.register(i, memfd(stack, "i915"), memfd(stack, "drm"))
                with wire.packet(self.sock) as reply:
                    assert reply == (wire.REGISTERED, i, 0, b"", [])


def fake_witness(fd):
    name = os.readlink(f"/proc/self/fd/{fd}").split(":")[-1].split()[0]
    return {"exp_name": name, "size": str(os.fstat(fd).st_size)}


@contextmanager
def session(*, poll_fail=False, factory=Software):
    with ExitStack() as stack:
        parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        stack.callback(parent.close)
        parent.settimeout(2)
        s = Session(parent)

        def thread():
            try:
                with child:
                    worker.serve(child, lambda life: factory(life, s.events))
            except Exception as e:
                s.errors.append(e)

        def poll(fd):
            s.events.append(("poll", os.pread(fd, 1, 0)))
            if poll_fail:
                raise RuntimeError("drain timeout")

        stack.enter_context(patch.object(gpu, "witness", side_effect=fake_witness))
        stack.enter_context(patch.object(gpu, "poll_fence", side_effect=poll))
        t = threading.Thread(target=thread)
        t.start()
        try:
            yield s
        finally:
            parent.close()
            t.join(3)
            assert not t.is_alive(), "worker did not exit"


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.fd_count = len(os.listdir("/proc/self/fd"))

    def tearDown(self):
        self.assertEqual(len(os.listdir("/proc/self/fd")), self.fd_count, "fd leak")

    def test_wire_fixture(self):
        # Literal fixtures from egl-worker-bridge.rs::tests::little_endian_records.
        h = b"EOW2\x02\0\x04\0\x01\x02\x03\x04\x01\x02\x03\x04\x05\x06\x07\x08"
        self.assertEqual(wire.HEADER.pack(wire.MAGIC, wire.VERSION, wire.FRAME,
                                          0x04030201, 0x0807060504030201), h)
        body = bytes.fromhex("0b000000 07000000 41523234 0000000000000000 01000000 40000000 00000000"
                             " 41523234 1200000000000003 01000000 80000000 00000000")
        with ExitStack() as stack, patch.object(gpu, "witness", side_effect=fake_witness):
            dims, src, dst, ids = worker.decode_pair(body,
                [memfd(stack, "i915", 448), memfd(stack, "drm", 896)], None, set())
        self.assertEqual((dims, src["planes"], dst["planes"], dst["modifier"], len(ids)),
                         ((11, 7), [(64, 0)], [(128, 0)], 0x0300000000000012, 2))

    def test_pipelined_frames_drain_and_restart(self):
        for _ in range(2):
            with session() as s, ExitStack() as stack:
                s.ready()
                acquire = memfd(stack, "fence")
                os.write(acquire, b"acquire")
                for i in range(2):
                    wire.send(s.sock, wire.FRAME, i, i+1, fds=[acquire])
                for i in range(2):
                    with wire.packet(s.sock) as (op, slot, seq, body, fds):
                        self.assertEqual((op, slot, seq, body, len(fds)), (wire.DONE, i, i+1, b"", 1))
                        self.assertFalse(os.get_inheritable(fds[0]))
                        self.assertEqual(os.pread(fds[0], 1, 0), bytes([seq]))
                wire.send(s.sock, wire.DRAIN, 0, 2)
                with wire.packet(s.sock) as record:
                    self.assertEqual(record, (wire.DRAINED, 0, 2, b"", []))
                    self.assertEqual(s.events[-1], "destroy context")
                self.assertEqual(s.sock.recv(100), b"")
            self.assertEqual(s.errors, [])
            self.assertEqual(s.events[5:12], ["wait", ("sample", 1, 2, SIZE), "fence",
                                              "wait", ("sample", 3, 4, SIZE), "fence",
                                              ("poll", b"\x02")])

    def test_recorded_rtx_layout_and_maximum_rights(self):
        size = (1920, 1080)
        linear = layout(planes=[(7680, 0)])
        with ExitStack() as stack, patch.object(gpu, "witness", side_effect=fake_witness):
            src = memfd(stack, "i915", 7680 * 1080)
            dst = memfd(stack, "drm", 8847360)
            a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            with a, b:
                # First cover the exact historical BO. Then exercise the ABI
                # maximum with synthetic auxiliary planes sharing the same fd.
                for n in (1, 4):
                    planes = [(7680, 0)] + [(256, 4096*i) for i in range(1, n)]
                    body = (wire.DIMENSIONS.pack(*size) + wire.encode_layout(linear) +
                            wire.encode_layout(layout(BLOCK, planes=planes)))
                    wire.send(a, 2, 0, 0, body, [src] + [dst]*n)
                    with wire.packet(b) as (op, slot, serial, record, fds):
                        self.assertEqual((op, slot, serial, len(fds)), (2, 0, 0, 1+n))
                        dims, _, m, ids = worker.decode_pair(record, fds, None, set())
                        self.assertEqual((dims, m["modifier"], m["planes"], len(ids)),
                                         (size, BLOCK, planes, 2))

    def test_idle_drain(self):
        with session() as s:
            s.ready()
            wire.send(s.sock, wire.DRAIN, 0, 0)
            with wire.packet(s.sock) as msg:
                self.assertEqual(msg, (wire.DRAINED, 0, 0, b"", []))
        self.assertEqual(s.errors, [])
        self.assertNotIn("wait", s.events)

    def test_paired_parent_allocates_worker_never_allocates(self):
        body = wire.DIMENSIONS.pack(*SIZE) + wire.encode_layout(layout()) + wire.encode_layout(layout(BLOCK))
        with session() as s, ExitStack() as stack:
            acquire = memfd(stack, "sync")
            os.write(acquire, b"acquire")
            for i in range(2):
                wire.send(s.sock, 2, i, 0, body, [memfd(stack, "i915"), memfd(stack, "drm")])
                with wire.packet(s.sock) as record:
                    self.assertEqual(record, (3, i, 0, b"", []))
                wire.send(s.sock, 4, i, i+1, fds=[acquire])
                with wire.packet(s.sock) as (op, slot, seq, body_, fds):
                    self.assertEqual((op, slot, seq, body_, len(fds)), (5, i, i+1, b"", 1))
            wire.send(s.sock, 6, 0, 2)
            with wire.packet(s.sock) as record:
                self.assertEqual(record, (7, 0, 2, b"", []))
        self.assertNotIn("allocate", s.events)
        self.assertEqual(s.events[-1], "destroy context")
        self.assertEqual(s.errors, [])

    def test_paired_reject_foreign_destination(self):
        for mod, exporter in [(BLOCK, "nvidia"), (BLOCK, "i915"), (0, "drm"), (1 << 56, "drm")]:
            with self.subTest(mod=mod, exporter=exporter):
                with session() as s, ExitStack() as stack:
                    s.register(0, memfd(stack, "i915"), memfd(stack, exporter), dst_layout=layout(mod))
                    self.assertEqual(s.sock.recv(100), b"")
                self.assertEqual(s.events, [])
                self.assertIsInstance(s.errors[0], ValueError)

    def test_paired_reject_dst_replacement(self):
        with session() as s, ExitStack() as stack:
            dst = memfd(stack, "drm")
            for i in range(2):
                s.register(i, memfd(stack, "i915"), dst)
                if i == 0:
                    with wire.packet(s.sock):
                        pass
                else:
                    self.assertEqual(s.sock.recv(100), b"")
        self.assertRegex(str(s.errors[0]), "aliases")

    def test_bad_dimensions_or_first_slot(self):
        for w, h, i in [(0, 10, 0), (100, 8193, 0), (8192, 8192, 0), (1, 1, 1), (1, 1, 8)]:
            with self.subTest(w=w, h=h, i=i), session() as s, ExitStack() as stack:
                s.register(i, memfd(stack, "i915"), memfd(stack, "drm"), size=(w, h))
                self.assertEqual(s.sock.recv(100), b"")
                self.assertEqual(s.events, [])

    def test_source_checks(self):
        cases = [(layout(), "other"), (layout(BLOCK), "i915"), (layout(fmt=0), "i915"),
                 (layout(planes=[(0, 0)]), "i915"), (layout(planes=[(PITCH, 1)]), "i915"),
                 (layout(planes=[(0xffffffff, 0)]), "i915"), (layout(planes=[]), "i915"),
                 (layout(planes=[(PITCH, 0), (1, 0)]), "i915")]
        for m, name in cases:
            with self.subTest(m=m, name=name), session() as s, ExitStack() as stack:
                s.register(0, memfd(stack, name), memfd(stack, "drm"), src_layout=m)
                self.assertEqual(s.sock.recv(100), b"")
                self.assertEqual(s.events, [])

    def test_alias_or_eof_mid_setup(self):
        for alias in (False, True):
            with session() as s, ExitStack() as stack:
                fd = memfd(stack, "i915")
                s.register(0, fd, memfd(stack, "drm"))
                with wire.packet(s.sock):
                    pass
                if alias:
                    s.register(1, fd, memfd(stack, "drm"))
                    self.assertEqual(s.sock.recv(100), b"")
            self.assertIsInstance(s.errors[0], ValueError if alias else EOFError)
            self.assertEqual(s.events[-1], "destroy context")

    def test_bad_commands(self):
        for op, i, k, body, nfds in [
                (wire.FRAME, 1, 0, b"", 1), (wire.FRAME, 0, 2, b"", 1),
                (wire.FRAME, 2, 1, b"", 1), (wire.FRAME, 0, 1, b"x", 1),
                (wire.FRAME, 1, 1, b"", 0), (wire.FRAME, 1, 1, b"", 2),
                (wire.FRAME, 1, 1, b"", 1),  # non-fence
                (wire.DRAIN, 0, 0, b"", 1), (wire.DRAIN, 0, 1, b"", 0),
                (1, 0, 0, b"", 0), (8, 0, 0, b"", 0), (0xffff, 0, 0, b"", 0)]:
            with self.subTest(op=op, i=i, k=k, nfds=nfds), session() as s, ExitStack() as stack:
                s.ready()
                fd = memfd(stack, "not-fence")
                wire.send(s.sock, op, i, k, body, [fd]*nfds)
                self.assertEqual(s.sock.recv(100), b"")
                self.assertNotIn("fence", s.events)

    def test_drain_timeout_never_acked(self):
        with session(poll_fail=True) as s, ExitStack() as stack:
            s.ready()
            fd = memfd(stack, "fence")
            os.write(fd, b"acquire")
            wire.send(s.sock, wire.FRAME, 0, 1, fds=[fd])
            with wire.packet(s.sock):
                pass
            wire.send(s.sock, wire.DRAIN, 0, 1)
            self.assertEqual(s.sock.recv(100), b"")
        self.assertRegex(str(s.errors[0]), "timeout")
        self.assertEqual(s.events[-1], "destroy context")

    def test_truncation_and_invalid_headers_close_all_installed_rights(self):
        with ExitStack() as stack:
            fd = memfd(stack, "test")
            for data, n in [(b"", 1), (b"bad", 1), (b"x"*101, 2),
                            (b"x"*20, 32), (b"x"*20, 1), (b"EOW1\x01"+b"\x00"*15, 1)]:
                with self.subTest(n=n), session() as s:
                    rights = array.array("i", [fd]*n)
                    s.sock.sendmsg([data], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, rights)])
                    self.assertEqual(s.sock.recv(100), b"")
                    self.assertEqual(s.events, [])

    def test_reject_stream_socket(self):
        a, b = socket.socketpair()
        with a, b, self.assertRaises(ValueError):
            worker.serve(b, lambda stack: self.fail("loaded GPU"))

    def test_executable_fail_closed_pre_gpu(self):
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with a, b, subprocess.Popen([str(ROOT / "worker.py"), "--parent-dest", "--socket-fd", str(b.fileno())],
                                    pass_fds=(b.fileno(),), stderr=subprocess.PIPE) as p:
            b.close()
            a.send(b"wrong")
            _, stderr = p.communicate(timeout=3)
            self.assertEqual(p.returncode, 2)
            self.assertIn(b"short record", stderr)
            self.assertEqual(a.recv(100), b"")

    def test_no_fake_sync_files(self):
        with ExitStack() as stack, self.assertRaises(ValueError):
            gpu.GPU.wait(None, memfd(stack, "not-sync_file"))

    def test_real_fdinfo_refuses_ordinary_fd(self):
        with ExitStack() as stack, self.assertRaisesRegex(ValueError, "not a DMA-BUF"):
            gpu.check_layout(layout(), [memfd(stack, "i915")], SIZE)

    def test_native_fence_order_and_fd_ownership(self):
        obj = gpu.GPU.__new__(gpu.GPU)
        obj.d = 7
        obj.api = Mock()
        calls = []

        def fn(name, result, *types):
            def invoke(*args):
                calls.append(name)
                if name == "eglCreateSyncKHR":
                    if args[2][0] == 0x3145:
                        os.close(args[2][1])  # ownership transferred to EGL
                    return 11
                if name == "eglDupNativeFenceFDANDROID":
                    return os.memfd_create("native-fence")
                return 1
            return invoke

        obj.fn = fn
        with ExitStack() as stack, patch.object(gpu, "check_fence"):
            fd = memfd(stack, "acquire")
            obj.wait(fd)
            os.fstat(fd)  # worker packet still owns the original
            done = obj.fence()
            stack.callback(os.close, done)
            os.fstat(done)
        self.assertEqual(calls, ["eglCreateSyncKHR", "eglWaitSyncKHR", "eglDestroySyncKHR",
                                 "eglCreateSyncKHR", "glFlush", "eglDupNativeFenceFDANDROID",
                                 "eglDestroySyncKHR"])

    def test_drain_rejects_ready_errored_sync_file(self):
        def failed(fd, command, info, mutate):
            self.assertEqual((fd, command, len(info)), (77, 0xc0383e04, 56))
            info[32:36] = (-5).to_bytes(4, "little", signed=True)

        with patch.object(gpu, "check_fence"), patch.object(gpu.select, "poll") as poll, \
                patch.object(gpu.fcntl, "ioctl", side_effect=failed):
            poll.return_value.poll.return_value = [(77, gpu.select.POLLIN)]
            with self.assertRaisesRegex(RuntimeError, "did not signal success"):
                gpu.poll_fence(77)

    def test_tiled_modifier(self):
        for m, expected in [(0, False), ((1 << 56)-1, False), (0x100000000000010, False),
                            (0x0300000000000000, False), (BLOCK, True)]:
            self.assertEqual(gpu.nvidia_tiled(m), expected)

    def test_sample_no_readback_and_full_viewport(self):
        obj = gpu.GPU.__new__(gpu.GPU)
        obj.program = 91
        calls = []
        obj.fn = lambda name, *types: lambda *args: calls.append((name, args))
        obj.sample(12, 31, SIZE)
        self.assertEqual(calls, [
            ("glBindFramebuffer", (gpu.FB, 31)), ("glViewport", (0, 0, *SIZE)),
            ("glUseProgram", (91,)), ("glBindTexture", (0x8d65, 12)),
            ("glDrawArrays", (4, 0, 3)), ("glGetError", ())])

    def test_child_environment(self):
        with patch.dict(os.environ, {"DISPLAY": ":1", "GBM_BACKEND": "intel",
                                     "__EGL_VENDOR_LIBRARY_FILENAMES": "mesa"}):
            with patch.object(Path, "is_file", return_value=True):
                native.select_vendor()
            self.assertNotIn("DISPLAY", os.environ)
            self.assertEqual(os.environ["GBM_BACKEND"], "nvidia-drm")
            self.assertEqual(os.environ["__EGL_VENDOR_LIBRARY_FILENAMES"], native.VENDOR_JSON)


if __name__ == "__main__":
    unittest.main()
