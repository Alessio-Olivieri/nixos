# NVIDIA Linux EGL: device count alone retains five GPU descriptors

Observed 2026-11-29 on a Dell Precision 7560, RTX A4000 Laptop GPU
(`10de:24b7`) with Intel TGL (`8086:9a60`), Linux 6.18.35, NVIDIA
595.71.05, GLVND 1.7.0, egl-gbm 1.1.3, Mesa EGL 26.1.2 and libgbm 26.0.3.
This is a release/hot-removal blocker, not evidence of unbounded growth or
an EGL specification violation. No production fix or driver switch is active.

## Small upstream reproducer

Run `python3 egl-count-fds.py` on a Linux system with NVIDIA EGL available.
Python's standard library suffices; no build, Niri, display server, GL context,
caller-opened GPU node, GBM device or root access is needed. The source in this
checkout is `maintenance/egl-count-fds.py`. Exact invocation for the measured
NixOS generation (normal vendor discovery):

```sh
egl=/nix/store/dpi7sgi4dmnddwjwdi57d8x06sx49vkn-libglvnd-1.7.0/lib/libEGL.so.1.1.0
env -i HOME="$HOME" PATH="$PATH" python3 -B \
  /etc/nixos/maintenance/egl-count-fds.py --egl "$egl"
```

In the same PID: no graphics FDs immediately before
`eglQueryDevicesEXT(0, NULL, &count)`; four devices reported and **three
`/dev/nvidia0` plus two `/dev/nvidiactl`** FDs afterward. `eglReleaseThread()`
returned true. All five were still open after 32 seconds. Selecting only
`10_nvidia.json` for a fresh child reported one device and the same five FDs.
There is no application display to terminate in this reproducer. Exit code 0
means the measurement completed, not that GPU release passed.

In the default-discovery child-only trace the five opens fall between
`client-extensions` (epoch 1795947943.047902) and the count return
(1795947944.519547). First open, stack from caller toward syscall:

```
libEGL.so.1.1.0!eglQueryDevicesEXT+0x102
  libEGL_nvidia.so.595.71.05 [0xab562 ... 0xaaa99; pthread_once on stack]
    libnvidia-glsi.so.595.71.05 [0x4c07c ... 0x404d8]
      libc openat("/dev/nvidiactl", O_RDWR) = 3
```

GLVND v1.7.0 `src/EGL/libegl.c:960-1017,1019-1043` dispatches count to
each device-capable vendor, without adding a device-to-vendor map entry on
the count-only branch. `eglReleaseThread` at line 786 releases calling-thread
state, dispatching to vendors if thread state exists; it is not a per-device
shutdown API. An open stack identifies the call path, not the proprietary
object that ultimately retains the FD.

## Display and render controls

Counts are residual NVIDIA-related FDs **in a still-live test process**,
not total system owners. Unless noted, sampled at 2 s after cleanup.

| Test | Result |
|---|---|
| Client extensions/procedure lookup only | 0 |
| NVIDIA GBM create/destroy, no EGL | 0 graphics FDs (original four-arm capture, 1 s) |
| Device count / full list / PCI identification | 5 / 5 / 6 |
| `EGL_PLATFORM_DEVICE_EXT`: get only / init+terminate / render+cleanup | 6 / 8 / 14 |
| `EGL_PLATFORM_GBM_KHR`: get only / init+terminate / render+cleanup | 6 / 8 / 14 |
| Intel-only context, GLES pixel readback, cleanup | Passed, 0 graphics FDs |
| RTX GLES pixel readback | Passed on both platforms; release failed even with thread release last |
| Intel context remains current while three RTX render workers run and exit in sequence | Old Intel pixel verified and new pixel drawn each cycle. **14 / 14 / 14** while Intel still live, 32 s after each worker exit |
| Separate 32 s count-only / GBM initialize-only runs | 5 / 8 |
| `EGL_EXT_display_alloc` | Unsupported on tested dispatch: not advertised, no destroy entry point. No ordinary handle passed to destroy |

Two enumerated handles matched the RTX PCI address. The original follow-up
probe correctly refused to pick the first; its four unsupported direct/identify
arms are not zero results. The revised probe logs both matches and
disambiguates by a unique `EGL_NV_device_cuda` advertisement, then validates
the display vendor (`NVIDIA`) when initialized and renderer (`NVIDIA RTX A4000
Laptop GPU/PCIe/SSE2`) when current. It does not force the EGL vendor for the
direct-vs-GBM comparison.

An egl-gbm 1.1.3 instrumentation build counted descriptors around its
**imported vendor calls** in `src/gbm-display.c`. With a caller-supplied GBM
device, the initial FD is the caller's render node; `display->fd` is -1.

| Boundary in GBM init-only child | Graphics FDs before -> after |
|---|---|
| `FindGbmDevice`: vendor `QueryDevicesEXT(0, NULL, ...)` | 1 -> 6 (three adapter and two control FDs) |
| List, extension queries | 6 -> 6 |
| First vendor DRM path query | 6 -> 7 (one extra RTX render FD) |
| Inner `GetPlatformDisplay(EGL_PLATFORM_DEVICE_EXT, ...)`; outer registration | 7 -> 7 |
| Inner `Initialize` | 7 -> 9 (two adapter FDs) |
| Inner `Terminate` | 9 -> 9 |
| App releases thread, destroys GBM and closes its own FD | 9 -> 8 |

Stock -> instrumented -> stock replay: **8 -> 8 -> 8** residual FDs in
independent processes; each selected library was verified in that child's
maps. The terminate hook releases its temporary reference after calling inner
terminate. The outer handle may persist, but it does not explain the count-only
case or establish ownership of a specific FD. The render-case residual was
seven adapter, four control, two RTX render and one modeset FD. Stable counts
across cycles are consistent with retained process state; neither its exact
lifetime nor a proprietary reference chain is established.

**Requested vendor behavior:** provide a supported way for a surviving process
to release all kernel references to an idle GPU, including those created by
enumeration with no display, and subsequently rediscover and render on it.
Alternatively document an existing supported sequence and test it against
both the count-only and mixed-GPU cases. Destroying a uniquely allocated
display, if supported end to end in a future stack, would still need the
no-display control. Related [prior report](https://forums.developer.nvidia.com/t/resource-leak-after-destroying-egl-context/335957);
[display allocation specification](https://registry.khronos.org/EGL/extensions/EXT/EGL_EXT_display_alloc.txt).

## Precision qualification and reproduction

The local checkout was already dirty at `851b59f05ab437fa6412dca18f55f11398ce50f6`.
Generation 192 uses nixpkgs `a0374025a863d007d98e3297f6aa46cc3141c2f0`,
Niri 26.04 `precision-gpu-diagnostic-3`, Smithay
`ff5fa7df392cecfba049ffed55cdaa4e98a8e7ef` with the local cleanup patch,
and xwayland-satellite 0.8.1 with the local global-removal backport.
`tty.rs::device_removed` invalidates caches, removes the render node and
re-enumerates. Smithay's `GbmGlesBackend` drops the node entry and prunes
absent renderers; its shared display registry uses weak handles. The prior
removal journal records successful unbind, context destruction, termination
and zero tracked strong display references. Those are userspace milestones,
not the kernel gate.

| Physical stage | Status | Evidence / limit |
|---|---|---|
| Intel primary, Linux GPU bindings | Passed | Niri selected renderD128 (PCI `00:02.0`); its i915 render-engine time advanced. RTX `01:00.0` and audio `.1` bound to `nvidia`/`snd_hda_intel`, alone in IOMMU group 18 |
| Niri release without a guest | Failed (previous qualification); not repeated | `precision-windows qualify-niri` recorded Niri PID 3781 still an owner at 30 s; Linux drivers and display restoration reported. No transfer or guest start |
| Connected external output and layout return | Unverified | Only Intel eDP-1 connected, 1920x1080 @ 60.003 Hz, position 0,0 scale 1. All RTX connectors disconnected |
| Wayland/Xwayland window state, input, new frames across release | Unverified | Niri PID 3781/start 2876, satellite 3930, Xwayland 3932 present. Helper readback is not a desktop-window survival test |
| VFIO, Windows RTX render, Looking Glass input/frames, guest shutdown and Linux reuse | Unverified; 0 full round trips | VM stopped. No candidate passed standalone release, so no detach, bind or guest launch |

The ordinary running Niri held 21 RTX node/control FDs; its 65 dma-buf and
5 sync-file descriptors were not attributed to either adapter. This is **not**
a release-window inventory. No independent conclusion about scanout, leases,
DRM master, fences, other users' FDs or live client migration during release.
No application was stopped. The packaged path is direct QEMU/QMP under a user
systemd unit, not a libvirt domain/hook. `modules/precision-windows/niri_host.py`
owns the validated runtime ignore/restore include; `qualification.py` polls
the root owner gate; `gpu.py::prepare` separately checks group membership,
checks owners, gates normal device opens and rescans before binding. `controller.py`
assigns both functions, `/dev/kvmfr0` and the Looking Glass viewer. These
safeguards were not modified or exercised by a fake transfer.

From the supplied bundle, re-run the independent arms in fresh directories
(refuses overwrites). Only child discovery is overridden in the comparison:

```sh
cd "$HOME/Downloads/precision-egl-codex"
python3 -B draft/probe.py --output repeat-matrix
python3 -B draft/probe.py --case count --case gbm-init --case intel-live \
  --settle 32 --output repeat-deadline
python3 -B draft/probe.py --case count --case gbm-init --trace --output repeat-stacks
(cd draft && nix build --impure --expr 'import ./traced-platform.nix' --out-link ./result-traced)
python3 -B draft/probe.py --case gbm-init --gbm-platform current --output repeat-stock
python3 -B draft/probe.py --case gbm-init --gbm-platform \
  ./draft/result-traced/share/egl/egl_external_platform.d/15_nvidia_gbm.json --output repeat-markers
python3 -B draft/probe.py --case gbm-init --gbm-platform current --output repeat-replay
```

Local evidence: `egl-count-minimal.log`, `egl-count-vendor.log`,
`egl-final-matrix/`, `egl-deadline/`, `egl-stacks/`, `egl-markers/gbm-init.stderr`,
`egl-stock/`, `egl-replay/`, `egl-session.json`. Check each final JSONL status
and child exit separately. The two original evidence archives were hash-verified
and not modified. No upstream submission has been made.

No system rollback or deployment transition is needed. The checkout additions
are this report and the standalone reproducer; neither is in the host build.
The bundle contains the adapted probe, local evidence and a Nix out-link
(`draft/result-traced`, removable with `unlink draft/result-traced` from the
bundle). No activation, compositor restart or driver change. Retained system
generations 183-192 use the same 595.71.05 kernel module. A 580.142 user library
in the store is not a compatible live driver A/B. Another driver requires a
separately built matching kernel/userspace test generation and a separately
approved deployment/boot, not library substitution into this session.
