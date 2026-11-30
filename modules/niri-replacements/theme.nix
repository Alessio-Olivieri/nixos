{ pkgs }:
let
  theme = variant: pkgs.catppuccin-gtk.override {
    accents = [ "lavender" ];
    size = "standard";
    inherit variant;
  };
  mocha = theme "mocha";
  latte = theme "latte";
  assets = import ../../home/modules/unified-theme/assets.nix { inherit pkgs; };
  manifest = pkgs.writeText "unified-theme-manifest.json" (builtins.toJSON {
    inherit assets;
    gtkRoots = {
      dark = "${mocha}/share/themes/catppuccin-mocha-lavender-standard";
      light = "${latte}/share/themes/catppuccin-latte-lavender-standard";
    };
  });
in pkgs.writeShellApplication {
  # Keep the established command for the GNOME extension as well as Niri.
  name = "switch-theme";
  runtimeInputs = [ pkgs.python3 pkgs.glib pkgs.libnotify pkgs.tmux ];
  text = ''
    export UNIFIED_THEME_MANIFEST=${manifest}
    exec ${pkgs.python3}/bin/python3 ${./theme.py} "$@"
  '';
}
