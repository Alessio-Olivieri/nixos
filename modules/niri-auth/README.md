# Precision Niri authentication

This module retains face-before-password authentication for GDM, login and sudo
and adds a separate, bounded face authentication path for Niri's swaylock. It is
specific to the existing `lexyo` account, Niri session and
`niri-trial-lock.service` unit. It does not enroll a face or activate hardware.
The client and worker independently resolve that fixed username in the installed
account database, reject root or a missing account, and freeze the resolved UID
for each attempt. This preserves NixOS's existing persistent UID allocation;
the module neither assigns a new UID nor assumes that it is declared in Nix.

## Using the lock screen

Press **Enter** while looking at the camera to start a face attempt. Swaylock
only starts PAM when an authentication request is submitted; this integration
does not scan automatically as soon as the screen locks. Typing the password and
pressing Enter remains available. A failed face attempt, missing model, camera
failure, busy broker, rejected session or unavailable service falls through to
the ordinary password stack. A broker attempt has a hard deadline, so a hung
camera cannot indefinitely prevent password authentication.

Howdy remains convenience authentication: face success is sufficient in the
configured services. Password fallback prevents lockout; it does not turn face
recognition into a second mandatory factor or eliminate biometric spoofing risk.

## Why a broker is needed

The pinned swaylock **1.8.5** `pam.c` creates an unprivileged authentication child
and refuses setuid/setgid execution. Pinned Howdy **3.0.0**, revision
`d3ab99382f88f043d15f15c1450ab69433892a1c`, checks the user's model file from the
calling PAM process before starting its comparison child. Directly enabling
Howdy in swaylock would conflict with keeping `/var/lib/howdy/models` private.

Upstream sources reviewed:

- https://github.com/swaywm/swaylock/blob/v1.8.5/pam.c
- https://github.com/boltgolt/howdy/blob/d3ab99382f88f043d15f15c1450ab69433892a1c/howdy/src/pam/main.cc
- The locked Nixpkgs Howdy package sets `user_models_dir=/var/lib/howdy/models`.

The GUI and PAM client therefore remain unprivileged. A root socket service
performs exactly one fixed face-only PAM transaction. No binary is made setuid,
no sudo/Polkit authentication exception is added, and the model directories remain
root-owned 0700. The broker never receives a password or biometric data.

## Trust boundaries

1. The unprivileged client accepts no arguments. It checks the PAM service,
   operation and account, verifies that its runtime directory/socket are owned
   by root, and checks the connected server's `SO_PEERCRED` UID is root.
2. The worker checks the kernel-provided peer UID equals the independently
   resolved UID of `lexyo`. The same account must retain that UID before success.
   It checks that the
   peer belongs to that user's exact `niri-trial-lock.service` user unit.
3. A directly associated logind session must be active, local, class `user` and
   Wayland. If logind supplies a desktop label, it must be `niri`; empty or
   absent desktop metadata is allowed because GDM can omit it. Unexpected
   lookup errors still reject the request. The exact lock unit above retains
   checked After, BindsTo, Requisite and PartOf dependencies on `niri.service`.
   User units usually live outside a session scope; in that case the verified
   lock unit must have exactly one matching active local session. Missing or
   ambiguous identity fails closed.
4. The worker obtains the original peer's pidfd atomically from the socket using
   `SO_PEERPIDFD` before reading a request, verifies it stays alive, and rechecks
   the same active session after authentication. Numeric PID reuse cannot select
   a replacement process. This requires the modern Linux kernel in this
   Precision configuration; unavailable kernel support fails closed. The protocol contains only
   `AUTH` and a success/failure response, with no selectable user or command.
5. The fixed `precision-niri-face` PAM stack contains one required Howdy
   authentication rule and a required Unix account-status rule. It contains no
   password authentication fallback or success-on-error rule. The conversation
   rejects password and username prompts.
6. Only the *outer* swaylock stack treats the result as sufficient and retains
   normal Unix password authentication plus the final denial rule. Direct
   `swaylock.howdy` remains false deliberately because the broker owns that step.
7. One connection is admitted at a time. The worker has a 9-second alarm and a
   10-second systemd runtime limit; systemd terminates the whole process group,
   including the recognizer. The client stops after 12 seconds. Temporary polling
   limits slow bursts and automatically recover, instead of permanently failing
   the socket. Memory/task limits, a read-only filesystem, private network, no capabilities,
   no privilege escalation and camera-specific device access constrain it.

The account owner already controls their user service manager and processes;
this is not a security boundary against malicious code already running as that
same account. The boundary protects root execution, other accounts, model files
and the authentication result from untrusted socket inputs. The broker returns
no reusable credential or privileged capability to a caller.

## Configuration choices

`services.precision-niri-auth.enableFaceUnlock` defaults to whether Niri is
enabled. Setting it to `false` removes the broker and its PAM rule while keeping
password unlock and GDM/login/sudo face authentication.

`services.precision-niri-auth.additionalPamServices` defaults to `[]`. It accepts
`"polkit-1"` and `"su"` as explicit additional face-before-password policies.
This is an intentional change from the old implicit *global* Howdy setting,
which applied required authentication to other PAM consumers. The global rule
is not silently restored. Each optional service needs its own physical tests.

The configured camera remains `/dev/video2`; verify that this is the IR stream
on the laptop. The emitter utility is installed, but its service is not enabled
without verifying the device and saved calibration. The code does not replace
existing models, select a new device, or attempt emitter calibration. The broker
allows only the camera device configured in Howdy.

## Offline checks and physical acceptance

`config.system.build.precisionNiriAuthCheck` evaluates the PAM policy and builds
the broker's C checks. The full Precision build depends on this gate. The broker
tests use real Unix socket peer credentials and pidfds, with injected session
and authenticator callbacks. They reject wrong peer UIDs, malformed requests,
authentication/account failure, vanished/changed sessions, malformed responses,
closed peers, and password prompts. They **do not run Howdy, open a camera or
authenticate a real person**.

After the operator deliberately activates the built generation, acceptance must
confirm: actual Niri/logind/unit identity; correct face; wrong face; no camera;
no model; closed lid; service unavailable; successful password after each
failure; empty-password rejection; and lock/suspend/hibernate recovery. Keep a
working password and authenticated recovery console available for those tests.
Review broker diagnostics with the `precision-niri-face@*.service` system units.
No model, password or image content belongs in those logs or in Git.
