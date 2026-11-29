import runpy
import unittest
from pathlib import Path

check_outputs = runpy.run_path(str(Path(__file__).with_name("egl-worker-live-check.py")))["check_outputs"]


class ActiveModeTest(unittest.TestCase):
    def setUp(self):
        self.lg = dict(make="LG Electronics", model="LG FULL HD", serial="0x01010101",
                       logical={"x": 1920}, current_mode=1,
                       modes=[dict(width=1920, height=1080, refresh_rate=hz) for hz in (60000, 74973)])
        self.outputs = {"eDP-1": {"logical": {"x": 0}}, "HDMI-A-1": self.lg}

    def test_selected_not_preferred(self):
        check_outputs(self.outputs, 74973)
        with self.assertRaises(RuntimeError):
            check_outputs(self.outputs, 60000)
        self.lg["current_mode"] = 0
        check_outputs(self.outputs)  # Existing callers do not constrain refresh.
        with self.assertRaises(RuntimeError):
            check_outputs(self.outputs, 74973)

    def test_invalid_selection(self):
        for index in (None, -1, 2, True):
            with self.subTest(index=index), self.assertRaises(RuntimeError):
                self.lg["current_mode"] = index
                check_outputs(self.outputs, 74973)

    def test_other_monitor_or_inactive_internal(self):
        self.lg["serial"] = "other"
        with self.assertRaises(RuntimeError):
            check_outputs(self.outputs, 74973)
        self.outputs["eDP-1"]["logical"] = None
        with self.assertRaises(RuntimeError):
            check_outputs(self.outputs)
