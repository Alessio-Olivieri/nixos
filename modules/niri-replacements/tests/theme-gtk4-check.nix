{ pkgs }:
assert pkgs.lib.versionAtLeast pkgs.gtk4.version "4.20";
pkgs.runCommandCC "precision-gtk4-live-theme-check" {
  nativeBuildInputs = [ pkgs.pkg-config ];
  buildInputs = [ pkgs.gtk4 ];
} ''
  export PYTHONDONTWRITEBYTECODE=1
  ${pkgs.python3}/bin/python3 - <<'PY'
  import importlib.util
  from pathlib import Path
  spec = importlib.util.spec_from_file_location("theme", "${../theme.py}")
  theme = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(theme)
  # Use representative CSS without icon/image expressions, which need a display.
  # Repeated color/keyframe names verify that inactive imports are skipped.
  roots = {mode: Path(mode).resolve() for mode in ("light", "dark")}
  for mode, fg, bg, opacity in (("light", "#102030", "#e0f0ff", "0.2"),
                              ("dark", "#e0f0ff", "#102030", "0.7")):
      folder = roots[mode] / "gtk-4.0"
      folder.mkdir(parents=True)
      css = (f"@define-color precision_fg {fg};\n"
             f"@define-color precision_bg {bg};\n"
             "@keyframes precision_pulse {\n"
             f"  from {{ opacity: {opacity}; }}\n"
             "  to { opacity: 1; }\n}\n"
             ".probe { color: @precision_fg; background-color: @precision_bg; }\n")
      (folder / "gtk.css").write_text(css)
  Path("wrapper.css").write_bytes(theme.gtk4_css(roots))
  PY
  $CC -std=c11 -Wall -Wextra -Werror ${./gtk4_media_check.c} \
    $(pkg-config --cflags --libs gtk4) -o gtk4-media-check
  G_DEBUG=fatal-criticals ./gtk4-media-check wrapper.css \
    light/gtk-4.0/gtk.css dark/gtk-4.0/gtk.css
  touch "$out"
''
