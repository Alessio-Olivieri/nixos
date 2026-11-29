"""Worker-only subset of ../egl-worker-prototype/gpu.py; no probe/runtime-home imports."""
import ctypes as C
import fcntl
import os
from pathlib import Path
import select
import struct
from native import Native, device_info, open_render, EGL_NONE, checked, proc, select_vendor
from wire import AR24

P, I, U, L = C.c_void_p, C.c_int, C.c_uint, C.c_uint64
PI, PU, PL = C.POINTER(I), C.POINTER(U), C.POINTER(L)
FB, TEX, COLOR = 0x8D40, 0x0DE1, 0x8CE0
# Replaced with absolute library filenames by the Nix package.
LIBS = {"egl": "@egl@", "gbm": "@gbm@"}


def attr(*items):
    return (I * (len(items) + 1))(*items, EGL_NONE)


def fdinfo(fd):
    return dict(line.split(":", 1) for line in
                (s.strip() for s in Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines())
                if ":" in line)


def witness(fd):
    return {k: v.strip() for k, v in fdinfo(fd).items()
            if k in {"ino", "size", "count", "exp_name", "name"}}


def check_layout(m, fds, size):
    if (m["format"] != AR24 or m["size"] != list(size) or
        not 0 <= m["modifier"] < (1 << 64) or
        not 1 <= len(m["planes"]) == len(fds) <= 4):
        raise ValueError(f"unacceptable layout {m}")
    for i, ((stride, offset), fd) in enumerate(zip(m["planes"], fds)):
        if not (0 < stride <= 0x7fffffff and 0 <= offset <= 0x7fffffff):
            raise ValueError("invalid pitch/offset")
        info = witness(fd)
        if "exp_name" not in info or int(info["size"]) <= offset:
            raise ValueError(f"not a DMA-BUF plane: {info}")
        if i == 0 and m["modifier"] == 0 and (
                stride < size[0] * 4 or
                offset + (size[1]-1)*stride + size[0]*4 > int(info["size"])):
            raise ValueError("linear AR24 exceeds plane bounds")


def check_fence(fd):
    if os.readlink(f"/proc/self/fd/{fd}") not in ("anon_inode:sync_file", "anon_inode:[sync_file]"):
        raise ValueError("expected Linux sync_file")


def poll_fence(fd):
    check_fence(fd)
    poll = select.poll()
    poll.register(fd, select.POLLIN)
    ready = poll.poll(3000)
    if not ready or ready[0][1] != select.POLLIN:
        raise RuntimeError(f"sync_file drain failed: {ready}")
    # Linux x86_64 SYNC_IOC_FILE_INFO (_IOWR('>', 4, struct sync_file_info)).
    # poll readiness alone does not distinguish an errored dma_fence.
    info = bytearray(56)
    fcntl.ioctl(fd, 0xc0383e04, info, True)
    if struct.unpack_from("=i", info, 32)[0] != 1:
        raise RuntimeError("final sync_file did not signal success")


def nvidia_tiled(mod):
    # DRM_FORMAT_MOD_NVIDIA_TEGRA_TILED or BLOCK_LINEAR_2D.
    return mod >> 56 == 3 and ((mod & ((1 << 56) - 1)) == 1 or bool(mod & 0x10))


def check_local_exporter(fd):
    if witness(fd).get("exp_name") != "drm":  # archived target driver's exact exporter
        raise ValueError("unexpected exporter for local NVIDIA allocation")


class GPU:
    def __init__(self, stack):
        select_vendor()
        self.api = a = Native()
        a.load(LIBS)
        self.device = device_info()
        self.fd = open_render(self.device)
        stack.callback(os.close, self.fd)
        self.gbm = a.gbm_create_device(self.fd)
        if not self.gbm:
            raise OSError(C.get_errno(), "gbm_create_device")
        stack.callback(a.gbm_device_destroy, self.gbm)
        self.d = self.ck(a.get_display(self.gbm), "get GBM display")
        self.ck(a.eglInitialize(self.d, None, None), "initialize GBM display")
        stack.callback(lambda: self.ck(a.eglReleaseThread(), "eglReleaseThread"))
        stack.callback(lambda: self.ck(a.eglTerminate(self.d), "eglTerminate"))
        if b"NVIDIA" not in (a.eglQueryString(self.d, 0x3053) or b""):
            raise RuntimeError("expected NVIDIA EGL vendor")
        self.exts = set((a.eglQueryString(self.d, 0x3055) or b"").decode("ascii").split())
        required = {"EGL_EXT_image_dma_buf_import_modifiers", "EGL_EXT_image_dma_buf_import",
                    "EGL_ANDROID_native_fence_sync", "EGL_KHR_wait_sync"}
        if not required <= self.exts:
            raise RuntimeError(f"missing EGL extensions {required-self.exts}")
        self.ck(a.eglBindAPI(0x30A0), "bind GLES")
        self.ctx = self.ck(a.create_context(self.d), "create context")
        stack.callback(lambda: self.ck(a.eglDestroyContext(self.d, self.ctx), "destroy context"))
        self.ck(a.eglMakeCurrent(self.d, None, None, self.ctx), "make current")
        stack.callback(lambda: self.ck(a.eglMakeCurrent(self.d, None, None, None), "unbind"))
        self.functions = {}
        string = self.fn("glGetString", C.c_char_p,U)
        if b"nvidia" not in (string(0x1f01) or b"").lower():
            raise RuntimeError("expected NVIDIA GL renderer")
        if b"GL_OES_EGL_image_external_essl3" not in (string(0x1f03) or b"").split():
            raise RuntimeError("external ES3 sampler unsupported")
        dims = (I*2)()
        self.fn("glGetIntegerv", None,U,PI)(0x0d3a, dims)  # GL_MAX_VIEWPORT_DIMS
        self.max_viewport = tuple(dims)
        self.fn("glDisable", None,U)(0x0bd0)  # GL_DITHER
        self.glcheck("consumer state")
        self.mods = self.modifiers()
        self.program = self.sampler(stack)

    def ck(self, result, stage):
        return checked(self.api, result, stage)

    def fn(self, name, result, *args):
        if name not in self.functions:
            self.functions[name] = proc(self.api, name, result, *args)
        return self.functions[name]

    def glcheck(self, stage):
        err = self.fn("glGetError", U)()
        if err:
            raise RuntimeError(f"{stage} GL error {err:#x}")

    def modifiers(self):
        q = self.fn("eglQueryDmaBufModifiersEXT", U, P,I,I,PL,PU,PI)
        n = I()
        self.ck(q(self.d, AR24, 0, None, None, C.byref(n)), "modifier count")
        if not 0 < n.value <= 256:
            raise RuntimeError(f"unexpected AR24 modifier count {n.value}")
        mods, external = (L*n.value)(), (U*n.value)()
        self.ck(q(self.d, AR24, n.value, mods, external, C.byref(n)), "modifiers")
        return [[m, bool(x)] for m, x in zip(mods[:n.value], external[:n.value])]

    def objects(self, stack, kind):
        value = U()
        self.fn("glGen"+kind, None, I,PU)(1, C.byref(value))
        stack.callback(self.fn("glDelete"+kind, None, I,PU), 1, C.byref(value))
        return value.value

    def texture(self, stack, target=TEX):
        t = self.objects(stack, "Textures")
        self.fn("glBindTexture", None, U,U)(target,t)
        for prop in (0x2800, 0x2801):
            self.fn("glTexParameteri", None, U,U,I)(target, prop, 0x2600)
        for prop in (0x2802, 0x2803):
            self.fn("glTexParameteri", None, U,U,I)(target, prop, 0x812f)
        return t

    def framebuffer(self, stack, texture):
        fb = self.objects(stack, "Framebuffers")
        self.bind(fb)
        self.fn("glFramebufferTexture2D", None, U,U,U,U,I)(FB,COLOR,TEX,texture,0)
        self.glcheck("attach texture")
        status = self.fn("glCheckFramebufferStatus", U,U)(FB)
        if status != 0x8cd5:
            raise RuntimeError(f"FBO incomplete {status:#x}")
        return fb

    def bind(self, fb):
        self.fn("glBindFramebuffer", None, U,U)(FB,fb)

    def image(self, stack, m, fds, size, external=False):
        check_layout(m, fds, size)
        if any(n > lim for n, lim in zip(size, self.max_viewport)):
            raise ValueError("viewport would be silently clamped")
        if not any(mod == m["modifier"] and (not only or external) for mod,only in self.mods):
            raise RuntimeError("layout not advertised for non-external AR24")
        attrs = [0x3057,size[0],0x3056,size[1],0x3271,m["format"]]
        for i, ((pitch,offset), fd) in enumerate(zip(m["planes"],fds)):
            base = [0x3272,0x3275,0x3278,0x3440][i]
            mb = 0x3443 + 2*i
            attrs += [base,fd,base+1,offset,base+2,pitch,mb,m["modifier"] & 0xffffffff,
                      mb+1,m["modifier"] >> 32]
        img = self.ck(self.fn("eglCreateImageKHR", P,P,P,U,P,PI)(
            self.d,None,0x3270,None,attr(*attrs)), "eglCreateImageKHR DMA-BUF")
        stack.callback(lambda: self.ck(self.fn("eglDestroyImageKHR", U,P,P)(self.d,img),
                                      "destroy image"))
        target = 0x8d65 if external else TEX
        t = self.texture(stack, target)
        self.fn("glEGLImageTargetTexture2DOES", None,U,P)(target,img)
        self.glcheck("bind DMA-BUF image to texture")
        return t if external else self.framebuffer(stack,t)

    def sampler(self, stack):
        # Oversized triangle: UVs (0,0), (2,0), (0,2) are *intentional*.
        # Clipping to NDC [-1,1] maps the viewport exactly to [0,1]^2.
        vs = b"""#version 300 es
        out vec2 uv;
        void main() {uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
                     gl_Position=vec4(uv*2.-1.,0.,1.);}"""
        fs = b"""#version 300 es
        #extension GL_OES_EGL_image_external_essl3 : require
        precision highp float; uniform highp samplerExternalOES tex;
        in vec2 uv; out vec4 color;
        void main() {color=texture(tex,uv);}"""
        program = self.fn("glCreateProgram", U)()
        stack.callback(self.fn("glDeleteProgram",None,U),program)
        for kind, source in ((0x8b31,vs),(0x8b30,fs)):
            shader = self.fn("glCreateShader", U,U)(kind)
            stack.callback(self.fn("glDeleteShader",None,U),shader)
            self.fn("glShaderSource",None,U,I,C.POINTER(C.c_char_p),PI)(
                shader,1,C.byref(C.c_char_p(source)),None)
            self.fn("glCompileShader",None,U)(shader)
            ok = I()
            self.fn("glGetShaderiv",None,U,U,PI)(shader,0x8b81,C.byref(ok))
            if not ok.value:
                msg = C.create_string_buffer(2048)
                self.fn("glGetShaderInfoLog",None,U,I,PI,P)(shader,len(msg),None,msg)
                raise RuntimeError(msg.value.decode())
            self.fn("glAttachShader",None,U,U)(program,shader)
        self.fn("glLinkProgram",None,U)(program)
        self.fn("glGetProgramiv",None,U,U,PI)(program,0x8b82,C.byref(ok))
        if not ok.value:
            raise RuntimeError("external sampler link failed")
        return program

    def sample(self, tex, fb, size):
        self.bind(fb)
        self.fn("glViewport",None,I,I,I,I)(0,0,*size)
        self.fn("glUseProgram",None,U)(self.program)
        self.fn("glBindTexture",None,U,U)(0x8d65,tex)
        self.fn("glDrawArrays",None,U,I,I)(4,0,3)
        self.glcheck("NVIDIA external draw")

    def fence(self):
        sync = self.ck(self.fn("eglCreateSyncKHR", P,P,U,PI)(self.d,0x3144,attr()), "create fence")
        fd = -1
        try:
            self.fn("glFlush", None)()
            fd = self.fn("eglDupNativeFenceFDANDROID", I,P,P)(self.d,sync)
            if fd < 0:
                raise RuntimeError(f"dup native fence: EGL {self.api.eglGetError():#x}")
        finally:
            try:
                self.destroy_sync(sync)
            except BaseException:
                if fd >= 0:
                    os.close(fd)
                raise
        return fd

    def destroy_sync(self, sync):
        self.ck(self.fn("eglDestroySyncKHR", U,P,P)(self.d,sync), "destroy sync")

    def wait(self, fd):
        check_fence(fd)
        create = self.fn("eglCreateSyncKHR", P,P,U,PI)
        # EGL_ANDROID_native_fence_sync transfers fd ownership on the call;
        # never re-close the numeric fd, even on a driver error (fatal here).
        attrs = attr(0x3145, -1)
        attrs[1] = os.dup(fd)
        sync = self.ck(create(self.d,0x3144,attrs), "import fence")
        try:
            self.ck(self.fn("eglWaitSyncKHR", I,P,P,I)(self.d,sync,0), "queue GPU wait")
        finally:
            self.destroy_sync(sync)
