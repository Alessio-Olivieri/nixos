{ pkgs, lib, config, ... }:
let
  catppuccinTheme = import ./unified-theme/vscode-theme.nix { inherit pkgs; };
in {
  options = {
    vscode-module.enable = lib.mkEnableOption "Enables vscode";
  };

  config = lib.mkIf config.vscode-module.enable {
    programs.vscode = {
      enable = true;
      package = pkgs.vscode.override {
        commandLineArgs = "--password-store=gnome-libsecret";
      };     
      mutableExtensionsDir = true;
      # The old package=vscodium setup used Code's extension directory. Retain
      # that entire list in Code as well as installing it in Codium's own path.
      profiles.default.extensions = config.programs.vscodium.profiles.default.extensions;
    };

    programs.vscodium = {
      enable = true;
      # Both packages export lib/vscode. Prefer Code's overlapping profile links;
      # each launcher uses its own absolute store resource path, so Codium keeps
      # its complete runtime, distinct command and desktop entries. Keep normal
      # collision checks enabled for the rest of the Home Manager profile.
      package = lib.lowPrio pkgs.vscodium;
      mutableExtensionsDir = true;
      profiles.default.extensions = with pkgs; [
        # arrterian.nix-env-selector
        
        open-vsx.kylinideteam.kylin-clangd
        open-vsx.kylinideteam.cppdebug
        open-vsx.kylinideteam.kylin-cmake-tools
        open-vsx.jajera.vsx-remote-ssh
        open-vsx.jeanp413.open-remote-ssh
        open-vsx.kelvin.vscode-sshfs



        # ms-vscode-remote.remote-containers
        # ms-vscode-remote.remote-ssh
        # vscode-extensions.mkhl.direnv
        open-vsx.jnoortheen.nix-ide


        #3timeslazy.vscodium-devpodcontainers
        # open-vsx.jeanp413.open-remote-ssh
        open-vsx.nerditation.open-remote-distrobox
        # open-vsx."3timeslazy".vscodium-devpodcontainers
        vscode-extensions.yzhang.markdown-all-in-one
        vscode-extensions.mechatroner.rainbow-csv
        catppuccinTheme
        vscode-extensions.catppuccin.catppuccin-vsc-icons
      ]; 
    };

    home.file.".vscode-oss/argv.json".source = lib.mkForce (
      # IMPORTANT: You must replace the path below with the absolute path
      # to your own vscode-settings.json file.
      config.lib.file.mkOutOfStoreSymlink "/etc/nixos/home/modules/submodules/argv-vscodium.json"
    );

    # This section creates a symlink to a writable settings.json file. [1]
    # This allows you to edit your VSCode settings directly, and the changes
    # will persist and can be committed to your configuration repository.
    # The path is for standard VSCode on Linux. If you use VSCodium, change
    # ".config/Code/User/settings.json" to ".config/VSCodium/User/settings.json".
    home.file.".config/Code/User/settings.json".source = lib.mkForce (
      # IMPORTANT: You must replace the path below with the absolute path
      # to your own vscode-settings.json file.
      config.lib.file.mkOutOfStoreSymlink "/etc/nixos/home/modules/submodules/vscode-settings.json"
    );
    home.file.".config/VSCodium/User/settings.json".source = lib.mkForce (
      # IMPORTANT: You must replace the path below with the absolute path
      # to your own vscode-settings.json file.
      config.lib.file.mkOutOfStoreSymlink "/etc/nixos/home/modules/submodules/vscode-settings.json"
    );
  };
}
