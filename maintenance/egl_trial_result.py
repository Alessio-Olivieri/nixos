"""Classify the two native experiments, never qualify or act on a compositor."""
import json
from pathlib import Path
import re
import sys


def assess(root, vendor, drm=Path("/sys/class/drm")):
    def load(name):
        return json.loads((root / name).read_text())

    before, after = load("before.json"), load("after.json")
    for key in ("driver", "niri", "libraries", "devices"):
        if before[key] != after[key]:
            raise ValueError(f"{key} changed during test")
    if before["devices"]["intel"]["pci"] != "0000:00:02.0":
        raise ValueError("unexpected Intel device")
    log = (root / "count.log").read_text()
    counts = [json.loads(s) for s in log.splitlines() if s.startswith("{")]
    if (not re.search(r"^EGL devices: [1-9]\d*$", log, re.M)
            or [r["stage"] for r in counts] != ["before-count", "after-count", "thread-released",
                                                "32s-later-same-process"]
            or len({r["pid"] for r in counts}) != 1
            or counts[1]["mapped_nvidia_egl"] != [vendor]):
        raise ValueError("incomplete or mismatched count-only experiment")
    if counts[0]["fds"] or counts[0]["device_maps"]:
        raise ValueError("count child already held GPU resources")
    report = load("mixed/report.json")
    case, = report["cases"]
    if (case["case"] != "intel-live" or case["status"] != "observed"
            or case["execution"]["returncode"] != 0 or report["settle"] < 32):
        raise ValueError("intel-live did not complete as required")
    rows = [json.loads(s) for s in (root / "mixed/intel-live.jsonl").read_text().splitlines()]
    samples = [r for r in rows if r["stage"] == "intel-pixel-after-worker"]
    if ([r["cycle"] for r in samples] != [1, 2, 3]
            or len([r for r in rows if r["stage"] == "nvidia-pixel-verified"]) != 3
            or rows[-1]["stage"] != "final" or vendor not in rows[-1]["mapped"]):
        raise ValueError("missing Intel/RTX samples or mismatched mixed child vendor")

    def non_intel(path):
        node = Path(path)
        if node.parent == Path("/dev/dri"):
            return (drm / node.name / "device").resolve(strict=True).name != "0000:00:02.0"
        return True  # Do not silently attribute an unknown DMA-BUF mapping to Intel.

    return {
        "count_fds": counts[-1]["fds"], "count_maps": counts[-1]["device_maps"],
        "cycle_rtx_fds": [r["nvidia_count"] for r in samples],
        "cycle_non_intel_maps": [[p for p in r["device_maps"] if non_intel(p)] for r in samples],
        "final_rtx_fds": case["nvidia_fds"], "final_device_maps": rows[-1]["device_maps"],
    }


def released(result):
    return not any((result["count_fds"], result["count_maps"], any(result["cycle_rtx_fds"]),
                    any(result["cycle_non_intel_maps"]), result["final_rtx_fds"],
                    result["final_device_maps"]))


if __name__ == "__main__":
    try:
        result = assess(Path(sys.argv[1]), sys.argv[2])
    except (OSError, KeyError, ValueError, IndexError, TypeError) as error:
        sys.exit(f"Inconclusive: {error}")
    print(json.dumps(result, indent=2))
    if not released(result):
        sys.exit("Native release not established; do NOT launch Gaming")
    print("Native driver screen passed; not compositor or guest qualification.")
