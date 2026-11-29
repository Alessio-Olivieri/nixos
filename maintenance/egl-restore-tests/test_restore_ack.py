"""Offline tests. By default patch a private copy; --helper tests the built candidate.

niri-host-test-doubles.patch separately adapts only the upstream Niri unit-test
doubles to the new IPC and device observations. Never include it in the package.
"""
import argparse
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch


helper_path = None


def setUpModule():
    global helper
    path = helper_path
    if path is None:
        maintenance = Path(__file__).resolve().parents[1]
        source = maintenance.parent / "modules/precision-windows"
        work = tempfile.TemporaryDirectory()
        unittest.addModuleCleanup(work.cleanup)
        path = Path(work.name) / "niri_host.py"
        for name in ("niri_host.py", "compositor_guard.py"):
            shutil.copyfile(source / name, path.parent / name)
        subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "-p1",
                        "-i", maintenance / "egl-restore-ack.patch"], cwd=path.parent, check=True)
    helper = runpy.run_path(str(path))


class RestoreAckTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup((root := tempfile.TemporaryDirectory()).cleanup)
        root = Path(root.name)
        self.pci = root / "pci" / "0000:01:00.0"
        self.card = self.pci / "drm" / "card37"
        self.card.mkdir(parents=True)
        self.node = root / "pci-0000:01:00.0-card"
        self.node.symlink_to("/dev/null")  # two innocuous, distinct char devices, no DRM opens
        dev = self.node.stat().st_rdev
        (self.card / "dev").write_text(f"{os.major(dev)}:{os.minor(dev)}\n")
        self.proc = root / "proc"
        for pid in (42, 99):
            for sub in ("fd", "fdinfo"):
                (self.proc / str(pid) / sub).mkdir(parents=True)
        self.runtime = root / "windows-gpu.kdl"
        self.runtime.write_text(helper["IGNORED"])
        self.identity = dict(bootId="boot", startTime="54321", niriPid=42, niriInvocation="ab"*16,
                             niriConfig="/nix/store/test.kdl", niriSocket="/run/user/1001/test.sock")
        self.panel = {"eDP-1": {"current_mode": 0, "logical": {"x": 0}}}
        self.original = dict(self.identity, outputs=self.panel, nvidiaOutputs=[],
                             runtimeOriginal=helper["EMPTY"], layoutDetached=True)
        self.live = copy.deepcopy(self.panel)
        self.now = 0
        self.after_write = self.open_seat
        self.scope = helper["restore"].__globals__
        self.clock = Mock(monotonic=lambda: self.now, sleep=self.advance)
        self.identify = Mock(side_effect=lambda pid: self.identity.copy())
        self.outputs = Mock(side_effect=lambda identity, **kw: copy.deepcopy(
            self.live if "timeout" in kw else {"eDP-1": self.panel["eDP-1"]}))

        def write(content):
            helper["write_runtime"](content)
            self.after_write()

        changes = patch.dict(self.scope, {
            "RUNTIME_INCLUDE": self.runtime, "RTX_PCI": self.pci, "RTX_CARD_NODE": self.node,
            "seat_fds": lambda pid, card: helper["seat_fds"](pid, card, self.proc),
            "service_properties": Mock(return_value={"ActiveState": "active", "MainPID": "42"}),
            "validate_runtime": Mock(), "process_identity": self.identify, "outputs": self.outputs,
            "time": self.clock, "write_runtime": write,
        })
        changes.start()
        self.addCleanup(changes.stop)

    def advance(self, seconds):
        self.now += seconds

    def open_seat(self, pid=42, number=12, node=None, flags=os.O_RDWR):
        entry = self.proc / str(pid)
        (entry / "fd" / str(number)).symlink_to(node or self.node)
        (entry / "fdinfo" / str(number)).write_text(f"flags:\t{flags:o}\n")

    def connector(self, name="HDMI-A-1", status="connected", enabled="enabled"):
        port = self.card / f"{self.card.name}-{name}"
        port.mkdir(exist_ok=True)
        (port / "status").write_text(status + "\n")
        (port / "enabled").write_text(enabled + "\n")
        return port

    def remember_hdmi(self):
        self.original["outputs"]["HDMI-A-1"] = {"current_mode": 1, "logical": {"x": 1920}}
        self.original["nvidiaOutputs"] = ["HDMI-A-1"]
        self.live = copy.deepcopy(self.original["outputs"])

    def restore(self):
        before = copy.deepcopy(self.original)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            try:
                helper["restore"](self.original)
            finally:
                self.assertEqual(self.original, before, "do not clear durable recovery evidence")
        return json.loads(out.getvalue())

    def test_return_without_hdmi_needs_real_absent_present_edge(self):
        self.assertEqual(self.restore(), {"restored": True, "changed": True, "ack": "rtx-card-reopened"})
        self.assertEqual(self.runtime.read_text(), helper["EMPTY"])

    def test_stale_edp_cannot_ack_without_seat_even_if_other_owners_exist(self):
        def impostors():
            self.open_seat(pid=99)  # worker or logind
            self.open_seat(node="/dev/zero")  # render node, not the primary
            self.open_seat(number=13, flags=os.O_PATH)
            self.open_seat(number=14, flags=os.O_RDONLY)
        self.after_write = impostors
        with self.assertRaisesRegex(RuntimeError, "within 15s"):
            self.restore()
        self.assertEqual(self.now, 15)
        self.assertEqual(self.runtime.read_text(), helper["EMPTY"])

    def test_failed_release_or_missing_ignore_is_not_a_reopen(self):
        self.open_seat()
        self.after_write = lambda: None
        for runtime in (helper["IGNORED"], helper["EMPTY"]):
            with self.subTest(runtime=runtime):
                self.runtime.write_text(runtime)
                with self.assertRaisesRegex(RuntimeError, "baseline"):
                    self.restore()
                self.assertEqual(self.runtime.read_text(), helper["EMPTY"])

    def test_unknown_baseline_repairs_include_but_does_not_ack(self):
        (self.card / "dev").write_text("1:99\n")
        with self.assertRaisesRegex(RuntimeError, "sysfs.*disagree"):
            self.restore()
        self.assertEqual(self.runtime.read_text(), helper["EMPTY"])

    def test_fdinfo_error_is_not_a_negative_observation(self):
        self.open_seat()
        (self.proc / "42/fdinfo/12").unlink()
        self.after_write = lambda: None
        with self.assertRaisesRegex(RuntimeError, "Cannot prove RTX re-open"):
            self.restore()
        self.assertEqual(self.runtime.read_text(), helper["EMPTY"])

    def test_transient_fd_during_outputs_does_not_ack(self):
        def query(identity, **kw):
            if self.runtime.read_text() == helper["EMPTY"]:
                (self.proc / "42/fd/12").unlink()
            return self.live
        self.outputs.side_effect = query
        with self.assertRaisesRegex(RuntimeError, "within 15s"):
            self.restore()

    def test_connected_hdmi_waits_for_exact_active_layout_and_kms(self):
        self.remember_hdmi()
        self.connector(enabled="disabled")
        def converge(identity, **kw):
            if "timeout" not in kw:
                return {"eDP-1": self.panel["eDP-1"]}
            if self.now < 1:
                return self.live  # identical but stale: connector disabled in KMS
            self.connector()
            if self.now < 2:
                return {"eDP-1": self.panel["eDP-1"]}
            if self.now < 3:
                return self.live | {"HDMI-A-1": {"current_mode": None, "logical": None}}
            if self.now < 4:
                return self.live | {"HDMI-A-1": {"current_mode": 1, "logical": {"x": 0}}}
            return self.live
        self.outputs.side_effect = converge
        self.assertTrue(self.restore()["restored"])
        self.assertEqual(self.now, 4)

    def test_stale_hdmi_in_ignored_snapshot_cannot_ack_even_after_fd_returns(self):
        self.remember_hdmi()
        self.connector()
        self.outputs.side_effect = lambda identity, **kw: self.live
        with self.assertRaisesRegex(RuntimeError, "never disappeared"):
            self.restore()
        self.assertEqual(self.runtime.read_text(), helper["EMPTY"])

    def test_every_saved_active_rtx_connector_must_return(self):
        self.remember_hdmi()
        self.connector()
        self.original["nvidiaOutputs"].append("DP-2")
        self.original["outputs"]["DP-2"] = {"current_mode": 0, "logical": {"x": 3840}}
        self.live = copy.deepcopy(self.original["outputs"])
        self.connector("DP-2", enabled="disabled")
        self.assertEqual(helper["nvidia_outputs"](), ["DP-2", "HDMI-A-1"])
        with self.assertRaisesRegex(RuntimeError, "within 15s"):
            self.restore()

    def test_physical_unplug_requires_stale_logical_output_to_disappear(self):
        self.remember_hdmi()
        self.connector(status="disconnected", enabled="disabled")
        with self.assertRaisesRegex(RuntimeError, "within 15s"):
            self.restore()
        self.live.pop("HDMI-A-1")
        (self.proc / "42/fd/12").unlink()
        self.runtime.write_text(helper["IGNORED"])
        self.assertTrue(self.restore()["restored"])

    def test_unknown_connector_status_is_not_an_unplug(self):
        self.remember_hdmi()
        self.connector(status="unknown")
        self.live.pop("HDMI-A-1")
        with self.assertRaisesRegex(RuntimeError, "within 15s"):
            self.restore()

    def test_identity_change_at_each_side_of_observation_cannot_ack(self):
        for field in self.identity:
            for stage in range(5):  # snapshot, before write, both fd samples, final verification
                with self.subTest(field=field, stage=stage):
                    self.runtime.write_text(helper["IGNORED"])
                    (self.proc / "42/fd/12").unlink(missing_ok=True)
                    changed = self.identity | {field: "different"}
                    self.identify.side_effect = [self.identity.copy()] * stage + [changed]
                    with self.assertRaisesRegex(RuntimeError, "Niri (changed|exited)"):
                        self.restore()
                    self.assertEqual(self.runtime.read_text(), helper["IGNORED" if stage < 2 else "EMPTY"])

    def test_delayed_reply_at_deadline_cannot_ack(self):
        def slow(identity, **kw):
            if "timeout" in kw:  # post-write IPC
                self.advance(15)
            return self.live
        self.outputs.side_effect = slow
        with self.assertRaisesRegex(RuntimeError, "within 15s"):
            self.restore()

    def test_malformed_replies_errors_and_wrong_peer_on_actual_query_socket(self):
        for reply, pid, uid in [(b'{"Err":"busy"}\n', 42, 1001), (b'{"Ok":"Handled"}\n', 42, 1001),
                                (b"partial", 42, 1001), (b"garbage\n", 42, 1001),
                                (b"unused", 99, 1001), (b"unused", 42, 0)]:
            with self.subTest(reply=reply, pid=pid, uid=uid):
                peer = MagicMock()
                peer.__enter__.return_value = peer
                peer.getsockopt.return_value = struct.pack("3i", pid, uid, 100)
                peer.makefile.return_value = io.BytesIO(reply)
                with patch.object(socket, "socket", return_value=peer), \
                        self.assertRaises((RuntimeError, ValueError)):
                    helper["outputs"](self.identity)
                if (pid, uid) != (42, 1001):
                    peer.sendall.assert_not_called()
                else:
                    peer.sendall.assert_called_once_with(b'"Outputs"\n')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--helper", type=Path)
    args, remaining = parser.parse_known_args()
    helper_path = args.helper
    sys.argv[1:] = remaining
    unittest.main()
