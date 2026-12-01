# Shared worker module for the default Precision desktop and the legacy
# egl-worker specialisation. Niri and its pinned guard use the same package.
{ lib, inputs, ... }: {
  system.nixos.tags = lib.mkAfter [ "egl-worker" ];
  nixpkgs.overlays = lib.mkAfter [
    (_final: prev: {
      niri = import ./egl-worker-niri.nix {
        pkgs = import ./precision-graphics-pkgs.nix {
          inherit inputs;
          system = prev.stdenv.hostPlatform.system;
        };
        base = prev.niri;
      };
    })
  ];
}
