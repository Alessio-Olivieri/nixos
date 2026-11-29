"""Offscreen EGL/GBM operations; the caller owns every ExitStack and transport fd."""
import ctypes as C
import errno
import os
from pathlib import Path
import select
import sys

sys.path.insert(0, str(Path.home() / "Downloads/precision-egl-codex/draft"))
from native import Native, device_info, open_render, EGL_NONE
from probe import checked, proc, initialize, Pixel

P, I, U, L, F = C.c_void_p, C.c_int, C.c_uint, C.c_uint64, C.c_float
PI, PU, PL = C.POINTER(I), C.POINTER(U), C.POINTER(L)
FB, TEX, COLOR = 0x8D40, 0x0DE1, 0x8CE0
AR24 = int.from_bytes(b"AR24", "little")
INVALID = (1 << 56) - 1
# Exact GLVND + GBM pair from Stage 1's test-620 mixed/report.json.
LIBS = {"egl": "/nix/store/dpi7sgi4dmnddwjwdi57d8x06sx49vkn-libglvnd-1.7.0/lib/libEGL.so.1",
        "gbm": "/nix/store/vqdj7h2d94f494in371j7jwz8akymryi-mesa-libgbm-26.0.3/lib/libgbm.so.1"}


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


def poll_fence(fd):
    if os.readlink(f"/proc/self/fd/{fd}") not in ("anon_inode:sync_file", "anon_inode:[sync_file]"):
        raise ValueError("expected Linux sync_file")
    poll = select.poll()
    poll.register(fd, select.POLLIN)
    ready = poll.poll(3000)
    if not ready or ready[0][1] != select.POLLIN:
        raise RuntimeError(f"sync_file drain failed: {ready}")


class GPU:
    def __init__(self, vendor, stack, log):
        self.api = a = Native()
        self.log = log
        a.load(LIBS, "context")
        for name, result, args in (
            ("gbm_bo_create_with_modifiers2", P, (P,U,U,U,PL,U,U)),
            ("gbm_bo_create", P, (P,U,U,U,U)), ("gbm_bo_destroy", None, (P,)),
            ("gbm_bo_get_modifier", L, (P,)), ("gbm_bo_get_format", U, (P,)),
            ("gbm_bo_get_plane_count", I, (P,)), ("gbm_bo_get_stride", U, (P,)),
            ("gbm_bo_get_stride_for_plane", U, (P,I)), ("gbm_bo_get_offset", U, (P,I)),
            ("gbm_bo_get_fd_for_plane", I, (P,I)), ("gbm_bo_get_fd", I, (P,))):
            a.bind(a.gbm, name, result, *args)
        self.device = device_info(vendor)
        self.fd = open_render(self.device)
        stack.callback(os.close, self.fd)
        self.gbm = a.gbm_create_device(self.fd)
        if not self.gbm:
            raise OSError(C.get_errno(), "gbm_create_device")
        stack.callback(a.gbm_device_destroy, self.gbm)
        self.d = self.ck(a.get_display(self.gbm), "get GBM display")
        version, actual = initialize(a, self.d, vendor)
        stack.callback(lambda: self.ck(a.eglReleaseThread(), "eglReleaseThread"))
        stack.callback(lambda: self.ck(a.eglTerminate(self.d), "eglTerminate"))
        self.exts = set(a.extensions(self.d))
        required = {"EGL_EXT_image_dma_buf_import_modifiers", "EGL_EXT_image_dma_buf_import",
                    "EGL_ANDROID_native_fence_sync", "EGL_KHR_wait_sync"}
        if not required <= self.exts:
            raise RuntimeError(f"missing EGL extensions {required-self.exts}")
        self.ck(a.eglBindAPI(0x30A0), "bind GLES")
        self.ctx = self.ck(a.create_context(self.d), "create context")
        stack.callback(lambda: self.ck(a.eglDestroyContext(self.d, self.ctx), "destroy context"))
        self.ck(a.eglMakeCurrent(self.d, None, None, self.ctx), "make current")
        stack.callback(lambda: self.ck(a.eglMakeCurrent(self.d, None, None, None), "unbind"))
        strings = a.gl_strings()
        if vendor not in strings["renderer"].lower():
            raise RuntimeError(f"unexpected renderer {strings}")
        self.functions = {}
        self.mods = self.modifiers()
        log("context", device=self.device, egl=actual, version=version, ctx=self.ctx,
            gl=strings, extensions=sorted(self.exts), ar24_modifiers=self.mods)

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

    def allocate(self, stack, size, render=True, local_scanout=False):
        a = self.api
        C.set_errno(0)
        flags = 4 if render else 0
        if local_scanout:
            if self.device["pci"] != "0000:01:00.0":
                raise ValueError("scanout candidate must be allocated on RTX")
            bo = a.gbm_bo_create(self.gbm, *size, AR24, flags | 1)
        else:
            bo = a.gbm_bo_create_with_modifiers2(self.gbm, *size, AR24, (L*1)(0), 1, flags)
        if not bo and not local_scanout:
            self.log("gbm-fallback", call="gbm_bo_create_with_modifiers2", errno=C.get_errno())
            C.set_errno(0)
            bo = a.gbm_bo_create(self.gbm, *size, AR24, flags | 16)
        if not bo:
            raise OSError(C.get_errno(), "GBM allocation failed")
        stack.callback(a.gbm_bo_destroy, bo)
        n, mod = a.gbm_bo_get_plane_count(bo), a.gbm_bo_get_modifier(bo)
        self.log("bo-layout", planes=n, modifier=mod)
        if not 1 <= n <= 4 or mod == INVALID or (not local_scanout and mod != 0):
            raise RuntimeError(f"unexpected BO; planes={n}, modifier={mod:#x}")
        meta = {"size": list(size), "format": a.gbm_bo_get_format(bo), "modifier": mod, "planes":[]}
        fds = []
        for i in range(n):
            C.set_errno(0)
            fd = a.gbm_bo_get_fd_for_plane(bo, i)
            if fd < 0 and n == 1 and C.get_errno() == errno.ENOSYS:
                self.log("gbm-fallback", call="gbm_bo_get_fd_for_plane", errno=errno.ENOSYS)
                C.set_errno(0)
                fd = a.gbm_bo_get_fd(bo)
            if fd < 0:
                raise OSError(C.get_errno(), "GBM DMA-BUF export")
            stack.callback(os.close, fd)
            fds.append(fd)
            pitch = a.gbm_bo_get_stride_for_plane(bo, i)
            if not pitch and n == 1:
                pitch = a.gbm_bo_get_stride(bo)
            meta["planes"].append([pitch, a.gbm_bo_get_offset(bo, i)])
        check_layout(meta, fds, size)
        self.log("allocated", layout=meta, buffers=[witness(fd) for fd in fds])
        return meta, fds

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
        vs = b"""#version 300 es
        out vec2 uv;
        void main() {uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
                     gl_Position=vec4(uv*2.-1.,0.,1.);}"""
        fs = b"""#version 300 es
        #extension GL_OES_EGL_image_external_essl3 : require
        precision highp float; uniform samplerExternalOES tex;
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

    def sample(self, tex, program, fb, size, seq, verify):
        self.bind(fb)
        self.fn("glViewport",None,I,I,I,I)(0,0,*size)
        self.fn("glUseProgram",None,U)(program)
        self.fn("glBindTexture",None,U,U)(0x8d65,tex)
        self.fn("glDrawArrays",None,U,I,I)(4,0,3)
        self.glcheck("NVIDIA external draw")
        if verify:
            self.verify(size,seq)

    def local(self, stack, size):
        t = self.texture(stack)
        self.fn("glTexImage2D", None,U,I,I,I,I,I,U,U,P)(TEX,0,0x1908,*size,0,0x1908,0x1401,None)
        return t,self.framebuffer(stack,t)

    def paint(self, fb, size, seq):
        self.bind(fb)
        self.fn("glEnable", None,U)(0x0c11)
        for i, color in enumerate(colors(seq)):
            self.fn("glScissor", None,I,I,I,I)(i*(size[0]//2),0,size[0]//2,size[1])
            self.fn("glClearColor", None,F,F,F,F)(*(x/255 for x in color))
            self.fn("glClear", None,U)(0x4000)
        self.fn("glDisable", None,U)(0x0c11)
        self.glcheck("paint")

    def copy_and_verify(self, src, local, size, seq, verify):
        self.bind(src)
        self.fn("glBindTexture", None,U,U)(TEX,local[0])
        self.fn("glCopyTexSubImage2D", None,U,I,I,I,I,I,I,I)(TEX,0,0,0,0,0,*size)
        self.glcheck("Intel GPU texture copy")
        if verify:
            self.bind(local[1])
            self.verify(size,seq)

    def verify(self, size, seq, swizzle=False):
        for x, color in zip((0,size[0]-1),colors(seq)):
            if swizzle:
                color = [color[2],color[1],color[0],color[3]]
            p = (C.c_ubyte*4)()
            self.fn("glReadPixels", None,I,I,I,I,U,U,P)(x,size[1]//2,1,1,0x1908,0x1401,p)
            self.glcheck("verify")
            if list(p) != color:
                raise RuntimeError(f"frame {seq} x={x} got {list(p)}, expected {color}")

    def fence(self):
        sync = self.ck(self.fn("eglCreateSyncKHR", P,P,U,PI)(self.d,0x3144,attr()), "create fence")
        try:
            self.fn("glFlush", None)()
            fd = self.fn("eglDupNativeFenceFDANDROID", I,P,P)(self.d,sync)
            if fd < 0:
                raise RuntimeError(f"dup native fence: EGL {self.api.eglGetError():#x}")
            return fd
        finally:
            self.destroy_sync(sync)

    def destroy_sync(self, sync):
        self.ck(self.fn("eglDestroySyncKHR", U,P,P)(self.d,sync), "destroy sync")

    def wait(self, fd):
        if os.readlink(f"/proc/self/fd/{fd}") not in ("anon_inode:sync_file", "anon_inode:[sync_file]"):
            raise RuntimeError("not a sync_file")
        dup = os.dup(fd)
        sync = self.fn("eglCreateSyncKHR", P,P,U,PI)(self.d,0x3144,attr(0x3145,dup))
        if not sync:
            os.close(dup)
            self.ck(sync,"import fence")
        try:
            self.ck(self.fn("eglWaitSyncKHR", I,P,P,I)(self.d,sync,0), "queue GPU wait")
        finally:
            self.destroy_sync(sync)


def colors(seq):
    a = [seq*71 % 256, seq*97 % 256, seq*131 % 256, 255]
    return a, [255-a[0],255-a[1],255-a[2],255]
