{ lib, pkgs, ... }:
let
  cycle = pkgs.writeShellApplication {
    name = "precision-profile-cycle";
    runtimeInputs = [ pkgs.coreutils pkgs.util-linux ];
    text = ''
      # No arguments or arbitrary sysfs paths are accepted by this helper.
      [[ $# == 0 ]] || exit 2
      exec 9>/run/precision-profile.lock
      flock 9
      profile=/sys/firmware/acpi/platform_profile
      choices=$(cat /sys/firmware/acpi/platform_profile_choices)
      case "$(cat "$profile")" in
        quiet) next=balanced ;;
        balanced) next=performance ;;
        *) next=quiet ;;
      esac
      case " $choices " in
        *" $next "*) ;;
        *) echo "Dell profile unavailable: $next" >&2; exit 1 ;;
      esac
      printf '%s\n' "$next" > "$profile"
      [[ $(cat "$profile") == "$next" ]]
    '';
  };
  shortcut = pkgs.writeShellApplication {
    name = "precision-profile-next";
    runtimeInputs = [ pkgs.libnotify ];
    text = ''
      # The store copy is not setuid; use the NixOS security wrapper.
      if ! /run/wrappers/bin/pkexec ${lib.getExe cycle}; then
        notify-send --urgency=critical "Dell power profile" "Could not change the firmware profile."
        exit 1
      fi
    '';
  };
in {
  # Use the documented kernel platform-profile interface. TLP still controls
  # CPU/battery policy; throttled still controls CPU power and temperature limits.
  # Do not enable power-profiles-daemon alongside TLP.
  environment.systemPackages = [ shortcut ];
  security.polkit.extraConfig = ''
    polkit.addRule(function(action, subject) {
      if (action.id == "org.freedesktop.policykit.exec" &&
          action.lookup("program") == "${lib.getExe cycle}" &&
          subject.user == "lexyo" && subject.local && subject.active) {
        return polkit.Result.YES;
      }
    });
  '';
  home-manager.users.lexyo = {
    xdg.dataFile."gnome-shell/extensions/precision-profile-osd@alessio.local".source = ./profile-osd;
    dconf.settings = {
      "org/gnome/shell".enabled-extensions = lib.mkAfter [ "precision-profile-osd@alessio.local" ];
      # Fn is handled by the keyboard firmware; GNOME receives F9.
      "org/gnome/settings-daemon/plugins/media-keys".custom-keybindings = lib.mkAfter [
        "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/precision-profile/"
      ];
      "org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/precision-profile" = {
        name = "Dell fan / power profile";
        binding = "F9";
        command = lib.getExe shortcut;
      };
    };
  };
}
