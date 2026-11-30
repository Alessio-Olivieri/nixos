# Precision Niri validation and physical qualification

## Default-worker source promotion — 30 November 2026

| Check | Result |
|---|---|
| Full promoted `#precision` toplevel derivation evaluation, using the existing lock offline | PASSED; evaluation, not a full build |
| Default Niri, worker, Windows controller and generated Niri configuration against the old worker specialisation | PASSED; identical derivations and output paths |
| `precision-base` against the previous ordinary `precision` | PASSED; identical full system derivation |
| Compatibility `precision-egl-worker` child against the previous worker child | PASSED; identical full system derivation |
| Historical driver trials | PASSED; both retain the native renderer without the isolated worker |
| Niri session command and keep-running policy | PASSED; same executable/configuration, `restartIfChanged = false` |
| NVIDIA driver, kernel, PCI identities and Gaming flags | PASSED; unchanged from the old worker specialisation |
| Lock, hardware, GPU/Windows sources, worker implementation, monitor and shortcut files | PASSED; byte-identical to the uploaded baseline |
| Guarded updater behavior | PASSED, 12 focused checks including clean local-edit merge, idempotence, conflict refusal, ownership/mode and Git preservation, exact restore and concurrent-edit protection |
| Application of this payload to the uploaded tree and a tree with local edits | PASSED, 10 rehearsal checks including exact desired-tree result, merge/refusal, repeated apply, and restoration of the original local edits |
| Authentication and replacement-service check outputs | PASSED; authentication check reused from the store and replacement-system check built offline |
| Full promoted system build, laptop activation, boot and another physical Gaming cycle | NOT RUN by this source update |

`#precision` is now the normal worker desktop. `#precision-base` retains the
previous ordinary desktop, while `#precision-egl-worker` keeps the compatibility
specialisation. The existing generated-config and worker checks were compared
by derivation identity; they were not rebuilt remotely. The promoted system's
runtime packages match the old worker child; generated manual/help packages
account for the different system derivation. The worker's earlier
three physical round trips below are retained as historical evidence, not
counted as new tests of this source promotion.

## Isolated-output candidate (29 November; supersedes the older topology)

| Check | Result |
|---|---|
| Ordinary 192 dual-output baseline, LG HDMI-A-1 at 1080p60, eDP active | PASSED for actual presentation feedback: 1,800/1,800, no discards; hardware missed-refresh counter unavailable |
| Packaged EOW2 paired-layout registration, Intel acquire + RTX completion, two-slot reuse and clean restart | PASSED offscreen; eight full-size copies, 16 corner pixels checked |
| Linux external display, scrolling, cursor and input | PASSED by operator at 60 and 74.973 Hz. Matching 60 Hz runs presented all 1,800 frames at ~60 fps. Two 75 Hz runs reached 74.97 fps, one reached 64.81 fps; no discards in any. Numeric input latency and ordinary 75 Hz baseline UNVERIFIED. |
| Candidate vendor/FD/mapping census and fresh Linux offload | PASSED: Mesa EGL in Niri, NVIDIA EGL in separate worker, direct Intel/RTX GLX, including RTX from a user service |
| No-guest release and positive RTX re-open | PASSED before each launch: empty owner list, same verified Niri, full saved 75 Hz layout |
| Guest hardware, input and both screens | PASSED all three: graphics/audio bound to VFIO; operator saw moving RTX 3D on Looking Glass and direct HDMI, used keyboard and mouse and reported responsive Linux. Cycle 2 Windows adapter query: `NVIDIA RTX A4000 Laptop GPU`, OK, 32.0.15.8092. |
| Clean in-guest shutdown, Linux drivers, CUDA, outputs and applications | PASSED **3/3**, QEMU exits 0; `nvidia`/`snd_hda_intel`, same Niri PID/start, same original windows, native/X11 echo tests, fresh Intel/NVIDIA direct rendering. No reboot or compositor restart. |

Use [the candidate checkpoint](EGL-WORKER.md). An offscreen copy or a Linux
HDMI animation is not evidence that the Windows guest rendered anything.

## Historical driver-trial physical status, before 195

| Acceptance check | Result |
|---|---|
| Ordinary accelerated rendering on both Linux GPUs | PASSED on 192 and gen 193 `egl595`: GLX direct, Intel UHD TGL and NVIDIA RTX A4000 Laptop |
| No-guest NVIDIA release on 595.71.05 | FAILED (existing retained report, not rerun); no VFIO transfer |
| Fresh RTX hardware render and same Intel context/pixel survives each worker, 595.99.02 | PASSED, 3/3 |
| Native release, 595.99.02 | FAILED: count-only 5 FDs; 14 FDs and 7 NVIDIA mappings in each mixed cycle at 32 s |
| Accelerated Linux rendering, Intel continuity and RTX reinitialization on 620.73.04 | PASSED, gen 194 `egl620`, three live Intel/RTX cycles |
| Native release on 620.73.04 | FAILED: 5 count-only FDs; 14 FDs and 7 VMAs in every mixed cycle |
| Native display-only cross-GPU framebuffer feasibility, R620 | FAILED: kernel faults; this path must not be used for HDMI |
| Process-isolated, offscreen Intel-to-RTX render and resource release | PASSED, 192: 100 restarts, 3,200 frames, 300 color-checked; same Intel context, final shared-buffer refcount 1/1 and no NVIDIA FDs/VMAs in Intel process each cycle |
| Isolated worker error/restart handling | PASSED for invalid layout and injected disconnect; not a compositor failure-recovery test |
| HDMI performance, simultaneous displays, frame pacing, dropped frames, utilization, input latency | UNVERIFIED; NVIDIA connectors physically disconnected |
| Surviving responsive Wayland/X11 applications, same Niri PID/start time and responsive Intel desktop during handoff | UNVERIFIED |
| Safe VFIO transfer, Windows physical RTX detection and moving accelerated 3D | UNVERIFIED |
| Continuously updated Looking Glass frames, keyboard/mouse and direct HDMI Gaming | UNVERIFIED |
| In-guest clean shutdown, Linux bindings, original outputs, surviving apps and fresh RTX rendering after return | UNVERIFIED |

**Complete Gaming round trips: 0/3.** See [driver checkpoint](EGL-DRIVER-TRIAL.md)
for test commands and raw records. Do not launch Gaming until no-guest
qualification succeeds. The dated material below describes earlier work.

## Evidence rules

This document is the single physical acceptance checklist for the integrated
Precision candidate. No item below is marked passed by source inspection, mocked
tests or a successful Nix build. Record the booted generation, date, display and
accessory arrangement, observed result, and useful log for each completed item.
Final automated build results and exact test counts are maintained in `STATUS.md`.

### Fresh 28 November candidate preparation

The guarded update touched exactly **8 target paths** and the intact validator
exited **0**. The **239 focused checks** passed: 122 Windows Python, 16
JavaScript display-consistency, 51 satellite, 24 replacement, 17 GPU-indicator
and 9 Niri/configuration cases. Authentication/broker checks, the full generated
KDL parser and the complete Precision toplevel also passed.

The fresh generated KDL selects
`/nix/store/94szinmsbvz65kils63xax38csbinly8-xwayland-satellite-0.8.1/bin/xwayland-satellite`.
Its Niri package is
`/nix/store/jy3q0bdvjzfc0958fvlbdzxh7v176q40-niri-26.04`, with runtime marker
`precision-gpu-diagnostic-3`, candidate `2026-11-28.3`, and fix
`79aaba68930a674540f7deac8a5dd6106cf15dd7`. The 30-second qualification
deadline is unchanged. `flake.lock` is unchanged.

The resulting toplevel is
`/nix/store/hyrr56jf2r6cx151dwkb6z2cskmf0dsn-nixos-system-precision7560-niri-26.05.20260611.a037402`
and is **boot-prepared as generation 192**. The system profile now resolves to
192, while both `/run/booted-system` and `/run/current-system` independently
remain generation 191 at
`/nix/store/qmz9av0xj6l4dnkjflsjl5cgil0ma0w7-nixos-system-precision7560-niri-26.05.20260611.a037402`.
That currently booted Niri is the historical `precision-gpu-diagnostic-2`.
No switch, activation, reboot, qualification, GPU action, Niri/Xwayland restart,
or Windows launch was performed on the fresh candidate.

The earlier supervised 30-second qualification **failed** with Niri PID 3672
still owning NVIDIA; no guest started and no GPU transferred. It is historical
failure evidence, not evidence for candidate 192. NVIDIA release/hardware stays
unqualified and no hardware release/run was performed in this preparation. The
restoration-acknowledgment gap is distinct: the helper accepts an already-matching
output layout before GPU re-add ends. The prior satellite exit 101 is unresolved.
Stale `diagnostic-2`/`.2` references in the downloaded docs bundle are only a
historical bundle discrepancy, not candidate configuration proof.

Use `pending`, `pass`, `fail`, or `N/A`, with a reason. The laptop battery was
removed in the reported setup: battery discharge and charge-threshold tests are
**N/A until a battery is installed**. Keep AC connected throughout checks.
Generation 192 is verified boot-prepared but not booted; all physical checks for
it remain **pending**. Earlier observations do not establish acceptance of this
candidate.

The checks below are ordered to preserve a working desktop and password recovery.
Do not automate reboot, logout, PAM enrollment, sleep, GPU detachment, VM launch,
firmware writes or failure injection. A human at the laptop chooses each physical
step after saving work. Code review/building can proceed without those actions.

## 1. Build and identify the candidate

Build the normal `#precision` target and its focused gates from the actual local
repository, using a `path:` reference so newly added files are included. Keep the
input lock and existing unrelated edits. These commands build/check without
activating a generation:

```sh
cd /etc/nixos
python3 -B -m unittest discover -s modules/precision-windows/tests -p 'test_*.py'
python3 -B -m unittest discover -s modules/precision-niri/desktop -p 'test_*.py'
nix build --no-link --no-write-lock-file \
  'path:/etc/nixos#nixosConfigurations.precision.config.system.build.precisionNiriCheck'
nix build --no-link --no-write-lock-file \
  'path:/etc/nixos#nixosConfigurations.precision.config.system.build.precisionNiriAuthCheck'
nix build --no-link --no-write-lock-file \
  'path:/etc/nixos#checks.x86_64-linux.precision-windows-safety'
nix build --no-link --no-write-lock-file \
  'path:/etc/nixos#checks.x86_64-linux.precision-gpu-indicator'
nix build --impure --no-link --no-write-lock-file \
  --file /etc/nixos/modules/niri-replacements/tests/evaluate.nix \
  --argstr machinePath /etc/nixos
nix build --no-link --no-write-lock-file \
  'path:/etc/nixos#nixosConfigurations.precision.config.system.build.toplevel'
```

Review the full diff and build output before installation. The fresh 28
November validator exited 0, the guarded update changed exactly 8 target paths,
and all 239 focused cases plus the normal full build passed. Its toplevel is:

```text
/nix/store/hyrr56jf2r6cx151dwkb6z2cskmf0dsn-nixos-system-precision7560-niri-26.05.20260611.a037402
```

`flake.lock` is unchanged and the 30-second deadline is preserved. The exact
boot-preparation command completed without switching the active system:

```sh
sudo nixos-rebuild boot --flake path:/etc/nixos#precision --no-write-lock-file
```

The system profile now identifies **generation 192** at the path above.
`/run/booted-system` and `/run/current-system` remain generation 191 at
`/nix/store/qmz9av0xj6l4dnkjflsjl5cgil0ma0w7-nixos-system-precision7560-niri-26.05.20260611.a037402`.
No switch, activation or reboot was performed, so a successful build/boot does
not prove the candidate runs.

For the next supervised check, keep AC connected, deliberately boot 192, and
verify that active Niri reports `precision-gpu-diagnostic-3`. Keep generation
191 available as fallback and retain GNOME in GDM. If desktop or X11 health is
uncertain or NVIDIA ownership remains, stop before Windows. Otherwise, perform
only one disposable X11 window release/return cycle; no Windows. Collect with
`collect.sh` after the check. This is not a command to activate or run anything
now.

If generation 192 must be withdrawn after boot preparation, the generation
rollback command is:

```sh
sudo nixos-rebuild boot --rollback
```

For a source rollback, stop further edits and use the applicable backup receipt
as authority: restore only changed paths with a `before` hash from `files/<path>`
and remove only newly created paths whose `before` is `null`, after checking the
recorded current hash. Retain modes, ownership and unrelated content; do not
overwrite `/etc/nixos` with the backup directory wholesale. Rerun the validation
and build gates after a reviewed source rollback. If a booted candidate fails
physical qualification, select the retained prior generation from the boot menu
or use the reviewed generation rollback from a recovery session. Never run
`switch` or reboot merely to prepare this report.

After the intentional boot, inspect from a terminal in a fresh Niri session:

```sh
readlink -f /run/current-system
readlink -f /nix/var/nix/profiles/system
printf '%s\n' "$XDG_CURRENT_DESKTOP" "$XDG_SESSION_TYPE"
systemctl --user show niri.service -p ActiveState -p MainPID -p InvocationID
niri validate --config "$HOME/.config/niri-trial/config.kdl"
niri msg outputs
systemctl --user --no-pager --failed
systemctl --no-pager status precision-niri-face.socket
```

- [ ] Record the booted generation and confirm this is a fresh Niri session.
- [ ] Record the explicit diagnostic Niri Gaming opt-in for generation 192;
  permission must remain independently guarded by admission and does not count
  as qualification.
- [ ] Inspect `~/.config/niri-trial/windows-gpu.kdl`: Linux ownership requires the canonical empty management comment, not an `ignore-drm-device` block. Do not delete unknown contents or a recovery record to silence an error.
- [ ] Confirm the internal Intel panel is active and Linux owns both NVIDIA functions before any Windows test.

Read-only Windows/GPU observations:

```sh
precision-windows status
sudo -n /run/current-system/sw/bin/precision-windows-gpu inspect
cat /run/gpu-indicator/status.json
readlink /sys/bus/pci/devices/0000:01:00.0/driver
readlink /sys/bus/pci/devices/0000:01:00.1/driver
cat /sys/bus/pci/devices/0000:01:00.0/power/runtime_status
cat /sys/bus/pci/devices/0000:01:00.1/power/runtime_status
ls -l /dev/kvmfr0
```

Do not use `nvidia-smi` as a passive idle-power observation: an active GPU probe
can disturb the state being measured. The `inspect` action checks state and
owners; `prepare`, `release`, VM launch, USB selection and shutdown are actions.

## 2. Desktop and devices

- [ ] One Waybar and notification daemon; launcher, files, browser, settings and power menus work. `Win+Q` closes the focused window.
- [ ] Verify German symbols explicitly, then focus/move, width presets, maximize/fullscreen, floating/tabbed layout, overview and all ten workspace shortcuts.
- [ ] Internal-only and each intended external-monitor arrangement: mode, scale, physical layout, focus, movement, unplug/replug and desktop continuity. Identify which physical ports are NVIDIA-wired.
- [ ] Audio output/input, mute, microphone mute, playback, brightness and F9 profile changes; repeat after a sleep cycle.
- [ ] `Win+S` Bluetooth opens Overskride. Pair and reconnect the actual accessory, test its function, then repeat after sleep. Preserve the existing BlueZ power-on-boot preference unless deliberately changed.
- [ ] KDE Connect discovery, pairing and transfer; test the needed phone features and confirm the Niri daemon does not remain active in GNOME. Existing GSConnect state may not constitute KDE Connect pairing.
- [ ] Light/dark theme switching and local-time scheduling; verify GTK3/GTK4 appearance, preserved custom CSS and open applications. A theme change must not terminate applications.
- [ ] Night Light schedule is 20:00–06:00 local time at 3509 K. Observe tint on each Linux-owned display; use the menu to disable it for this login, verify neutral color, then restore the schedule. Guest-owned NVIDIA output has Windows' own display/color policy.
- [ ] `Win+V` clipboard selection for intended content types, application-marked sensitive offers excluded, and history gone after full logout. Do not use real secrets as test content.
- [ ] QR encoding (`Win+Shift+Q`) and selected-screen decoding (`Win+Ctrl+Shift+Q`); verify exact decoded content and no residual capture files after completion/cancellation.
- [ ] Supported USB headset: discovery, battery/status and only supported controls. Unplug during a menu interaction and verify a clear failure without applying a setting to another device. Unsupported devices are reported, not claimed to work.
- [ ] Charging menu with no battery reports that controls are unavailable. With a battery later installed, test an operator-selected temporary preset, required authorization and firmware readback; restore the configured 75–80% preference. Do not perform charging writes while the battery is absent.
- [ ] File chooser, browser/OBS screen sharing, screenshot permissions, removable media and keyring-dependent applications in each intended display arrangement.

## 3. Authentication and power

Keep a known working password and a local text-console recovery route before
this phase. Do not send passwords, face images, biometric models or credential
files to a coding agent. Face recognition is convenience authentication and does
not eliminate the password or necessarily unlock the password-encrypted keyring.

- [ ] Verify that `/dev/video2` is the actual IR stream and that the emitter works. Record a stable device identity if available; do not guess a replacement node.
- [ ] Preserve existing enrolled models. If enrollment is needed, the operator runs `precision-howdy-enroll`, approves elevation and completes the camera step. The fixed account selection and root-owned model directory must remain intact.
- [ ] Lock with `Win+Alt+L`. Press **Enter** to begin face authentication. Verify a correct face succeeds and an incorrect/unavailable face does not.
- [ ] Enter the normal password and verify recovery when face recognition fails. An empty password must be rejected when face authentication has not succeeded. Test a missing/unavailable camera and a deliberately unavailable broker only during a supervised recovery test. A broker failure/timeout must fall through to password.
- [ ] Verify the authenticated local Niri session is required; other users, remote/non-Niri sessions and unrelated processes cannot obtain a success response. The source tests cover policy branches; physical observation covers the real session metadata and unit.
- [ ] GDM/login/sudo retain the intended face-before-password behavior. Additional PAM consumers remain excluded unless explicitly configured. Verify normal password fallback and expected keyring prompts.
- [ ] At roughly four idle minutes, internal backlight dims; activity restores its prior value unless the user changed it while dimmed. At five minutes the session locks; at ten minutes displays blank and wake correctly.
- [ ] Keep-awake prevents the intended idle actions; ordinary idle behavior resumes when it is released.
- [ ] The power-menu Suspend and Hibernate choices establish the lock first. Test each separately, returning to a locked session with applications, input, audio and displays preserved.
- [ ] Test lid close/open separately. Test the physical power button's logind hibernate behavior with work saved; verify inhibitors and wake/lock behavior.
- [ ] Fifteen-minute automatic hibernation occurs only with a present, discharging battery, available hibernation and no blocking inhibitor. **N/A with the removed battery or on AC.**

A camera or face-broker problem is not grounds to make Swaylock setuid, grant
unprivileged access to models, remove the final PAM denial rule, or accept empty
passwords. Use the retained password route and repair the identified failure.

## 4. Windows Light and USB

The operator starts **Windows — Light** after saving any guest work. Light uses
the existing disk/OVMF/TPM and QXL/SPICE; NVIDIA remains available to Linux.

- [ ] Guest boots with the existing identity and data; input, resize, network and SPICE HDA audio work.
- [ ] Linux NVIDIA ownership, external Linux display and existing applications remain unchanged.
- [ ] TI-Nspire CX II `0451:e022`: attach before launch, insert after launch, unplug/replug and use another USB port. Verify the actual Windows calculator application, not just a QEMU device listing.
- [ ] Test **Windows — TI-Nspire USB** pause/resume. Avoid also forwarding the calculator through a second SPICE USB path.
- [ ] DualShock 4 `054c:09cc`: test each controller, both together, hotplug/reconnect and actual guest input. Player order may change after reconnect.
- [ ] Closing the viewer requests clean Windows shutdown. Confirm guest exit and return of USB devices to Linux. A delayed shutdown must not permit a second copy of the same disk/TPM.

## 5. Supervised Niri Gaming qualification

### A. Use generation 192 for the next supervised check

The 28 November source deliberately preserves
`services.precision-windows.niriGamingEnabled = true`. This permission is not a
qualification declaration. The **next** supervised check is narrower than the
later full Gaming qualification checklist below:

1. Keep AC connected and save work; preserve generation 191/GNOME as fallback.
2. Deliberately boot generation 192 and start a fresh Niri session. Verify the
   active Niri marker is `precision-gpu-diagnostic-3`, then verify the running
   package and generated configuration match generation 192.
3. Confirm desktop and X11 are healthy and inspect NVIDIA ownership. If health is
   uncertain or NVIDIA ownership remains, stop before Windows and collect
   evidence; do not weaken or clear a recovery state to continue.
4. Only if those gates pass, perform **one disposable X11 window release/return
   cycle**. No Windows launch. Collect with `collect.sh` after the check.

Do not run `qualify-niri`, start/restart Niri or Xwayland as a test setup, or use
live GPU/PAM/session replacement. The independent guard remains active and must
still reject unknown service state, concurrent/untracked compositors, a different
configuration, unavailable Intel output, stale release state or other GPU users.
Later Windows checks require a separate reviewed qualification decision after
this bounded cycle has passed.

### B. Bounded release and return without a guest

This is a supervised developer operation using the packaged host-display helper,
not a currently provided `precision-windows qualify` subcommand. Before execution,
prepare and review the exact snapshot, timeout and restoration steps against the
built helper. Do not improvise raw sysfs unbind, module-removal commands, or manual
edits of the watched include. If the bounded cleanup procedure cannot be made
concrete and reviewable, stop and retain the ordinary configuration.

- [ ] Capture the session PID/invocation, original output state and controlled include.
- [ ] Release only the pinned NVIDIA device through the validated include. The same Niri process and active Intel panel must survive.
- [ ] Confirm zero relevant NVIDIA owners with the independent root inspection; unknown owners or timeout stop the test.
- [ ] Restore through the helper and confirm original layout/session identity, Linux NVIDIA use and the canonical empty runtime include. Record internal-only and NVIDIA-monitor-connected cases separately.
- [ ] Verify failed restoration leaves an explicit persistent failure and a recovery snapshot. Do not mark a handoff passed merely because the include was written or CUDA is available.

### C. One complete guest cycle, then failure boundaries

Only after the bounded release/return succeeds does the operator start
`precision-windows gaming` from the intentionally opted-in Niri session.

- [ ] Verify the existing guest, NVIDIA rendering and intended guest-owned external output. Linux cannot use a NVIDIA-wired display during guest ownership.
- [ ] Looking Glass shows frames on the Linux side using the intended native Wayland backend; record its log rather than assuming the backend from the session name.
- [ ] Right Ctrl capture/release, ordinary guest shortcuts and pointer behavior work. `Win+Escape` toggles shortcut inhibition so host shortcuts can be restored; host lock/power controls remain reachable. Do not assume guest multi-touch gestures from basic pointer success.
- [ ] SPICE HDA audio, TI-Nspire auto/pause/resume and DualShock operation pass in Gaming as well as Light. Keep the existing `spice:usbAudio=no` behavior.
- [ ] Closing the viewer requests clean shutdown. Wait for actual guest exit before release; delayed shutdown must retain VFIO ownership and the installation lock.
- [ ] After exit, verify Linux drivers, DRM display device, CUDA and power-state result, then the same Niri session, original output layout and surviving applications. With an active Linux NVIDIA display, an awake GPU is expected; without one, verify the established idle-power policy.
- [ ] Repeat with NVIDIA HDMI deliberately unplugged while the guest owns it, accepting only the intended unplug exception. Changed monitor identity/topology must not silently reuse an old layout.
- [ ] Supervise viewer reconnect/delayed-shutdown tests without killing a live guest. Inspect separate GPU/display recovery failures; neither success may erase the other's failure.

On failure, stop further Gaming attempts and retain logs, status and the snapshot.
Never clear `gpu-recovery-failed` or `display-recovery-failed` merely to retry, force
module unloading, kill the compositor/applications, reset hardware repeatedly or
start a second VM. First identify actual guest/GPU ownership and recover through
a reviewed procedure. A failed GPU return may require using the saved-generation
fallback after a deliberate clean shutdown; it is not proof that the guest disk
is damaged.

### D. End qualification explicitly

Record each result and return the temporary opt-in to false unless the operator
chooses to retain it after successful qualification. That decision belongs in the
reviewed repository, with the hardware evidence. Finally use a full logout to
GNOME and test its preserved repaired-Mutter Gaming path. Concurrent same-user
GNOME and Niri sessions are not the qualification workflow.

## 6. Session round trip and completion

- [ ] Fully log out of Niri, log into GNOME/PaperWM, and verify existing apps, theme, keyring, networking, sound, Light and the established Gaming behavior.
- [ ] Niri desktop/replacement daemons are inactive in GNOME; no duplicate phone, clipboard, gamma or notification service remains from Niri. The system authentication socket may remain available; its worker must refuse a non-Niri lock context.
- [ ] Return to Niri and repeat basic launch/lock/display checks. The controlled GPU include is empty and there is no unresolved recovery failure.
- [ ] Attach dated results and relevant logs to this checklist. Leave untested items pending and battery-dependent items N/A.

Useful logs for an identified failure:

```sh
journalctl --user -b -u niri.service -u niri-trial-lock.service --no-pager -n 150
journalctl --user -b -u precision-windows.service --no-pager -n 150
journalctl -b -u 'precision-niri-face@*.service' --no-pager -n 150
journalctl -b -u display-manager.service --no-pager -n 150
```

Completion of this checklist is the evidence needed to plan removal of GNOME and
PaperWM. Removal itself is a separate reviewed change; this candidate retains the
fallback deliberately.
