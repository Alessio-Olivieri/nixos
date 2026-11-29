"""NVIDIA GBM / surfaceless ES3 subset of the prototype's native/probe helpers."""
import ctypes as C
import os
from pathlib import Path
import re
import stat


P, I, U = C.c_void_p, C.c_int, C.c_uint
PI = C.POINTER(I)
EGL_NONE = 0x3038
PCI = "0000:01:00.0"
VENDOR_JSON = "/run/opengl-driver/share/glvnd/egl_vendor.d/10_nvidia.json"
PLATFORM_JSON = "/run/opengl-driver/share/egl/egl_external_platform.d/15_nvidia_gbm.json"


def select_vendor():
    # Called only by the exec'd worker, before dlopen. Parent must use a clean
    # exec environment too: LD_PRELOAD/LD_LIBRARY_PATH act before Python main.
    for k in tuple(os.environ):
        if (k.startswith(("__EGL", "__GL", "__NV", "GBM_", "DRI_", "MESA_",
                          "LIBGL_", "GALLIUM_", "NVIDIA_", "EGL_")) or
                k in ("DISPLAY", "WAYLAND_DISPLAY")):
            del os.environ[k]
    for manifest in (VENDOR_JSON, PLATFORM_JSON):
        if not Path(manifest).is_file():
            raise RuntimeError(f"missing NVIDIA manifest {manifest}")
    os.environ.update(__EGL_VENDOR_LIBRARY_FILENAMES=VENDOR_JSON, GBM_BACKEND="nvidia-drm",
                      __EGL_EXTERNAL_PLATFORM_CONFIG_FILENAMES=PLATFORM_JSON,
                      __GL_SHADER_DISK_CACHE="0")


def device_info():
    node = Path(f"/dev/dri/by-path/pci-{PCI}-render").resolve(strict=True)
    if node.parent != Path("/dev/dri") or not re.fullmatch(r"renderD[0-9]+", node.name):
        raise RuntimeError("expected canonical DRM render node")
    st = node.stat()
    if not stat.S_ISCHR(st.st_mode):
        raise RuntimeError("not a character device")
    device = Path(f"/sys/dev/char/{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}/device")
    if device.resolve(strict=True).name != PCI or (device / "driver").resolve(strict=True).name != "nvidia":
        raise RuntimeError("mismatched render PCI function or kernel driver")
    return {"node": str(node), "rdev": st.st_rdev, "pci": PCI}


def open_render(device):
    fd = os.open(device["node"], os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW)
    st = os.fstat(fd)
    if not stat.S_ISCHR(st.st_mode) or st.st_rdev != device["rdev"]:
        os.close(fd)
        raise RuntimeError("render node changed while opening")
    return fd


def proc(api, name, result, *arguments):
    ptr = api.eglGetProcAddress(name.encode("ascii"))
    if not ptr:
        raise RuntimeError(f"unavailable procedure {name}")
    return C.CFUNCTYPE(result, *arguments)(ptr)


def checked(api, result, stage):
    if not result:
        raise RuntimeError(f"{stage} failed, EGL error {api.eglGetError():#x}")
    return result


class Native:
    def bind(self, lib, name, result, *args):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = result, args
        setattr(self, name, fn)

    def load(self, libraries):
        self.gbm = C.CDLL(libraries["gbm"], use_errno=True)
        self.bind(self.gbm, "gbm_create_device", P, I)
        self.bind(self.gbm, "gbm_device_destroy", None, P)
        self.egl = C.CDLL(libraries["egl"])
        for name, result, args in (
                ("eglGetProcAddress", P, [C.c_char_p]), ("eglGetError", I, []),
                ("eglQueryString", C.c_char_p, [P, I]), ("eglInitialize", U, [P, PI, PI]),
                ("eglBindAPI", U, [U]), ("eglCreateContext", P, [P, P, P, PI]),
                ("eglMakeCurrent", U, [P, P, P, P]), ("eglDestroyContext", U, [P, P]),
                ("eglReleaseThread", U, []), ("eglTerminate", U, [P])):
            self.bind(self.egl, name, result, *args)

    def get_display(self, gbm):
        return proc(self, "eglGetPlatformDisplayEXT", P, U, P, PI)(0x31D7, gbm, (I*1)(EGL_NONE))

    def create_context(self, d):
        return self.eglCreateContext(d, None, None, (I*3)(0x3098, 3, EGL_NONE))
