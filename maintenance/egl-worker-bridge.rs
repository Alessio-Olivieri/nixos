//! Parent half of the per-surface EGL worker. Linux only.
//!
//! `submit` returning Ok transfers a job, not a finished copy. Its callback runs once
//! on the transport thread; post to the main loop, don't wait there or in the callback.
//! A returned sync_file orders the Intel read and RTX write, not KMS retirement.
//! The caller must fence source reuse and retire scanout before destination reuse.
//! On transport error abandon the generation: disconnect is not a completion fence.
//! Inputs must be the compositor's own verified Intel and RTX allocations; layout
//! and DMA inode checks do not prove which PCI device allocated a buffer.

use std::io::{self, IoSlice, IoSliceMut};
use std::mem::MaybeUninit;
use std::os::fd::{AsFd, AsRawFd, BorrowedFd, OwnedFd};
use std::os::unix::process::CommandExt;
use std::process::{Child, Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

use anyhow::{anyhow, bail, ensure, Context, Result};
use async_channel::{Receiver, Sender, TrySendError};
use smithay::backend::allocator::dmabuf::Dmabuf;
use smithay::backend::allocator::{Buffer, Fourcc, Modifier};
use smithay::reexports::rustix;
use rustix::event::{poll, PollFd, PollFlags};
use rustix::io::Errno;
use rustix::net::{
    recvmsg, sendmsg, socketpair, AddressFamily, RecvAncillaryBuffer, RecvAncillaryMessage,
    RecvFlags, ReturnFlags, SendAncillaryBuffer, SendAncillaryMessage, SendFlags, SocketFlags,
    SocketType,
};

const QUEUE: usize = 2;
const SLOTS: usize = 8;
const MAX_RIGHTS: usize = 5; // one Intel plane and up to four NVIDIA planes
const IO_TIMEOUT: Duration = Duration::from_secs(8);
const EXIT_TIMEOUT: Duration = Duration::from_secs(2);

type Done = Box<dyn FnOnce(Result<OwnedFd>) + Send + 'static>;

type Drains = Vec<thread::JoinHandle<bool>>;
pub(super) enum Pause {
    Begin(std::sync::mpsc::Sender<Drains>),
    End,
}

/// A preflight lease stops only compositor-owned copy processes. KMS keeps the
/// last frame; there is no ownership exemption. EOF resumes even on controller loss.
pub(super) fn pause_listener() -> Result<calloop::channel::Channel<Pause>> {
    use std::io::{Read, Write};
    use std::os::linux::net::SocketAddrExt;
    use std::os::unix::net::{SocketAddr, UnixListener};
    let uid = rustix::process::getuid();
    let name = format!("precision-egl-pause-{}-{}", uid.as_raw(), std::process::id());
    let listener = UnixListener::bind_addr(&SocketAddr::from_abstract_name(name)?)?;
    let (sender, receiver) = calloop::channel::channel();
    thread::Builder::new().name("egl-preflight".into()).spawn(move || {
        for connection in listener.incoming() {
            let Ok(mut stream) = connection else { break };
            if rustix::net::sockopt::socket_peercred(&stream).map(|c| c.uid) != Ok(uid) { continue; }
            let (tx, rx) = std::sync::mpsc::channel();
            if sender.send(Pause::Begin(tx)).is_err() { break; }
            let result: Result<()> = (|| {
                let mut drains = rx.recv_timeout(IO_TIMEOUT)?;
                let end = Instant::now() + IO_TIMEOUT;
                while !drains.iter().all(thread::JoinHandle::is_finished) {
                    ensure!(Instant::now() < end, "output worker did not drain before preflight");
                    thread::sleep(Duration::from_millis(10));
                }
                for drain in drains.drain(..) {
                    ensure!(drain.join().unwrap_or(false), "output worker drain failed");
                }
                stream.set_write_timeout(Some(IO_TIMEOUT))?;
                stream.set_read_timeout(Some(Duration::from_secs(30)))?;
                stream.write_all(b"P")?;
                ensure!(stream.read(&mut [0])? == 0, "unexpected preflight request");
                Ok(())
            })();
            if let Err(err) = result { tracing::warn!("worker preflight lease: {err:#}"); }
            if sender.send(Pause::End).is_err() { break; }
        }
    })?;
    Ok(receiver)
}

struct Job {
    src: Dmabuf,
    dst: Dmabuf,
    acquire: OwnedFd,
    done: Done,
}

pub(super) struct Bridge {
    jobs: Sender<Job>,
    thread: thread::JoinHandle<bool>,
}

impl Bridge {
    /// Starts the transport thread. The process is exec'd lazily on the first job.
    pub(super) fn start() -> Result<Self> {
        let (jobs, rx) = async_channel::bounded(QUEUE);
        let thread = thread::Builder::new()
            .name("egl-worker-ipc".into())
            .spawn(move || run(rx))
            .context("start EGL worker transport thread")?;
        Ok(Self { jobs, thread })
    }

    pub(super) fn drain(self) -> thread::JoinHandle<bool> {
        drop(self.jobs);
        self.thread
    }

    /// Never calls `done` on rejection. Accepted callbacks receive either the
    /// matching native release fence or an error; no implicit-sync fallback.
    pub(super) fn submit(
        &mut self,
        src: Dmabuf,
        dst: Dmabuf,
        acquire: OwnedFd,
        done: impl FnOnce(Result<OwnedFd>) + Send + 'static,
    ) -> Result<()> {
        self.jobs
            .try_send(Job { src, dst, acquire, done: Box::new(done) })
            .map_err(|e| match e {
                TrySendError::Full(_) => anyhow!("EGL worker queue full"),
                TrySendError::Closed(_) => anyhow!("EGL worker bridge closed"),
            })
    }
}

fn notify(done: Done, result: Result<OwnedFd>) {
    if std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| done(result))).is_err() {
        tracing::error!("EGL worker completion callback panicked");
    }
}

fn run(rx: Receiver<Job>) -> bool {
    let mut session = None;
    while let Ok(Job { src, dst, acquire, done }) = rx.recv_blocking() {
        match frame(&mut session, src, dst, acquire) {
            Ok(fd) => notify(done, Ok(fd)),
            Err(err) => {
                // Close first: racing try_send either fails or is in this drain.
                rx.close();
                tracing::warn!("EGL worker generation lost: {err:#}");
                notify(done, Err(err));
                while let Ok(job) = rx.try_recv() {
                    notify(job.done, Err(anyhow!("EGL worker generation lost")));
                }
                return false;
            }
        }
    }
    if let Some(mut peer) = session {
        if let Err(err) = peer.drain() {
            tracing::warn!("EGL worker teardown failed: {err:#}");
            return false;
        }
    }
    true
}

// Bound each whole exchange, including retries after signals and backpressure.
// DONTWAIT is per call (the exec'd peer gets a normal blocking socket).
fn ready(socket: &OwnedFd, events: PollFlags, end: Instant) -> Result<()> {
    loop {
        let left = end.checked_duration_since(Instant::now()).context("EGL worker timeout")?;
        let mut fds = [PollFd::new(socket, events)];
        match poll(&mut fds, Some(&left.try_into()?)) {
            Ok(0) => bail!("EGL worker timeout"),
            Ok(_) if fds[0].revents().intersects(events) => return Ok(()),
            Ok(_) => bail!("EGL worker socket disconnected: {:?}", fds[0].revents()),
            Err(Errno::INTR) => continue,
            Err(e) => return Err(e.into()),
        }
    }
}

fn send(socket: &OwnedFd, data: &[u8], rights: &[BorrowedFd<'_>], end: Instant) -> Result<()> {
    ensure!(rights.len() <= MAX_RIGHTS, "too many outgoing EGL worker fds");
    let mut space = [MaybeUninit::uninit(); rustix::cmsg_space!(ScmRights(MAX_RIGHTS))];
    let mut control = SendAncillaryBuffer::new(&mut space);
    if !rights.is_empty() {
        ensure!(control.push(SendAncillaryMessage::ScmRights(rights)), "SCM_RIGHTS overflow");
    }
    loop {
        ready(socket, PollFlags::OUT, end)?;
        match sendmsg(socket, &[IoSlice::new(data)], &mut control, SendFlags::NOSIGNAL | SendFlags::DONTWAIT) {
            Err(Errno::INTR | Errno::AGAIN) => continue,
            Ok(n) if n == data.len() => return Ok(()),
            Ok(_) => bail!("short EGL worker seqpacket send"),
            Err(e) => return Err(e.into()),
        }
    }
}

fn reply(socket: &OwnedFd, expected: &[u8], count: usize, end: Instant) -> Result<Vec<OwnedFd>> {
    // All replies are header-only. Oversize replies must set MSG_TRUNC.
    let mut bytes = [0; HEADER];
    let mut space = [MaybeUninit::uninit(); rustix::cmsg_space!(ScmRights(1))];
    let mut control = RecvAncillaryBuffer::new(&mut space);
    loop {
        ready(socket, PollFlags::IN, end)?;
        match recvmsg(
            socket, &mut [IoSliceMut::new(&mut bytes)], &mut control,
            RecvFlags::CMSG_CLOEXEC | RecvFlags::DONTWAIT,
        ) {
            Err(Errno::INTR | Errno::AGAIN) => continue,
            Err(e) => return Err(e.into()),
            Ok(msg) => {
                // RecvAncillaryBuffer owns installed rights, including on an
                // early return after MSG_CTRUNC. Linux drops the undisclosed tail.
                ensure!(!msg.flags.intersects(ReturnFlags::TRUNC | ReturnFlags::CTRUNC), "truncated EGL worker reply");
                ensure!(msg.bytes == HEADER && bytes == expected, "unexpected EGL worker reply (opcode/slot/serial or EOF)");
                let mut fds = Vec::new();
                for cmsg in control.drain() {
                    match cmsg {
                        RecvAncillaryMessage::ScmRights(iter) => fds.extend(iter),
                        _ => bail!("unexpected control message in EGL worker reply"),
                    }
                }
                ensure!(fds.len() == count, "wrong EGL worker reply fd count");
                return Ok(fds);
            }
        }
    }
}

// UAPI linux/sync_file.h. Query only the status, never wait on the main loop
// and never treat an arbitrary readable fd (e.g. eventfd) as a sync_file.
#[derive(Default)]
#[repr(C)]
struct SyncFileInfo {
    name: [u8; 32],
    status: i32,
    flags: u32,
    num_fences: u32,
    pad: u32,
    fence_info: u64,
}

fn check_fence(fd: &OwnedFd) -> Result<()> {
    use rustix::ioctl::{ioctl, opcode, Opcode, Updater};
    const FILE_INFO: Opcode = opcode::read_write::<SyncFileInfo>(b'>', 4);
    let mut info = SyncFileInfo::default();
    // SAFETY: exact _IOWR struct with num_fences=0, no userspace array.
    unsafe { ioctl(fd, Updater::<FILE_INFO, _>::new(&mut info)) }.context("expected sync_file")?;
    ensure!(info.status >= 0, "sync_file error status {}", info.status);
    Ok(())
}

struct ChildGuard(Child);

impl ChildGuard {
    fn wait_clean(&mut self, end: Instant) -> Result<()> {
        loop {
            if let Some(status) = self.0.try_wait()? {
                ensure!(status.success(), "EGL worker exited with {status}");
                return Ok(());
            }
            ensure!(Instant::now() < end, "EGL worker did not exit after drain");
            thread::sleep(Duration::from_millis(10));
        }
    }
}

impl Drop for ChildGuard {
    fn drop(&mut self) {
        if !matches!(self.0.try_wait(), Ok(Some(_))) {
            // Session drops the control socket before this guard. EOF asks the
            // worker to unwind. A stuck driver remains a real owner, not one
            // to signal away; wait off the compositor thread.
            if let Err(e) = self.0.wait() {
                tracing::warn!("reap EGL worker: {e}");
            }
        }
    }
}

fn spawn_command(mut cmd: Command) -> Result<(OwnedFd, ChildGuard)> {
    let (parent, peer) =
        socketpair(AddressFamily::UNIX, SocketType::SEQPACKET, SocketFlags::CLOEXEC, None)?;
    // In case the compositor started with an empty stdio slot. Do not dup2
    // over a fixed fd: std::process also needs a private exec-error pipe.
    let peer = if peer.as_raw_fd() < 3 { rustix::io::fcntl_dupfd_cloexec(&peer, 3)? } else { peer };
    let fd = peer.as_raw_fd();
    let parent_pid = std::process::id() as libc::pid_t;
    cmd.arg("--parent-dest").arg("--socket-fd").arg(fd.to_string())
        .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
    // SAFETY: after fork, only async-signal-safe syscall setup. Fail closed if Linux
    // close_range(CLOEXEC) is unavailable. This covers non-CLOEXEC seat/DRM
    // fds and racing opens, while preserving std's error pipe until exec.
    unsafe {
        cmd.pre_exec(move || {
            if libc::prctl(libc::PR_SET_PDEATHSIG, libc::SIGKILL, 0, 0, 0) == -1 {
                return Err(io::Error::last_os_error());
            }
            if libc::getppid() != parent_pid {
                return Err(io::Error::from_raw_os_error(libc::ESRCH));
            }
            if libc::syscall(libc::SYS_close_range, 3u32, u32::MAX, libc::CLOSE_RANGE_CLOEXEC) == -1
                || libc::fcntl(fd, libc::F_SETFD, 0) == -1 {
                return Err(io::Error::last_os_error());
            }
            crate::utils::signals::unblock_all()
        });
    }
    let child = cmd.spawn().context("exec packaged EGL output worker")?;
    Ok((parent, ChildGuard(child)))
}

// EOW2. Never cast native structs onto the wire.
const HEADER: usize = 20;
const REGISTER: u16 = 2;
const REGISTERED: u16 = 3;
const FRAME: u16 = 4;
const DONE: u16 = 5;
const DRAIN: u16 = 6;
const DRAINED: u16 = 7;

fn header(op: u16, slot: u32, serial: u64) -> [u8; HEADER] {
    let mut b = [0; HEADER];
    b[..4].copy_from_slice(b"EOW2");
    b[4..6].copy_from_slice(&2u16.to_le_bytes());
    b[6..8].copy_from_slice(&op.to_le_bytes());
    b[8..12].copy_from_slice(&slot.to_le_bytes());
    b[12..].copy_from_slice(&serial.to_le_bytes());
    b
}

#[derive(Debug, PartialEq, Eq)]
struct Key {
    size: (u32, u32),
    layout: Vec<u8>,
    ids: Vec<(u64, u64)>,
}

impl Key {
    fn new(src: &Dmabuf, dst: &Dmabuf) -> Result<Self> {
        let size = src.size();
        ensure!(size == dst.size() && (1..=8192).contains(&size.w) && (1..=8192).contains(&size.h)
            && size.w * size.h <= 16_777_216, "invalid paired DMA dimensions");
        ensure!(!src.y_inverted() && !dst.y_inverted(), "inverted DMA layout not supported");
        ensure!(src.format().code == Fourcc::Argb8888 && src.format().modifier == Modifier::Linear
            && src.num_planes() == 1, "source must be single-plane linear AR24");
        let m = u64::from(dst.format().modifier);
        ensure!(dst.format().code == Fourcc::Argb8888 && (1..=4).contains(&dst.num_planes())
            && m >> 56 == 3 && ((m & 0x00ff_ffff_ffff_ffff) == 1 || m & 0x10 != 0),
            "destination must be NVIDIA tiled AR24");
        let (w, h) = (size.w as u32, size.h as u32);
        let mut layout = Vec::new();
        layout.extend(w.to_le_bytes());
        layout.extend(h.to_le_bytes());
        let mut ids = Vec::new();
        for buf in [src, dst] {
            layout.extend((buf.format().code as u32).to_le_bytes());
            layout.extend(u64::from(buf.format().modifier).to_le_bytes());
            layout.extend((buf.num_planes() as u32).to_le_bytes());
            for ((fd, stride), offset) in buf.handles().zip(buf.strides()).zip(buf.offsets()) {
                ensure!((1..=i32::MAX as u32).contains(&stride) && offset <= i32::MAX as u32,
                    "invalid DMA plane stride/offset");
                layout.extend(stride.to_le_bytes());
                layout.extend(offset.to_le_bytes());
                let st = rustix::fs::fstat(fd).context("identify DMA plane")?;
                ids.push((st.st_dev as u64, st.st_ino as u64));
            }
        }
        ensure!(!ids[1..].contains(&ids[0]), "aliased Intel and RTX allocations");
        Ok(Self { size: (w, h), layout, ids })
    }

    fn overlaps(&self, other: &Self) -> bool {
        self.ids.iter().any(|id| other.ids.contains(id))
    }
}

struct Slot {
    key: Key,
    // Pin every plane inode: a free/allocate cycle may reuse an unpinned
    // inode number. The same allocation can legitimately be re-exported as
    // a different Smithay Dmabuf, with different fd numbers.
    _buffers: (Dmabuf, Dmabuf),
}

#[derive(Debug, PartialEq, Eq)]
enum Lookup {
    Hit(u32),
    Add(u32),
    Rotate,
}

fn lookup(slots: &[Slot], key: &Key) -> Lookup {
    if let Some(i) = slots.iter().position(|s| s.key == *key) {
        return Lookup::Hit(i as u32);
    }
    if slots.len() >= SLOTS || slots.iter().any(|s| s.key.size != key.size || s.key.overlaps(key)) {
        return Lookup::Rotate;
    }
    Lookup::Add(slots.len() as u32)
}

struct Session {
    socket: OwnedFd,
    child: ChildGuard,
    slots: Vec<Slot>,
    serial: u64,
}

impl Session {
    fn start() -> Result<Self> {
        let (socket, child) = spawn_command(Command::new(env!("PRECISION_OUTPUT_WORKER")))?;
        Ok(Self { socket, child, slots: Vec::new(), serial: 0 })
    }

    fn register(&mut self, slot: u32, key: Key, src: Dmabuf, dst: Dmabuf) -> Result<()> {
        let mut record = header(REGISTER, slot, 0).to_vec();
        record.extend_from_slice(&key.layout);
        let rights: Vec<_> = src.handles().chain(dst.handles()).collect();
        let end = Instant::now() + IO_TIMEOUT;
        send(&self.socket, &record, &rights, end)?;
        reply(&self.socket, &header(REGISTERED, slot, 0), 0, end)?;
        self.slots.push(Slot { key, _buffers: (src, dst) });
        Ok(())
    }

    fn copy(&mut self, slot: u32, acquire: OwnedFd) -> Result<OwnedFd> {
        let k = self.serial.checked_add(1).context("EGL worker frame serial exhausted")?;
        let end = Instant::now() + IO_TIMEOUT;
        send(&self.socket, &header(FRAME, slot, k), &[acquire.as_fd()], end)?;
        let mut fds = reply(&self.socket, &header(DONE, slot, k), 1, end)?;
        let fence = fds.pop().context("missing EGL release fence")?;
        check_fence(&fence).context("invalid EGL release fence")?;
        self.serial = k;
        Ok(fence)
    }

    fn drain(&mut self) -> Result<()> {
        let end = Instant::now() + IO_TIMEOUT;
        send(&self.socket, &header(DRAIN, 0, self.serial), &[], end)?;
        reply(&self.socket, &header(DRAINED, 0, self.serial), 0, end)?;
        self.child.wait_clean(Instant::now() + EXIT_TIMEOUT)
    }
}

fn frame(session: &mut Option<Session>, src: Dmabuf, dst: Dmabuf, acquire: OwnedFd) -> Result<OwnedFd> {
    check_fence(&acquire).context("invalid source acquire fence")?;
    let key = Key::new(&src, &dst)?;
    let plan = session.as_ref().map_or(Lookup::Add(0), |s| lookup(&s.slots, &key));
    if plan == Lookup::Rotate {
        // A *clean* DRAINED + exit is the only way to recycle a namespace.
        // Keep the old Session in place on error so run() can fail callbacks
        // before any potentially slow final reap.
        session.as_mut().context("no EGL worker to drain")?.drain()?;
        *session = None;
    }
    if session.is_none() {
        *session = Some(Session::start()?);
    }
    let s = session.as_mut().context("no EGL worker session")?;
    let slot = match plan { Lookup::Hit(i) | Lookup::Add(i) => i, Lookup::Rotate => 0 };
    if !matches!(plan, Lookup::Hit(_)) {
        s.register(slot, key, src, dst)?;
    }
    s.copy(slot, acquire)
}

#[cfg(test)]
mod tests {
    use super::*;
    use rustix::fs::{memfd_create, MemfdFlags};
    use rustix::io::{fcntl_getfd, FdFlags};
    use rustix::pipe::{pipe_with, PipeFlags};
    use smithay::backend::allocator::dmabuf::DmabufFlags;

    fn memfd() -> OwnedFd {
        memfd_create("egl-bridge-test", MemfdFlags::CLOEXEC).unwrap()
    }

    fn buf(fd: &OwnedFd, modifier: u64, stride: u32) -> Dmabuf {
        let mut b = Dmabuf::builder((11, 7), Fourcc::Argb8888, modifier.into(), DmabufFlags::empty());
        assert!(b.add_plane(fd.try_clone().unwrap(), 0, 0, stride));
        b.build().unwrap()
    }

    const TILED: u64 = 0x0300_0000_0000_0012;

    fn pair() -> (Dmabuf, Dmabuf) {
        (buf(&memfd(), 0, 64), buf(&memfd(), TILED, 128))
    }

    fn sockets() -> (OwnedFd, OwnedFd) {
        socketpair(AddressFamily::UNIX, SocketType::SEQPACKET, SocketFlags::CLOEXEC, None).unwrap()
    }

    fn deadline() -> Instant {
        Instant::now() + Duration::from_secs(2)
    }

    #[test]
    fn little_endian_records() {
        assert_eq!(
            &header(FRAME, 0x04030201, 0x0807060504030201),
            b"EOW2\x02\0\x04\0\x01\x02\x03\x04\x01\x02\x03\x04\x05\x06\x07\x08"
        );
        let (src, dst) = pair();
        let key = Key::new(&src, &dst).unwrap();
        assert_eq!(
            key.layout,
            b"\x0b\0\0\0\x07\0\0\0\
              AR24\0\0\0\0\0\0\0\0\x01\0\0\0\x40\0\0\0\0\0\0\0\
              AR24\x12\0\0\0\0\0\0\x03\x01\0\0\0\x80\0\0\0\0\0\0\0"
        );
    }

    #[test]
    fn cache_tracks_both_allocations_and_metadata_not_fd_numbers() {
        let (a, b) = (memfd(), memfd());
        let src = buf(&a, 0, 64);
        let dst = buf(&b, TILED, 128);
        let key = Key::new(&src, &dst).unwrap();
        let slots = [Slot { key, _buffers: (src, dst) }];
        let src = buf(&a, 0, 64);
        let dst = buf(&b, TILED, 128);
        assert_eq!(lookup(&slots, &Key::new(&src, &dst).unwrap()), Lookup::Hit(0));
        for (src, dst) in [
            (src.clone(), buf(&memfd(), TILED, 128)),
            (buf(&memfd(), 0, 64), dst.clone()),
            (src.clone(), buf(&b, TILED, 256)),
        ] {
            assert_eq!(lookup(&slots, &Key::new(&src, &dst).unwrap()), Lookup::Rotate);
        }
        assert!(Key::new(&src, &buf(&a, TILED, 128)).is_err());
        let mut slots = Vec::from(slots);
        for i in 1..=SLOTS {
            let (src, dst) = pair();
            let key = Key::new(&src, &dst).unwrap();
            if i == SLOTS {
                assert_eq!(lookup(&slots, &key), Lookup::Rotate);
            } else {
                assert_eq!(lookup(&slots, &key), Lookup::Add(i as u32));
                slots.push(Slot { key, _buffers: (src, dst) });
            }
        }
    }

    #[test]
    fn rights_are_cloexec_and_closed_on_every_bad_reply() {
        let (tx, rx) = sockets();
        let h = header(DONE, 2, 1);
        for (data, n, ok) in [
            (h.to_vec(), 1, true),
            (header(DONE, 1, 1).to_vec(), 1, false),
            (header(DONE, 2, 2).to_vec(), 1, false),
            (header(REGISTERED, 2, 1).to_vec(), 1, false),
            ([h.as_slice(), b"!"].concat(), 1, false),
            (h.to_vec(), 0, false),
            (h.to_vec(), 2, false),
            (h.to_vec(), MAX_RIGHTS, false),
        ] {
            let (r, w) = pipe_with(PipeFlags::CLOEXEC | PipeFlags::NONBLOCK).unwrap();
            send(&tx, &data, &vec![w.as_fd(); n], deadline()).unwrap();
            drop(w);
            let res = reply(&rx, &h, 1, deadline());
            assert_eq!(res.is_ok(), ok);
            if let Ok(fds) = res {
                assert!(fcntl_getfd(&fds[0]).unwrap().contains(FdFlags::CLOEXEC));
                assert!(check_fence(&fds[0]).is_err()); // readable/writable is not a fence
            }
            // Leaked received/queued writer => EAGAIN rather than EOF.
            assert_eq!(rustix::io::read(&r, &mut [0u8; 1]).unwrap(), 0);
        }
        assert!(reply(&rx, &h, 1, Instant::now() + Duration::from_millis(10)).is_err());
        drop(tx);
        assert!(reply(&rx, &h, 1, deadline()).is_err());
    }

    #[test]
    fn queue_full_and_loss_complete_only_accepted_jobs() {
        let (jobs, rx) = async_channel::bounded(QUEUE);
        let mut bridge = Bridge { jobs, thread: thread::spawn(|| true) };
        let (results, done) = std::sync::mpsc::channel();
        for i in 0..=QUEUE {
            let (src, dst) = pair();
            let results = results.clone();
            let res = bridge.submit(src, dst, memfd(), move |r| {
                results.send((i, r.is_err())).unwrap();
            });
            assert_eq!(res.is_ok(), i < QUEUE);
        }
        // First acquire is not a sync_file. No worker/hardware is needed.
        run(rx);
        let (src, dst) = pair();
        assert!(bridge.submit(src, dst, memfd(), |_| panic!("unexpected callback")).is_err());
        drop(results);
        assert_eq!(done.into_iter().collect::<Vec<_>>(), vec![(0, true), (1, true)]);
    }

    #[test]
    fn exec_whitelists_only_peer_socket() {
        // Mimic a forgotten non-CLOEXEC seat fd without making any fd in
        // this multithreaded test process inheritable.
        let sentinel = memfd();
        let fd = sentinel.as_raw_fd();
        let mut mock = Command::new("/bin/sh");
        mock.arg("-c").arg(format!(
            "test \"$0\" = --parent-dest && test \"$1\" = --socket-fd && test -S /proc/self/fd/\"$2\" && test ! -e /proc/self/fd/{fd}"
        ));
        unsafe {
            mock.pre_exec(move || {
                if libc::fcntl(fd, libc::F_SETFD, 0) < 0 {
                    return Err(io::Error::last_os_error());
                }
                Ok(())
            });
        }
        let (_socket, mut child) = spawn_command(mock).unwrap();
        child.wait_clean(deadline()).unwrap();
    }

    #[test]
    fn drain_requires_matching_ack_and_successful_exit() {
        for (ack, exit, ok) in [(7, 0, true), (6, 0, false), (7, 1, false)] {
            let (socket, peer) = sockets();
            let child = Command::new("/bin/sh").arg("-c").arg(format!("exit {exit}")).spawn().unwrap();
            let mut s = Session { socket, child: ChildGuard(child), slots: vec![], serial: 7 };
            let mock = thread::spawn(move || {
                reply(&peer, &header(DRAIN, 0, 7), 0, deadline()).unwrap();
                send(&peer, &header(DRAINED, 0, ack), &[], deadline()).unwrap();
            });
            assert_eq!(s.drain().is_ok(), ok);
            mock.join().unwrap();
        }
    }
}
