# Precision Niri integration

**Current, 30 November:** `#precision` imports the existing isolated-worker module
directly, so the normal rebuild and boot entry use the working worker. The old
ordinary host definition is `#precision-base`; compatibility and driver-trial
outputs extend that base to avoid applying the worker overlay twice. GNOME and
existing known-good generations remain fallback choices. This is a source
promotion, not another physical test or a change to the worker implementation.

The 195 `egl-worker` specialization passed all three same-session Gaming round
trips with eDP and the LG at 74.973 Hz. On a new worker login use
`precision-windows qualify-niri` before Gaming; see [operation and evidence](EGL-WORKER.md).

**Historical isolated candidate checkpoint:** The ordinary HDMI moving-content baseline
and new EOW2 two-slot smoke test are complete. Follow [EGL-WORKER.md](EGL-WORKER.md)
for the separate candidate, physical comparison, guarded no-guest qualification,
and return to generation 192. Do not select either driver trial or repeat the
foreign-buffer test. Do not launch Gaming on the strength of the baseline.

**Historical sequence (29 November):** follow [the driver checkpoint](EGL-DRIVER-TRIAL.md)
before the historical steps below. `egl595` failed native release on generation
193. `egl620` reproduced it on 194. The native foreign-buffer display-only
trial caused kernel faults. Recovery to normal 192 and the separate-renderer
prototype are complete. Next: integrate the proven Intel-owned source,
RTX-local output path in a reversible Niri candidate, and collect real HDMI
baseline/candidate presentation measurements. Keep the direct foreign
framebuffer path disabled. Do not
repeat 595.71.05 diagnostics or attempt a guest on a failed native screen. A
promising driver still requires no-guest `precision-windows qualify-niri` and
full physical acceptance. If both drivers fail, compare the supported EGL
lifetime path and a real isolated DMA-BUF renderer prototype before integrating
anything into Niri. A separate VFIO boot is not approved.

Updated 28 November 2026 from the latest `/etc/nixos` preparation; earlier
source-integration work is retained as history below.

## Goal and current boundary

Use the normal `#precision` configuration for the Niri desktop and its supporting
services. Keep the existing GDM/GNOME/PaperWM session available until the laptop's
camera, sleep/resume, external displays and Windows GPU return have passed the
physical acceptance checklist. This is one integrated source tree, not another
trial flake or a sequence of appended overrides.

The established `niri-trial` names remain for configuration files and user units
to preserve continuity with the installed trial. They are now owned by the
repository's `modules/precision-niri` module.

## Ownership

| Owner | Responsibility |
| --- | --- |
| `modules/precision-niri` | Niri KDL, Waybar, launcher, notifications, wallpaper, lock and idle policy, common settings and power menus |
| `modules/niri-replacements` | Bluetooth UI, KDE Connect, shared theme helper, Night Light, private clipboard history, QR, headset and charging menus |
| `modules/niri-auth` | Explicit PAM policy, protected Howdy models, enrollment launcher, bounded Niri face-authentication broker |
| `modules/precision-windows` and `precision-windows.nix` | Existing Windows guest, compositor admission, GPU handoff/recovery, Looking Glass, USB and sleep inhibition |
| Existing hardware/graphics modules | PCI/IOMMU topology, NVIDIA configuration, disks, swap/hibernation and platform power policy |

The shared GNOME manager gains an opt-in safe theme helper. Only the Precision
integration selects it; other hosts retain their existing choice. The lock file
and the underlying GPU root helper are unchanged.

## Work completed in source

- Consolidated replacement services and settings access. Bluetooth opens
  Overskride directly; it does not depend on the GNOME Bluetooth panel.
- Added scheduled/manual Catppuccin switching with preservation of unknown user
  CSS, scheduled Night Light, capability-aware headset controls and battery-aware
  charging controls through the existing privileged helper.
- Corrected QR handling to preserve complete symbols, newlines and UTF-8, with
  private temporary files and cleanup.
- Added idle dim/restore without overwriting a later manual brightness change.
  Manual sleep waits for locking; the physical power key follows logind's
  hibernate policy and existing inhibitors.
- Added a face-only privileged broker for the unprivileged Swaylock PAM client.
  The fixed `lexyo` account is resolved from the installed account database;
  no numeric UID is assigned or changed. Password authentication remains.
- Strengthened Niri GPU admission, exact configuration/socket/session checks,
  validation before runtime KDL changes, and persistent display-recovery failure
  handling. GPU recovery and display recovery remain separate results.

## Remaining sequence

1. **Complete:** merge this source update into the actual `/etc/nixos`, preserving
   local edits and live customizations. The guarded updater applied 37 targets
   with a receipt and backup.
2. **Complete:** run the intact validator and complete Precision build on the
   laptop. The fresh 28 November candidate updated exactly 8 targets, the
   validator exited 0, and all 239 focused checks passed: 122 Windows Python, 16
   JavaScript, 51 satellite, 24 replacement, 17 GPU-indicator and 9 Niri/config
   cases. Authentication/broker checks and generated KDL parsing also passed.
3. **Complete build preparation:** generation **192** is verified at
   `/nix/store/hyrr56jf2r6cx151dwkb6z2cskmf0dsn-nixos-system-precision7560-niri-26.05.20260611.a037402`.
   It uses Niri runtime marker `precision-gpu-diagnostic-3`, candidate
   `2026-11-28.3`, and fix `79aaba68930a674540f7deac8a5dd6106cf15dd7`.
   `/run/booted-system` and `/run/current-system` remain generation 191 at
   `/nix/store/qmz9av0xj6l4dnkjflsjl5cgil0ma0w7-nixos-system-precision7560-niri-26.05.20260611.a037402`;
   its marker is historical `precision-gpu-diagnostic-2`. No activation,
   switch, reboot, release/run or Windows action occurred. The 30-second
   deadline and `flake.lock` remain unchanged.
4. **Next supervised check exactly:** keep AC connected, deliberately boot 192,
   verify the active Niri marker, and, only if the desktop/X11 are healthy,
   perform one disposable X11 window release/return cycle. No Windows. Stop
   before Windows if NVIDIA ownership remains or health is uncertain. Collect
   with `collect.sh` after the check. Do not run `qualify-niri` or restart
   Niri/Xwayland as setup.
5. Preserve the existing explicit
   `services.precision-windows.niriGamingEnabled = true`; permission does not
   mark Gaming qualified. Any later broader Windows qualification is a separate
   reviewed step after the bounded cycle. NVIDIA release/hardware is unqualified;
   the distinct helper gap is that restoration can acknowledge an already-matching
   output layout before GPU re-add ends. Return the opt-in to false if that later
   qualification remains failed or unknown.
6. If boot preparation must be withdrawn, use
   `sudo nixos-rebuild boot --rollback`. This changes boot preparation only; do
   not switch or reboot merely to update documentation.
7. Consider retiring GNOME/PaperWM only after the full physical matrix passes.

The downloaded docs bundle's stale `diagnostic-2`/`.2` references are historical
discrepancy only, not proof of fresh generation 192. Current build evidence is
recorded in `STATUS.md`; feature coverage is in
`PARITY.md`. Neither a source review nor a successful build proves hardware
acceptance.
