# Backport the exact upstream fix for the Precision's observed global-removal
# panic to the locked 0.8.1 package. This is independent of NVIDIA FD release.
{ pkgs }:
let
  base = pkgs.xwayland-satellite;
  fix = "79aaba68930a674540f7deac8a5dd6106cf15dd7";
  runtimePatch = ./xwayland-satellite-global-removal.patch;
  # The packaged upstream derivation disables checks because its integration
  # suite expects a display. These in-process library tests exercise the real
  # global-removal handler without starting Niri, Xwayland or a Windows guest.
  regression = base.overrideAttrs (old: {
    pname = "precision-xwayland-satellite-global-removal-tests";
    # The tests add no dependencies; reuse the original locked vendor exactly.
    cargoDeps = base.cargoDeps;
    patches = (old.patches or [ ]) ++ [
      runtimePatch
      ./xwayland-satellite-global-removal-tests.patch
    ];
    doCheck = true;
    cargoTestFlags = [ "--lib" ];
  });
in
assert pkgs.lib.assertMsg (base.version == "0.8.1")
  "Review the Precision global-removal backport before changing satellite versions.";
base.overrideAttrs (old: {
  patches = (old.patches or [ ]) ++ [ runtimePatch ];
  passthru = (old.passthru or { }) // {
    precisionGlobalRemovalFix = fix;
    tests = (old.passthru.tests or { }) // {
      precisionGlobalRemoval = regression;
    };
  };
})
