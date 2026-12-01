{ pkgs, lib ? pkgs.lib }:
let
  palettes = import ../../../../home/modules/unified-theme/palettes.nix;
  css = builtins.readFile ./waybar.css;
  files = mode: p: {
    "appearance.kdl" = pkgs.writeText "niri-${mode}-appearance.kdl" ''
      // Managed by unified-theme; only appearance, never GPU or output state.
      layout {
          focus-ring {
              on
              width 2
              active-color "#${p.lavender}"
              inactive-color "#${p.surface2}"
          }
      }
    '';
    "waybar.css" = pkgs.writeText "niri-${mode}-waybar.css"
      (lib.replaceStrings
        (map (name: "@${name}@") (builtins.attrNames p))
        (map (name: "#${p.${name}}") (builtins.attrNames p)) css);
    "fuzzel.ini" = pkgs.writeText "niri-${mode}-fuzzel.ini" ''
      # Managed by unified-theme.
      [main]
      filter-desktop=yes
      font=JetBrainsMono Nerd Font:size=11
      terminal=${pkgs.kitty}/bin/kitty
      width=55
      lines=12
      horizontal-pad=18
      vertical-pad=12
      inner-pad=8
      icon-theme=${if mode == "dark" then "Papirus-Dark" else "Papirus-Light"}
      layer=overlay
      [colors]
      background=${p.base}f2
      text=${p.text}ff
      match=${p.lavender}ff
      selection=${p.surface1}ff
      selection-text=${p.text}ff
      selection-match=${p.lavender}ff
      border=${p.lavender}ff
      [border]
      width=2
      radius=12
    '';
    "mako.conf" = pkgs.writeText "niri-${mode}-mako.conf" ''
      # Managed by unified-theme.
      font=JetBrainsMono Nerd Font 10
      background-color=#${p.base}f2
      text-color=#${p.text}
      border-color=#${p.lavender}
      border-size=2
      border-radius=10
      padding=12
      width=360
      margin=12
      default-timeout=7000
      max-visible=5
      anchor=top-right
      layer=overlay
      [urgency=critical]
      border-color=#${p.red}
      default-timeout=0
    '';
    "swaylock.conf" = pkgs.writeText "niri-${mode}-swaylock.conf" ''
      # Managed by unified-theme.
      color=${p.base}
      image=${./wallpaper.png}
      scaling=fill
      font=JetBrainsMono Nerd Font
      indicator-radius=85
      indicator-thickness=5
      inside-color=${p.base}dd
      ring-color=${p.lavender}
      key-hl-color=${p.blue}
      line-color=00000000
      separator-color=00000000
      inside-wrong-color=${p.base}dd
      ring-wrong-color=${p.red}
      text-color=${p.text}
      show-failed-attempts
    '';
  };
in {
  light = files "light" palettes.latte;
  dark = files "dark" palettes.mocha;
}
