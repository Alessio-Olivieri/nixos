{ lib, inputs, ... }:
{
  services.precision-windows.gamingEnabled = lib.mkDefault false;
  services.precision-windows.useHostCompositorBaseline = lib.mkForce false;
  nixpkgs.overlays = [
    (_final: previous: {
      mutter = import ./mutter-hdmi-candidate.nix {
        pkgs = import ./precision-graphics-pkgs.nix {
          inherit inputs;
          system = previous.stdenv.hostPlatform.system;
        };
      };
    })
  ];

  # Activation must not end the current desktop. A separately authorized,
  # one-shot test controller restarts GDM only after normal user logout.
  systemd.services.display-manager = {
    restartIfChanged = false;
    stopIfChanged = false;
  };
}
