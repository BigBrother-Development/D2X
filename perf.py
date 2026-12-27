"""Keep the bridge responsive when the CPU is busy (a game running, a laptop on battery).

A normal-priority thread that sleeps 4 ms between polls gets scheduled late when other programs saturate the
CPU, and Windows may also throttle a background process to save power. That shows up as lag or a pad that
seems dead. This raises the priority of the process and of the engine thread, asks Windows for a 1 ms timer
and opts out of power throttling. Every step is best effort: a failure is logged and never raises.
"""
import ctypes
from ctypes import wintypes as w

import storage

_ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000
_THREAD_PRIORITY_HIGHEST = 2
_PROCESS_POWER_THROTTLING = 4   # PROCESS_INFORMATION_CLASS::ProcessPowerThrottling
_THREAD_POWER_THROTTLING = 3    # THREAD_INFORMATION_CLASS::ThreadPowerThrottling
_THROTTLING_VERSION = 1
_THROTTLING_EXECUTION_SPEED = 0x1


class _PowerThrottlingState(ctypes.Structure):
    _fields_ = [("Version", w.ULONG), ("ControlMask", w.ULONG), ("StateMask", w.ULONG)]


def _kernel32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = w.HANDLE
    k.GetCurrentThread.restype = w.HANDLE
    k.SetPriorityClass.argtypes = [w.HANDLE, w.DWORD]
    k.SetPriorityClass.restype = w.BOOL
    k.SetThreadPriority.argtypes = [w.HANDLE, ctypes.c_int]
    k.SetThreadPriority.restype = w.BOOL
    for name in ("SetProcessInformation", "SetThreadInformation"):
        f = getattr(k, name)   # Windows 8 and later
        f.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
        f.restype = w.BOOL
    return k


def _no_throttle():
    """A state that turns EXECUTION_SPEED throttling off (control bit set, state bit clear)."""
    return _PowerThrottlingState(_THROTTLING_VERSION, _THROTTLING_EXECUTION_SPEED, 0)


def boost_process():
    """Call once at startup, before the engine thread starts."""
    results = []
    try:
        k = _kernel32()
        proc = k.GetCurrentProcess()
        results.append("priority class %s" % ("ok" if k.SetPriorityClass(proc, _ABOVE_NORMAL_PRIORITY_CLASS)
                                              else "failed (%d)" % ctypes.get_last_error()))
        st = _no_throttle()
        results.append("power throttling off %s" % (
            "ok" if k.SetProcessInformation(proc, _PROCESS_POWER_THROTTLING, ctypes.byref(st), ctypes.sizeof(st))
            else "failed (%d)" % ctypes.get_last_error()))
    except Exception as e:
        results.append("error %r" % e)
    try:
        # 1 ms timer: without it time.sleep(0.004) rounds up to the default tick of about 15.6 ms.
        rc = ctypes.WinDLL("winmm").timeBeginPeriod(1)
        results.append("1 ms timer %s" % ("ok" if rc == 0 else "failed (%d)" % rc))
    except Exception as e:
        results.append("1 ms timer error %r" % e)
    storage.log("perf (process): " + ", ".join(results))


def boost_thread():
    """Call from inside the thread that polls the controller."""
    results = []
    try:
        k = _kernel32()
        th = k.GetCurrentThread()
        results.append("thread priority %s" % ("ok" if k.SetThreadPriority(th, _THREAD_PRIORITY_HIGHEST)
                                               else "failed (%d)" % ctypes.get_last_error()))
        st = _no_throttle()
        results.append("thread power throttling off %s" % (
            "ok" if k.SetThreadInformation(th, _THREAD_POWER_THROTTLING, ctypes.byref(st), ctypes.sizeof(st))
            else "failed (%d)" % ctypes.get_last_error()))
    except Exception as e:
        results.append("error %r" % e)
    storage.log("perf (engine thread): " + ", ".join(results))
