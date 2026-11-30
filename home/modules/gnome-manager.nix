{ pkgs, pkgsUnstable, lib, config, ... }:
let
  # ClipQR 8 supports GNOME 50; the stable input still packages version 7.
  clipqr = pkgsUnstable.gnomeExtensions.clipqr;

  # Appearance packages, state and scheduling are owned by unified-theme.nix.
  # Keep desktop functionality here; no application is killed to change colors.

  batteryHealthChargingPatched = pkgs.gnomeExtensions.battery-health-charging.overrideAttrs (old: {
    postPatch = (old.postPatch or "") + ''
      # Replace hardcoded /usr/local/bin path with NixOS system path
      substituteInPlace lib/driver.js \
        --replace-fail '/usr/local/bin/batteryhealthchargingctl-''${user}' \
                       '/run/current-system/sw/bin/batteryhealthchargingctl' \
        --replace-fail 'const [status] = await execCheck(argv);' \
                       'const [status] = [exitCode.SUCCESS];'
    '';
  });


in
{
  options = {
    gnome-manager.enable = lib.mkEnableOption "Enables gnome Nix settings";
    gnome-manager.safeThemeSwitching = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = "Compatibility option; all hosts use the unified non-destructive controller.";
    };
    gnome-manager.batteryHealthCharging = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = "Enable the battery charge extension when no vendor daemon owns charge limits.";
    };
  };

  config = lib.mkIf config.gnome-manager.enable {
    fonts.fontconfig.enable = true;

    home.packages = with pkgs; [
      adwaita-icon-theme
      gnome-themes-extra
      cantarell-fonts          
      papirus-icon-theme
      # Removed cursor packages since we are using default to fix the arrow
      
      dconf2nix
      dconf-editor
      
      # Extensions
      gnomeExtensions.paperwm
      gnomeExtensions.user-themes 
      gnomeExtensions.boost-volume
      gnomeExtensions.smile-complementary-extension
      gnomeExtensions.just-perfection
      # gnomeExtensions.tophat
      gnomeExtensions.headsetcontrol
      gnomeExtensions.quick-settings-audio-panel
      gnomeExtensions.appindicator #Needed for jdownloader
      gnomeExtensions.gsconnect
      gnomeExtensions.blur-my-shell
      gnomeExtensions.caffeine
      clipqr
      gnomeExtensions.clipboard-indicator
    ] ++ lib.optional config.gnome-manager.batteryHealthCharging batteryHealthChargingPatched;

    xdg.dataFile."gnome-shell/extensions/${batteryHealthChargingPatched.extensionUuid}" = lib.mkIf config.gnome-manager.batteryHealthCharging {
      source = "${batteryHealthChargingPatched}/share/gnome-shell/extensions/${batteryHealthChargingPatched.extensionUuid}";
      force = true;
    };


    dconf = {
      enable = true;
      settings = {
        "org/gnome/shell" = {
          disable-user-extensions = false;
          enabled-extensions = [
              "user-theme@gnome-shell-extensions.gcampax.github.com"
              "paperwm@paperwm.github.com"
              pkgs.gnomeExtensions.paperwm.extensionUuid
              pkgs.gnomeExtensions.boost-volume.extensionUuid
              pkgs.gnomeExtensions.smile-complementary-extension.extensionUuid
              pkgs.gnomeExtensions.just-perfection.extensionUuid
              # pkgs.gnomeExtensions.tophat.extensionUuid
              pkgs.gnomeExtensions.headsetcontrol.extensionUuid
              pkgs.gnomeExtensions.quick-settings-audio-panel.extensionUuid
              pkgs.gnomeExtensions.appindicator.extensionUuid 
              pkgs.gnomeExtensions.gsconnect.extensionUuid
              pkgs.gnomeExtensions.blur-my-shell.extensionUuid
              pkgs.gnomeExtensions.caffeine.extensionUuid
              clipqr.extensionUuid
              pkgs.gnomeExtensions.clipboard-indicator.extensionUuid
          ] ++ lib.optional config.gnome-manager.batteryHealthCharging batteryHealthChargingPatched.extensionUuid;
        };

            # Stop GNOME from indexing files and draining battery when unplugged
        "org/freedesktop/Tracker3/Miner/Files" = {
          index-on-battery = false;
        };
        
        # --- THE MAGIC FIX: TELL THE EXTENSION POLKIT IS ALREADY INSTALLED ---
        "org/gnome/shell/extensions/Battery-Health-Charging" = {
          polkit-status = "installed";
          configuration-mode = "sysfs";
          charging-mode = "bal";
        };
        
        "org/gnome/desktop/interface" = {
          enable-hot-corners = false;
          show-battery-percentage = true;
          # cursor-theme removed! This ensures the arrow (mouse) is always visible.
        };
      };
    };
  };
}
