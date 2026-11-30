# Palette adapter based on the MIT-licensed Catppuccin Zen templates at
# c855685442c6040c4dda9c8d3ddc7b708de1cbaa. See LICENSE.catppuccin.
# All colors come from the shared desktop palette; CSS uses the browser's
# system appearance media query, so mode changes do not rewrite profile files.
{ lib }:
let
  palettes = import ../unified-theme/palettes.nix;
  identities = { blue = "blue"; turquoise = "teal"; green = "green";
    yellow = "yellow"; orange = "peach"; red = "red"; pink = "pink"; purple = "mauve"; };
  identityCSS = p: lib.concatStringsSep "\n" (lib.mapAttrsToList (name: color: ''
    .identity-color-${name} {
      --identity-tab-color: #${p.${color}} !important;
      --identity-icon-color: #${p.${color}} !important;
    }
  '') identities);
  chrome = mode: p: ''
    @media (prefers-color-scheme: ${mode}) {
      :root {
        --uc-base: #${p.base}; --uc-mantle: #${p.mantle}; --uc-crust: #${p.crust};
        --uc-text: #${p.text}; --uc-accent: #${p.lavender};
        --uc-surface: #${p.surface0}; --uc-overlay: #${p.overlay1};
        --lwt-accent-color: #${p.mantle} !important;
        --lwt-text-color: #${p.text} !important;
        --toolbar-color: #${p.text} !important;
        --toolbar-text-color: #${p.text} !important;
        --toolbar-bgcolor: #${p.mantle} !important;
        --toolbar-field-background-color: #${p.base} !important;
        --toolbar-field-color: #${p.text} !important;
        --toolbar-field-focus-color: #${p.text} !important;
        --toolbar-field-focus-background-color: #${p.base} !important;
        --toolbar-field-focus-border-color: #${p.lavender} !important;
        --tab-selected-bgcolor: #${p.surface0} !important;
        --tab-selected-textcolor: #${p.text} !important;
        --arrowpanel-background: #${p.base} !important;
        --arrowpanel-color: #${p.text} !important;
        --arrowpanel-border-color: #${p.surface1} !important;
        --sidebar-background-color: #${p.mantle} !important;
        --sidebar-text-color: #${p.text} !important;
        --lwt-sidebar-background-color: #${p.mantle} !important;
        --lwt-sidebar-text-color: #${p.text} !important;
        --focus-outline-color: #${p.lavender} !important;
        --toolbox-bgcolor-inactive: #${p.mantle} !important;
        accent-color: #${p.lavender};
      }
      #navigator-toolbox, #TabsToolbar {
        background-color: #${p.mantle} !important;
        color: #${p.text} !important;
      }
      .urlbar-background, #urlbar-background,
      .sidebar-placesTree { background-color: #${p.base} !important; }
      .urlbarView-url { color: #${p.lavender} !important; }
      ${identityCSS p}
    }
  '';
  content = mode: p: ''
    @media (prefers-color-scheme: ${mode}) {
      /* Deliberately limited to browser UI. Websites belong to Dark Reader
         or their native theme; no global document recoloring. */
      @-moz-document url-prefix("about:"), url-prefix("chrome://devtools/") {
        :root {
          --in-content-page-background: #${p.base} !important;
          --in-content-page-color: #${p.text} !important;
          --in-content-text-color: #${p.text} !important;
          --in-content-box-background: #${p.mantle} !important;
          --in-content-primary-button-background: #${p.lavender} !important;
          --in-content-primary-button-text-color: #${p.crust} !important;
          --color-accent-primary: #${p.lavender} !important;
          --color-accent-primary-hover: color-mix(in srgb, #${p.lavender} 80%, #${p.text}) !important;
          --link-color: #${p.lavender} !important;
          --background-color-canvas: #${p.base} !important;
          --background-color-box: #${p.mantle} !important;
          --newtab-background-color: #${p.base} !important;
          --newtab-background-color-secondary: #${p.surface0} !important;
          --newtab-text-primary-color: #${p.text} !important;
          --theme-body-background: #${p.base} !important;
          --theme-body-color: #${p.text} !important;
          --theme-toolbar-background: #${p.mantle} !important;
          --theme-selection-background: #${p.surface1} !important;
          --theme-selection-color: #${p.text} !important;
        }
        ${identityCSS p}
      }
      @-moz-document url-prefix("resource://pdf.js/") {
        :root {
          --main-color: #${p.text} !important;
          --body-bg-color: #${p.mantle} !important;
          --toolbar-bg-color: #${p.base} !important;
          --toolbar-border-color: #${p.surface1} !important;
          --button-hover-color: #${p.surface0} !important;
        }
      }
    }
  '';
in {
  userChrome = chrome "light" palettes.latte + chrome "dark" palettes.mocha;
  userContent = content "light" palettes.latte + content "dark" palettes.mocha;
}
