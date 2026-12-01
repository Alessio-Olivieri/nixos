# Precision 7560: documentation and code index

| If you need to… | Start here |
|---|---|
| Launch Windows Gaming or Light, switch screens, release input or shut down | [Operator guide](../WINDOWS-GUIDE.md) |
| Rebuild the default worker desktop or recover `precision-base` | [Host commands](../README.md) · [Worker runbook](niri/EGL-WORKER.md) |
| Check what passed on physical hardware and what is only built | [Status](niri/STATUS.md) · [Acceptance checklist](niri/VALIDATION.md) |
| Maintain desktop features and fallbacks | [Niri feature map](niri/PARITY.md) · [Integration plan](niri/PLAN.md) |
| Understand why native NVIDIA EGL release was not used | [Driver trials](niri/EGL-DRIVER-TRIAL.md) · [Original EGL investigation](niri/NVIDIA-EGL-RELEASE.md) |

## Where to change the code

| Responsibility | Source |
|---|---|
| Default worker desktop, previous desktop and historical trials | [Flake targets](../flake.nix) · [shared worker module](../maintenance/egl-worker-host.nix) · [patched Niri package](../maintenance/egl-worker-niri.nix) |
| Shared Niri desktop and ASUS rollout | [Shared Niri guide](unified-desktop/NIRI.md) · [Home Manager wiring](../modules/desktop/niri/home.nix) |
| Precision LG mode and Intel renderer | [Precision desktop fragment](../modules/precision-niri/desktop/config.kdl) |
| Intel composition, RTX-local scanout and fences | [Niri integration](../maintenance/egl-worker-niri.patch) · [Smithay integration](../maintenance/egl-worker-smithay.patch) |
| Worker protocol and lifetime | [Parent bridge](../maintenance/egl-worker-bridge.rs) · [worker ABI and tests](../maintenance/egl-output-worker/README.md) |
| EGL vendor selection and Linux offload | [Desktop GPU policy](../modules/precision-desktop-gpu.nix) |
| Gaming admission, release and restoration | [Controller](../modules/precision-windows/controller.py) · [qualification](../modules/precision-windows/qualification.py) · [root GPU helper](../modules/precision-windows/gpu.py) · [candidate patch wiring](../modules/precision-windows/package.nix) |
| Check a running worker desktop without transferring the GPU | [Live check](../maintenance/egl-worker-live-check.py) · [HDMI presentation benchmark](../maintenance/egl-hdmi-baseline/run.py) |

For other machines, see the [repository host index](../README.md). Historical
driver and GNOME results are not qualification reports for a new Niri session.
