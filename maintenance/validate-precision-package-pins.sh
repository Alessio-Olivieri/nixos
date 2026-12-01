#!/usr/bin/env bash
# Validate the shared system inputs and the Precision-only graphics pin.
# --eval-only checks evaluation and wiring, not package builds or live hardware.
# Completed systems retain external GC roots so a later GC does not discard them.
set -Eeuo pipefail
umask 077

usage() {
  cat <<'EOF'
Usage: validate-precision-package-pins.sh [REPO] [--eval-only|--build]

REPO defaults to /etc/nixos. --build is the default.
Evaluates only the daily Precision and ASUS systems, then builds focused checks
and both complete systems. --eval-only skips all builds.

Logs, the package report and completed system output links are kept outside the
repository under $XDG_STATE_HOME/nixos-package-pins (or ~/.local/state).
No activation, reboot, garbage collection, Git change or lock update is run.
EOF
}

if [[ "${1:-}" == --help || "${1:-}" == -h ]]; then
  usage
  exit 0
fi
if (( $# > 2 )); then
  usage >&2
  exit 2
fi

repo_arg="${1:-/etc/nixos}"
mode="${2:---build}"
case "$mode" in
  --eval-only|--build) ;;
  *) usage >&2; exit 2 ;;
esac
if [[ ! -d "$repo_arg" || ! -f "$repo_arg/flake.nix" || ! -f "$repo_arg/flake.lock" ]]; then
  printf 'ERROR: expected flake.nix and flake.lock in %s\n' "$repo_arg" >&2
  exit 2
fi
repo="$(cd -- "$repo_arg" && pwd -P)"
case "$repo" in
  *'#'*|*'?'*|*$'\n'*|*$'\r'*)
    printf 'ERROR: repository path cannot contain #, ?, or a newline.\n' >&2
    exit 2
    ;;
esac
for required in nix realpath mktemp tee df; do
  if ! command -v "$required" >/dev/null 2>&1; then
    printf 'ERROR: %s is required; run this validator on the NixOS laptop.\n' "$required" >&2
    exit 2
  fi
done

state_base="${XDG_STATE_HOME:-${HOME:?Set HOME or XDG_STATE_HOME}/.local/state}"
if [[ "$state_base" != /* ]]; then
  printf 'ERROR: XDG_STATE_HOME must be an absolute path.\n' >&2
  exit 2
fi
state_dir="$(realpath -m -- "$state_base/nixos-package-pins")"
case "$state_dir" in
  "$repo"|"$repo"/*)
    printf 'ERROR: choose XDG_STATE_HOME outside the repository.\n' >&2
    exit 2
    ;;
esac
mkdir -p -- "$state_dir"
run_dir="$(mktemp -d -- "$state_dir/validation-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")"
log="$run_dir/validation.log"
: > "$log"
flake="path:$repo"

note() {
  printf '%s\n' "$*" | tee -a "$log"
}

failed() {
  local status="$1"
  local line="${2:-unknown}"
  trap - ERR
  printf '\nFAILED (exit %s, script line %s). No system was activated.\nLog: %s\n' \
    "$status" "$line" "$log" | tee -a "$log" >&2
  exit "$status"
}
trap 'failed "$?" "$LINENO"' ERR

run() {
  {
    printf '\n$ '
    printf '%q ' "$@"
    printf '\n'
  } | tee -a "$log"
  "$@" 2>&1 | tee -a "$log"
  printf '\n' | tee -a "$log"
}

note "Repository: $repo"
note "Mode: $mode"
note "Validation log: $log"
note 'Storage below is informational; available space must cover downloads and build scratch space.'
run df -h /nix/store /tmp /var/tmp "$repo"
run df -i /nix/store /tmp /var/tmp "$repo"

note 'Evaluating the package provenance and host-isolation report...'
report_tmp="$run_dir/report.json.tmp"
report_stderr="$run_dir/report.stderr"
if nix eval --json --no-update-lock-file "$flake#precisionPackagePinsReport" \
    > "$report_tmp" 2> "$report_stderr"; then
  if [[ -s "$report_stderr" ]]; then
    cat -- "$report_stderr" | tee -a "$log"
  fi
  mv -- "$report_tmp" "$run_dir/report.json"
  cat -- "$run_dir/report.json" | tee -a "$log"
  printf '\n' | tee -a "$log"
else
  status=$?
  cat -- "$report_stderr" | tee -a "$log" >&2
  failed "$status" "$LINENO"
fi

for host in precision asus-fa608up; do
  note "Evaluating the complete $host system and Home Manager derivation..."
  run nix eval --raw --no-update-lock-file \
    "$flake#nixosConfigurations.$host.config.system.build.toplevel.drvPath"
done
run nix eval --raw --no-update-lock-file \
  "$flake#checks.x86_64-linux.precision-graphics-pins.drvPath"

if [[ "$mode" == --eval-only ]]; then
  note 'PASS: both daily systems and graphics-pin assertions evaluate.'
  note 'Evaluation only: packages were not built; live graphics and VM handoff were not tested.'
  note "Package report: $run_dir/report.json"
  exit 0
fi

for check in precision-graphics-pins niri-precision niri-asus precision-windows-safety; do
  note "Building focused check: $check"
  run nix build --no-link --no-update-lock-file --max-jobs 1 -L \
    "$flake#checks.x86_64-linux.$check"
done

for host in precision asus-fa608up; do
  note "Building the complete $host system without activation..."
  run nix build --out-link "$run_dir/system-$host" \
    --no-update-lock-file --max-jobs 1 -L \
    "$flake#nixosConfigurations.$host.config.system.build.toplevel"
  note "Completed system retained by GC root: $run_dir/system-$host"
done

note 'PASS: focused checks and both complete daily systems built successfully.'
note 'No system was activated. Physical display, suspend and Windows GPU handoff still require laptop testing.'
note "Package report: $run_dir/report.json"
note "Validation log: $log"
