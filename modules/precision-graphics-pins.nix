# Export four graphics packages from June; retain the main system package set.
# Applied before the existing host and experimental compositor overlays.
{ inputs, lib, config, pkgs, ... }:
let
  june = import ../maintenance/precision-graphics-pkgs.nix {
    inherit inputs;
    system = pkgs.stdenv.hostPlatform.system;
  };
in {
  nixpkgs.overlays = lib.mkBefore [
    (final: _previous: {
      inherit (june) niri xwayland-satellite mutter;
      # Capture the FINAL Mutter, including the daily lifecycle patch or an
      # explicitly selected historical candidate. Never mix a new Shell ABI
      # with the pinned Mutter, or silently run the wrong candidate.
      gnome-shell = june.gnome-shell.override { mutter = final.mutter; };
    })
  ];
  assertions = [
    {
      assertion = config.networking.hostName == "precision7560";
      message = "The June graphics package pin belongs only to the Precision.";
    }
    {
      assertion = toString pkgs.path == toString inputs.nixpkgs.outPath;
      message = "Precision must use the main NixOS package set; only four graphics packages are pinned.";
    }
    {
      # Proprietary/Mesa drivers are loaded from /run/opengl-driver at runtime.
      # A later libc release crossing needs a deliberate compatibility review.
      assertion = lib.versions.majorMinor pkgs.glibc.version
        == lib.versions.majorMinor june.glibc.version;
      message = "Precision's June graphics closure and current system cross glibc release versions; review driver loading before this release upgrade.";
    }
  ];
}
