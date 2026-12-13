"""Entrypoint for Antigravity Skill Launcher (Scheme D desktop overlay)."""

from __future__ import annotations

import argparse
import ctypes
import os
import sys
import time
from ctypes import wintypes
from pathlib import Path

_APP_DIR = str(Path(__file__).resolve().parent)
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from store import LauncherStore
from ui import SkillPaletteWindow
from win_hook import KeyboardHookBridge, find_antigravity_hwnd

ERROR_ALREADY_EXISTS = 183
SYNCHRONIZE = 0x00100000
WAIT_TIMEOUT = 0x00000102


def acquire_single_instance_mutex(
    name: str = "Local\\AntigravitySkillLauncherMutex",
    retries: int = 8,
    delay_sec: float = 0.25,
) -> int | None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    for attempt in range(max(1, retries)):
        handle = kernel32.CreateMutexW(None, False, name)
        if handle:
            if ctypes.get_last_error() != ERROR_ALREADY_EXISTS:
                return int(handle)
            kernel32.CloseHandle(handle)
        if attempt + 1 < retries:
            time.sleep(delay_sec)
    return None


def _open_parent_process(parent_pid: int) -> int | None:
    if parent_pid <= 0:
        return None
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    handle = kernel32.OpenProcess(SYNCHRONIZE, False, parent_pid)
    return int(handle) if handle else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Antigravity 双栏 Skill 命令面板（双击 // 呼出）")
    parser.add_argument("--show", action="store_true", help="启动时立即弹出显示面板")
    parser.add_argument("--parent-pid", type=int, default=0, help="父桥接进程 PID；父进程退出时自动关闭")
    args = parser.parse_args()

    parent_handle = _open_parent_process(args.parent_pid)
    if args.parent_pid > 0 and not parent_handle:
        return 0

    mutex = acquire_single_instance_mutex()
    if mutex is None:
        return 0

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    store = LauncherStore()
    store.load()

    no_hook = os.environ.get("SKILL_LAUNCHER_TEST_NO_HOOK") == "1"
    hook_bridge = None if no_hook else KeyboardHookBridge(lambda: bool(store.get_state().get("enabled", True)))
    window = SkillPaletteWindow(store=store, hook_bridge=hook_bridge)
    if hook_bridge is not None:
        hook_bridge.start()

    if args.show:
        window.show_above_antigravity(hwnd=find_antigravity_hwnd(), clear_slash=False)

    parent_timer: QTimer | None = None
    if parent_handle:
        parent_timer = QTimer()
        parent_timer.setInterval(500)

        def _check_parent() -> None:
            res = kernel32.WaitForSingleObject(parent_handle, 0)
            if res != WAIT_TIMEOUT:
                parent_timer.stop()
                app.quit()

        parent_timer.timeout.connect(_check_parent)
        parent_timer.start()

    def _cleanup() -> None:
        if hook_bridge is not None:
            hook_bridge.stop()
        if parent_timer is not None:
            parent_timer.stop()
        if parent_handle:
            kernel32.CloseHandle(parent_handle)
        kernel32.CloseHandle(mutex)

    app.aboutToQuit.connect(_cleanup)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
