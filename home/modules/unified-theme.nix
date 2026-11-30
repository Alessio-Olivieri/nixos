{ config, lib, pkgs, ... }:
let
  cfg = config.unified-theme;
  assets = import ./unified-theme/assets.nix { inherit pkgs; };
  theme = variant: pkgs.catppuccin-gtk.override {
    accents = [ "lavender" ]; size = "standard"; inherit variant;
  };
in {
  options.unified-theme = {
    enable = lib.mkEnableOption "one Catppuccin Latte/Mocha appearance authority" // { default = true; };
    package = lib.mkOption {
      type = lib.types.package;
      readOnly = true;
      default = import ../../modules/niri-replacements/theme.nix { inherit pkgs; };
      description = "The existing switch-theme command with shared desktop adapters.";
    };
  };
  config = lib.mkIf cfg.enable {
    home.packages = [ cfg.package (theme "latte") (theme "mocha") pkgs.papirus-icon-theme ];
    qt.enable = true;
    qt.platformTheme.name = "qtct";
    programs.fzf.enable = true;
    programs.fzf.enableBashIntegration = true;
    programs.bat = {
      enable = true;
      themes = {
        "Catppuccin Latte" = { src = assets; file = "light/bat.tmTheme"; };
        "Catppuccin Mocha" = { src = assets; file = "dark/bat.tmTheme"; };
      };
    };
    xdg.configFile = {
      # Existing shells already point at this path. Preserve it so their very
      # next Starship invocation reads the new palette without a new shell.
      "starship.toml".source = config.lib.file.mkOutOfStoreSymlink
        "${config.xdg.configHome}/unified-theme/starship.toml";
      "unified-theme/palettes.json".source = "${assets}/palettes.json";
      "ghostty/themes/Unified-Catppuccin-Latte".source = "${assets}/light/ghostty.theme";
      "ghostty/themes/Unified-Catppuccin-Mocha".source = "${assets}/dark/ghostty.theme";
      "unified-theme/shell-light.sh".source = "${assets}/light/shell.sh";
      "unified-theme/shell-dark.sh".source = "${assets}/dark/shell.sh";
      "unified-theme/starship-light.toml".source = "${assets}/light/starship.toml";
      "unified-theme/starship-dark.toml".source = "${assets}/dark/starship.toml";
    };
    programs.starship.configPath = "${config.xdg.configHome}/unified-theme/starship.toml";
    programs.bash.initExtra = lib.mkAfter ''
      __unified_theme_prompt() {
        local previous_status=$?
        local appearance=light
        local mode_file="''${XDG_STATE_HOME:-$HOME/.local/state}/unified-theme/mode"
        if [ -r "$mode_file" ]; then IFS= read -r appearance < "$mode_file"; fi
        case "$appearance" in dark|light) ;; *) appearance=light ;; esac
        export STARSHIP_CONFIG="${config.xdg.configHome}/unified-theme/starship-$appearance.toml"
        if [ "''${__unified_theme_last:-}" != "$appearance" ]; then
          if [ -n "''${UNIFIED_FZF_COLORS:-}" ]; then
            local previous_fzf="''${FZF_DEFAULT_OPTS:-}"
            FZF_DEFAULT_OPTS="''${previous_fzf//"$UNIFIED_FZF_COLORS"/}"
          fi
          . "${config.xdg.configHome}/unified-theme/shell-$appearance.sh"
          export FZF_DEFAULT_OPTS="''${FZF_DEFAULT_OPTS:-} $UNIFIED_FZF_COLORS"
          __unified_theme_last="$appearance"
        fi
        return "$previous_status"
      }
      __unified_theme_prompt
      if [[ "''${PROMPT_COMMAND[*]-}" != *__unified_theme_prompt* ]]; then
        if [[ "$(declare -p PROMPT_COMMAND 2>/dev/null)" == "declare -a"* ]]; then
          PROMPT_COMMAND=(__unified_theme_prompt "''${PROMPT_COMMAND[@]}")
        else
          PROMPT_COMMAND="__unified_theme_prompt''${PROMPT_COMMAND:+; $PROMPT_COMMAND}"
        fi
      fi
      fzf() {
        local fzf_theme="''${XDG_CONFIG_HOME:-$HOME/.config}/unified-theme/shell.sh"
        [ ! -r "$fzf_theme" ] || . "$fzf_theme"
        command fzf ''${UNIFIED_FZF_COLORS:+"$UNIFIED_FZF_COLORS"} "$@"
      }
      bind 'set colored-stats on'
      bind 'set colored-completion-prefix on'
    '';
    home.activation.unifiedTheme = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
      run ${cfg.package}/bin/switch-theme init
    '';
    systemd.user.services.unified-theme = {
      Unit = {
        Description = "Shared Catppuccin appearance (07:00 / 20:00; manual until next boundary)";
        After = [ "graphical-session-pre.target" ];
        PartOf = [ "graphical-session.target" ];
      };
      Service = {
        ExecStart = "${cfg.package}/bin/switch-theme watch";
        Restart = "on-failure";
        RestartSec = 5;
      };
      Install.WantedBy = [ "graphical-session.target" ];
    };
  };
}
