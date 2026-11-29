"""Bounded Niri display release/return qualification; never transfers the GPU."""
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time


LINUX_DRIVERS = {"0000:01:00.0": "nvidia", "0000:01:00.1": "snd_hda_intel"}
SAFE_STATES = {"not-started", "stopped", "guest-failed"}
INTERRUPTS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


def write_json(path, value):
    """Replace evidence atomically and durably before changing the live include."""
    fd, temporary = tempfile.mkstemp(prefix=".handoff-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(temporary).unlink(missing_ok=True)


def inspect_linux(config, timeout=8):
    # Deliberately do not call the controller's unbounded GPU action wrapper.
    result = subprocess.run(
        ["/run/wrappers/bin/sudo", "-n", config["gpu_helper"], "inspect"],
        capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError("GPU inspection failed: " + (result.stderr + result.stdout).strip())
    inspected = json.loads(result.stdout)
    if inspected.get("drivers") != LINUX_DRIVERS:
        raise RuntimeError("Unexpected NVIDIA driver binding: " + str(inspected.get("drivers")))
    if not isinstance(inspected.get("owners"), list):
        raise RuntimeError("GPU inspection did not return an owner list")
    return inspected


def qualify_niri(controller, verify):
    """Run a supervised compositor-only cycle using the existing guarded helper.

    Display helpers are bounded by the controller (30s detach, 45s restore);
    root inspections/logind queries have 8s limits and owner release has a 30s
    total deadline. No guest assets, VFIO operations, or driver writes are used.
    """
    config, state = controller["CONFIG"], Path(controller["STATE"])
    if not config.get("gaming_enabled") or not config.get("niri_gaming_enabled"):
        raise RuntimeError("Niri Gaming qualification requires both Gaming and Niri Gaming opt-ins")
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (state / "installation.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("The Windows installation is already in use") from None
        status_path = state / "status.json"
        previous = json.loads(status_path.read_text()) if status_path.exists() else {"state": "not-started"}
        if not isinstance(previous, dict) or previous.get("state") not in SAFE_STATES:
            raise RuntimeError("Previous Windows/GPU/display state needs inspection before qualification; existing recovery evidence was preserved")
        if controller["external_vm_running"]():
            raise RuntimeError("The existing Windows installation is already open in another QEMU/Quickemu process")

        expected_pid = verify(config)
        display = controller["host_display"]
        snapshot = display("snapshot")
        if snapshot.get("backend") != "niri" or snapshot.get("niriPid", snapshot.get("shellPid")) != expected_pid:
            raise RuntimeError("Qualification requires the same verified Niri session")
        inspected = inspect_linux(config)
        logind = subprocess.run(
            [config["systemctl"], "show", "--property=MainPID", "--value", "systemd-logind.service"],
            capture_output=True, text=True, timeout=8)
        try:
            logind_pid = int(logind.stdout.strip())
        except ValueError:
            logind_pid = 0
        if logind.returncode or logind_pid <= 0:
            raise RuntimeError("Cannot verify the systemd-logind process before display release")
        busy = controller["non_compositor_owners"](inspected["owners"], expected_pid, logind_pid)
        if busy:
            raise RuntimeError("NVIDIA has non-compositor owners; close them before qualification: " + json.dumps(busy))

        # Nothing above this point overwrites earlier recovery/report evidence.
        snapshot_path = state / "linux-displays-before-gaming.json"
        report_path = state / "niri-handoff-check.json"
        report = {"state": "running", "started": time.time(), "niriPid": expected_pid,
                  "snapshot": str(snapshot_path), "guestStarted": False, "gpuTransferred": False,
                  "displayRestored": False, "linuxDriversVerified": False, "restored": False}
        pending = {"state": "qualifying-niri", "mode": "qualification", "pid": os.getpid(),
                   "report": str(report_path), "snapshot": str(snapshot_path)}
        old_handlers = {number: signal.getsignal(number) for number in INTERRUPTS}
        restore_needed = False
        failure = None
        recovery_state = None

        def interrupted(number, _frame):
            raise RuntimeError("Qualification interrupted by " + signal.Signals(number).name)

        try:
            for number in INTERRUPTS:
                signal.signal(number, interrupted)
            try:
                snapshot["layoutDetached"] = True
                write_json(snapshot_path, snapshot)
                restore_needed = True
                write_json(status_path, pending)
                write_json(report_path, report)
                display("detach", snapshot)
                deadline = time.monotonic() + 30
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise RuntimeError("NVIDIA owners did not release within 30 seconds; Gaming remains unqualified")
                    inspected = inspect_linux(config, timeout=min(8, remaining))
                    report["ownersAfterRelease"] = inspected["owners"]
                    if time.monotonic() > deadline:
                        raise RuntimeError("NVIDIA owner inspection exceeded the release deadline")
                    if not inspected["owners"]:
                        break
                    time.sleep(min(0.25, max(0, deadline - time.monotonic())))
                if verify(config) != expected_pid:
                    raise RuntimeError("Niri changed during display release")
            except BaseException as error:
                failure = str(error) or type(error).__name__
            finally:
                # One interrupt requests cleanup. Repeated interrupts must not
                # interrupt the single bounded restoration attempt.
                for number in INTERRUPTS:
                    signal.signal(number, signal.SIG_IGN)
                if restore_needed:
                    try:
                        display("restore", snapshot)
                        if verify(config) != expected_pid:
                            raise RuntimeError("Niri changed during display restoration")
                        report["displayRestored"] = True
                    except BaseException as error:
                        recovery_state = "display-recovery-failed"
                        report["displayRestoreError"] = str(error) or type(error).__name__
                        failure = (failure + "; " if failure else "") + "Display restoration failed: " + report["displayRestoreError"]
                    try:
                        inspect_linux(config)
                        report["linuxDriversVerified"] = True
                    except BaseException as error:
                        recovery_state = "gpu-recovery-failed"
                        report["linuxDriversError"] = str(error) or type(error).__name__
                        failure = (failure + "; " if failure else "") + "Linux GPU binding could not be verified: " + report["linuxDriversError"]
                    if recovery_state:
                        write_json(status_path, dict(pending, state=recovery_state, error=failure))
                    else:
                        snapshot["layoutDetached"] = False
                        write_json(snapshot_path, snapshot)
                        write_json(status_path, previous)
                        report["restored"] = True
                report.update(state="failed" if failure else "passed", finished=time.time())
                if failure:
                    report["error"] = failure
                if recovery_state:
                    report["recoveryState"] = recovery_state
                write_json(report_path, report)
        finally:
            for number, handler in old_handlers.items():
                signal.signal(number, handler)
        if failure:
            raise RuntimeError(failure + "\nQualification report: " + str(report_path))
        return report
