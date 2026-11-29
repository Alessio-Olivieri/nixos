"""Exercise candidate validation with the actual pinned Niri parser, headlessly.

This is run while building precision-host-display, after substituting its exact
Niri binary and generated configuration. It never contacts a running compositor
and uses only private temporary files as the watched runtime include.
"""
import argparse
import json
from pathlib import Path
import runpy
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--helper", type=Path, required=True)
    parser.add_argument("--niri", type=Path)
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    helper = runpy.run_path(str(args.helper))
    validate = helper["validate_runtime"]
    scope = validate.__globals__
    config = args.config or Path(helper["NIRI_CONFIG"])
    binary = args.niri or Path(helper["NIRI"])
    original_source = config.read_bytes()
    source = original_source.decode()
    assert 'render-drm-device "/dev/dri/by-path/pci-0000:00:02.0-render"' in source, \
        "The Precision's generated Intel render pin must be part of this check"
    assert source.count(helper["INCLUDE_TEXT"]) == 1

    with tempfile.TemporaryDirectory(prefix="precision-niri-parser-") as directory:
        root = Path(directory)
        runtime = root / "runtime" / "windows-gpu.kdl"
        runtime.parent.mkdir()
        previous = {name: scope[name] for name in ("NIRI", "RUNTIME_INCLUDE")}
        scope.update(NIRI=str(binary), RUNTIME_INCLUDE=runtime)
        try:
            def check(content, candidate=config, reject=False):
                before = runtime.read_bytes() if runtime.exists() else None
                entries = set(runtime.parent.iterdir())
                error = None
                try:
                    validate(content, {"niriConfig": str(candidate)})
                except RuntimeError as caught:
                    error = caught
                assert (runtime.read_bytes() if runtime.exists() else None) == before, \
                    "Validation changed the watched include"
                assert set(runtime.parent.iterdir()) == entries, \
                    "Candidate files were not cleaned up"
                assert config.read_bytes() == original_source, \
                    "Validation changed the immutable generated root"
                if reject:
                    assert error is not None and "Niri rejected" in str(error), \
                        "The complete candidate must reject malformed required configuration"
                elif error:
                    raise error

            # Start with no runtime file, then exercise both directions twice.
            # During restoration the saved runtime file still contains IGNORED;
            # validation must parse the proposed EMPTY include instead.
            check(helper["EMPTY"])
            assert not runtime.exists()
            runtime.write_text(helper["EMPTY"])
            for _ in range(2):
                check(helper["IGNORED"])
                runtime.write_text(helper["IGNORED"])
                check(helper["EMPTY"])
                runtime.write_text(helper["EMPTY"])
            print("PASS: full pinned config, absent include, and two release/restore cycles")

            # Other includes stay at their original absolute paths. Relative
            # includes inside them must keep resolving against the child file.
            children = root / "children"
            children.mkdir()
            child = children / "child.kdl"
            nested = children / "nested.kdl"
            child.write_text('include "nested.kdl"\n')
            nested.write_text('layout { gaps 7; }\n')
            with_child = root / "with-child.kdl"
            with_child.write_text(source + "\ninclude " + json.dumps(str(child)) + "\n")
            check(helper["IGNORED"], with_child)
            check(helper["EMPTY"], with_child)
            nested.write_text("}\n")
            check(helper["IGNORED"], with_child, reject=True)
            check(helper["EMPTY"], with_child, reject=True)
            nested.unlink()
            check(helper["IGNORED"], with_child, reject=True)
            print("PASS: required nested relative includes remain parsed, including errors")

            duplicate = root / "duplicate-debug.kdl"
            duplicate.write_text(source + "\ndebug {}\n")
            check(helper["EMPTY"], duplicate, reject=True)
            print("PASS: genuinely duplicated root debug is rejected; all private candidates cleaned")
        finally:
            scope.update(previous)


if __name__ == "__main__":
    main()
