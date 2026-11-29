# EOW2 asynchronous output worker

The interface is [`../egl-worker-bridge.rs`](../egl-worker-bridge.rs).
Launch one packaged `worker.py --parent-dest --socket-fd N` per output's
worker generation. `N` (≥3) is the child's end of an unnamed, connected Linux
`AF_UNIX/SOCK_SEQPACKET` socketpair. The worker imports both parent-owned
buffers. It **never allocates a destination BO**, returns a plane fd, calls
KMS or creates an Intel context.

## Wire ABI

One `sendmsg` per record. All fields unsigned little endian, packed without
padding. Every record starts with 20 bytes: `b"EOW2"`, `u16 version=2`,
`u16 opcode`, `u32 slot`, `u64 serial` (Python `<4sHHIQ>`).

| Opcode | Direction | Slot / serial | Body | SCM_RIGHTS |
|---|---|---|---|---|
| 2 REGISTER | → | i / 0 | `u32 width,height`, source layout, destination layout | source fds then destination fds |
| 3 REGISTERED | ← | i / 0 | empty | none |
| 4 FRAME | → | i / k | empty | 1 acquire sync_file |
| 5 DONE | ← | i / k | empty | 1 completion sync_file |
| 6 DRAIN | → | 0 / last k (or 0) | empty | none |
| 7 DRAINED | ← | 0 / last k (or 0) | empty | none |

Layout = `u32 fourcc, u64 modifier, u32 plane_count` (`<IQI>`) followed by
`plane_count` pairs `u32 stride_bytes, u32 offset_bytes` (`<II>`).
Supply one fd per plane in order, even when destination planes share a BO.
Source: AR24 (`0x34325241`), explicitly linear, exactly one plane, actual
`i915` exporter and sufficient size through the last row. Destination: AR24,
explicit NVIDIA tiled modifier, 1..4 planes, actual exporter **exactly `drm`**.
Both layouts have the same dimensions, 1..8192 per axis, ≤16,777,216 pixels.
Received fd counts, offsets, pitches, plane bounds and EGL capabilities are
checked. The bridge rejects inverted layouts; there is no transform field.

Register lazily at consecutive slots 0..7, same dimensions, no BO shared
between distinct pairs. First REGISTERED is enough to start FRAME.
Frame serials start at 1 and increment globally by one without wrapping.
The bridge retains both parent buffers and caches by layout and inode, not
fd number. On overlap, size change or a full cache, it drains the whole
generation and starts another. There is **no** HELLO, asset export,
individual eviction or RELEASE opcode.

The trusted parent must create destinations on its verified `0000:01:00.0`
GBM-only allocator using rendering+scanout usage. A `drm` exporter name,
NVIDIA modifier or successful PRIME import is not proof of physical locality.
The recorded 1920×1080 RTX layout had modifier `0x0300000000606014`, pitch
7680, offset 0 and size 8,847,360 bytes. Those are observations, not identity
checks or fixed dimensions. Parent verifies allocation provenance and its own
RTX KMS device/plane compatibility before using a destination for scanout.
Never use an Intel source for RTX KMS or a destination for Intel rendering.

DONE means commands submitted, **not** fence signaled or pageflip retired.
Fence source reuse and use the completion as KMS IN_FENCE (or wait before
commit). Do not overwrite any destination still pending or displayed. Parent
tracks retirement, including failed commits and output disable. DRAIN waits
up to 3 s for the last completion in the single GPU stream and checks kernel
fence status. It destroys worker-side references/context before DRAINED and
exit 0; it does not wait for or imply scanout retirement.

Use `MSG_CMSG_CLOEXEC`, check truncation and ancillary counts, close every
installed fd on success and failure. Senders retain their own copies.
Malformed data, socket loss, failed import/draw/fence/teardown are fatal;
no error datagram. On failure abandon the generation, reap the child and
retire outstanding KMS state separately. The bridge supervises timeouts;
a stuck kernel driver may delay process exit. No idle timeout.

## Installation, rendering and verification

Package `worker.py` (0755), `native.py`, `wire.py`, `gpu.py` together,
read-only, with pinned CPython 3. No pip dependencies or user-home imports.
The parent Nix package substitutes `@egl@` (GLVND libEGL) and `@gbm@` (Mesa
libgbm) in `gpu.py` with absolute library paths. An unsubstituted checkout
is for software tests only. Use a clean exec environment, trusted interpreter
and no preload/Python startup hooks or unrelated inherited fds. Only this
child selects NVIDIA's GLVND vendor JSON and GBM backend. Needs x86-64 Linux,
procfs DMA-BUF fdinfo, sync_file, sysfs PCI identity, render-node access and
the NVIDIA GBM backend and EGL external-platform manifests in `native.py`.
Needs surfaceless configless ES3, external ESSL3 sampling, EGL DMA-BUF
import/modifiers, native fence sync and server waits. No fallback.

The GPU core is derived from `../egl-worker-prototype/gpu.py`. After the
GPU-side acquire wait it rebinds the external texture and draws to the RTX
FBO. A full-size viewport and UVs `(0,0),(2,0),(0,2)` on NDC vertices
`(-1,-1),(3,-1),(-1,3)` map the clipped viewport to `[0,1]²`, with no
extra half-scale or Y flip. Nearest sampling preserves texel centers.
There is no transform, tone mapping, `glFinish`, client wait or pixel readback
in FRAME. Completion uses native fence creation, `glFlush`, fd duplication
and EGL sync destruction. The prototype's mid-row color checks do not prove
physical top/bottom orientation; asymmetric corners on actual scanout remain
a hardware qualification item.

Run `python3 -B -m unittest -v` in this directory for software-only tests
(real seqpacket/SCM_RIGHTS, mock DMA-BUF/fences/driver). They do not establish
hardware performance, KMS compatibility or integration.
