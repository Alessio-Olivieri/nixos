import json
from pathlib import Path
import tempfile
import unittest

from egl_trial_result import assess, released


class DriverScreen(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.vendor = "/example/libEGL_nvidia.so.595.99.02"
        self.drm = self.root / "drm"
        device = self.root / "0000:00:02.0"
        device.mkdir()
        (self.drm / "renderD128").mkdir(parents=True)
        (self.drm / "renderD128/device").symlink_to(device)
        stack = {"driver": "595.99.02", "niri": {"pid": 42, "start_ticks": 1},
                 "libraries": {}, "devices": {"intel": {"pci": device.name}}}
        for name in ("before", "after"):
            (self.root / (name + ".json")).write_text(json.dumps(stack))
        self.counts = [dict(stage=s, pid=21, fds={}, device_maps=[], mapped_nvidia_egl=[self.vendor])
                       for s in ("before-count", "after-count", "thread-released", "32s-later-same-process")]
        (self.root / "mixed").mkdir()
        self.case = dict(case="intel-live", status="observed", execution={"returncode": 0}, nvidia_fds=[])
        self.rows = []
        for i in range(1, 4):
            self.rows.extend([{"stage": "nvidia-pixel-verified"},
                              dict(stage="intel-pixel-after-worker", cycle=i, nvidia_count=0,
                                   device_maps=["/dev/dri/renderD128"])])
        self.rows.append(dict(stage="final", mapped=[self.vendor], device_maps=[]))

    def result(self):
        (self.root / "count.log").write_text("EGL devices: 4\n" + "\n".join(map(json.dumps, self.counts)))
        (self.root / "mixed/report.json").write_text(json.dumps(dict(settle=32, cases=[self.case])))
        (self.root / "mixed/intel-live.jsonl").write_text("\n".join(map(json.dumps, self.rows)))
        return released(assess(self.root, self.vendor, self.drm))

    def test_native_screen_only(self):
        self.assertTrue(self.result())

    def test_retained_after_count(self):
        self.counts[-1]["fds"] = {"3": "/dev/nvidiactl"}
        self.assertFalse(self.result())

    def test_unknown_mapping_while_intel_alive(self):
        self.rows[1]["device_maps"].append("/dmabuf:unknown")
        self.assertFalse(self.result())

    def test_worker_still_owns_adapter(self):
        self.rows[3]["nvidia_count"] = 14
        self.assertFalse(self.result())

    def test_missing_draw(self):
        self.rows.pop(0)
        with self.assertRaises(ValueError):
            self.result()

    def test_wrong_vendor(self):
        self.counts[1]["mapped_nvidia_egl"] = ["/wrong/libEGL_nvidia.so.595.71.05"]
        with self.assertRaises(ValueError):
            self.result()

    def test_pid_reuse(self):
        path = self.root / "after.json"
        stack = json.loads(path.read_text())
        stack["niri"]["start_ticks"] += 1
        path.write_text(json.dumps(stack))
        with self.assertRaises(ValueError):
            self.result()
