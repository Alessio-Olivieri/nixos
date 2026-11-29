"""Run one private, non-interactive native EGL baseline on gen192's physical LG output."""
import csv
import argparse
import hashlib
import json
import math
import os
import pwd
import shutil
import socket
import statistics
import struct
import subprocess as sp
import time
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = Path.home() / ".local/state/precision-egl-driver-tests"
TARGET = "HDMI-A-1"
WARMUP = 120
TOTAL = WARMUP + 1800
HZ = os.sysconf("SC_CLK_TCK")
BUILD_UIDS = {p.pw_uid for p in pwd.getpwall() if p.pw_name.startswith("nixbld")}
BUILD_NAMES = {"cc1plus", "cc1", "rustc", "cargo", "ninja", "make", "ld", "ld.lld", "clang", "clang++"}
SOURCES = ("motion.c", "build.sh", "run.py")


def write(path, data):
    with path.open("x") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def metadata(candidate, refresh_mhz):
    generation = (candidate or Path("/nix/var/nix/profiles/system-192-link")).resolve(strict=True)
    if not all(Path(p).resolve() == generation for p in ("/run/current-system", "/run/booted-system")):
        raise RuntimeError("expected generation is not both booted and active")
    if socket.gethostname() != "precision7560":
        raise RuntimeError("not precision7560")
    outputs = json.loads(sp.check_output(["niri", "msg", "--json", "outputs"], timeout=4))
    o = outputs[TARGET]
    if not outputs.get("eDP-1", {}).get("logical") or (o["logical"]["x"], o["logical"]["y"]) != (1920, 0):
        raise RuntimeError("expected the original dual-display layout")
    m = o["modes"][o["current_mode"]]
    if (o["make"], o["model"], m["width"], m["height"], m["refresh_rate"], o["logical"]["scale"],
        o["vrr_enabled"]) != ("LG Electronics", "LG FULL HD", 1920, 1080, refresh_mhz, 1, False):
        raise RuntimeError(f"LG output is not in the expected fixed 1080p mode ({refresh_mhz} mHz)")
    drm = [p for p in Path("/sys/class/drm").glob("card*-" + TARGET)
           if (p / "status").read_text().strip() == "connected"]
    if len(drm) != 1:
        raise RuntimeError("expected one connected physical HDMI-A-1")
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(os.environ["NIRI_SOCKET"])
        pid, uid, _ = struct.unpack("3i", s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if uid != os.getuid() or Path(f"/proc/{pid}/comm").read_text().strip() != "niri":
        raise RuntimeError("unexpected Niri socket peer")
    worker = None
    if candidate:
        exe = Path(f"/proc/{pid}/exe").resolve()
        if (exe != (generation / "sw/bin/niri").resolve() or
                "precision-egl-worker-1" not in sp.check_output([exe, "--version"], text=True)):
            raise RuntimeError("candidate compositor does not match the live IPC peer")
        children = set()
        for task in Path(f"/proc/{pid}/task").glob("*/children"):
            try:
                children.update(map(int, task.read_text().split()))
            except FileNotFoundError:
                continue
        matching = []
        for child in children:
            p = Path("/proc") / str(child)
            try:
                if (b"--parent-dest" in (p / "cmdline").read_bytes().split(b"\0") and
                        "libEGL_nvidia.so" in (p / "maps").read_text()):
                    matching.append(child)
            except FileNotFoundError:
                continue
        if len(matching) != 1:
            raise RuntimeError("expected one active RTX worker in the comparison topology")
        worker, = matching
    return dict(at=datetime.now().astimezone().isoformat(), host=socket.gethostname(),
                booted_and_active=str(generation), profile=os.readlink("/nix/var/nix/profiles/system"),
                niri_pid=pid, niri_exe=os.readlink(f"/proc/{pid}/exe"), worker_pid=worker, connector=drm[0].name,
                pci=(drm[0]/"device/device").resolve().name, name=TARGET, make=o["make"],
                model=o["model"], mode=m, vrr=o["vrr_enabled"], logical=o["logical"],
                dri_prime=os.environ.get("DRI_PRIME"), logical_cpus=os.cpu_count(), ticks_per_sec=HZ)


def process(pid):
    p = Path("/proc") / str(pid)
    ticks = sum(map(int, (p / "stat").read_text().rsplit(")", 1)[1].split()[11:13]))
    engines = {}
    for fd in (p / "fd").iterdir():
        try:
            if not os.readlink(fd).startswith("/dev/dri/"):
                continue
            fields = dict(line.split(":", 1) for line in (p / "fdinfo" / fd.name).read_text().splitlines()
                          if line.startswith("drm-"))
        except (FileNotFoundError, PermissionError):
            continue
        if "drm-client-id" not in fields:
            continue
        key = "/".join(fields[k].strip() for k in ("drm-pdev", "drm-client-id"))
        if key not in engines:
            engines[key] = {k[11:]: int(v.split()[0]) for k, v in fields.items()
                            if k.startswith("drm-engine-") and v.split()[-1] == "ns"}
    return dict(cpu_ticks=ticks, engine_ns=engines)


def sample(client, niri, gpu, worker=None):
    row = dict(mono_ns=time.monotonic_ns(), load=os.getloadavg(),
               cpu_ticks=list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9])),
               workload=process(client), compositor=process(niri))
    if worker:
        row["worker"] = process(worker)
    uids = 0
    names = Counter()
    for p in Path("/proc").glob("[0-9]*"):
        try:
            uids += p.stat().st_uid in BUILD_UIDS
            name = (p / "comm").read_text().strip()
            if name in BUILD_NAMES:
                names[name] += 1
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    row.update(nixbld_process_count=uids, visible_build_tools=names)
    if gpu and shutil.which("nvidia-smi"):
        try:
            value = sp.check_output(["nvidia-smi", "-i", "00000000:01:00.0",
                                     "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                                    text=True, timeout=1.5, stderr=sp.DEVNULL)
            row["hdmi_nvidia_device_busy_pct"] = int(value.strip())
        except (sp.SubprocessError, ValueError):
            row["hdmi_nvidia_device_busy_pct"] = None
    return row


def summarize(out, rows, refresh_mhz):
    with (out / "frames.csv").open() as f:
        frames = sorted(csv.DictReader(f), key=lambda r: int(r["frame"]))
    if [int(r["frame"]) for r in frames] != list(range(TOTAL)):
        raise RuntimeError("incomplete frame feedback")
    measured = frames[WARMUP:]
    presented = [r for r in measured if r["status"] == "presented"]
    if len(presented) < 2 or any(r["sync_output"] != TARGET for r in presented):
        raise RuntimeError("insufficient identified presentations")
    intervals = [int(b["presentation_ns"]) - int(a["presentation_ns"])
                 for a, b in zip(presented, presented[1:])]
    if min(intervals) <= 0:
        raise RuntimeError("nonmonotonic presentation feedback")
    seq = [int(r["sequence"]) for r in presented]
    steps = [b - a for a, b in zip(seq, seq[1:])]
    valid_msc = min(seq) > 0 and min(steps) > 0
    missed = sum(s - 1 for s in steps) if valid_msc else None
    estimate = sum(max(0, round(ns * refresh_mhz / 1e12) - 1) for ns in intervals)
    ns = sorted(intervals)
    data = dict(workload="1280x720 EGL/GLES2 native window, moving scissored bar, swap interval 1",
                warmup_submissions=WARMUP, warmup_presented=sum(r["status"] == "presented" for r in frames[:WARMUP]),
                submissions=len(measured), presented=len(presented), discarded=len(measured)-len(presented),
                sync_output=TARGET, presentation_span_s=sum(ns)/1e9,
                fps_between_first_last=len(ns)*1e9/sum(ns), msc_missed_refreshes=missed,
                msc_gap_events=sum(s>1 for s in steps) if valid_msc else None,
                mode_refresh_mhz=refresh_mhz, timing_estimated_missed_refreshes=estimate,
                refresh_ns_histogram=Counter(r["refresh_ns"] for r in presented),
                feedback_flags_histogram=Counter(r["flags"] for r in presented),
                interval_ms={k: ns[math.ceil(q*len(ns))-1]/1e6 for k,q in
                             (("p50",.5),("p95",.95),("p99",.99),("max",1))},
                input_latency="unverified; no input monitoring",
                visual_quality="unverified; no visual observation or capture")
    steady = [r for r in rows if int(measured[0]["submit_monotonic_ns"]) <= r["mono_ns"]
              <= int(measured[-1]["submit_monotonic_ns"])]
    if len(steady) >= 2:
        a, b = steady[0], steady[-1]
        dt = b["mono_ns"] - a["mono_ns"]
        metrics = dict(sample_span_s=dt/1e9, samples=len(steady))
        for key in ("workload", "compositor", "worker"):
            if key not in a:
                continue
            metrics[key+"_cpu_pct_of_one_core"] = (b[key]["cpu_ticks"]-a[key]["cpu_ticks"])*1e11/HZ/dt
            first, last = a[key]["engine_ns"], b[key]["engine_ns"]
            metrics[key+"_engine_pct_of_wall"] = {
                f"{client}/{engine}": (last[client][engine]-v)*100/dt
                for client in first.keys() & last.keys() for engine,v in first[client].items()
                if engine in last[client]}
        delta = [y-x for x,y in zip(a["cpu_ticks"], b["cpu_ticks"])]
        metrics["host_cpu_busy_pct_excluding_iowait"] = 100*(1-(delta[3]+delta[4])/sum(delta))
        values = [r["hdmi_nvidia_device_busy_pct"] for r in steady if r.get("hdmi_nvidia_device_busy_pct") is not None]
        metrics["hdmi_nvidia_device_busy_pct"] = (dict(samples=len(values), mean=statistics.mean(values),
                                                        min=min(values), max=max(values)) if values else None)
        metrics.update(loadavg_start=a["load"], loadavg_end=b["load"],
                       nixbld_process_count_max=max(r["nixbld_process_count"] for r in steady),
                       build_tools_seen=sorted(set().union(*(r["visible_build_tools"] for r in steady))))
        data["steady_resource_samples"] = metrics
    write(out/"summary.json", data)
    return data


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, help="exact built egl-worker specialization")
    parser.add_argument("--refresh-mhz", type=int, choices=(60000, 74973), default=60000)
    args = parser.parse_args()
    candidate = args.candidate
    meta = metadata(candidate, args.refresh_mhz)
    run = datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8]
    out = STATE / (("candidate" if candidate else "gen192") + "-hdmi-motion-" + run)
    out.mkdir(parents=True, exist_ok=False)
    print("Evidence:", out, flush=True)
    write(out/"start.json", meta)
    write(out/"source-sha256.json", {f: hashlib.sha256((HERE/f).read_bytes()).hexdigest() for f in SOURCES})
    build = HERE / ("build-" + run)
    build.mkdir()
    rows = []
    try:
        with (out/"build.log").open("x") as log:
            sp.run(["bash", HERE/"build.sh"], cwd=build, stdout=log, stderr=sp.STDOUT, check=True)
        with (out/"frames.csv").open("x") as frames, (out/"client.log").open("x") as log, \
             (out/"resources.jsonl").open("x") as samples:
            env = dict(os.environ, MESA_SHADER_CACHE_DISABLE="true")
            env.pop("WAYLAND_DEBUG", None)
            child = sp.Popen([build/"motion", str(args.refresh_mhz)], stdout=frames, stderr=log, env=env)
            try:
                while child.poll() is None:
                    try:
                        r = sample(child.pid, meta["niri_pid"], len(rows)%3 == 0, meta["worker_pid"])
                    except (FileNotFoundError, ProcessLookupError):
                        if child.poll() is not None:
                            break
                        raise
                    rows.append(r)
                    samples.write(json.dumps(r)+"\n")
                    samples.flush()
                    try:
                        child.wait(timeout=1)
                    except sp.TimeoutExpired:
                        pass
                if child.returncode:
                    raise RuntimeError(f"workload exited {child.returncode}; see client.log")
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
        post = metadata(candidate, args.refresh_mhz)
        write(out/"end.json", post)
        if any(post[k] != meta[k] for k in ("niri_pid","connector","pci","mode","niri_exe","worker_pid")):
            raise RuntimeError("session/output changed")
        print(json.dumps(summarize(out, rows, args.refresh_mhz), indent=2))
    finally:
        for name in ("layer.h","layer.c","presentation.h","presentation.c","xdg.c","motion"):
            (build/name).unlink(missing_ok=True)
        build.rmdir()


if __name__ == "__main__":
    main()
