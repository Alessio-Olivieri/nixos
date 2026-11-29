#!/usr/bin/env python3
"""Dedicated Precision Stage 2 exercise. Start with python3 -B run.py --help."""
import argparse
import array
import collections
import contextlib
import json
import math
import os
from pathlib import Path
import shlex
import signal
import socket
import subprocess
import sys
import time
import traceback
import uuid

sys.dont_write_bytecode = True
from gpu import GPU, Pixel, fdinfo, poll_fence, witness, colors
from native import clean_environment, graphics_maps, process_identity, device_info

SELF = Path(__file__).resolve()
STATE = Path.home() / ".local/state/precision-egl-driver-tests"
INTS = array.array("i")
TIMEOUT = 8
Stack = contextlib.ExitStack


def log(event, **details):
    print(json.dumps(dict(event=event, pid=os.getpid(), ns=time.monotonic_ns(), **details)),
          flush=True)


def env(gpu, out):
    e, _ = clean_environment(os.environ)
    vendor = {"intel":"50_mesa", "nvidia":"10_nvidia"}[gpu]
    return dict(e, __EGL_VENDOR_LIBRARY_FILENAMES=f"/run/opengl-driver/share/glvnd/egl_vendor.d/{vendor}.json",
                PYTHONDONTWRITEBYTECODE="1", __GL_SHADER_DISK_CACHE="0", MESA_SHADER_CACHE_DISABLE="true",
                XDG_CACHE_HOME=str(out), TMPDIR=str(out))


def snapshot(label, intel=False):
    fds = {}
    for path in Path("/proc/self/fd").iterdir():
        try:
            target = os.readlink(path)
            info = fdinfo(int(path.name))
            fds[path.name] = [target, {k:v.strip() for k,v in info.items()
                              if k.startswith("drm-") or k in ("ino","count","exp_name")}]
        except FileNotFoundError:
            continue
    rows = Path("/proc/self/maps").read_text().splitlines()
    lib = graphics_maps()
    vmas = [r for r in rows if any(x in r for x in ("/dev/dri/", "/dev/nvidia", "dmabuf",
                                                       "/drm", "/i915", "sync_file"))]
    nv_nodes = [device_info("nvidia")["node"]] + [
        str(x.resolve()) for x in Path("/dev/dri/by-path").glob("pci-0000:01:00.0-card")]
    refs = [t for t,_ in fds.values() if t.startswith("/dev/nvidia") or t in nv_nodes]
    bad_maps = [r for r in rows if "nvidia" in r.lower() or any(n in r for n in nv_nodes)]
    log("snapshot", label=label, fds=fds, fd_count=len(fds), vmas=vmas, vma_total=len(rows),
        vendor_libs=lib, nvidia_fds=refs, nvidia_maps=bad_maps)
    if intel and (refs or bad_maps):
        raise RuntimeError("Intel process unexpectedly owns NVIDIA devices/libraries")
    return collections.Counter(t for t,_ in fds.values())


def send(s, kind, fds=(), **data):
    payload = json.dumps(dict(kind=kind, **data)).encode()
    rights = [(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array("i",fds))] if fds else []
    if s.sendmsg([payload], rights, socket.MSG_NOSIGNAL) != len(payload):
        raise RuntimeError("short packet")


@contextlib.contextmanager
def packet(s, kind, count=None):
    data, controls, flags, _ = s.recvmsg(8192,socket.CMSG_SPACE(8*INTS.itemsize),socket.MSG_CMSG_CLOEXEC)
    with Stack() as close:
        fds = []
        for level,typ,raw in controls:
            if (level,typ) != (socket.SOL_SOCKET,socket.SCM_RIGHTS):
                raise ValueError("unexpected control message")
            rights = array.array("i")
            rights.frombytes(raw)
            for fd in rights:
                close.callback(os.close,fd)
                fds.append(fd)
        if flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
            raise ValueError("truncated packet")
        if not data:
            raise EOFError(f"peer closed waiting for {kind}")
        msg = json.loads(data)
        if msg["kind"] == "error":
            raise RuntimeError("worker: "+msg["error"])
        if msg["kind"] != kind or (count is not None and len(fds) != count):
            raise ValueError(f"expected {kind}/{count}, received {msg}/{len(fds)}")
        yield msg,fds


def transmit_fence(s, kind, g, seq):
    f = g.fence()
    try:
        send(s,kind,[f],seq=seq)
    finally:
        os.close(f)


def receive_fence(s, kind, g, seq, drain=False):
    with packet(s,kind,1) as (m,f):
        if m["seq"] != seq:
            raise ValueError(f"{kind}: stale serial {m}")
        if drain:
            poll_fence(f[0])
        g.wait(f[0])


def verified(seq, frames):
    return seq in (1,frames) or seq%16 == 0


def worker(a):
    with socket.socket(fileno=a.sock) as s:
        s.settimeout(TIMEOUT)
        try:
            with Stack() as life:
                g = GPU("nvidia",life,log)
                snapshot("worker-ready")
                with Stack() as shared:
                    msg,f = shared.enter_context(packet(s,"layout"))
                    m = msg["layout"]
                    if not f or any(witness(fd).get("exp_name") != "i915" for fd in f):
                        raise ValueError("expected an Intel-exported source")
                    b = g.image(shared,m,f,a.size,external=True)
                    program = g.sampler(shared)
                    out_meta, out_fds = g.allocate(shared, a.size, local_scanout=True)
                    dest = g.image(shared, out_meta, out_fds, a.size)
                    log("rtx-local-target", layout=out_meta, allocator=g.device["pci"])
                    send(s,"ready")
                    for seq in range(1,a.frames+1):
                        receive_fence(s,"acquire",g,seq)
                        g.sample(b,program,dest,a.size,seq,verified(seq,a.frames))
                        transmit_fence(s,"release",g,seq)
                        if a.fault == "disconnect" and seq == 1:
                            raise ConnectionAbortedError("injected post-submit disconnect")
                    receive_fence(s,"drain",g,a.frames,drain=True)
                snapshot("worker-drained")
                send(s,"drained")
                with packet(s,"stop",0):
                    pass
            snapshot("worker-egl-closed")
            send(s,"bye")
            return 0
        except Exception as e:
            log("worker-error",type=type(e).__name__,error=str(e),traceback=traceback.format_exc())
            if a.fault != "disconnect":
                with contextlib.suppress(OSError):
                    send(s,"error",error=str(e))
            return 2


def halt(p):
    if p.poll() is None:
        try:
            p.wait(timeout=2)
        except subprocess.TimeoutExpired:
            p.terminate()
            try:
                p.wait(timeout=1)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(timeout=2)


def cycle(a,g,cycle_id,fault,observer_life):
    started = time.monotonic()
    with Stack() as resources:
        s,child = socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        resources.callback(s.close)
        resources.callback(child.close)
        s.settimeout(TIMEOUT)
        argv = [sys.executable,"-B",str(SELF),*config_args(a),"--sock",str(child.fileno()),
                "--fault",fault,"--out",str(a.out)]
        logfile = resources.enter_context((a.out/f"worker-{cycle_id:03}.jsonl").open("x"))
        p = subprocess.Popen(argv,pass_fds=(child.fileno(),),env=env("nvidia",a.out),
                             stdin=subprocess.DEVNULL,stdout=logfile)
        child.close()
        resources.callback(halt,p)
        resources.callback(s.close)  # wake peer before wait on any exception
        log("spawn",cycle=cycle_id,worker=p.pid,fault=fault)
        obs = []
        timings = []
        with Stack() as shared:
            m,f = g.allocate(shared,a.size)
            layout = {**m,"planes":[[0,0]]} if fault == "bad-layout" else m
            send(s,"layout",f,layout=layout)
            for fd in f:
                o = os.dup(fd)
                observer_life.callback(os.close,o)
                obs.append(o)
            log("before-intel-image", layout=m, witness=[witness(o) for o in obs])
            b = g.image(shared,m,f,a.size)
            with packet(s,"ready",0):
                pass
            log("active-images", witness=[witness(o) for o in obs])
            snapshot("shared-live",True)
            for seq in range(1,a.frames+1):
                start = time.monotonic_ns()
                g.paint(b,a.size,seq)
                transmit_fence(s,"acquire",g,seq)
                receive_fence(s,"release",g,seq)
                timings.append((time.monotonic_ns()-start)/1e6)
            transmit_fence(s,"drain",g,a.frames)
            with packet(s,"drained",0):
                pass
        log("intel-shared-closed",witness=[witness(o) for o in obs])
        send(s,"stop")
        with packet(s,"bye",0):
            pass
        if p.wait(timeout=TIMEOUT):
            raise RuntimeError(f"worker exit {p.returncode}")
        terminal = [witness(o) for o in obs]
        # fdinfo's count includes the transient fd used by the kernel's fdinfo
        # read on some kernels. Calibrate against an ordinary stand-alone dma-buf.
        log("reaped",worker=p.pid,witness=terminal,cycle=cycle_id)
        return dict(frames=a.frames,verified=sum(verified(i,a.frames) for i in range(1,a.frames+1)),
                    frame_ms=timings,worker=p.pid,cycle_seconds=time.monotonic()-started,
                    final_witness=terminal), obs


def parent(a):
    log("start",generation=os.readlink("/nix/var/nix/profiles/system"),
        kernel=os.uname().release,driver=Path("/sys/module/nvidia/version").read_text().strip(),
        identity=process_identity(os.getpid()), booted=os.path.realpath("/run/booted-system"),
        current=os.path.realpath("/run/current-system"))
    snapshot("pre-EGL",True)
    results = []
    with Stack() as life:
        g = GPU("intel",life,log)
        marker = Pixel(g.api,life)
        red = 1
        marker.paint(red,1-red)
        baseline = snapshot("intel-baseline",True)
        # With no EGL import, hold only one observer past GBM BO destruction.
        with Stack() as control:
            with Stack() as bo:
                _,f = g.allocate(bo,(64,64))
                lone = os.dup(f[0])
                control.callback(os.close,lone)
            ref = witness(lone)
            log("sole-fd-control",witness=ref)
        for idx in range(a.cycles + (1 if a.inject != "none" else 0)):
            with Stack() as observers:
                fault = a.inject if a.inject != "none" and idx == (1 if a.cycles>1 else 0) else "none"
                try:
                    row, fds = cycle(a,g,idx,fault,observers)
                except Exception as e:
                    expected = ((fault == "bad-layout" and "invalid pitch/offset" in str(e))
                                or (fault == "disconnect" and isinstance(e,(EOFError,BrokenPipeError,ConnectionResetError))))
                    log("cycle-error",cycle=idx,error=str(e),expected=expected)
                    if not expected:
                        raise
                    fds = []
                else:
                    if fault != "none":
                        raise RuntimeError(f"injection {fault} not detected")
                    results.append(row)
                g.bind(marker.frame.value)
                marker.verify(red,1-red)
                red = 1-red
                marker.paint(red,1-red)
                log("continuity",cycle=idx,context=g.ctx,fbo=marker.frame.value,red=red)
                if fds:
                    until = time.monotonic() + 2
                    while True:
                        terminal = [witness(fd) for fd in fds]
                        if all(w["count"] == ref["count"] for w in terminal):
                            break
                        if time.monotonic() > until:
                            raise RuntimeError(f"shared references remain: {terminal}; control {ref}")
                        time.sleep(.025)
                    row["post_continuity_witness"] = terminal
                    log("sole-observer",cycle=idx,witness=terminal)
            post = snapshot("post-reap",True)
            if post != baseline:
                raise RuntimeError(f"parent fd targets changed: +{post-baseline} -{baseline-post}")
    snapshot("parent-egl-closed",True)
    lat = sorted(v for r in results for v in r["frame_ms"])
    report = dict(allocator=a.allocator,flow=a.flow,size=a.size,cycles=len(results),
                  frames=len(lat),verified_frames=sum(r["verified"] for r in results),
                  injected=a.inject,frame_ms_p50=lat[len(lat)//2],
                  frame_ms_p95=lat[math.ceil(.95*len(lat))-1],frame_ms_max=lat[-1],
                  control=ref,cycles_detail=results)
    (a.out/"result.json").write_text(json.dumps(report,indent=2)+"\n")
    log("success",**{k:v for k,v in report.items() if k != "cycles_detail"})


def config_args(a):
    return ["--allocator",a.allocator,"--flow",a.flow,"--size",*map(str,a.size),
            "--frames",str(a.frames),"--cycles",str(a.cycles),"--inject",a.inject]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allocator", choices=["intel"], default="intel")
    parser.add_argument("--flow", choices=["intel-to-nv"], default="intel-to-nv")
    parser.add_argument("--size",type=int,nargs=2,default=(256,144))
    parser.add_argument("--frames",type=int,default=8)
    parser.add_argument("--cycles",type=int,default=3)
    parser.add_argument("--inject",choices=["none","bad-layout","disconnect"],default="none")
    parser.add_argument("--trace",action="store_true",help="strace own prototype ioctls and FD passing")
    for option,opts in (("--out",dict(type=Path)),("--sock",dict(type=int)),("--fault",dict(default="none"))):
        parser.add_argument(option,help=argparse.SUPPRESS,**opts)
    a = parser.parse_args()
    if int(Path("/proc/sys/kernel/tainted").read_text()) & (1 << 7):
        sys.exit("Kernel recorded an oops; do not run GPU tests on this boot")
    if not (1 <= a.frames <= 240 and 1 <= a.cycles <= 100 and
            all(2 <= n <= lim and n%2==0 for n,lim in zip(a.size,(3840,2160)))):
        parser.error("limits: 1..240 frames, 1..100 cycles, even dimensions 2..3840 x 2..2160")
    if a.sock is not None:
        return worker(a)
    if a.out:
        parent(a)
        return 0
    os.umask(0o077)
    a.out = STATE/("stage2-"+time.strftime("%Y%m%dT%H%M%S")+"-"+uuid.uuid4().hex[:8])
    a.out.mkdir(mode=0o700)
    (a.out/"command.txt").write_text(shlex.join([sys.executable,"-B",str(SELF),*sys.argv[1:]])+"\n")
    cmd = [sys.executable,"-B",str(SELF),*config_args(a),"--out",str(a.out)]
    if a.trace:
        cmd = ["strace","-f","-yy","-e","trace=ioctl,sendmsg,recvmsg","-o",str(a.out/"trace"),*cmd]
    print(a.out,flush=True)
    with (a.out/"parent.jsonl").open("x") as out,(a.out/"stderr").open("x") as err:
        p = subprocess.Popen(cmd,stdout=out,stderr=err,start_new_session=True,
                             env=env("intel",a.out),stdin=subprocess.DEVNULL)
        try:
            return p.wait(timeout=min(240,15+10*a.cycles+a.frames*a.cycles))
        finally:
            if p.poll() is None:
                os.killpg(p.pid,signal.SIGKILL)
                p.wait(timeout=2)


if __name__ == "__main__":
    sys.exit(main())
