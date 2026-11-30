# Obsidian appearance change

## Implemented

The supplied `home/modules/obsidian-module.nix` replaced the complete `appearance.json` on every activation with fixed dark values. The change retains the existing vault path, `.obsidian-desktop` configuration-folder override, pinned Catppuccin theme revision, registry setup and LevelDB override logic, and changes appearance handling:

- Checks whether the current user has an Obsidian process before running any of the existing activation body; defers if the app is open. It never closes or restarts Obsidian.
- Performs one merge of `appearance.json` after saving its original bytes in an adjacent timestamped backup. The merge sets `theme` to `system`, uses Catppuccin, removes the old module's obsolete `baseColorScheme` field, and appends `unified-catppuccin` to enabled CSS snippets while preserving the other fields and snippet IDs.
- A per-vault marker prevents subsequent rebuilds from resetting interactive appearance settings.
- A reserved `snippets/unified-catppuccin.css` is generated from the same central `palettes.nix` as other applications. It supplies every Catppuccin RGB palette value separately for `.theme-light` (Latte) and `.theme-dark` (Mocha), and sets the accent to Lavender. Semantic red/yellow/green/syntax colors remain distinct.
- Existing personal CSS snippets, font sizes, UI choices and other JSON fields are preserved. A colliding snippet is backed up on initial adoption.
- Installs `obsidian-theme-setup`, which applies this appearance merge after the user has closed Obsidian normally. If the **entire original first-time vault/config-folder setup** was deferred, activate Home Manager/NixOS again after closing it to complete that original setup too.

The dual-flavor CSS follows Obsidian's native theme class changes. There is no independent schedule. Initial setup is read on a normal app launch; live native OS/Electron theme propagation must be checked on the physical desktop. No claim of live graphical testing is made. Subsequent user disabling of the snippet or choosing a fixed theme remains a deliberate interactive customization.

## Validation

`python -m unittest discover -s home/modules/obsidian -p test_appearance.py -v`: **3 tests passed**, covering original-data backup, unrelated-field/snippet preservation, subsequent user changes surviving repeated setup, palette RGB generation, malformed JSON preservation, and deferral with no writes while Obsidian runs. Python syntax compilation passed. Parent is handling Nix evaluation and package-level checks.

## Primary evidence

- Official Obsidian settings: https://obsidian.md/help/settings — `Adapt to system` is the native base-color-scheme option.
- Official CSS variables: https://docs.obsidian.md/Reference/CSS%20variables/Foundations/Colors — documented semantic/accent variables.
- Official CSS snippets: https://obsidian.md/help/snippets — snippet mechanism.
- Existing exact pinned Catppuccin stylesheet inspected directly: https://raw.githubusercontent.com/catppuccin/obsidian/667e1a893086bc8dec1db32b97ed6b23fdfd5d83/theme.css — `--ctp-*` RGB-triplet variables, Latte/Mocha defaults and `--ctp-accent`.
- Catppuccin theme's primary documentation: https://github.com/catppuccin/obsidian — light is Latte; default dark flavor is Mocha; optional Style Settings can select other flavors.
- Obsidian's official plugin catalogue preserves the Style Manager author's configuration mapping: https://community.obsidian.md/plugins/style-manager — native appearance mode maps to `appearance.json` `theme`, active theme maps to `cssTheme`, snippets to `enabledCssSnippets`. No Style Manager plugin was installed.
