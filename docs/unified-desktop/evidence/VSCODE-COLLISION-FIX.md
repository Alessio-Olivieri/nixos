# VS Code / VSCodium profile collision: revision 2

## Implemented change

`home/modules/vscode-module.nix` now sets:

```nix
programs.vscodium.package = lib.lowPrio pkgs.vscodium;
```

Both programs remain enabled. Code retains its default package priority of 5;
Codium uses priority 10. Lower numbers win when packages export the same profile
path. This is package metadata: neither editor's original derivation nor its
immutable application resources are changed. Normal Home Manager collision
checking remains enabled.

Both packages install resources under `lib/vscode`, so equal priorities cause
Home Manager's merged package environment to fail. Choosing Code's overlapping
profile links is safe for these pinned packages: each `bin/code` or `bin/codium`
wrapper executes its own store-local launcher, and that launcher sets an absolute
`VSCODE_PATH` to its own package. Neither reads its runtime from the merged
profile's `lib/vscode` directory.

The two distinct commands, desktop entries, URL handlers, profile directories,
settings links, mutable extension directories and the existing 12-extension
development/theme list are retained. The Zellij editor command still points
directly to the unchanged Codium package.

## Actual validation

Validation used the exact pinned nixpkgs and Home Manager from revision 2. It ran
in a disposable `/tmp` Nix namespace that reused the existing cache at the same
logical `/nix/store` paths. This was validation infrastructure, not a change to the
user's configuration.

| Check | Result | Evidence |
|---|---|---|
| Evaluated actual Home Manager package metadata | Code priority 5; Codium priority 10; both original package outputs unchanged | `vscode-evaluated-config.json` |
| Extension/settings preservation | Both have the same 12 configured extensions, mutable extension directories, and the original shared settings source | `vscode-evaluated-config.json` |
| Real fixed `pkgs.buildEnv` | **Passed**, with `ignoreCollisions = false` | `vscode-fixed-build.json`, `vscode-fixed-build.log` |
| Real original equal-priority combination | **Failed as expected**, reproducing a collision at `lib/vscode/resources.pak` | `vscode-unprioritised-build.log` |
| Both launcher resource paths | Own immutable package resource paths confirmed | `vscode-profile-check.json` |
| Both application and URL-handler desktop entries | Distinct entries preserved | `vscode-profile-check.json` |
| `code --version` through combined profile | Exit 0; version **1.119.0** | `vscode-profile-check.json` |
| `codium --version` through combined profile | Exit 0; version **1.116.02821** | `vscode-profile-check.json` |
| Locale that failed in the user's build | Combined `zh-CN.pak` link selects Code; each editor's own locale file still exists | `vscode-profile-check.json` |

The successful combined output is:

```text
/nix/store/jzrrkqp10zq365l701561lnsfx4fxs4b-vscode-vscodium-priority-check
```

VS Code was actually built from the pinned upstream binary archive; VSCodium was
obtained from its binary substitute. The build expression selects the two
packages from the actual `precision` Home Manager configuration, rather than
testing a fabricated package layout. `verify-editors.nix` at the distribution root contains the fixed
case and the deliberately failing `unprioritised` negative control.

The first attempt failed during archive extraction because the temporary user
namespace ran as UID 0 while the archive contained UID 1000. Running the namespace
as the mapped ordinary user resolved this; the unchanged real derivation then
built successfully. The initial infrastructure failure is retained separately in
`vscode-fixed-build-attempt1-namespace-uid.log`.

The CLI checks used temporary user-data/extension directories with graphical and
editor IPC variables removed. They did not open GUI windows, reuse a personal
profile, or test extension execution. No full Home Manager package environment or
complete NixOS system closure was built for this focused fix.

## Pinned source evidence

- nixpkgs revision `a7ecea3deccfbdbf22945a89984fcc5a169da8aa`,
  `pkgs/applications/editors/vscode/generic.nix`: installs both packages below the
  default `libraryName = "vscode"` and injects each package's absolute
  `VSCODE_PATH` into its launcher.
- The same revision, `lib/meta.nix`: `lowPrio = setPrio 10`.
- The same revision, `pkgs/build-support/buildenv/default.nix`: reads each
  package's `meta.priority`; `ignoreCollisions` defaults to false.
- Home Manager revision `8355f0a16b2dbb06a97959a918af5b239bbe05ae`,
  `modules/programs/vscode/mkVscodeModule.nix`: adds `cfg.package` unchanged to
  `home.packages`, so the package-specific priority reaches the real profile
  builder.
