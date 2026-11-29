#!/usr/bin/env bash
# Invoked by run.py from a fresh private build directory. Use only local gen192 dependencies.
set -eu
store=/nix/store
scan=$store/rklfwd61v1scvn1870jv6nkvspqxfigb-wayland-scanner-1.25.0-bin/bin/wayland-scanner
protocols=$store/fgq3g4mnlwdll7gmhd5gcgyx10103zxx-wayland-protocols-1.48/share/wayland-protocols
wlr=$store/70x0ap4gy4752rgrjlr2g2kxna37l87z-niri-26.04-vendor/source-registry-0/wayland-protocols-wlr-0.3.12/wlr-protocols
wl=$store/b89rbd2k8k3a8va6xkmh4nizgrpwv0y4-wayland-1.25.0/lib
gl=$store/dpi7sgi4dmnddwjwdi57d8x06sx49vkn-libglvnd-1.7.0/lib
gen() {
    "$scan" client-header "$2" "$1.h"
    "$scan" private-code "$2" "$1.c"
}
gen layer "$wlr/unstable/wlr-layer-shell-unstable-v1.xml"
gen presentation "$protocols/stable/presentation-time/presentation-time.xml"
# The layer protocol's unused popup request references an xdg interface.
"$scan" private-code "$protocols/stable/xdg-shell/xdg-shell.xml" xdg.c
export TMPDIR="$PWD"
"$store/788mx070y81zjlg5ipcl0cra3afviw9k-gcc-wrapper-15.2.0/bin/cc" \
    -std=gnu11 -O2 -Wall -DEGL_NO_X11 -I. \
    -I"$store/v3jm5z02mx668hx7gwd9kwxqxpfyd62i-wayland-1.25.0-dev/include" \
    -I"$store/0jngqd8asdfjk44si8yalhrrzvyk6azh-libglvnd-1.7.0-dev/include" \
    ../motion.c layer.c presentation.c xdg.c -L"$wl" -L"$gl" -Wl,-rpath,"$wl:$gl" \
    -lwayland-client -lwayland-egl -lEGL -lGLESv2 -o motion
