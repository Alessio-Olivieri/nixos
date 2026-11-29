# Windows Gaming — physical driver trials and recovery, 2026-11-29

## Current checkpoint: Stage 2 offscreen worker passed on recovered generation 192

Recovery verified: boot and current closure both match 192, driver 595.71.05,
Niri PID 3753, eDP active, both GLX renderers hardware accelerated, both RTX
functions Linux-bound, no new kernel oops or GPU hang in this boot's journal.
Windows stopped. The prepared profile remains 194's ordinary Linux parent.
The R620 worker files were interrupted drafts. On recovered 192 the completed
offscreen prototype passed **100 independent worker restarts**, with 32
changing 1920x1080 frames per worker. Intel allocated a linear i915 AR24
DMA-BUF; the RTX process sampled it into its own explicitly modified, tiled
GBM buffer allocated with rendering and scanout usage. The two processes
exchanged plane layout, DMA-BUF FDs and native acquire/release fences over a
private seqpacket socket. Sampled pixels at both ends of 300 frames matched
the expected changing colors. No CPU frame copy, KMS commit or physical
presentation. After each worker was reaped the same Intel context/pixel
survived. The Intel process returned to eight FDs with zero NVIDIA FD/mapping
matches; **all 100** DMA-BUFs returned to the calibrated single-observer refcount
before the observer closed. Immediate worker exit alone had not proved this.
Malformed layout was rejected. A separate three-worker run with 360 frames
and 27 pixel-verified frames passed across an injected worker disconnect.

Final evidence under `~/.local/state/precision-egl-driver-tests/`:
`stage2-20261129T123441-d7502ce9` and `stage2-20261129T123513-a98c0fc2`.
Each includes `command.txt`, raw per-process JSONL and `result.json`. Three
protocol/metadata tests passed; the intact normal validator returned the
unchanged generation 192 closure. No new GPU hang/oops observed in this
boot and no non-cooperating application was stopped.

The offscreen loop's measured message/fence turnaround was p50 0.19 ms,
p95 58.45 ms, max 73.23 ms (100-worker run). This is **not** screen frame
pacing: it includes IPC and occasional synchronous pixel verification and
doesn't wait for physical presentation. It proves neither 60 Hz nor a
performance regression. **Next: integrate the isolated output path and
measure real HDMI**, not repeat these driver/prototype experiments.
Use `~/Downloads/precision-egl-codex/WINDOWS-GAMING-STAGE2-CONTINUE.md`.

Both driver trials are complete. **Do not rerun them or start Windows.**
Generation 194 `egl620` booted with matching kernel module, Mesa and NVIDIA
GLX renderers, 32/64-bit vendor libraries and Niri PID 3672/start ticks 3190.
Count-only: five FDs, no device VMAs. Mixed: 14/14/14 NVIDIA FDs and 7/7/7
device VMAs at 32 s; Intel survived and all three fresh RTX draws passed.
Raw evidence: `test-620-8WFhhwYg/` beside the R595 result below.

The first Stage 2 native display-only experiment **failed unsafely**. On R620,
testing secondary-GPU framebuffer registration for an Intel-owned buffer
without presenting it produced two kernel oopses in the NVIDIA DRM path.
Neither test reported a usable framebuffer. No mode or output change was
requested. The internal panel and Niri IPC still responded, but this kernel
is not a safe basis for more GPU tests. Do not retry the experiment or use
the vanilla Niri display-only fallback for this GPU. Do not force a driver
unload, secondary GPU reset or unbind. Windows remained stopped.

Why this changes the implementation choice: locked Niri `src/backend/tty.rs`
has a `render_node: None` path. It allocates linear buffers on the primary GPU,
then asks Smithay `backend/drm/exporter/gbm.rs` to register the foreign buffer
on the output device. That path is not a suitable implicit fallback here.
Instead, use the DRM compositor's primary-plane render/damage boundary
(`smithay/src/backend/drm/compositor/mod.rs`, `render_frame`) to keep the Intel
composition buffer separate from the NVIDIA-local presentation buffer. Preserve
the render fence, add a worker-completion fence for KMS and recycle buffers
only after their consumer releases them. Do not fall back to full-frame CPU
copies. This is a proposed integration boundary, not a working compositor.

**Historical recovery instruction (already completed):** AC online; normal generation 192 retained. Save progress and
use a normal systemd reboot to `nixos-generation-192.conf` for one boot. Do
not force shutdown if it stalls. This does not alter generation 194's normal
Linux default. No reboot here is a same-session handoff.

**Next commands after logging into Niri as `lexyo`:**

```sh
test "$(realpath /run/booted-system)" = "$(realpath /nix/var/nix/profiles/system-192-link)" &&
test "$(realpath /run/current-system)" = "$(realpath /run/booted-system)" &&
test "$(cat /sys/module/nvidia/version)" = 595.71.05 &&
systemctl --user show niri.service -p ActiveState -p MainPID &&
niri msg outputs && precision-windows status &&
sudo -n /run/current-system/sw/bin/precision-windows-gpu inspect
```

Resume the worker prototype under `maintenance/egl-worker-prototype/` after
checking the new boot journal and GPU health. Prototype design: Intel draws
into an **Intel-owned** shareable buffer; isolated NVIDIA worker samples it
and renders into an **RTX-local** target. Explicit fences for reuse, no CPU
frame copies, no KMS operations on foreign buffers. Prove process exit and
fresh worker startup repeatedly before integrating Niri or moving any device.
The HDMI cable was absent; external pacing, integration and guest handoff
remain unverified. Connect the normal HDMI monitor for comparison on the
healthy baseline, not to troubleshoot the faulted kernel.

## First driver result

Generation 193 booted `egl595`
on Linux 6.18.35; the test verified both 32/64-bit NVIDIA userspace and the
live module. Direct Intel and RTX GLX passed. Count-only reported 5 residual
FDs (3 adapter, 2 control), no device VMAs. In `intel-live` each RTX worker drew
on the A4000, exited and left **14/14/14 FDs and 7/7/7 VMAs** (2 adapter,
5 control mappings) in the surviving process at 32 seconds. The same Intel
context preserved its old pixel and drew a new one each time. This repeats the
595.71.05 FD failure; the seven mappings are new measurements, not inferred
baseline data. Niri PID 3756/start ticks 3806 stayed unchanged throughout.
Both PCI functions remained Linux-bound; only eDP was connected.
Evidence: `~/.local/state/precision-egl-driver-tests/20261129-stage1/test-595-SkAtEmjW/`.
No no-guest qualification, VFIO transfer, guest launch or HDMI performance
claim on this driver. Normal, non-specialized 192/193 are rollback choices.

## Second trial — exact continuation

**Pre-reboot checkpoint:** step 1 is complete; do not prepare another
generation. `system-194-link` was verified at the expected parent; both the
`egl620` entry and generation 192 were listed. Immediately before requesting
the one-shot reboot, 193 `egl595` was still running, AC was online, only eDP
was active, the guest was stopped, no QEMU was present and logind listed no
shutdown blocker. After login start at step 3.

The full R620 system build passed. Its normal parent is
`/nix/store/90r8n8gxwvjmyam4slgn7mgrxx6mhrnp-nixos-system-precision7560-niri-26.05.20260611.a037402`;
its `egl620` child is
`/nix/store/4k9yw5ih1y318vhs4whzpvhxk6xsqjhn-nixos-system-precision7560-egl-620.73.04-niri-26.05.20260611.a037402`.
Verified the child module version `620.73.04`, `6.18.35` vermagic and both
userspace architectures in the built closure. The R620 test refused to run on
the still-active R595 system, as intended. Build and identity logs:
`620-build.log`, `620-eval.json`, `620-closure-check.log` in the same evidence
directory. A built module is **not** evidence of release on hardware.

1. Prepare the normal parent (boot only, not switch):
   `sudo nixos-rebuild boot --flake 'path:/etc/nixos#precision-egl620' --no-write-lock-file`.
   Expect `system-194-link`; confirm the profile points to the exact parent
   above, and `systemctl --no-pager reboot --boot-loader-entry=help` lists
   `nixos-generation-194-specialisation-egl620.conf` and the normal 192
   fallback. Stop if anything differs.
2. With AC online, no running guest/QEMU, no shutdown block inhibitor and the
   result checkpoint saved, request the single trial boot:
   `systemctl reboot --boot-loader-entry=nixos-generation-194-specialisation-egl620.conf`.
3. Log into Niri as `lexyo`; resume the agent with **“rebooted, resume”**.
   The next test command is `bash /etc/nixos/maintenance/egl-driver-test.sh 620.73.04`.
   Check for existing complete `test-620-*/` evidence before running again.
   Do not launch Windows. If release fails on R620 too, begin the two Stage 2
   investigations; first prove any candidate release path or explicit DMA-BUF
   worker on the hardware outside Niri. If release passes, qualify Niri without
   a guest before the first Gaming attempt.

The one-shot selection leaves ordinary Linux as the default. If the R620
desktop fails to start, select the **non-specialized generation 192** in
systemd-boot. To withdraw newly prepared 194 while the system profile is still
194, `sudo nixos-rebuild boot --rollback` returns boot preparation to **193's
normal parent**. If the profile has since changed, do not roll it back blindly.

## Historical handoff: generation 193 prepared, 192 still running

The explicit-flake `boot` succeeded. The system profile is `system-193-link`
at the verified normal parent. The boot manager listed both
`nixos-generation-193-specialisation-egl595.conf` and `nixos-generation-192.conf`.
Immediately before the one-shot reboot, 192 was still booted/current, AC was
online, Windows was stopped, no QEMU was present and no shutdown block
inhibitor was listed. Do **not** repeat the generation preparation. Target:
`/nix/store/f4r52akqayjvl1iqr8m4a56pzp5cp1w5-nixos-system-precision7560-egl-595.99.02-niri-26.05.20260611.a037402`.
After login to Niri, run `bash /etc/nixos/maintenance/egl-driver-test.sh 595.99.02`.
If this terminal agent does not reconnect, resume from step 4 below.

## State and evidence before boot preparation

- Booted/current/default: generation 192, kernel 6.18.35, NVIDIA 595.71.05,
  Niri 26.04 `precision-gpu-diagnostic-3`, PID 3781/start ticks 2876,
  `jy3q0bdvjzfc0958fvlbdzxh7v176q40-niri-26.04/bin/niri` in the store.
  Satellite PID 3930, Xwayland 3932. AC online. `precision-windows status`:
  stopped; no live QEMU. Do not remove the installation lock.
- `0000:00:02.0` i915, group 2; `0000:01:00.0` and `.1`, group 18 contains
  exactly the RTX `10de:24b7` (nvidia) and `10de:228b` (snd_hda_intel).
  Root inspect: Niri, PID 1 and logind PID 1932; no process terminated. In
  normal desktop operation Niri itself had 21 RTX descriptors and 22 named
  NVIDIA VMAs. Those are **not** release-window samples. The archived failed
  qualification listed only Niri at the deadline; it reported display and
  binding restoration. Only Intel eDP-1 at 1920x1080/60.003 Hz is connected.
- Existing dirty checkout `851b59f`, original `flake.lock` SHA-256
  `7600e332101bd7a4623313d5042f06df0e0da68280abcd86ec61585f6f139ace`.
  The normal output still resolves to **exactly** generation 192. The trial
  parent is also normal 595.71.05; its added boot menu child has 595.99.02.
- Evidence directory `~/.local/state/precision-egl-driver-tests/20261129-stage1/`:
  `preflight.log`, `baseline-glx.log`, versioned NVIDIA metadata and checksums,
  `595.99.02-runfile.json`, `595-build.log`, `595-closure-check.log` and the
  normal/native validation logs. Intact release-followup validator exit 0;
  native-diagnostics validator 44 passed; separate source rerun 122 controller
  and 9 Niri tests passed. The seven new verdict regressions passed, and the
  wrapper refused to run against the wrong boot (192). The intact validator
  passed again after adding the trial outputs. No fallback generations removed.

| Driver | Official availability and build | Native result |
|---|---|---|
| 595.71.05 | normal baseline | FAILED historically: count 5 after 32 s; RTX 14/14/14 beside the surviving Intel context |
| 595.99.02 | exact release booted and version matched, gen 193 `egl595` | FAILED: count 5; RTX 14/14/14, 7 mappings each; Intel continuity and RTX hardware reinitialization PASSED |
| 620.73.04 | exact official release booted on 194 `egl620`, both userspace architectures verified | FAILED: count 5; RTX 14/14/14, 7 mappings each; Intel continuity and RTX hardware reinitialization PASSED |

For each version `<v>` the vendor publishes
`https://download.nvidia.com/XFree86/Linux-x86_64/<v>/`: `README/supportedchips.html`
lists `24B7` as NVIDIA RTX A4000 Laptop GPU, `README/minimumrequirements.html`
lists Linux 4.15+, and `README/kernel_open.html` describes module flavors.
`NVIDIA-Linux-x86_64-<v>.run.sha256sum` supplies the flat runfile checksum.
The 595 ancillary pins were calculated from the matching source archives; the
620 companion pins match [nixpkgs production](https://github.com/NixOS/nixpkgs/commit/b723e5d671e99c27ec7d980c3e1766256d7c0f42).
Use the *locked host*'s `nvidiaPackages.mkDriver` (`maintenance/egl-driver-trial.nix`),
not a newer nixpkgs input or a vendor installer executed against the system.

## First-trial commands (historical)

Keep AC connected. Connect and power the normal external HDMI monitor if
available: measure the native accelerated baseline **before changing the
compositor**, at the same mode and topology as the candidate. Lack of HDMI
does not block the standalone EGL release test.

1. Prepare the **parent** full system, boot only; this requires ordinary local
   sudo authentication. Do **not** run `switch` or boot the child as default.

   ```sh
   sudo nixos-rebuild boot --flake 'path:/etc/nixos#precision-egl595' --no-write-lock-file
   ```

   The initial `--store-path` invocation tried to resolve `nixos-config` on
   this rebuild frontend and failed **before** creating 193. The explicit
   flake invocation above was tested in `build` mode; its exact result was
   `/nix/store/mpyyvvi2kpia6k2wpryx95hqs6pb29d8-nixos-system-precision7560-niri-26.05.20260611.a037402`.

2. Before reboot, verify the expected profile and write the actual generation
   and next command to the evidence directory. Expected next generation 193,
   with 192 retained; refuse any unexpected profile. Only the next boot selects
   the trial. A normal subsequent boot uses the normal Linux parent.

   ```sh
   (
     set -eu
     d="$HOME/.local/state/precision-egl-driver-tests/20261129-stage1"
     test "$(readlink -f /nix/var/nix/profiles/system)" = "$(readlink -f "$d/system-595")"
     test "$(readlink /nix/var/nix/profiles/system)" = system-193-link
     entry=nixos-generation-193-specialisation-egl595.conf
     sudo test -f "/boot/loader/entries/$entry"
     test "$(cat /sys/class/power_supply/AC/online)" = 1
     test "$(precision-windows status | python3 -c 'import json,sys; print(json.load(sys.stdin)["state"])')" = stopped
     if pgrep -f '^[^ ]*qemu-system-' >/dev/null; then echo 'Guest running: do not reboot' >&2; exit 1; fi
     printf 'Prepared gen 193; currently gen 192; one-shot %s.\nAfter Niri login: bash /etc/nixos/maintenance/egl-driver-test.sh 595.99.02\n' "$entry" > "$d/next-boot.txt"
     sudo systemctl reboot --boot-loader-entry="$entry"
   )
   ```

3. After login to **Niri**, from a terminal as `lexyo`:

   ```sh
   bash /etc/nixos/maintenance/egl-driver-test.sh 595.99.02
   ```

   The test refuses a different boot, current closure, kernel, module, mapped
   NVIDIA EGL library, or wrong 32/64-bit vendor libraries. It runs Intel and
   PRIME GLX, the existing count-only reproducer (32 s), and the supplied
   `draft/probe.py --case intel-live --settle 32` with device VMA observations.
   The mixed test checks a retained Intel pixel and a new draw after each of
   three fresh RTX contexts. Inspect `test-595-*/` (including both renderers,
   `count.log`, `mixed/intel-live.jsonl` and the verdict). A completed probe
   process or a suspended adapter does not prove release.

4. Resume the agent with: **“Continue /etc/nixos/docs/niri/EGL-DRIVER-TRIAL.md
   after the 595 driver boot; inspect hardware results and follow
   WINDOWS-GAMING-PROMPT.md.”** If the test was not yet run, run it once.
   On native release failure, preserve results then build the independent
   `path:/etc/nixos#nixosConfigurations.precision-egl620.config.system.build.toplevel`
   with `--no-write-lock-file --out-link "$d/system-620"`. Record a **new**
   generation/boot checkpoint for that specific trial. If 595 releases, skip
   the second boot; proceed to real qualification and physical acceptance.
   Do not treat either a native screen or `qualify-niri` as evidence that
   Windows rendered on the RTX.

**Rollback:** Before boot preparation no runtime rollback is needed. After
one-shot trial boot, reboot to the normal non-specialized entry (or explicitly
select generation 192). If withdrawing 193 as the prepared default while the
system profile is *still exactly 193*, use `sudo nixos-rebuild boot --rollback`
and verify it selects 192. Never roll back an unrelated newer generation.
Leave all existing boot entries, guest assets and local edits intact.
