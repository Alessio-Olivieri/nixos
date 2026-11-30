# Isolated Niri output

## Default Precision desktop — 30 November 2026

The working worker is now included directly in **`#precision`**. Use:

```sh
sudo nixos-rebuild switch --flake path:/etc/nixos#precision --no-write-lock-file
```

For boot-only preparation, replace `switch` with `boot`. Select the new normal
Precision entry at the next boot; no worker specialisation selection is needed.
Niri's running process survives a switch. A changed compositor takes effect on
the next Niri login; changed kernel/driver components require a reboot.

`#precision-base` retains the previous desktop. The compatibility target
`#precision-egl-worker` still provides its `egl-worker` specialisation on that
base. Driver experiments also keep using the base; the worker is never layered
over itself. The worker source, pinned driver and guarded handoff are unchanged.

Existing known-good boot entries remain recovery choices. To prepare the
pre-worker desktop explicitly, run:

```sh
sudo nixos-rebuild boot --flake path:/etc/nixos#precision-base --no-write-lock-file
```

Then reboot into its normal entry. The pre-worker desktop is a Linux fallback;
the worker's Gaming acceptance does not apply to its native EGL renderer.

The evidence below records the earlier specialisation-based deployment.
Default-target source validation is recorded in [VALIDATION.md](VALIDATION.md).

## Physical acceptance — 29 November 2026

**PASSED: 3/3 same-session Gaming round trips** on the generation 195
`egl-worker` specialization, with the LG connected. The original implementation
and build checkpoints below are historical. Initial preflight as `lexyo`:
192 running, ordinary parent of 194 selected, original
lock SHA-256 `7600e332101bd7a4623313d5042f06df0e0da68280abcd86ec61585f6f139ace`.
No default VFIO, kernel change, guest disk operation or foreign KMS probe.

## What changed

The default `#precision` uses the existing repository patches and the
`precision-egl-worker-1` binary (also pinned in the controller), exactly as the
compatibility `egl-worker` specialisation does. `#precision-base` keeps the
diagnostic-3 Niri without the worker. The TTY backend
accepts the Intel primary and the RTX by PCI identity. It takes the RTX seat
device for KMS/GBM **without** initializing its EGL renderer. The compositor
selects Mesa for its own GLVND initialization before starting threads, not by
installing a desktop-wide vendor override.

The output uses Smithay’s own primary-plane swapchain. Only GBM allocations
made on the KMS device itself can pass its allocator-only framebuffer exporter.
There is no invalid-modifier, foreign, direct-client or software-scanout fallback.
Each local AR24 tiled slot owns a paired Intel linear AR24 source in its slot
userdata. This makes source age follow the presented slot. Intel composes the
whole scene (including cursor) into that source. Worker registration carries
both layouts and both sets of plane FDs over a private socketpair. The worker
does a GPU-side full-image copy, **not zero-copy**. Intel's acquire fence orders
the sample; the returned RTX completion sync_file is installed on the actual
DRM primary plane. Neither fence alone releases the scanning slot: Smithay
retains it until replaced at pageflip. Presentation callbacks use DRM vblank.
No socket read, GL shader check or blocking fence wait is on the isolated
output's compositor render loop.

Each active external surface has its own worker, distinct pool and completion
channel. EOF/malformed replies do not queue a frame. Late callbacks for a
removed Wayland output cannot submit against a replacement. Output mode/layout
support outside the tested AR24 linear/tiled pair is not claimed. A rejected
modifier must not trigger the ordinary display-only path.

Preflight does not exempt the worker's PID. The compositor cooperatively pauses
its workers while holding the last external frame. The preflight client checks
the peer's PID/UID, waits for drain acknowledgment, and still performs the
independent busy-owner inspection. Closing the pause lease resumes rendering;
the normal ignore operation drops the seat, KMS and workers. The root helper
still requires zero owners. Re-add acknowledgment requires the actual pinned
Niri to reacquire the PCI primary node after its absence under ignore; the old
enabled HDMI layout must also be active unless the monitor is really unplugged.

## Historical evidence and physical continuation

**Live generation 195, 29 November:** Both booted/current resolved to the child
below; system profile remained its parent. Niri PID 3727/start ticks 3230,
Intel/Mesa EGL in Niri, NVIDIA EGL in the independent worker. Both direct GLX
renderers and NVIDIA offload from a user service passed. At 60 Hz the candidate
presented 1,800/1,800, 0 discards, 60.003 fps; p95 16.782 ms vs 16.758 ms on
192. Niri/worker CPU were 6.90/2.06% of one core; RTX mean 29.3%.

The operator wants **1920x1080@74.973**, not the LG's EDID-preferred 60 Hz.
Selected live with `niri msg output HDMI-A-1 mode 1920x1080@74.973`; eDP stayed
1080p60.003. The per-monitor rule in `modules/precision-niri/desktop/config.kdl`
passed the generated normal config check; it is **not in booted 195**. Neither
local customization file was edited. Use `--refresh-mhz 74973` on the same
motion benchmark: first run 64.813 fps, p95 26.700 ms, 282 estimated missed
refreshes; repeat 74.972 fps, p95 13.428 ms, 0 estimated misses. Both were
1,800/1,800, zero discards. Cause of variability unverified. Operator reported
smooth and responsive at 75 Hz. No ordinary-192 75 Hz timing comparison yet.

Actual `precision-windows qualify-niri` **passed** with HDMI connected at
74.973 Hz, both disposable clients open, zero owners at release, positive
`rtx-card-reopened`, same Niri and full original outputs, fresh Intel/NVIDIA
rendering. The qualification did not transfer a PCI function or start Windows.
Evidence: `integration-20261129T114342Z/last-qual-path` and `boot195-*.log`.

**Gaming evidence:** `qual195-FxJX7xZu`, `gaming1-g0lX5ay7`,
`gaming2-tUfKLTAI`, `gaming3-hRotR0Tl` in that integration directory. Three
separate launches (QEMU 7309, 11359, 12304); both PCI functions on vfio-pci.
Each had a fresh persisted no-guest pass; the operator reported moving 3D on
both paths, working viewer keyboard/mouse and responsive Linux, followed by
shutdown from inside Windows. In cycle 2 the Windows adapter query also showed
the physical RTX A4000 driver 32.0.15.8092, status OK. Every guest exited 0,
CUDA verified 32 results on each return, both drivers came back, current
outputs exactly equaled the pre-launch snapshot and both disposable terminals
echoed a fresh token. Same Niri PID/start throughout; a fresh GLX client on
each GPU passed after every return. Last HDMI test: 74.972 fps, 1,800/1,800,
p95 13.460 ms, zero estimated misses. Hardware sequence counter unavailable.
No matching kernel oops, Xid, hang or flip timeout in the boot journal.
Unrelated-to-handoff timing: before first detach the journal did report
touchpad jump warnings and small GL texture update errors; their cause was not
established. The two test windows were closed after acceptance, not before.

**Daily use:** boot the default `#precision` worker desktop, log into Niri and
leave eDP enabled. When using the historical tested 195 specialisation instead,
set the LG mode after login
with `niri msg output HDMI-A-1 mode 1920x1080@74.973` (the monitor defaults
to 60). Run `precision-windows qualify-niri` once for the new session, then
`precision-windows gaming` or **Windows — Gaming**. Inside Windows select
**Windows on laptop** or **Windows on HDMI**. Keep the viewer open; Right Ctrl
toggles input capture. Use Start → Power → Shut down, then wait for
`precision-windows status` to show `stopped` and both recoveries `passed`.

**Persistent 75 Hz build checkpoint:** parent
`/nix/store/cqc5ngskqkcfn53x4bn1nqrp8ghfp562-nixos-system-precision7560-niri-26.05.20260611.a037402`,
child
`/nix/store/kvy93awz9i3wmr1w3yd2815h6r44lwqk-nixos-system-precision7560-egl-worker-niri-26.05.20260611.a037402`
(`integration-20261129T114342Z/candidate-75`). Installed for boot as
**generation 196**, with the same worker Niri binary. The system profile and
worker child matched those store paths. The packaged config names this exact LG
and selects its 74.973 Hz mode. The verified entry for a future boot is
`nixos-generation-196-specialisation-egl-worker.conf`. Do **not** reinstall.
Booted/current remained the tested 195 worker and the running desktop was not
switched. On the first 196 worker login verify the automatic rate using
`niri msg outputs` before `precision-windows qualify-niri`. Automatic selection
on that boot is not yet a physical result. Both the tested 195 worker and
ordinary 192 fallback entries are still installed; ordinary Linux stays default.

### Read-only check on the first 196 worker login

With the same LG connected, verify the expected boot closure, compositor, worker
and **active** 75 Hz mode before qualifying. A pass here is not a GPU handoff.

```sh
cd /etc/nixos
c=/nix/var/nix/profiles/system-196-link/specialisation/egl-worker
w=/nix/store/m5pwmkygwxm99mx6qjx34j4bx1vbraif-precision-egl-output-worker
python3 -B maintenance/egl-worker-live-check.py "$c" "$w" --refresh-mhz 74973
```

### Historical baseline and generation 195 build record

Evidence directories under `~/.local/state/precision-egl-driver-tests/`:

- `gen192-hdmi-motion-20261129T124300-59df87ba`: cleanly destroyed native GLES
  layer, Intel renderer, concurrent eDP 1080p60.003 at (0,0) and LG 1080p60 at
  (1920,0), scale 1. After 120 warm-ups the moving 1280x720 workload got
  1,800 HDMI presentations, 0 discards; 59.999 fps, p50/p95/p99/max intervals
  16.668/16.758/16.812/19.306 ms. Zero **timestamp-estimated** missed refreshes;
  MSC counter unavailable. Niri 15.28% of one CPU core, Niri Intel render
  engine 12.31%; NVIDIA device-wide 26.3% mean from ten samples. Rust compiler
  activity was observed. No input monitoring or human smoothness observation.
- `integration-20261129T114342Z`: identity, physical EOW2 offscreen samples,
  builds and gate logs. Historic native release failures on all three drivers
  remain failures. Do not repeat them.

**Build checkpoint, before boot preparation:** `final-system-build.log` completed
successfully. Exact parent and child:

```
/nix/store/9ccfbjs109fa56dbbn3y4n4jf2sgcp2p-nixos-system-precision7560-niri-26.05.20260611.a037402
/nix/store/bx81d1pivwk1apv6k93gmkrwdi7da62x-nixos-system-precision7560-egl-worker-niri-26.05.20260611.a037402
```

Candidate Niri `77wvj13nwfvmj5nvb8p3z6d4j0kzbq70-niri-26.04`;
worker `m5pwmkygwxm99mx6qjx34j4bx1vbraif-precision-egl-output-worker`.
At that checkpoint the normal validator built the exact 192 closure. Candidate checks included
22 worker, 14 re-open/restore, 75 preflight/admission tests and the normal
upstream package check hooks. `final-eval.json` records that the candidate has
no session-wide EGL vendor override. On **ordinary 192**, fresh Intel GLX,
direct NVIDIA GLX and `systemd-run --user ... nvidia-offload` all returned the
intended hardware renderers; the later 195 results are recorded above.

**Historical one-shot boot of 195; do not repeat boot preparation.** The noninteractive
sudo attempt did not change the profile. The operator then ran the boot command
locally. `system-195-link` and the system profile were independently verified
at the parent above. The boot manager listed both the 195 worker entry and 192.
Immediately before the one-shot reboot request, both booted/current still
matched 192; AC online, Windows stopped, no QEMU or shutdown blocker; Linux
owned both PCI functions. HDMI stayed connected. The one-shot command was
`systemctl reboot --boot-loader-entry=nixos-generation-195-specialisation-egl-worker.conf`.
If Niri or eDP fails, boot
`nixos-generation-192.conf`; do not attempt qualification or Gaming.

The historical build and diagnostic commands below are for reproducing the
195 investigation, **not** for 196 installation or rollback. Build in a fresh
directory so the archived evidence links cannot be overwritten:

```sh
cd /etc/nixos
e="$(mktemp -d)"
nix build --no-write-lock-file --out-link "$e/candidate-final" \
  'path:/etc/nixos#nixosConfigurations.precision-egl-worker.config.system.build.toplevel'
readlink -f "$e/candidate-final" "$e/candidate-final/specialisation/egl-worker"
```

Generation 195 diagnostic commands, as `lexyo` (the benchmark below assumes
the original 60 Hz comparison mode; use `--refresh-mhz 74973` at 75 Hz):

```sh
cd /etc/nixos
e="$HOME/.local/state/precision-egl-driver-tests/integration-20261129T114342Z"
c="$e/candidate-final/specialisation/egl-worker"
python3 -B maintenance/egl-worker-live-check.py "$c" "$e/worker"
precision-windows status
sudo -n /run/current-system/sw/bin/precision-windows-gpu inspect
glx="$(nix build --no-link --print-out-paths --no-write-lock-file \
  'path:/etc/nixos#nixosConfigurations.precision.pkgs.mesa-demos')/bin/glxinfo"
"$glx" -B
nvidia-offload "$glx" -B
systemd-run --user --pipe --wait --collect nvidia-offload "$glx" -B
python3 -B maintenance/egl-hdmi-baseline/run.py --candidate "$c"
```

Check for new DRM errors/oopses, input, cursor (including orientation), real
scrolling and animation with the LG connected. Stop on any fault, missing
output, unverified identity or failed worker; keep logs. If healthy and after
saving the pre-operation state, use **`precision-windows qualify-niri`** with
disposable native and X11 windows open. Inspect its actual persisted report,
original Niri PID/start time, released owners, restored layout, application
responsiveness and fresh offload. Only after a successful no-guest check use
the existing **Windows — Gaming** launcher (`precision-windows gaming`).
Require moving RTX-rendered Windows content via both Looking Glass and HDMI,
actual keyboard/mouse input, clean shutdown *inside Windows*, unchanged host
session/apps, restored Linux bindings/outputs and fresh accelerated rendering.
Repeat the full validated sequence three times. Do not substitute Light, reset
recovery state or kill an owner. Unobserved steps are **UNVERIFIED**.
