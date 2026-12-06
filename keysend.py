"""Press and release keyboard keys with SendInput (used for controller buttons an Xbox 360 pad cannot carry)."""
import ctypes
from ctypes import wintypes

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
MAPVK_VK_TO_VSC = 0

VK_F1 = 0x70         # VK_F1..VK_F12 are 0x70..0x7B
VK_LSHIFT = 0xA0
VK_LCONTROL = 0xA2

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    # MOUSEINPUT is the largest member; it must be here so sizeof(INPUT) matches what Windows expects.
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
_user32.SendInput.restype = wintypes.UINT
_user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
_user32.MapVirtualKeyW.restype = wintypes.UINT


def _send(vk, down):
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.ki.wVk = vk
    inp.ki.wScan = _user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC) & 0xFF
    inp.ki.dwFlags = 0 if down else KEYEVENTF_KEYUP
    return _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)) == 1


class KeySender:
    """Tracks which keys are held so each press and release is sent once, not on every poll.

    A key can carry modifiers (for example Ctrl). A modifier goes down with the first key that needs it and
    comes up when the last key that needs it is released, so two keys sharing Ctrl do not cut each other off.
    """

    def __init__(self):
        self._down = {}   # key -> modifiers pressed with it
        self._mods = {}   # modifier -> number of held keys using it

    def _mod_down(self, m):
        if self._mods.get(m, 0) == 0:
            _send(m, True)
        self._mods[m] = self._mods.get(m, 0) + 1

    def _mod_up(self, m):
        self._mods[m] -= 1
        if self._mods[m] == 0:
            _send(m, False)

    def set(self, vk, down, mods=()):
        if down and vk not in self._down:
            for m in mods:
                self._mod_down(m)
            if _send(vk, True):
                self._down[vk] = tuple(mods)
            else:
                for m in mods:
                    self._mod_up(m)
        elif not down and vk in self._down:
            _send(vk, False)
            for m in self._down.pop(vk):
                self._mod_up(m)

    def release_all(self):
        for vk in list(self._down):
            self.set(vk, False)
