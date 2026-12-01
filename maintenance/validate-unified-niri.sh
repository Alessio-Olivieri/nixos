#!/usr/bin/env bash
# Evaluate one real host and build only its desktop configuration check.
set -euo pipefail

repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
host="${1:-$(hostname -s)}"
mode="${2:---check}"
case "$host" in
  precision7560|precision) host=precision; check=niri-precision ;;
  asus-fa608up) check=niri-asus ;;
  msi-laptop) check=niri-msi ;;
  nixos) check=niri-vivobook ;;
  *) echo 'Usage: validate-unified-niri.sh [precision|asus-fa608up|msi-laptop|nixos] [--check|--eval-only]' >&2; exit 2 ;;
esac
case "$mode" in --check|--eval-only) ;; *) echo "Unknown mode: $mode" >&2; exit 2 ;; esac
command -v nix >/dev/null || { echo 'Run this on a machine with Nix installed.' >&2; exit 1; }

printf 'Evaluating the complete %s system and Home Manager configuration...\n' "$host"
nix eval --raw --no-update-lock-file \
  "path:$repo#nixosConfigurations.$host.config.system.build.toplevel.drvPath"
printf '\nEvaluating shared-desktop and host-isolation assertions...\n'
nix eval --raw --no-update-lock-file "path:$repo#checks.x86_64-linux.$check.drvPath"
printf '\n'
if [[ "$mode" == --check ]]; then
  nix build --no-link --no-update-lock-file "path:$repo#checks.x86_64-linux.$check"
  printf 'PASS: %s evaluates; generated Niri and theme configuration checks built.\n' "$host"
else
  printf 'PASS: %s evaluates. No packages were built.\n' "$host"
fi
printf 'This command does not build or activate the complete system, change the lock, or restart your session.\n'
