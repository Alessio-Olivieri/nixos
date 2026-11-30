> Historical record of the V2 release before the Firefox-only follow-up. Not current installation instructions.

# V2 — 30 November 2026

## Baseline

This complete package applies to the supplied `nixos-config(3).zip` working tree,
including its uncommitted default-EGL-worker and documentation changes. It
supersedes the old Zen/theme delivery for this new baseline. It is not an
incremental patch on top of V1.

`#precision` keeps the isolated EGL worker directly enabled. `#precision-base`
remains the supplied recovery output; legacy worker and driver-trial outputs
retain their original structure. The existing worker, NVIDIA package and
Intel-only wrapper resolve to exactly the same derivation outputs before and
after this theme/browser patch. The user's latest update reaches the physical
Gaming/Looking Glass/GPU-release/reinitialization stage; this release does not
assume that the named stage has also passed.

## Corrected defects

1. Both Code and Codium exported `lib/vscode` with equal profile priority,
   causing the reported Home Manager build collision. V2 gives only Codium
   lower profile-link priority; both complete applications retain their own
   absolute store resources and distinct entry points. Normal collision checking
   remains enabled. The actual broken combination fails as expected, the fixed
   combined environment builds, and both commands return their own versions.
2. Synthetic migration tests consulted the real desktop browser process list.
   V2 isolates that dependency in fixture transactions while independently
   testing the unmodified production guard. The tests now pass with harmless
   Firefox/Zen-named processes running. SQLite fixture connections are closed
   explicitly, removing Python3.13 ResourceWarnings. Real migration still
   requires browsers closed and retains all backup/compatibility safeguards.

3. A broader launch check found Zen's upstream native-host writer replacing
   Home Manager's managed manifest link with a direct package link. A later
   changed manifest then fails the pinned Home Manager collision check, even
   with the configured `hm-bak` backup extension. V2 makes Home Manager the sole
   registration owner through the retained Firefox module and disables Zen's
   duplicate writer. Both browsers share the same registration; Firefox need
   not run. Actual old/new-wrapper fixtures prove the changed-host activation
   failure is removed without overwriting the managed link.

## Additional validation

All eight output derivations and three specialisations evaluate. Zen, ABDM and
installed helper tools build; Zen starts in an offline disposable headless
profile, and the native-host manifest checker passes. No personal browser data
was accessed, no target system was activated, and no real Wayland/GPU or browser
extension connection test is claimed. The complete local system build remains
a gate before activation.

## Applying and undoing

Use the V2 folder and its own manifest/patch. The installer checks the exact
third-archive baseline and refuses conflicting changes. It preserves unrelated
staged, unstaged and untracked work. The rollback command printed by this V2
installation restores the third archive's worker-based Precision configuration,
not the pre-worker configuration from the earlier archive. Do not reuse V1's
backup path to undo V2.

The generated Niri configuration path changes with its new appearance/browser
bindings. Save work and start a fresh Niri login session once before validating
Gaming after activation, so the existing configuration-pinning guard agrees
with the running session. Theme-mode changes thereafter do not require logout.
