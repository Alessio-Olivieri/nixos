#!/usr/bin/env python3
"""One Windows installation, two manual modes, viewer-managed clean shutdown."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import resource
import runpy
import signal
import socket
import subprocess
import sys
import time

CONFIG = json.loads(Path("@config@").read_text())
ASSETS = Path("/home/lexyo/windows-11")
STATE = Path("/home/lexyo/.local/state/precision-windows")
RUNTIME = Path("/run/user/1001/precision-windows")


class HostDisplayRecoveryError(RuntimeError):
    """A pre-VM handoff failed and its compensating display restore failed."""


def notify(message, critical=False):
    print(message, flush=True)
    subprocess.run([CONFIG["notify"], "-u", "critical" if critical else "normal", "Windows", message], check=False)


def rpc(path, command, arguments=None, qmp=False):
    with socket.socket(socket.AF_UNIX) as connection:
        connection.settimeout(8)
        connection.connect(str(path))
        stream = connection.makefile("rwb", buffering=0)
        def receive():
            while True:
                line = stream.readline()
                if not line:
                    raise RuntimeError("Guest control connection closed")
                reply = json.loads(line)
                if "error" in reply:
                    raise RuntimeError(str(reply["error"]))
                if "return" in reply:
                    return reply["return"]
        if qmp:
            json.loads(stream.readline())
            stream.write(b'{"execute":"qmp_capabilities"}\r\n')
            receive()
        stream.write((json.dumps({"execute": command, "arguments": arguments or {}}) + "\r\n").encode())
        return receive()


def gpu(action):
    result = subprocess.run(["/run/wrappers/bin/sudo", "-n", CONFIG["gpu_helper"], action], capture_output=True, text=True)
    print(result.stdout, end="", flush=True)
    if result.returncode:
        raise RuntimeError((result.stderr + result.stdout).strip())
    return result.stdout


def host_display(action, snapshot=None):
    result = subprocess.run([CONFIG['host_display'], action], text=True,
                            input=json.dumps(snapshot) if snapshot is not None else None,
                            capture_output=True, timeout=45 if action == 'restore' else 30)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or 'Linux monitor handoff failed')
    return json.loads(result.stdout)


def non_compositor_owners(owners, shell_pid, logind_pid=None):
    # This exemption is ONLY for the preflight before disabling HDMI. The root
    # helper still requires zero owners, including GNOME, before any unbind.
    allowed = {shell_pid, 1}
    if logind_pid:
        allowed.add(logind_pid)
    # logind and PID1 can hold duplicates of GNOME's DRM lease. They too MUST
    # disappear from the final zero-owner scan; no driver is unbound around them.
    return [app for app in owners if len(app.get('pids', [])) != 1 or app['pids'][0] not in allowed
            or app.get('pid_count', len(app.get('pids', []))) != 1
            or app.get('kind') != 'application']


def detach_host_hdmi():
    snapshot = host_display('snapshot')
    logind_pid = int(subprocess.check_output(['/run/current-system/sw/bin/systemctl', 'show',
                     '--property=MainPID', '--value', 'systemd-logind.service'], text=True).strip() or '0')
    busy = non_compositor_owners(json.loads(gpu('inspect'))['owners'], snapshot['shellPid'], logind_pid)
    if busy:
        raise RuntimeError('NVIDIA is in use: ' + '; '.join(
            f"{app['name']} (PID {','.join(map(str, app['pids']))})" for app in busy))
    snapshot['layoutDetached'] = False
    if snapshot.get('backend') != 'niri':
        connected = {spec[0] for logical in snapshot['logical'] for spec in logical[5]}
        if not connected.intersection(snapshot['nvidiaHdmi']):
            return snapshot
    # Treat a partial/failed request as requiring restoration too. Persist this
    # before the first mutation so a crashed controller leaves a useful record.
    snapshot['layoutDetached'] = True
    saved_snapshot = STATE / 'linux-displays-before-gaming.json'
    saved_snapshot.write_text(json.dumps(snapshot))
    try:
        host_display('detach', snapshot)
        deadline = time.monotonic() + 15
        while (busy := json.loads(gpu('inspect'))['owners']):
            if time.monotonic() >= deadline:
                raise RuntimeError('Gaming refused; NVIDIA is still held by ' + '; '.join(
                    f"{app['name']} (PID {','.join(map(str, app['pids']))})" for app in busy))
            time.sleep(0.5)
    except Exception as handoff_error:
        try:
            host_display('restore', snapshot)
            snapshot['layoutDetached'] = False
            saved_snapshot.write_text(json.dumps(snapshot))
        except Exception as restore_error:
            raise HostDisplayRecoveryError(
                'Linux display release failed: ' + str(handoff_error)
                + '; restoring the previous display state also failed: '
                + str(restore_error)) from handoff_error
        raise
    return snapshot


def request_guest_shutdown(qemu):
    """A guest can exit between poll() and the QMP connection attempt."""
    if qemu.poll() is not None:
        return False
    try:
        rpc(RUNTIME / 'qmp.sock', 'system_powerdown', qmp=True)
    except Exception:
        if qemu.poll() is not None:
            return False
        raise
    return True


def recover_host_display(snapshot):
    if snapshot.get('backend') == 'niri':
        if snapshot.get('layoutDetached'):
            host_display('restore', snapshot)
        return
    current = host_display('snapshot')
    if any(not snapshot.get(key) or snapshot[key] != current.get(key)
           for key in ('displayOwner', 'displayBusId', 'shellPid')):
        raise RuntimeError('The compositor exited or was replaced during GPU handoff; the desktop session was not preserved')
    if snapshot.get('layoutDetached'):
        host_display('restore', snapshot)


def finish_status(status, qemu, transferred, snapshot):
    """Record display recovery independently of a successful CUDA recovery."""
    if status.get('state') == 'display-recovery-failed':
        return ('Linux display recovery failed: ' + str(status.get('error', 'unknown failure'))
                + '. Do not retry Gaming until this is resolved.', True)
    if qemu is not None:
        status['qemu_exit'] = qemu.returncode
    if snapshot is not None:
        try:
            recover_host_display(snapshot)
            status['display_recovery'] = 'passed'
        except Exception as error:
            status.update(state='display-recovery-failed', display_recovery='failed',
                          error=str(error))
            return ('Windows stopped, but Linux display recovery failed: ' + str(error) +
                    '. Do not retry Gaming until this is resolved.', True)
    status['state'] = 'guest-failed' if qemu is not None and qemu.returncode else 'stopped'
    if status['state'] == 'guest-failed':
        message = f"Windows exited with error {qemu.returncode}. See 'journalctl --user -u precision-windows'."
        if transferred:
            message += ' NVIDIA has been returned to Linux.'
        return message, True
    return ('Windows stopped. NVIDIA is available to Linux.' if transferred else 'Windows stopped.'), False


def qemu_arguments(mode):
    # Preserve the existing Quickemu guest's chipset, storage controller, NIC
    # model/MAC, OVMF code/variables and swtpm identity.
    # Expose 15 shared vCPUs in one socket; host CPUs remain unpinned.
    args = [CONFIG["qemu"], "-name", "windows-11,process=windows-11,debug-threads=on",
            "-machine", "q35,hpet=off,smm=on,vmport=off,accel=kvm",
            "-global", "kvm-pit.lost_tick_policy=discard", "-global", "ICH9-LPC.disable_s3=1",
            "-cpu", "host,+hypervisor,+invtsc,l3-cache=on,migratable=no,hv_passthrough",
            "-smp", "cpus=15,cores=15,threads=1,sockets=1", "-m", "16G" if mode == "gaming" else "8G",
            "-rtc", "base=localtime,clock=host,driftfix=slew", "-vga", "none",
            "-device", "qxl-vga,xres=1280,yres=800,ram_size=65536,vram_size=65536,vgamem_mb=64",
            "-display", "none", "-spice", f"disable-ticketing=on,unix=on,addr={RUNTIME}/spice.sock",
            "-device", "virtio-serial-pci",
            "-chardev", f"socket,id=agent0,path={RUNTIME}/agent.sock,server=on,wait=off",
            "-device", "virtserialport,chardev=agent0,name=org.qemu.guest_agent.0",
            "-chardev", "spicevmc,id=vdagent0,name=vdagent",
            "-device", "virtserialport,chardev=vdagent0,name=com.redhat.spice.0",
            "-device", "virtio-rng-pci,rng=rng0", "-object", "rng-random,id=rng0,filename=/dev/urandom",
            "-device", "usb-ehci,id=input", "-device", "usb-kbd,bus=input.0", "-device", "usb-tablet,bus=input.0",
            "-audiodev", "spice,id=audio0", "-device", "intel-hda", "-device", "hda-micro,audiodev=audio0",
            "-device", "e1000,netdev=nic,mac=52:54:00:12:34:56", "-netdev", "user,hostname=windows-11,id=nic",
            "-global", "driver=cfi.pflash01,property=secure,value=on",
            "-drive", f"if=pflash,format=raw,unit=0,file={CONFIG['firmware']},readonly=on",
            "-drive", f"if=pflash,format=raw,unit=1,file={ASSETS}/OVMF_VARS.fd",
            "-device", "ide-hd,drive=SystemDisk",
            "-drive", f"id=SystemDisk,if=none,format=qcow2,file={ASSETS}/disk.qcow2,discard=unmap,detect-zeroes=unmap,cache=writeback,aio=threads",
            "-chardev", f"socket,id=chrtpm,path={RUNTIME}/swtpm.sock",
            "-tpmdev", "emulator,id=tpm0,chardev=chrtpm", "-device", "tpm-tis,tpmdev=tpm0",
            "-qmp", f"unix:{RUNTIME}/qmp.sock,server=on,wait=off", "-serial", "none"]
    args += ["-device", "qemu-xhci,id=spicepass"]
    # Match the calculator model, never a transient USB bus/address or a whole
    # host controller. QEMU watches for insertion/reinsertion while Windows runs.
    args += ["-device", "usb-host,id=ti-nspire,bus=spicepass.0,vendorid=0x0451,productid=0xe022"]
    # DualShock controllers are reconciled individually after QMP is ready.
    for index in range(1, 4):
        args += ["-chardev", f"spicevmc,id=usbredir{index},name=usbredir",
                 "-device", f"usb-redir,chardev=usbredir{index},id=usbredirdev{index},bus=spicepass.0"]
    if mode == "gaming":
        args += ["-object", "memory-backend-file,id=looking-glass,mem-path=/dev/kvmfr0,size=128M,share=yes",
                 "-device", "ivshmem-plain,memdev=looking-glass",
                 "-device", "vfio-pci,host=0000:01:00.0,multifunction=on",
                 "-device", "vfio-pci,host=0000:01:00.1"]
    return args


def start_viewer(mode, force_spice=False):
    env = os.environ.copy()
    # A launcher inherited from an offloaded process must still use Intel.
    for key in ("__NV_PRIME_RENDER_OFFLOAD", "__GLX_VENDOR_LIBRARY_NAME", "__VK_LAYER_NV_optimus", "VK_ICD_FILENAMES", "VK_DRIVER_FILES"):
        env.pop(key, None)
    env["DRI_PRIME"] = "pci-0000_00_02_0"
    if mode == "gaming" and not force_spice:
        # This pinned client's emulated USB audio fails Windows start (Code 10).
        # Use the existing healthy HDA device over SPICE instead, in both modes.
        args = [CONFIG["looking_glass"], "lgmp:shmDevice=/dev/kvmfr0", f"spice:host={RUNTIME}/spice.sock", "spice:port=0", "spice:usbAudio=no"]
    else:
        args = [CONFIG["viewer"], "--title", f"Windows — {mode.title()}",
                "--spice-usbredir-auto-redirect-filter=-1,-1,-1,-1,0",
                "--spice-usbredir-redirect-on-connect=-1,-1,-1,-1,0",
                f"spice+unix://{RUNTIME}/spice.sock"]
    return subprocess.Popen(args, env=env)


def dualshock_devices():
    devices = set()
    for path in Path('/sys/bus/usb/devices').iterdir():
        try:
            if (path / 'idVendor').read_text().strip() != '054c' or (path / 'idProduct').read_text().strip() != '09cc':
                continue
            bus = int((path / 'busnum').read_text())
            address = int((path / 'devnum').read_text())
            if os.access(f'/dev/bus/usb/{bus:03}/{address:03}', os.R_OK | os.W_OK):
                devices.add((bus, address))
        except (OSError, ValueError):
            continue
    return devices


def sync_dualshocks():
    # Two wildcard usb-host entries can open the same physical device. Use
    # distinct current addresses and rediscover them after every reconnection.
    present = dualshock_devices()
    request = lambda command, args: rpc(RUNTIME / 'qmp.sock', command, args, qmp=True)
    slots = ('ps4-controller-1', 'ps4-controller-2')
    nodes = {node['name'] for node in request('qom-list', {'path': '/machine/peripheral'})}
    assigned = {}
    removing = False
    for name in (*slots, 'ps4-controller'):
        if name not in nodes:
            continue
        path = '/machine/peripheral/' + name
        identity = tuple(request('qom-get', {'path': path, 'property': prop}) for prop in ('hostbus', 'hostaddr'))
        if name not in slots or identity not in present or identity in assigned.values():
            request('device_del', {'id': name})
            removing = True
        else:
            assigned[name] = identity
    # device_del completes asynchronously. Reuse freed slots on the next pass.
    if removing:
        return
    available = iter(sorted(present - set(assigned.values())))
    for name in slots:
        if name in assigned:
            continue
        identity = next(available, None)
        if identity is None:
            break
        request('device_add', {'driver': 'usb-host', 'id': name, 'bus': 'spicepass.0',
                               'hostbus': identity[0], 'hostaddr': identity[1],
                               'vendorid': 0x054c, 'productid': 0x09cc})


def calculators():
    devices = {}
    for path in Path('/sys/bus/usb/devices').iterdir():
        try:
            if (path / 'idVendor').read_text().strip() != '0451' or (path / 'idProduct').read_text().strip() != 'e022':
                continue
            bus = int((path / 'busnum').read_text())
            address = int((path / 'devnum').read_text())
            devices[f'{bus}:{address}'] = (bus, address)
        except (OSError, ValueError):
            continue
    return devices


def calculator_action(selection):
    # Invoked by the installation's single controller, with an exact per-device
    # choice. No host controller passthrough, extra sudo, or second SPICE client.
    if selection == 'auto':
        devices = rpc(RUNTIME / 'qmp.sock', 'qom-list', {'path': '/machine/peripheral'}, qmp=True)
        if not any(device['name'] == 'ti-nspire' for device in devices):
            rpc(RUNTIME / 'qmp.sock', 'device_add', {
                'driver': 'usb-host', 'id': 'ti-nspire', 'bus': 'spicepass.0',
                'vendorid': 0x0451, 'productid': 0xe022,
            }, qmp=True)
        return
    if selection == 'disconnect':
        rpc(RUNTIME / 'qmp.sock', 'device_del', {'id': 'ti-nspire'}, qmp=True)
        return
    devices = calculators()
    if selection not in devices:
        raise RuntimeError('The selected TI-Nspire CX II is no longer connected.')
    bus, address = devices[selection]
    if not os.access(f'/dev/bus/usb/{bus:03}/{address:03}', os.R_OK | os.W_OK):
        raise RuntimeError('The desktop session cannot access this calculator. Reconnect it in the active login session.')
    rpc(RUNTIME / 'qmp.sock', 'device_add', {
        'driver': 'usb-host', 'id': 'ti-nspire', 'bus': 'spicepass.0',
        'hostbus': bus, 'hostaddr': address, 'vendorid': 0x0451, 'productid': 0xe022,
    }, qmp=True)


def choose_calculator():
    rows = ['auto', 'Enable automatic TI-Nspire CX II connection']
    rows += ['disconnect', 'Disconnect TI-Nspire from Windows']
    result = subprocess.run([CONFIG['chooser'], '--list', '--title=Windows — TI-Nspire USB',
                             '--text=TI-Nspire connects automatically by default. Disconnect pauses forwarding until enabled again or Windows restarts.',
                             '--column=Device', '--column=Action', '--hide-column=1', '--print-column=1',
                             '--width=620', '--height=280', *rows], capture_output=True, text=True)
    if result.returncode == 0 and result.stdout.strip():
        command('usb ' + result.stdout.strip())


def external_vm_running():
    for process in Path("/proc").iterdir():
        if not process.name.isdigit():
            continue
        try:
            executable = os.readlink(process / "exe")
            command = (process / "cmdline").read_bytes()
        except (OSError, PermissionError):
            continue
        if "qemu-system" in executable and b"windows-11/disk.qcow2" in command:
            return True
        if "swtpm" in executable and b"windows-11" in command:
            return True
    return False


def process_identity(pid):
    try:
        start = (Path('/proc') / str(int(pid)) / 'stat').read_text().rsplit(')', 1)[1].split()[19]
        return [Path('/proc/sys/kernel/random/boot_id').read_text().strip(), start]
    except (OSError, ValueError, TypeError, IndexError):
        return None


def refuse_unrecovered_host():
    if (STATE / 'status.json').exists():
        previous = json.loads((STATE / 'status.json').read_text())
        if previous.get('state') in {'gpu-recovery-failed', 'display-recovery-failed'}:
            raise RuntimeError('Previous Linux GPU/display recovery failed: ' + str(previous.get('error', previous['state'])) + '\nInspect and repair recovery before another Windows launch; this record does not imply that Windows crashed.')
        if previous.get('state') == 'qualifying-niri':
            raise RuntimeError('Previous Niri qualification needs inspection before another Windows launch; preserve the display snapshot and qualification report while checking recovery.')


def run(mode):
    if mode == "gaming":
        if not CONFIG.get('gaming_enabled', False):
            raise RuntimeError('Windows Gaming is disabled: the NVIDIA return path is not validated for this configuration. Windows Light remains available; no display or GPU changes were made.')
        soft, _ = resource.getrlimit(resource.RLIMIT_MEMLOCK)
        if soft != resource.RLIM_INFINITY and soft < 18 * 1024**3:
            raise RuntimeError("Windows Gaming requires at least 18 GiB of locked-memory allowance. Rebuild the Precision configuration and start it through the Gaming launcher; NVIDIA has not been detached.")
        runpy.run_path('@lib@/compositor_guard.py')['verify'](CONFIG)
    refuse_unrecovered_host()
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    RUNTIME.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = (STATE / "installation.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise RuntimeError("This Windows installation is already running")
    # A qualification can finish between the early check and locking. Light
    # must also preserve an unresolved recovery record rather than overwrite it.
    refuse_unrecovered_host()
    if external_vm_running():
        raise RuntimeError("The existing Windows installation is already open in another QEMU/Quickemu process")
    for name in ("disk.qcow2", "OVMF_VARS.fd", "tpm2-00.permall"):
        if not (ASSETS / name).is_file():
            raise RuntimeError(f"Missing existing Windows asset: {name}")
    if mode == "gaming" and not Path("/dev/kvmfr0").is_char_device():
        raise RuntimeError("Looking Glass shared-memory device is unavailable; boot the configured generation")
    # Only stale sockets owned by this controller, after the installation lock.
    for name in ("control.sock", "qmp.sock", "agent.sock", "spice.sock", "swtpm.sock"):
        path = RUNTIME / name
        if path.is_socket():
            path.unlink()
    status = {"mode": mode, "state": "starting", "pid": os.getpid(), "process_identity": process_identity(os.getpid())}
    def save():
        temporary = STATE / "status.tmp"
        temporary.write_text(json.dumps(status) + "\n")
        temporary.replace(STATE / "status.json")
    save()
    transferred = False
    host_snapshot = None
    qemu = tpm = viewer = None
    shutdown_requested = False
    deadline = None
    def request(*_):
        nonlocal shutdown_requested
        shutdown_requested = True
    signal.signal(signal.SIGTERM, request)
    signal.signal(signal.SIGINT, request)
    try:
        if mode == "gaming":
            host_snapshot = detach_host_hdmi()
            gpu("prepare")
            transferred = True
        tpm = subprocess.Popen([CONFIG["swtpm"], "socket", "--ctrl", f"type=unixio,path={RUNTIME}/swtpm.sock", "--terminate", "--tpmstate", f"dir={ASSETS}", "--tpm2"])
        for _ in range(100):
            if (RUNTIME / "swtpm.sock").exists():
                break
            if tpm.poll() is not None:
                raise RuntimeError("The existing Windows TPM could not start")
            time.sleep(0.1)
        qemu = subprocess.Popen(qemu_arguments(mode))
        for _ in range(200):
            if (RUNTIME / "spice.sock").exists() and (RUNTIME / "qmp.sock").exists():
                break
            if qemu.poll() is not None:
                raise RuntimeError(f"Windows failed to start (QEMU exit {qemu.returncode}); inspect journalctl --user -u precision-windows")
            time.sleep(0.1)
        viewer = start_viewer(mode)
        status.update(state="running", qemu_pid=qemu.pid)
        save()
        # Rebuild-managed guest integration; readiness wait happens separately,
        # never blocking viewer input or clean shutdown handling.
        sync = subprocess.run(['systemctl', '--user', 'start', '--no-block',
                               'precision-windows-guest-sync.service'], check=False)
        if sync.returncode:
            notify('Windows started, but its display-helper update could not be scheduled.', True)
        with socket.socket(socket.AF_UNIX) as control:
            control.bind(str(RUNTIME / "control.sock"))
            control.listen(4)
            control.settimeout(0.5)
            next_usb_sync = 0
            usb_sync_error = None
            while qemu.poll() is None:
                if status.get('state') == 'running' and time.monotonic() >= next_usb_sync:
                    try:
                        sync_dualshocks()
                        usb_sync_error = None
                    except Exception as error:
                        if str(error) != usb_sync_error:
                            print('DualShock USB: ' + str(error), flush=True)
                        usb_sync_error = str(error)
                    next_usb_sync = time.monotonic() + 2
                try:
                    connection, _ = control.accept()
                    with connection:
                        connection.settimeout(2)
                        command = connection.recv(1024).decode().strip()
                        if command == "shutdown":
                            request()
                        elif command.startswith('usb '):
                            try:
                                calculator_action(command[4:])
                                notify('TI-Nspire USB request accepted. Wait for Windows device detection before using it.')
                            except Exception as error:
                                notify('TI-Nspire USB: ' + str(error), True)
                        elif command in {"view", "console"} and (viewer is None or viewer.poll() is not None):
                            viewer = start_viewer(mode, command == "console")
                            status["state"] = "running"
                            deadline = None
                            save()
                        connection.sendall((json.dumps(status) + "\n").encode())
                except (socket.timeout, BrokenPipeError, ConnectionResetError):
                    pass
                if viewer is not None and viewer.poll() is not None:
                    viewer = None
                    if qemu.poll() is None and status.get('state') != 'shutting-down':
                        request()
                if shutdown_requested:
                    shutdown_requested = False
                    if qemu.poll() is not None:
                        break
                    try:
                        if not request_guest_shutdown(qemu):
                            break
                        status["state"] = "shutting-down"
                        deadline = time.monotonic() + 180
                        notify("Clean Windows shutdown requested; waiting for the guest to stop.")
                    except Exception as error:
                        status.update(state="shutdown-failed", error=str(error))
                        notify("Could not request guest shutdown: " + str(error), True)
                    save()
                if deadline is not None and time.monotonic() >= deadline:
                    deadline = None
                    status["state"] = "shutdown-timeout"
                    save()
                    notify("Windows has not shut down after 3 minutes. It is still running and locked. Run 'precision-windows console' to reopen it and shut down inside Windows. NVIDIA stays with the guest until it exits.", True)
        status.update(state="stopped", qemu_exit=qemu.returncode)
        status.pop('error', None)
    except HostDisplayRecoveryError as error:
        # detach_host_hdmi() did not return, so host_snapshot is still None.
        # Carry its failed compensating restore through the outer finally block.
        status.update(state='display-recovery-failed', display_recovery='failed',
                      error=str(error))
        save()
        raise
    finally:
        # A controller exception never detaches hardware from a live VM.
        if qemu is not None and qemu.poll() is None:
            status["state"] = "controller-error-guest-running"
            save()
            notify("The Windows controller encountered an error. Waiting for Windows to stop before releasing its disk or NVIDIA.", True)
            try:
                request_guest_shutdown(qemu)
            except Exception:
                pass
            qemu.wait()
        if viewer is not None and viewer.poll() is None:
            viewer.terminate()
            try:
                viewer.wait(timeout=10)
            except subprocess.TimeoutExpired:
                notify("Windows stopped, but its viewer did not exit. NVIDIA recovery will continue.", True)
        if tpm is not None:
            try:
                tpm.wait(timeout=10)
            except subprocess.TimeoutExpired:
                # QEMU is confirmed stopped; terminate only its leftover TPM process.
                tpm.terminate()
                try:
                    tpm.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    status["state"] = "tpm-cleanup-failed"
                    save()
                    notify("Windows stopped, but its TPM process has not exited. Keeping the installation locked until it stops.", True)
                    # Never allow another VM to mutate a live TPM state directory.
                    tpm.wait()
        if transferred:
            status["state"] = "returning-nvidia"
            save()
            try:
                gpu("release")
                status['gpu_recovery'] = 'passed'
            except Exception as error:
                status.update(state="gpu-recovery-failed", error=str(error))
                save()
                notify("Windows stopped, but NVIDIA recovery needs attention: " + str(error), True)
                raise
        message, critical = finish_status(status, qemu, transferred, host_snapshot)
        save()
        (RUNTIME / "control.sock").unlink(missing_ok=True)
        lock.close()
        notify(message, critical)


def command(action):
    with socket.socket(socket.AF_UNIX) as connection:
        connection.settimeout(5)
        try:
            connection.connect(str(RUNTIME / "control.sock"))
        except (FileNotFoundError, ConnectionRefusedError):
            path = STATE / "status.json"
            saved = json.loads(path.read_text()) if path.exists() else {"state": "not-started"}
            if action == "status":
                if saved.get("state") not in {"stopped", "not-started", "gpu-recovery-failed", "display-recovery-failed", "guest-failed", "qualifying-niri"}:
                    identity = saved.get("process_identity")
                    if not identity or process_identity(saved.get("pid")) != identity:
                        saved = {"state": "controller-unavailable", "last_state": saved}
                print(json.dumps(saved))
                return
            if saved.get("state") in {"stopped", "not-started", "guest-failed"}:
                raise RuntimeError("Windows is stopped. Start Windows — Light or Windows — Gaming from the application menu; 'console' only reconnects to a running VM.") from None
            if saved.get('state') == 'display-recovery-failed':
                raise RuntimeError('Windows is stopped, but Linux display recovery failed. Do not retry Gaming; inspect precision-windows status and the session journal.') from None
            raise RuntimeError("The Windows controller is unavailable. Check 'precision-windows status' and 'journalctl --user -u precision-windows'; do not start another copy while QEMU is running.") from None
        connection.sendall(action.encode())
        print(connection.recv(16384).decode(), end="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["gaming", "light", "status", "shutdown", "view", "console", "usb", "run", "qualify-niri"])
    parser.add_argument("mode", nargs="?", choices=["gaming", "light"])
    args = parser.parse_args()
    if args.action == 'gaming' and not CONFIG.get('gaming_enabled', False):
        raise RuntimeError('Windows Gaming is disabled while the NVIDIA return path is repaired. Windows Light remains available.')
    if args.action in {"gaming", "light"}:
        result = subprocess.run(["systemd-run", "--user", "--collect", "--unit=precision-windows", "--service-type=exec",
                                 *(["--property=LimitMEMLOCK=20G"] if args.action == 'gaming' else []),
                                 "--property=KillMode=process", "--property=TimeoutStopSec=infinity",
                                 "--property=SendSIGKILL=no", CONFIG["controller"], "run", args.action])
        if result.returncode:
            raise RuntimeError("Windows is already running or its service could not start. Use 'precision-windows view' to reopen it.")
    elif args.action == "qualify-niri":
        verify = runpy.run_path('@lib@/compositor_guard.py')['verify']
        inhibit = runpy.run_path('@lib@/sleep_guard.py')['inhibit_sleep']
        with inhibit():
            report = runpy.run_path('@lib@/qualification.py')['qualify_niri'](globals(), verify)
        print(json.dumps(report))
    elif args.action == "usb":
        choose_calculator()
    elif args.action == "run":
        if not args.mode:
            parser.error("run requires gaming or light")
        if args.mode == 'gaming':
            guard = runpy.run_path('@lib@/sleep_guard.py')['inhibit_sleep']
            with guard():
                run(args.mode)
        else:
            run(args.mode)
    else:
        command(args.action)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        notify(str(error), True)
        sys.exit(1)
