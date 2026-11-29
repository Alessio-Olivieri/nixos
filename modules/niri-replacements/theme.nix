{ pkgs }:
let
  theme = variant: pkgs.catppuccin-gtk.override {
    accents = [ "lavender" ];
    size = "standard";
    inherit variant;
  };
  mocha = theme "mocha";
  latte = theme "latte";
in pkgs.writeShellApplication {
  # Keep the established command for the GNOME extension as well as Niri.
  name = "switch-theme";
  runtimeInputs = [ pkgs.python3 pkgs.glib pkgs.libnotify ];
  text = ''
    export PRECISION_THEME_MOCHA_ROOT="${mocha}/share/themes/catppuccin-mocha-lavender-standard"
    export PRECISION_THEME_LATTE_ROOT="${latte}/share/themes/catppuccin-latte-lavender-standard"
    exec ${pkgs.python3}/bin/python3 ${./theme.py} "$@"
  '';
}
