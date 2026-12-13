"""Windows low-level keyboard hook, double-slash tracker, window geometry, and text insertion."""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from typing import Callable

from PySide6.QtCore import QObject, QRect, Signal
from PySide6.QtGui import QGuiApplication

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_QUIT = 0x0012

LLKHF_INJECTED = 0x00000010

VK_BACK = 0x08
VK_TAB = 0x09
VK_RETURN = 0x0D
VK_ESCAPE = 0x1B
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_V = 0x56
VK_DIVIDE = 0x6F
VK_OEM_1 = 0xBA  # ;:
VK_OEM_2 = 0xBF  # /?

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SW_RESTORE = 9

LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("iu", _INPUT_UNION)]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", WPARAM),
        ("lParam", LPARAM),
        ("time", wintypes.DWORD),
        ("pt", POINT),
    ]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, WPARAM, LPARAM)

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HANDLE
user32.CallNextHookEx.argtypes = [wintypes.HANDLE, ctypes.c_int, WPARAM, LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = [wintypes.HANDLE]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, WPARAM, LPARAM]
user32.PostThreadMessageW.restype = wintypes.BOOL
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.BringWindowToTop.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.AttachThreadInput.restype = wintypes.BOOL
user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT

kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wintypes.DWORD
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL


def _key_down(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def get_process_name_for_hwnd(hwnd: int) -> str:
    if not hwnd:
        return ""
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    proc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not proc:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(512)
        if kernel32.QueryFullProcessImageNameW(proc, 0, buf, ctypes.byref(size)):
            path = buf.value
            return path.rsplit("\\", 1)[-1].lower()
    finally:
        kernel32.CloseHandle(proc)
    return ""


_LAST_HWND_CACHE: tuple[int, bool, float] = (0, False, 0.0)


def is_antigravity_hwnd(hwnd: int) -> bool:
    global _LAST_HWND_CACHE
    if not hwnd:
        return False
    now = time.monotonic()
    cached_hwnd, cached_ok, cached_ts = _LAST_HWND_CACHE
    if hwnd == cached_hwnd and (now - cached_ts) < 1.0:
        return cached_ok
    ok = get_process_name_for_hwnd(hwnd) == "antigravity.exe"
    _LAST_HWND_CACHE = (hwnd, ok, now)
    return ok


def find_antigravity_hwnd() -> int:
    fg = user32.GetForegroundWindow()
    if fg and is_antigravity_hwnd(fg):
        return int(fg)

    found_hwnd = 0
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, LPARAM)

    def _enum_cb(hwnd: int, _lparam: int) -> bool:
        nonlocal found_hwnd
        if user32.IsWindowVisible(hwnd) and is_antigravity_hwnd(hwnd):
            found_hwnd = int(hwnd)
            return False
        return True

    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.EnumWindows.argtypes = [WNDENUMPROC, LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    cb = WNDENUMPROC(_enum_cb)
    user32.EnumWindows(cb, 0)
    return found_hwnd


def get_window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    if not hwnd:
        return None
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return (rect.left, rect.top, rect.right, rect.bottom)


def compute_overlay_rect(hwnd: int, panel_w: int = 700, panel_h: int = 440) -> QRect:
    """Compute logical QRect anchored right above Antigravity's chat composer."""
    screens = QGuiApplication.screens()
    primary = QGuiApplication.primaryScreen()

    phys = get_window_rect(hwnd)
    if not phys:
        geo = primary.availableGeometry()
        return QRect(
            geo.x() + (geo.width() - panel_w) // 2,
            geo.y() + (geo.height() - panel_h) // 2,
            panel_w,
            panel_h,
        )

    left, top, right, bottom = phys
    cx_phys = (left + right) // 2
    cy_phys = (top + bottom) // 2

    target_screen = primary
    for scr in screens:
        dpr = scr.devicePixelRatio() or 1.0
        sg = scr.geometry()
        sx1, sy1 = int(sg.x() * dpr), int(sg.y() * dpr)
        sx2, sy2 = int((sg.x() + sg.width()) * dpr), int((sg.y() + sg.height()) * dpr)
        if sx1 <= cx_phys <= sx2 and sy1 <= cy_phys <= sy2:
            target_screen = scr
            break

    dpr = target_screen.devicePixelRatio() or 1.0
    win_x = int(round(left / dpr))
    win_y = int(round(top / dpr))
    win_w = int(round((right - left) / dpr))
    win_h = int(round((bottom - top) / dpr))

    # Antigravity left sidebar is ~230 logical px; chat composer sits at bottom ~118 logical px
    sidebar_offset = 232 if win_w >= 960 else 0
    chat_x = win_x + sidebar_offset
    chat_w = max(360, win_w - sidebar_offset)

    avail = target_screen.availableGeometry()
    actual_w = min(panel_w, max(440, chat_w - 48), avail.width() - 24)
    actual_h = min(panel_h, max(320, win_h - 150), avail.height() - 24)

    x = chat_x + (chat_w - actual_w) // 2
    y = win_y + win_h - 118 - actual_h

    x = max(avail.x() + 12, min(x, avail.x() + avail.width() - actual_w - 12))
    y = max(avail.y() + 12, min(y, avail.y() + avail.height() - actual_h - 12))
    return QRect(x, y, actual_w, actual_h)


def _send_key_combo(vks: list[int]) -> None:
    inputs: list[INPUT] = []
    for vk in vks:
        inp = INPUT(type=INPUT_KEYBOARD)
        inp.iu.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)
        inputs.append(inp)
    for vk in reversed(vks):
        inp = INPUT(type=INPUT_KEYBOARD)
        inp.iu.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
        inputs.append(inp)
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def is_foreground_hwnd(hwnd: int) -> bool:
    if not hwnd:
        return False
    return int(user32.GetForegroundWindow() or 0) == int(hwnd)


def activate_hwnd(hwnd: int) -> bool:
    if not hwnd:
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    if is_foreground_hwnd(hwnd):
        return True
    fg = user32.GetForegroundWindow()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    target_tid = user32.GetWindowThreadProcessId(hwnd, None)
    cur_tid = kernel32.GetCurrentThreadId()
    attached_tids: list[int] = []
    for tid in (fg_tid, target_tid):
        if tid and tid != cur_tid and tid not in attached_tids:
            if user32.AttachThreadInput(cur_tid, tid, True):
                attached_tids.append(tid)
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        for tid in reversed(attached_tids):
            user32.AttachThreadInput(cur_tid, tid, False)
    return is_foreground_hwnd(hwnd)


def send_ctrl_v() -> None:
    _send_key_combo([VK_CONTROL, VK_V])


def send_vk(vk: int) -> None:
    _send_key_combo([vk])


def build_unicode_inputs(text: str) -> list[INPUT]:
    """Build Win32 SendInput KEYEVENTF_UNICODE key-down/key-up pairs for text."""
    inputs: list[INPUT] = []
    if not text:
        return inputs
    raw = text.encode("utf-16-le")
    for idx in range(0, len(raw), 2):
        code_unit = int.from_bytes(raw[idx : idx + 2], "little")
        down = INPUT(type=INPUT_KEYBOARD)
        down.iu.ki = KEYBDINPUT(wVk=0, wScan=code_unit, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0)
        up = INPUT(type=INPUT_KEYBOARD)
        up.iu.ki = KEYBDINPUT(
            wVk=0,
            wScan=code_unit,
            dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP,
            time=0,
            dwExtraInfo=0,
        )
        inputs.append(down)
        inputs.append(up)
    return inputs


def send_unicode_text(text: str) -> None:
    """Type text via SendInput KEYEVENTF_UNICODE (bypasses IME and clipboard)."""
    inputs = build_unicode_inputs(text)
    if not inputs:
        return
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


class DoubleSlashTracker:
    """Pure state machine for double-slash detection with URL ('://') protection."""

    def __init__(self, threshold_sec: float = 0.38, colon_guard_sec: float = 0.75) -> None:
        self.threshold_sec = threshold_sec
        self.colon_guard_sec = colon_guard_sec
        self._last_slash_time: float = 0.0
        self._last_colon_time: float = 0.0

    def reset(self) -> None:
        self._last_slash_time = 0.0
        self._last_colon_time = 0.0

    def on_colon(self, now: float | None = None) -> None:
        t = time.monotonic() if now is None else now
        self._last_colon_time = t
        self._last_slash_time = 0.0

    def on_other_key(self) -> None:
        self._last_slash_time = 0.0

    def on_slash(self, now: float | None = None) -> bool:
        t = time.monotonic() if now is None else now
        if self._last_colon_time and (t - self._last_colon_time) <= self.colon_guard_sec:
            self._last_slash_time = 0.0
            return False
        if self._last_slash_time and (t - self._last_slash_time) <= self.threshold_sec:
            self._last_slash_time = 0.0
            return True
        self._last_slash_time = t
        return False


class KeyboardHookBridge(QObject):
    """Runs a Win32 WH_KEYBOARD_LL hook on a dedicated thread and emits Qt signals."""

    triggered = Signal(int, str)  # (target_hwnd, mode: 'double_slash' | 'alt_slash')

    def __init__(self, is_enabled_fn: Callable[[], bool]) -> None:
        super().__init__()
        self._is_enabled = is_enabled_fn
        self._tracker = DoubleSlashTracker()
        self._hook_handle = None
        self._hook_proc = None  # keep strong reference!
        self._thread_id: int = 0
        self._thread = None

    def start(self) -> None:
        import threading

        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run_loop, name="Win32KeyHook", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None

    def _run_loop(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()

        def _low_level_proc(n_code: int, w_param: int, l_param: int) -> int:
            if n_code >= 0 and w_param in (WM_KEYDOWN, WM_SYSKEYDOWN):
                try:
                    kb = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    if not (kb.flags & LLKHF_INJECTED) and self._is_enabled():
                        vk = int(kb.vkCode)
                        shift = _key_down(VK_SHIFT)
                        ctrl = _key_down(VK_CONTROL)
                        alt = _key_down(VK_MENU)
                        win = _key_down(VK_LWIN) or _key_down(VK_RWIN)

                        if vk == VK_OEM_1 and shift and not ctrl and not alt and not win:
                            self._tracker.on_colon()
                        elif vk in (VK_OEM_2, VK_DIVIDE) and not ctrl and not win:
                            fg = user32.GetForegroundWindow()
                            if fg and is_antigravity_hwnd(fg):
                                if alt and not shift:
                                    self._tracker.reset()
                                    self.triggered.emit(int(fg), "alt_slash")
                                    return 1
                                if not alt and not shift:
                                    if self._tracker.on_slash():
                                        self.triggered.emit(int(fg), "double_slash")
                                        return 1
                            else:
                                self._tracker.reset()
                        elif vk not in (VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5):
                            self._tracker.on_other_key()
                except Exception:
                    pass
            return user32.CallNextHookEx(None, n_code, w_param, l_param)

        self._hook_proc = HOOKPROC(_low_level_proc)
        hmod = kernel32.GetModuleHandleW(None)
        self._hook_handle = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._hook_proc, hmod, 0)
        if not self._hook_handle:
            return

        msg = MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                pass
        finally:
            if self._hook_handle:
                user32.UnhookWindowsHookEx(self._hook_handle)
                self._hook_handle = None
            self._hook_proc = None
