#!/usr/bin/env bash
# From a terminal in the booted trial Niri session. No service or device changes.
set -euo pipefail
umask 077
version=${1:?expected trial version}
case "$version" in
    595.99.02) branch=595 ;;
    620.73.04) branch=620 ;;
    *) echo "Unknown driver trial: $version" >&2; exit 2 ;;
esac
state="$HOME/.local/state/precision-egl-driver-tests/20261129-stage1"
draft="$HOME/Downloads/precision-egl-codex/draft"
expected=$(realpath -e "$state/system-$branch/specialisation/egl$branch")
require() { "$@" || { printf 'Trial guard failed: %s\n' "$*" >&2; exit 1; }; }
require test "$(cat /sys/class/dmi/id/product_name)" = "Precision 7560"
require test "$(id -un)" = lexyo
require test "$(realpath /run/booted-system)" = "$expected"
require test "$(realpath /run/current-system)" = "$expected"
require test "$(cat /etc/precision-egl-trial)" = "$version"
require test "$(uname -r)" = 6.18.35
require test "$(cat /sys/module/nvidia/version)" = "$version"
require test "$(modinfo -F version nvidia)" = "$version"
lib=libEGL_nvidia.so.$version
egl64=$(realpath -e /run/opengl-driver/lib/libEGL_nvidia.so.0)
require test "${egl64##*/}" = "$lib"
require test "$(basename "$(realpath -e /run/opengl-driver-32/lib/libEGL_nvidia.so.0)")" = "$lib"
pid=$(systemctl --user show niri.service -p MainPID --value)
require grep -Fq " $egl64" "/proc/$pid/maps"
cd "$draft"
session() { python3 -B -c 'from probe import stack; import json; print(json.dumps(stack(),sort_keys=True))'; }
out=$(mktemp -d "$state/test-$branch-XXXXXXXX")
printf 'Evidence: %s\n' "$out"
session >"$out/before.json"
niri msg --json outputs >"$out/outputs.json"
precision-windows status >"$out/windows.json"
sudo -n /run/current-system/sw/bin/precision-windows-gpu inspect >"$out/owners.json"
python3 - "$out/windows.json" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    if json.load(f).get("state") not in {"stopped", "not-started"}:
        sys.exit("Windows state requires inspection; stopping before render tests")
PY
egl=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["libraries"]["egl"])' "$out/before.json")
gl=$(nix build --no-write-lock-file --no-link --print-out-paths \
    'path:/etc/nixos#nixosConfigurations.precision.pkgs.mesa-demos')/bin/glxinfo
timeout 20 "$gl" -B >"$out/intel-glx.txt"
timeout 20 nvidia-offload "$gl" -B >"$out/nvidia-glx.txt"
require grep -Eq '^OpenGL renderer string: .*Intel' "$out/intel-glx.txt"
require grep -Fq 'OpenGL renderer string: NVIDIA RTX A4000 Laptop GPU' "$out/nvidia-glx.txt"
for file in "$out/"*-glx.txt; do require grep -Fqx 'direct rendering: Yes' "$file"; done
env -i HOME="$HOME" PATH="$PATH" python3 -B /etc/nixos/maintenance/egl-count-fds.py \
    --egl "$egl" >"$out/count.log"
python3 -B probe.py --case intel-live --settle 32 --output "$out/mixed"
session >"$out/after.json"
python3 -B /etc/nixos/maintenance/egl_trial_result.py "$out" "$egl64" | tee "$out/verdict.txt"
