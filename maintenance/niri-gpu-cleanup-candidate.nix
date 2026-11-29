# Diagnostic instrumentation over the GPU-cleanup candidate for pinned Niri 26.04.
# The cleanup candidate failed the supervised 30-second Precision qualification.
# This revision makes teardown diagnostics visible under Niri's default filter.
# It does not claim to repair NVIDIA release; qualification remains required.
# Physical NVIDIA release/return on the Precision remains a required gate.
{ pkgs }:
assert pkgs.lib.assertMsg (pkgs.niri.version == "26.04")
  "The Precision GPU-cleanup backport must be reviewed against a new Niri version.";
pkgs.niri.overrideAttrs (old: {
  patches = (old.patches or [ ]) ++ [ ./niri-gpu-cleanup.patch ];

  # Retain the locked source and original fixed-output Cargo vendor derivation.
  # Apply the repository-owned Smithay backport in a normal derivation so the
  # patch is part of the Nix dependency graph; no Cargo/flake lock update needed.
  cargoDeps = pkgs.runCommand "niri-26.04-vendor-precision-gpu-diagnostic-3" {
    nativeBuildInputs = [ pkgs.patch pkgs.python3 ];
  } ''
    mkdir -p "$out"
    cp -rs ${old.cargoDeps}/. "$out/"
    # cp retains read-only directory modes from the store. Only these newly
    # created directories may be made writable; never follow file symlinks.
    find "$out" -type d -exec chmod u+w {} +
    smithay="$out/source-git-0/smithay-0.7.0"
    test -f "$smithay/Cargo.toml"
    rm -rf "$smithay"
    cp -rL ${old.cargoDeps}/source-git-0/smithay-0.7.0 "$smithay"
    chmod -R u+w "$smithay"
    patch --directory="$smithay" --strip=1 --fuzz=0 < ${./smithay-gpu-cleanup.patch}

    # Git vendors currently have an empty files map. Preserve its shape and
    # update any existing per-file entries rather than disabling verification.
    python3 - "$smithay" <<'PY'
    import hashlib
    import json
    import sys
    from pathlib import Path

    root = Path(sys.argv[1])
    path = root / ".cargo-checksum.json"
    data = json.loads(path.read_text())
    for name in data["files"]:
        data["files"][name] = hashlib.sha256((root / name).read_bytes()).hexdigest()
    path.write_text(json.dumps(data, sort_keys=True) + "\n")
    PY
  '';

  env = (old.env or { }) // {
    NIRI_BUILD_COMMIT = "precision-gpu-diagnostic-3";
  };
  passthru = (old.passthru or { }) // {
    precisionGpuCleanupCandidate = "2026-11-28.3";
  };
})
