# GNOME / Niri source evidence

- GNOME Shell 50.0 `js/ui/main.js`, `loadTheme`: application stylesheet overlays default stylesheet. A small color-only user theme retains upstream layout; no import of deprecated CSS resource names required. https://github.com/GNOME/gnome-shell/blob/50.0/js/ui/main.js
- GNOME Shell Extensions 50.0 `extensions/user-theme/extension.js`: changing the extension `name` key reloads stylesheet in place. https://github.com/GNOME/gnome-shell-extensions/blob/50.0/extensions/user-theme/extension.js
- Niri includes are watched, including missing optional includes: https://niri-wm.github.io/niri/Configuration%3A-Include.html
- Waybar `reload_style_on_change` watches CSS: https://github.com/Alexays/Waybar/blob/master/man/waybar.5.scd.in
- Mako `makoctl reload` reloads existing notifier: https://github.com/emersion/mako/blob/master/makoctl.c
- Libadwaita native color-scheme and system accent follow app policy; it is not equivalent to GTK4 theme selection: https://gnome.pages.gitlab.gnome.org/libadwaita/doc/1-latest/styles-and-appearance.html

No graphical session or physical GPU validation performed in this workspace.
