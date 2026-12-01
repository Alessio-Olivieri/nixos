# ASUS adapter: reuse the desktop, never the Precision's GPU/VM/camera policy.
{ config, pkgs, ... }: {
  imports = [ ../../modules/desktop/niri ];
  desktop.niri = {
    enable = true;
    customConfigDirectory = ./niri;
    renderDevice = "/dev/dri/by-path/pci-${config.hardware.asus-fa608up.amdPciAddress}-render";
    integratedGpuName = "AMD";
    powerProfileCommand = [ "${pkgs.asusctl}/bin/asusctl" "profile" "next" ];
    powerProfileLabel = "ASUS power profile";
    settingsActions = {
      "ROG Control Center" = [ "rog-open" ];
      "ASUS keyboard colours" = [ "asus-keyboard" "cycle" ];
      "Windows / virtual machines" = [ "${pkgs.virt-manager}/bin/virt-manager" "--connect" "qemu:///system" ];
    };
    extraBindings = ''
      XF86Launch3 hotkey-overlay-title="ROG Control Center" { spawn "rog-open"; }
      XF86Launch4 hotkey-overlay-title="ASUS keyboard colours" { spawn "asus-keyboard" "cycle"; }
    '';
  };
  # Match this host's existing GNOME power-button preference. Fan/keyboard
  # brightness remain firmware-owned; do not bind them a second time.
  services.logind.settings.Login.HandlePowerKey = "hibernate";
  home-manager.users.lexyo.niri-replacements.charging = {
    backend = "command";
    command = [ "rog-open" ];
  };
}
