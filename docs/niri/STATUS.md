# Precision Niri status

## 30 November: worker promoted to the default `#precision` source

`#precision` now imports the existing isolated-worker host module directly.
The previous ordinary desktop is `#precision-base`. Compatibility worker and
native-driver trial targets extend that base; historical lifecycle/scanout
packages also retain the previous desktop. No worker, controller, driver or
monitor implementation was changed.

Offline evaluation against the unchanged flake lock passed for the promoted
system. Its Niri, EGL worker, Windows controller, generated Niri configuration,
session command, NVIDIA driver and kernel are identical to the old worker
specialisation. The default has no worker specialisation to select. Source
validation and updater results are recorded in [VALIDATION.md](VALIDATION.md).
The fallback's full system derivation matches the old ordinary desktop; the
compatibility child's full system derivation matches the old worker child.

Normal use after applying the source update:

```sh
sudo nixos-rebuild switch --flake path:/etc/nixos#precision --no-write-lock-file
```

This source promotion was prepared remotely. The full promoted system has not
been built or activated on the laptop by this update, and no new generation
number or physical Gaming result is claimed. The earlier physical evidence
below remains dated evidence for the unchanged worker implementation.

## 29 November: Windows Gaming PASSED, 3/3 on the 195 worker

The physical RTX A4000 powered moving Windows 3D on Looking Glass and direct
HDMI. The operator tested keyboard/mouse and a responsive Linux desktop and
used in-guest shutdown each time. All three QEMUs exited 0; each return passed
CUDA, restored both Linux drivers and the 1080p74.973 LG layout, retained Niri
3727/start ticks 3230 and the original applications, and passed fresh hardware
GLX. The three no-guest qualifications each observed zero owners and a positive
RTX re-open. This applies to the **egl-worker specialization**, not ordinary
Niri. Windows is stopped. Generation **196** is installed for the next boot
with an automatic 74.973 Hz rule for this LG; 195 is still running. Neither
196 startup nor a 196 Gaming cycle is claimed. [Operation and evidence](EGL-WORKER.md).

## 29 November: isolated output candidate (historical pre-boot checkpoint)

**Windows Gaming remains UNVERIFIED, 0/3.** Normal 192 booted/current, normal
194 profile at preflight, kernel 6.18.35, NVIDIA 595.71.05. Niri PID 3753,
start ticks 2900. The LG HDMI monitor **was connected** alongside eDP this
time. On ordinary Niri, 1,800 measured presentations on HDMI had 0 discards,
p50/p95 16.668/16.758 ms. No physical input-latency or visual verdict.

The separate `precision-egl-worker` output layers the EOW2 compositor on
the locked Niri and Smithay cleanup candidate. The installed worker executable
was tested offscreen with the new **parent-owned, RTX-local** tiled targets:
two worker lifetimes, two reused pairs each, eight completed copies and 16
asymmetric corner pixels checked by independent NVIDIA contexts. This did not
register a KMS framebuffer, present HDMI, release a live compositor GPU, or
start Windows. [Current checkpoint and boot/rollback procedure](EGL-WORKER.md).
The older evidence below concerns other configurations.

The final reversible parent and `egl-worker` child **built successfully**.
After interactive sudo, generation **195** was verified prepared with the worker
specialization. Pre-reboot booted/current were still normal 192; the normal 192
fallback is retained. Next: one-shot 195 worker, then check the live session.

## 29 November: Windows Gaming driver trial (historical, native renderer)

**Gaming is not qualified.** Generation 193's `egl595` specialization booted
with matching 595.99.02 libraries and module. Intel and RTX direct rendering
passed. The count-only experiment retained 5 FDs. With Intel still rendering,
each of three RTX render/cleanup cycles retained 14 FDs and 7 device mappings
after 32 seconds. Release **failed**, as on 595.71.05. Niri remained PID 3756,
start ticks 3806. Only eDP was connected. No detach, qualification or guest
launch was attempted on this driver. Generation 194 `egl620` then booted and
physically reproduced the same 5 / 14,14,14 / 7,7,7 result. Neither driver
solved the problem. A separate display-only test on 194 produced NVIDIA DRM
kernel faults; stopped GPU testing for that boot. Recovery to normal 192
was verified. The isolated Intel-to-RTX worker then passed 100 fenced 1080p
restart cycles, with reference-count and Intel continuity checks. No change
to live Niri, Windows or the GPU bindings. HDMI and Gaming are unverified.
See [driver checkpoint](EGL-DRIVER-TRIAL.md) for precise boot, resume and
rollback instructions; the dated older sections below are historical.

This file is the canonical record of automated results, environmental blockers
and remaining hardware acceptance. The 27 November bundle remains preserved as
history below; the fresh 28 November preparation is recorded separately.

## Fresh diagnostic candidate/build: 28 November 2026

The authorized guarded update completed on exactly **8 target paths**, and the
intact validator exited **0**. Focused validation passed **239 checks**: 122
Windows Python cases, 16 JavaScript display-consistency cases, 51 satellite
cases, 24 replacement cases, 17 GPU-indicator cases and 9 Niri/configuration
cases, plus the full Precision toplevel and normal check hooks.

The candidate generated KDL selects the exact satellite binary below and its
parser validation passed:

```text
/nix/store/94szinmsbvz65kils63xax38csbinly8-xwayland-satellite-0.8.1/bin/xwayland-satellite
```

The candidate Niri package is:

```text
/nix/store/jy3q0bdvjzfc0958fvlbdzxh7v176q40-niri-26.04
```

Its runtime marker is `precision-gpu-diagnostic-3`, the candidate identifier is
`2026-11-28.3`, and it contains fix
`79aaba68930a674540f7deac8a5dd6106cf15dd7`. The existing 30-second
qualification deadline is preserved; it was not extended or relaxed. `flake.lock`
and all unrelated local edits were retained unchanged.

The fresh full toplevel built successfully at:

```text
/nix/store/hyrr56jf2r6cx151dwkb6z2cskmf0dsn-nixos-system-precision7560-niri-26.05.20260611.a037402
```

The authorized `boot` preparation made this **generation 192** and the
`/nix/var/nix/profiles/system` profile now resolves to generation 192. This did
not activate it. Independently verified `/run/booted-system` and
`/run/current-system` both still resolve to the pre-existing **generation 191**:

```text
/nix/store/qmz9av0xj6l4dnkjflsjl5cgil0ma0w7-nixos-system-precision7560-niri-26.05.20260611.a037402
```

That booted/current generation carries Niri runtime marker
`precision-gpu-diagnostic-2`. No switch, reboot, activation, qualification,
GPU action, Niri/Xwayland restart, or Windows launch was performed for this fresh
candidate. NVIDIA release and hardware therefore remain **unqualified**, and no
hardware release/run was performed on generation 192.

The prior supervised 30-second result remains historical evidence of failure,
not a result for this candidate: Niri PID 3672 retained NVIDIA ownership and no
guest or GPU transfer occurred. The distinct restoration-acknowledgment gap
also remains: the helper accepts an already-matching output layout before GPU
re-add ends. The earlier satellite exit 101 remains unresolved. References in
the downloaded docs bundle to `diagnostic-2` and `.2` are only a stale bundle
historical discrepancy, not proof of the freshly prepared configuration.

To withdraw this boot preparation, use `sudo nixos-rebuild boot --rollback`.
The next supervised check must keep AC connected, deliberately boot 192, verify
the active Niri marker, and then perform only one disposable X11 window
release/return cycle **if and only if** the desktop and X11 are healthy; no
Windows. Stop before Windows if NVIDIA ownership remains or health is uncertain,
and collect evidence with `collect.sh` after the check.

## Historical automated evidence: 27 November 2026

All results below concern the source applied to `/etc/nixos` on 27 November
2026, with the original input lock. They do not describe a running installation
on the laptop: the active desktop and booted generation were not changed.

| Check | Result | What it establishes |
| --- | --- | --- |
| Complete normal Precision derivation evaluation | PASS | NixOS/Home Manager options and assertions evaluate; host is `precision7560`, Niri Gaming is false, face broker is enabled, and the power key policy is hibernate |
| Gaming qualification variant evaluation | PASS | Explicit opt-in evaluates a complete system derivation and removes the GNOME-only launcher filter; it does not bypass the independent runtime guards |
| Face-disabled and optional PAM variants | PASS | Disabling Niri face unlock removes its socket/rule while preserving password authentication; explicit `polkit-1`/`su` opt-ins pass the policy assertions |
| Authentication gate and compiled broker | PASS | Four C test programs cover strict protocol, peer/attempt behavior, real session-admission logic and fixed-account identity; PAM policy assertions pass |
| Niri desktop/configuration gate | PASS | Nine desktop tests, pinned Niri KDL parsing, Fuzzel configuration and generated desktop-entry validation |
| Replacement/theme gate | PASS | Nineteen tests, including real QR encoding/decoding, multiline/UTF-8 and multiple-symbol cases, migration preservation, charging and headset command targeting |
| GPU indicator gate | PASS | Seventeen tests for GPU state, owner/state interpretation and presentation |
| Windows safety suite | PASS | 98 of 98 Python tests passed. The seven previously blocked Unix-domain-socket cases were rerun and passed 7 of 7 after validation on the laptop |
| Guarded updater unit tests | PASS | Fifteen tests for conflicts, hashes, paths, ownership, backups, rollback and competing updater instances |
| Update against the actual local configuration | PASS | The mandated `validate.sh` passed; the guarded updater applied 37 targets to `/etc/nixos`, retaining original backups, modes, unrelated local content and Git metadata |
| Focused installed integration packages | PASS | The actual Windows controller and Niri desktop packages built with their resolved configuration; the pinned Looking Glass client and repaired Mutter fallback built; 16 JavaScript display-consistency tests passed |
| Complete Precision system build | PASS | The full `#precision` toplevel build passed with output `/nix/store/v2n1p35j2j399c86zp5xbj4ybksjq4q2-nixos-system-precision7560-niri-26.05.20260611.a037402` |
| Boot generation preparation | PASS | Generation 186 was verified at that exact path; generation 185 remains the prior boot fallback |

The Windows tests were retained unchanged; none were skipped. The earlier
executor-only Unix-socket errors were cleared by rerunning all seven affected
cases on the laptop, with the complete suite then reporting 98 of 98 passed.
The authentication C tests use actual socketpairs/peer credentials and pidfds,
with mocked session observations and authenticator results. They never
authenticate a person or open a camera.

The full toplevel build completed after the guarded source application.
`flake.lock` is unchanged and no integration source changes were needed after
validation. The exact sudo `boot` command succeeded. Generation 186 was verified
as `/nix/store/v2n1p35j2j399c86zp5xbj4ybksjq4q2-nixos-system-precision7560-niri-26.05.20260611.a037402`;
generation 185 remains the prior fallback. This verifies boot preparation, not
running-system qualification: no switch or reboot was performed and the active
desktop remains untouched.

The existing VSCode/VSCodium evaluation warnings are unrelated inherited warnings;
this desktop migration does not rewrite that editor configuration. No flake input
was updated. The lock SHA-256 remains:

```text
7600e332101bd7a4623313d5042f06df0e0da68280abcd86ec61585f6f139ace
```

Raw check/build logs and evaluation summaries are in the downloaded bundle's
`verification/` directory. The bundle's updater installs repository source only;
it does not copy those logs into `/etc/nixos` or activate a generation.

The focused package build used an unprivileged local builder. An initial
root-mapped validation namespace could not preserve the archive's UID during
Looking Glass extraction; a later synthetic build-home cache also blocked the
next unsandboxed derivation. Those validation-environment issues were resolved
without editing the package pins, source hashes or laptop configuration. The
final package build completed successfully. Resulting paths:

```text
/nix/store/sapasgs2cib7a28j5vxhmhc1nwpb1y5d-niri-trial-desktop
/nix/store/xqp3kmg7lgxypani2g0i0n9zjr9b5l37-precision-windows-1.0
/nix/store/mzsw409x436s5kar80217v0b2sg86ihc-looking-glass-client-B7-826-236efcb1
/nix/store/w1krysf0wmi8mlm26cs0i5146hw9f6nm-mutter-50.1
```

These paths identify focused package outputs built during validation. Do not copy
store paths into the system configuration or treat a store output as activation.

## Historical applied source and boot preparation: 27 November 2026

The updater applied 37 guarded targets to the confirmed repository at
`/etc/nixos` (not `/etc/nixos/nixos`). Original files and the change receipt are
at `~/.local/state/precision-niri-update/backups/20261127T212105Z-vr4hzsod`.
The exact command completed successfully:

```sh
sudo nixos-rebuild boot --flake path:/etc/nixos#precision --no-write-lock-file
```

The generation verifier confirmed generation 186 at
`/nix/store/v2n1p35j2j399c86zp5xbj4ybksjq4q2-nixos-system-precision7560-niri-26.05.20260611.a037402`.
Generation 185 remains available as the prior fallback. This preparation does
not qualify the running desktop: no switch, logout or reboot was performed and
the active desktop is unchanged. Save work, keep a physical operator present,
reboot separately under supervision, and use `VALIDATION.md` for qualification.

If the source update must be rolled back after boot preparation, first stop
further edits and use the receipt as the authority: for each changed entry with a
backed-up `files/<path>`, restore the matching original after checking its
`before` SHA-256; for an entry whose `before` is `null`, remove only the newly
created path after verifying its current `after` hash. Build a reviewed
replacement generation before relying on that rollback for a future boot. Preserve unrelated local
content and file modes/ownership, then rerun the validation/build gates. Do not
restore the entire backup over `/etc/nixos`, and do not edit the receipt. If a
candidate generation is prepared later, retain the prior generation; after a
failed supervised boot, select that prior generation from the boot menu or use
NixOS generation rollback from a recovery session. Do not run `switch` or reboot
as part of report preparation.

## Integrated behavior

- The normal `#precision` output includes Niri and its declarative configuration.
  GDM, GNOME and PaperWM remain available for fallback.
- Bluetooth uses Overskride; KDE Connect has Niri-bound daemon/tray services.
- GNOME and Niri share a safe Catppuccin theme helper on this host. Scheduled
  theme switching, a manual toggle and Night Light are available.
- Clipboard history stays in private runtime storage. QR generation/scanning
  preserves complete decoded symbols rather than splitting multiline content.
- The settings menu includes headset capabilities and charging controls.
  Charging reports unavailable when the battery is absent.
- Idle policy dims after four minutes, locks after five and turns displays off
  after ten. Fifteen-minute idle hibernation requires confirmed battery power;
  AC power or unknown power state does not trigger it. Manual sleep locks first.
- Swaylock can request face recognition through a bounded root broker while its
  password fallback remains. Press Enter to initiate a face attempt. This does
  not enroll a face or calibrate the IR emitter.
- Windows Light, the existing guest disk/firmware/TPM, Looking Glass, USB device
  rules and GNOME GPU handoff remain. Niri Gaming is permitted only by the
  existing explicit diagnostic opt-in; it remains unqualified until supervised
  physical acceptance described in `VALIDATION.md`.

## What cannot be established here

Generation 192 was not activated, rebooted into or terminated. For this fresh
candidate no camera was opened, face enrolled, GPU detached, VM started or USB
device passed through. Earlier-generation supervised observations remain
historical evidence only. The physical acceptance matrix for candidate 192
remains pending, including behavior previously reported as working under an
earlier trial.

In particular, the exact IR stream and emitter behavior, live logind/session
identity, headset support, Bluetooth reconnect, output hotplug, hibernation and
NVIDIA return must be observed on the Precision. With the battery removed,
battery charging and discharge tests are N/A until a battery is installed.

## Known behavior and deliberate limits

- Bluetooth power-on-at-boot remains owned by the machine configuration. Use
  Overskride to turn the existing adapter on when necessary.
- Face recognition is convenience authentication, with the existing password
  as fallback. Password entry may still be needed to unlock a login keyring.
- Unknown custom GTK CSS is retained and can override the selected theme. Some
  running applications require reopening to reload their CSS.
- Headset controls depend on capabilities reported by the pinned HeadsetControl
  release. Charging selections are temporary; TLP can restore its configured
  defaults when policy reapplies.
- An external connector wired to the NVIDIA GPU cannot remain a Linux output
  while that same GPU belongs to Windows. The Intel internal panel is required
  by the Niri handoff checks.
- A display restoration failure persists independently of GPU/CUDA recovery
  and blocks a later Gaming attempt. Do not erase that state to force a retry.

See `PARITY.md` for feature mapping, `VALIDATION.md` for the physical sequence,
and `modules/niri-auth/README.md` for the authentication design and boundaries.
