#!/usr/bin/env python3
"""Render small adapters from one palette. No downloaded code or personal data."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import plistlib
import re
import shlex
import tomllib


ANSI = ["surface1", "red", "green", "yellow", "blue", "pink", "teal", "subtext1",
        "surface2", "red", "green", "yellow", "blue", "pink", "teal", "text"]


def starship(source, p):
    # Replace precisely the old palette table, leaving modules/layout byte-for-byte.
    names = {"arrow": "overlay1", "os": "teal", "os_admin": "yellow",
             "directory": "lavender", "time": "sky", "node": "green", "git": "peach",
             "git_status": "pink", "python": "yellow", "conda": "green", "java": "red",
             "rust": "maroon", "clang": "mauve", "duration": "red", "text_color": "text",
             "text_light": "subtext0", "red": "red"}
    table = "[palettes.normal]\n" + "".join(f'{name} = "#{p[color]}"\n' for name, color in names.items()) + "\n"
    rendered, count = re.subn(r"(?ms)^\[palettes\.normal\][^\n]*\n.*?(?=^\[|\Z)", lambda _: table, source)
    if count != 1:
        raise ValueError("Expected exactly one original Starship palette table")
    original, new = tomllib.loads(source), tomllib.loads(rendered)
    original.pop("palettes", None)
    new.pop("palettes", None)
    if original != new:
        raise ValueError("Starship non-palette settings changed")
    return rendered


def kitty(p):
    values = {"foreground": "text", "background": "base", "selection_foreground": "base",
              "selection_background": "lavender", "cursor": "lavender", "cursor_text_color": "base",
              "url_color": "lavender", "active_border_color": "lavender",
              "inactive_border_color": "surface1", "bell_border_color": "red",
              "active_tab_foreground": "base", "active_tab_background": "lavender",
              "inactive_tab_foreground": "text", "inactive_tab_background": "mantle",
              "tab_bar_background": "crust", "mark1_foreground": "base",
              "mark1_background": "lavender", "mark2_foreground": "base",
              "mark2_background": "peach", "mark3_foreground": "base", "mark3_background": "teal"}
    return "# Generated from unified-theme/palettes.nix\n" + "".join(
        f"{key} #{p[color]}\n" for key, color in values.items()) + "".join(
        f"color{i} #{p[color]}\n" for i, color in enumerate(ANSI))


def ghostty(p):
    keys = {"foreground": "text", "background": "base", "cursor-color": "lavender",
            "cursor-text": "base", "selection-foreground": "base", "selection-background": "lavender"}
    return "".join(f"{key} = #{p[color]}\n" for key, color in keys.items()) + "".join(
        f"palette = {i}=#{p[color]}\n" for i, color in enumerate(ANSI))


def gtk2(p):
    # The selected GTK package has no gtk-2.0 port. Use GTK2's supported built-in
    # rc color slots, without installing an obsolete theme engine.
    slots = {"NORMAL": ("base", "text"), "ACTIVE": ("surface1", "text"),
             "PRELIGHT": ("surface0", "text"), "SELECTED": ("surface1", "lavender"),
             "INSENSITIVE": ("mantle", "overlay1")}
    lines = ['style "unified-catppuccin" {']
    for state, (bg, fg) in slots.items():
        for role, color in (("bg", bg), ("base", bg), ("fg", fg), ("text", fg)):
            lines.append(f'  {role}[{state}] = "#{p[color]}"')
    return "\n".join(lines) + '\n}\nclass "*" style "unified-catppuccin"\n'


def qtct(p, flavor):
    # QPalette::ColorRole order, including Qt 6 Accent. Qt 5 reads its first 21 roles.
    # HighlightedText chooses a dark color for Lavender in both official palettes.
    roles = ["text", "surface0", "surface2", "surface1", "crust", "overlay0", "text", "base",
             "text", "base", "mantle", "crust", "lavender", "crust", "blue", "mauve",
             "surface0", "base", "mantle", "text", "overlay1", "lavender"]
    selected = p["text"] if flavor == "latte" else p["crust"]
    active = ["#ff" + (selected if i == 13 else p[color]) for i, color in enumerate(roles)]
    disabled = active.copy()
    for index in (0, 6, 8, 19, 20):
        disabled[index] = "#ff" + p["overlay1"]
    return "[ColorScheme]\n" + "".join(
        f"{name}={','.join(values)}\n" for name, values in
        (("active_colors", active), ("inactive_colors", active), ("disabled_colors", disabled)))


def tmux(p):
    # Appearance only: no keybindings, plugins, layout, session, or status content.
    options = {"status-style": f"bg=#{p['mantle']},fg=#{p['text']}",
               "message-style": f"bg=#{p['surface0']},fg=#{p['text']}",
               "message-command-style": f"bg=#{p['surface0']},fg=#{p['lavender']}",
               "pane-border-style": f"fg=#{p['surface1']}",
               "pane-active-border-style": f"fg=#{p['lavender']}",
               "window-status-style": f"fg=#{p['subtext0']},bg=#{p['mantle']}",
               "window-status-current-style": f"fg=#{p['lavender']},bg=#{p['surface0']}",
               "mode-style": f"fg=#{p['base']},bg=#{p['lavender']}"}
    return "".join(f"set-option -g {key} '{value}'\n" for key, value in options.items())


def zellij(p):
    # Legacy palette is explicitly supported by the pinned Zellij 0.44 branch.
    colors = {"fg": "text", "bg": "base", "black": "crust", "red": "red", "green": "lavender",
              "yellow": "yellow", "blue": "blue", "magenta": "pink", "cyan": "teal",
              "white": "text", "orange": "peach"}
    return "themes {\n  unified-catppuccin {\n" + "".join(
        f'    {key} "#{p[color]}"\n' for key, color in colors.items()) + "  }\n}\n"


def btop(p):
    values = {"main_bg": "base", "main_fg": "text", "title": "lavender", "hi_fg": "lavender",
              "selected_bg": "surface1", "selected_fg": "text", "inactive_fg": "overlay0",
              "graph_text": "subtext0", "meter_bg": "surface0", "proc_misc": "lavender",
              "cpu_box": "lavender", "mem_box": "green", "net_box": "teal", "proc_box": "lavender",
              "div_line": "surface1", "temp_start": "green", "temp_mid": "yellow", "temp_end": "red",
              "cpu_start": "teal", "cpu_mid": "lavender", "cpu_end": "red",
              "free_start": "green", "free_mid": "teal", "free_end": "blue",
              "cached_start": "teal", "cached_mid": "sky", "cached_end": "blue",
              "available_start": "green", "available_mid": "teal", "available_end": "blue",
              "used_start": "yellow", "used_mid": "peach", "used_end": "red",
              "download_start": "green", "download_mid": "teal", "download_end": "sky",
              "upload_start": "blue", "upload_mid": "lavender", "upload_end": "pink",
              "process_start": "lavender", "process_mid": "sky", "process_end": "teal"}
    return "".join(f'theme[{key}]="#{p[color]}"\n' for key, color in values.items())


def shell(p, flavor):
    colors = {"bg": "base", "bg+": "surface0", "fg": "text", "fg+": "text", "hl": "lavender",
              "hl+": "lavender", "info": "yellow", "prompt": "lavender", "pointer": "lavender",
              "marker": "green", "spinner": "lavender", "header": "subtext0", "border": "surface1"}
    fzf = "--color=" + ",".join(f"{k}:#{p[v]}" for k, v in colors.items())
    # No evaluation of browser/private/user-provided strings in this file.
    return (f"export UNIFIED_FZF_COLORS={shlex.quote(fzf)}\n"
            f"export BAT_THEME='Catppuccin {flavor.title()}'\n")


def tmtheme(p, flavor):
    rules = [("comment", "overlay1"), ("string", "green"), ("constant.numeric", "peach"),
             ("keyword", "mauve"), ("storage", "mauve"), ("entity.name.function", "blue"),
             ("entity.name.type", "yellow"), ("variable", "text"), ("invalid", "red"),
             ("markup.deleted", "red"), ("markup.inserted", "green"),
             ("markup.changed", "yellow"), ("markup.heading", "lavender")]
    data = {"name": "Catppuccin " + flavor.title(), "settings": [{"settings": {
        "background": "#" + p["base"], "foreground": "#" + p["text"],
        "caret": "#" + p["lavender"], "selection": "#" + p["surface1"],
        "lineHighlight": "#" + p["surface0"],
    }}] + [{"scope": scope, "settings": {"foreground": "#" + p[color]}} for scope, color in rules]}
    return plistlib.dumps(data).decode()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--palettes", type=Path, required=True)
    parser.add_argument("--starship", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    palettes = json.loads(args.palettes.read_text())
    source = args.starship.read_text()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "palettes.json").write_text(json.dumps(palettes, indent=2) + "\n")
    for mode, flavor in (("light", "latte"), ("dark", "mocha")):
        p = palettes[flavor]
        if len(p) != 26 or not all(re.fullmatch(r"[0-9a-f]{6}", v) for v in p.values()):
            raise ValueError("Invalid complete Catppuccin palette")
        folder = args.output / mode
        folder.mkdir(exist_ok=True)
        outputs = {"kitty.conf": kitty(p), "ghostty.theme": ghostty(p), "gtk2.rc": gtk2(p),
                   "starship.toml": starship(source, p), "qtct.conf": qtct(p, flavor),
                   "tmux.conf": tmux(p), "zellij.kdl": zellij(p), "btop.theme": btop(p),
                   "shell.sh": shell(p, flavor), "palette.json": json.dumps(p, indent=2) + "\n",
                   "bat.tmTheme": tmtheme(p, flavor)}
        for name, text in outputs.items():
            (folder / name).write_text(text)


if __name__ == "__main__":
    main()
