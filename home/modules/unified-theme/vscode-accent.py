#!/usr/bin/env python3
"""Set the shipped Catppuccin UI accent without modifying syntax token colors."""
import json
from pathlib import Path
import sys

ACCENT_PREFIXES = (
    "activityBar.", "button.", "checkbox.", "dropdown.", "focusBorder", "inputOption.",
    "list.", "menu.", "menubar.", "notificationLink.", "panel.", "panelTitle.",
    "peekView.", "pickerGroup.", "progressBar.", "radio.", "sash.", "scrollbarSlider.",
    "settings.", "sideBar.", "statusBar.", "statusBarItem.", "tab.", "textLink.",
    "toolbar.", "tree.", "welcomePage.", "widget.", "editorCursor.", "editorLink.",
)

def apply(root, palettes):
    changed = {flavor: 0 for flavor in palettes}
    for path in root.rglob("*.json"):
        if "themes" not in path.parts:
            continue
        data = json.loads(path.read_text())
        colors = data.get("colors") if isinstance(data, dict) else None
        if not isinstance(colors, dict):
            continue
        for flavor, palette in palettes.items():
            old = "#" + palette["mauve"]
            new = "#" + palette["lavender"]
            for key, value in list(colors.items()):
                if key.startswith(ACCENT_PREFIXES) and isinstance(value, str) and value.lower().startswith(old):
                    colors[key] = new + value[len(old):]
                    changed[flavor] += 1
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
    if not all(changed.values()):
        raise RuntimeError("Upstream Catppuccin theme structure changed: inspect before updating")
    return changed


if __name__ == "__main__":
    print(apply(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text())))
