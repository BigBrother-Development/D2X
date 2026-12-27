"""Crash diagnostics that work even when the process dies without any Python-level trace.

* start_heartbeat(): a thread that overwrites d2x-heartbeat.txt every couple of seconds with the time, the
  engine's last loop stage and how long ago the engine and the UI last ran. After a silent death the file
  shows when it happened and what it was doing.
* spawn() / run(): a tiny second process ("--watch <pid>") that waits for D2X to end and logs the exit code.
  A native crash, an external kill and a normal quit each give a different code. It deliberately imports
  nothing heavy (no pygame, no tkinter).
"""
import ctypes
import ctypes.wintypes as w
import os
import subprocess
import sys
import threading
import time

import storage

HEARTBEAT_FILE = os.path.join(storage.DATA_DIR, "d2x-heartbeat.txt")

_SYNCHRONIZE = 0x00100000
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_INFINITE = 0xFFFFFFFF
_CREATE_NO_WINDOW = 0x08000000
_CREATE_NEW_PROCESS_GROUP = 0x00000200

_EXIT_MEANING = {
    0x00000000: "normal exit",
    0xC0000005: "access violation (native crash)",
    0xC00000FD: "stack overflow",
    0xC000013A: "console close / Ctrl+C",
    0xC000041D: "unhandled exception inside a callback",
    0xC0000374: "heap corruption",
    0xC0000409: "fast fail / abort (stack buffer overrun, abort(), or a runtime fatal error)",
}


def start_heartbeat(describe, interval=2.0):
    """Overwrite the heartbeat file every `interval` seconds with describe() (a short status string)."""
    def loop():
        tmp = HEARTBEAT_FILE + ".tmp"
        while True:
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write("%s pid=%d %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), os.getpid(), describe()))
                os.replace(tmp, HEARTBEAT_FILE)
            except Exception:
                pass
            time.sleep(interval)
    threading.Thread(target=loop, name="heartbeat", daemon=True).start()


def spawn(pid):
    """Start the detached exit watcher for process `pid`. Never raises."""
    try:
        if storage.FROZEN:
            cmd = [sys.executable, "--watch", str(pid)]
        else:
            cmd = [sys.executable, os.path.abspath(sys.argv[0]), "--watch", str(pid)]
        # A one-file PyInstaller exe started from inside another instance would reuse that instance's
        # unpacked folder, which is deleted when the instance exits. This makes it unpack its own.
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
        subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=_CREATE_NO_WINDOW | _CREATE_NEW_PROCESS_GROUP,
                         close_fds=True)
    except Exception as e:
        storage.log("could not start the exit watcher: %r" % e)


def _last_heartbeat():
    try:
        age = time.time() - os.path.getmtime(HEARTBEAT_FILE)
        with open(HEARTBEAT_FILE, encoding="utf-8") as f:
            return "%s (written %.1fs ago)" % (f.read().strip(), age)
    except OSError:
        return "none"


def run(pid):
    """Entry point of the watcher process: wait for `pid` to end, then log its exit code."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = w.HANDLE
    k32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    k32.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    h = k32.OpenProcess(_SYNCHRONIZE | _PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        storage.log("watcher: cannot open pid %d (error %d)" % (pid, ctypes.get_last_error()))
        return
    k32.WaitForSingleObject(h, _INFINITE)
    code = w.DWORD(0)
    if not k32.GetExitCodeProcess(h, ctypes.byref(code)):
        storage.log("watcher: pid %d ended, exit code unavailable (error %d)" % (pid, ctypes.get_last_error()))
        return
    meaning = _EXIT_MEANING.get(code.value)
    storage.log("watcher: D2X pid %d ended with exit code 0x%08X (%d)%s. Last heartbeat: %s" % (
        pid, code.value, code.value, " = " + meaning if meaning else "", _last_heartbeat()))
