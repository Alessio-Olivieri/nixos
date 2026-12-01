# Isolated build/runtime dependency set for the reviewed graphics backports.
# This imports packages only. NixOS and Home Manager must use the main inputs.
{ inputs, system ? "x86_64-linux" }:
let
  expectedRevision = "a0374025a863d007d98e3297f6aa46cc3141c2f0";
  packages = import inputs.nixpkgs-precision {
    inherit system;
    config.allowUnfree = true;
  };
in
assert packages.lib.assertMsg
  ((inputs.nixpkgs-precision.rev or "") == expectedRevision)
  "Review the Precision graphics backports before changing their June source revision.";
assert packages.lib.assertMsg (packages.niri.version == "26.04")
  "The Precision graphics baseline requires Niri 26.04.";
assert packages.lib.assertMsg (packages.xwayland-satellite.version == "0.8.1")
  "The Precision graphics baseline requires Xwayland Satellite 0.8.1.";
assert packages.lib.assertMsg (packages.mutter.version == "50.1" && packages.gnome-shell.version == "50.1")
  "The Precision graphics baseline requires the matched Mutter/GNOME Shell 50.1 pair.";
packages
