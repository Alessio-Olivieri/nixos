# Only the explicitly selected boot entry changes Niri and its pinned guard.
{ lib, ... }: {
  system.nixos.tags = lib.mkAfter [ "egl-worker" ];
  nixpkgs.overlays = lib.mkAfter [
    (_final: prev: {
      niri = import ./egl-worker-niri.nix { pkgs = prev; base = prev.niri; };
    })
  ];
}
