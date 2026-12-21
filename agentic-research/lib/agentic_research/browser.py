"""Dedicated Chrome profile manager: stdlib only, Linux/macOS, no shell, no CDP."""

import ctypes
import ctypes.util
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager

BASE = os.path.join(
    os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "agentic-research/chrome"
)
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
MAC_BINS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]


def _dir(name):
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise ValueError(f"invalid profile name: {name!r}")
    d = os.path.join(os.path.realpath(BASE), name)
    if os.path.islink(d) or os.path.islink(os.path.join(d, "profile")):
        raise ValueError("unsafe profile link")
    os.makedirs(os.path.join(d, "profile"), mode=0o700, exist_ok=True)
    return d


@contextmanager
def _lock(d):
    import fcntl

    fd = os.open(os.path.join(d, ".lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _argv(pid):
    """Exact argv of pid (arg boundaries preserved), or None."""
    try:
        if sys.platform.startswith("linux"):
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                data = f.read()
            parts = data.split(b"\0")[:-1] if data else []
        else:  # macOS: sysctl KERN_PROCARGS2 = argc, exec path, NUL padding, argv...
            libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
            amax, sz = ctypes.c_int(0), ctypes.c_size_t(ctypes.sizeof(ctypes.c_int))
            if libc.sysctl((ctypes.c_int * 2)(1, 8), 2, ctypes.byref(amax), ctypes.byref(sz), None, 0):
                return None
            buf, sz = ctypes.create_string_buffer(amax.value), ctypes.c_size_t(amax.value)
            if libc.sysctl((ctypes.c_int * 3)(1, 49, pid), 3, buf, ctypes.byref(sz), None, 0):
                return None
            raw = buf.raw[: sz.value]
            argc = int.from_bytes(raw[:4], sys.byteorder)
            rest = raw[4:]
            rest = rest[rest.index(b"\0") :].lstrip(b"\0")
            parts = rest.split(b"\0")[:argc]
        return [p.decode(errors="surrogateescape") for p in parts]
    except (OSError, ValueError):
        return None


def _matches(st):
    a = _argv(st["pid"])
    return (
        bool(a)
        and not any(arg.startswith("--type=") for arg in a)
        and f"--user-data-dir={st['user_data_dir']}" in a
        and f"--remote-debugging-port={st['port']}" in a
    )


def _read(d):
    try:
        with open(os.path.join(d, "state.json")) as f:
            st = json.load(f)
    except (OSError, ValueError):
        return None
    ok = (
        isinstance(st, dict)
        and isinstance(st.get("pid"), int)
        and 1 < st["pid"] < 2**31
        and isinstance(st.get("port"), int)
        and 1024 <= st["port"] <= 65535
        and st.get("user_data_dir") == os.path.join(d, "profile")
    )  # never trust a foreign path
    return st if ok else None


def _write(d, st):
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".state.")  # 0600, atomic replace
    with os.fdopen(fd, "w") as f:
        json.dump(st, f)
    os.replace(tmp, os.path.join(d, "state.json"))


def _chrome():
    env = os.environ.get("CHROME_BIN")
    names = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
    for c in [env] if env else MAC_BINS + [shutil.which(n) for n in names]:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    raise FileNotFoundError("Chrome not found; set CHROME_BIN")


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start(name, url=None):
    d = _dir(name)
    with _lock(d):
        st = _read(d)
        if st and _matches(st):
            if url:
                try:
                    subprocess.run(
                        [_chrome(), f"--user-data-dir={st['user_data_dir']}", "--", url],
                        check=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                except subprocess.SubprocessError:
                    raise ValueError("could not open URL in dedicated profile") from None
            return {"name": name, "running": True, "started": False, "pid": st["pid"], "port": st["port"]}
        udd, port = os.path.join(d, "profile"), _free_port()
        args = [
            _chrome(),
            f"--user-data-dir={udd}",
            f"--remote-debugging-port={port}",
            "--no-first-run",
            "--no-default-browser-check",
        ] + (["--", url] if url else [])
        p = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
        )
        st = {"pid": p.pid, "port": port, "user_data_dir": udd}
        _write(d, st)
        for _ in range(15):  # Chrome exits fast if the profile is held by another instance
            if p.poll() is not None:
                raise ValueError(f"Chrome exited ({p.returncode}); profile may be in use elsewhere")
            time.sleep(0.1)
        if not _matches(st):
            raise ValueError("could not verify Chrome profile")
        return {"name": name, "running": True, "started": True, "pid": p.pid, "port": port}


def status(name):
    st = _read(_dir(name))
    if st and _matches(st):
        return {"name": name, "running": True, "pid": st["pid"], "port": st["port"]}
    return {"name": name, "running": False}


def stop(name, timeout=10.0):
    d = _dir(name)
    with _lock(d):
        st = _read(d)
        if not st:
            return {"name": name, "stopped": False, "reason": "no record"}
        pidfd = None
        try:
            if hasattr(os, "pidfd_open") and hasattr(
                signal, "pidfd_send_signal"
            ):  # Linux: pin the pid before verifying, no reuse race
                try:
                    pidfd = os.pidfd_open(st["pid"])
                except OSError:
                    pass
            if not _matches(st):
                return {"name": name, "stopped": False, "reason": "not running; record did not match"}
            if pidfd is not None:
                signal.pidfd_send_signal(pidfd, signal.SIGTERM)
            else:
                os.kill(st["pid"], signal.SIGTERM)  # macOS: small verify->kill window unavoidable
            end = time.monotonic() + timeout
            while time.monotonic() < end and _matches(st):
                time.sleep(0.2)
            if _matches(st):
                return {"name": name, "stopped": False, "reason": "still running after SIGTERM"}
            return {"name": name, "stopped": True, "pid": st["pid"]}
        finally:
            if pidfd is not None:
                os.close(pidfd)


def register(sub):
    ops = sub.add_parser("browser", help="manage a dedicated local Chrome profile").add_subparsers(
        required=True
    )
    for name, fn in (("start", start), ("status", status), ("stop", stop)):
        p = ops.add_parser(name)
        p.add_argument("name")
        p.set_defaults(fn=lambda a, action=fn: print(json.dumps(action(a.name))))
