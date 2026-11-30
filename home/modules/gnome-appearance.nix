{ config, lib, pkgs, ... }:
let
  palettes = import ./unified-theme/palettes.nix;
  shellTheme = p: ''
    /* Unified Catppuccin: color-only overlay on GNOME's default stylesheet.
       Keep GNOME/PaperWM/Just Perfection geometry and accessibility intact. */
    stage { color: #${p.text}; }
    #panel { background-color: #${p.mantle}; color: #${p.text}; }
    #panel .panel-button:hover, #panel .panel-button:active {
      background-color: #${p.surface1}; color: #${p.lavender};
    }
    .popup-menu-content, .quick-settings, .osd-window,
    .notification-banner, .message, .modal-dialog {
      background-color: #${p.base}; color: #${p.text};
      border-color: #${p.surface1};
    }
    .popup-menu-item:active, .quick-toggle:checked, .button:focus,
    .notification-button:focus, .dash-label {
      background-color: #${p.lavender}; color: #${p.base};
    }
    .workspace-dot { background-color: #${p.lavender}; }
    .slider { -barlevel-active-background-color: #${p.lavender}; }
  '';
  hook = pkgs.writeShellApplication {
    name = "unified-theme-gnome";
    runtimeInputs = [ pkgs.dconf ];
    text = ''
      if [ -z "''${DBUS_SESSION_BUS_ADDRESS:-}" ]; then exit 0; fi
      case "$1" in
        light) theme="UnifiedCatppuccin-Latte" ;;
        dark) theme="UnifiedCatppuccin-Mocha" ;;
        *) exit 2 ;;
      esac
      dconf write /org/gnome/shell/extensions/user-theme/name "'$theme'"
    '';
  };
in {
  config = lib.mkIf config.gnome-manager.enable {
    xdg.dataFile."themes/UnifiedCatppuccin-Latte/gnome-shell/gnome-shell.css".text = shellTheme palettes.latte;
    xdg.dataFile."themes/UnifiedCatppuccin-Mocha/gnome-shell/gnome-shell.css".text = shellTheme palettes.mocha;
    xdg.configFile."unified-theme/hooks.d/10-gnome" = {
      source = "${hook}/bin/unified-theme-gnome";
      executable = true;
    };
    dconf.settings = {
      "org/gnome/settings-daemon/plugins/media-keys".custom-keybindings = [
        "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/unified-theme/"
      ];
      "org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/unified-theme" = {
        name = "Toggle Catppuccin light / dark";
        command = "${config.unified-theme.package}/bin/switch-theme toggle";
        binding = "<Super><Shift>t";
      };
    };
  };
}
