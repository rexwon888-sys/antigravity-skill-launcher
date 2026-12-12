"""Entrypoint for Antigravity Skill Launcher (Scheme D desktop overlay)."""

from __future__ import annotations

import argparse
import ctypes
import sys

from PySide6.QtWidgets import QApplication

from store import LauncherStore
from ui import SkillPaletteWindow
from win_hook import KeyboardHookBridge, find_antigravity_hwnd

ERROR_ALREADY_EXISTS = 183


def acquire_single_instance_mutex(name: str = "Local\\AntigravitySkillLauncherMutex") -> int | None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.CreateMutexW(None, False, name)
    if not handle:
        return None
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(handle)
        return None
    return int(handle)


def main() -> int:
    parser = argparse.ArgumentParser(description="Antigravity 双栏 Skill 命令面板（双击 // 呼出）")
    parser.add_argument("--show", action="store_true", help="启动时立即弹出显示面板")
    args = parser.parse_args()

    mutex = acquire_single_instance_mutex()
    if mutex is None:
        return 0

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    store = LauncherStore()
    store.load()

    hook_bridge = KeyboardHookBridge(lambda: bool(store.get_state().get("enabled", True)))
    window = SkillPaletteWindow(store=store, hook_bridge=hook_bridge)
    hook_bridge.start()

    if args.show:
        window.show_above_antigravity(hwnd=find_antigravity_hwnd(), clear_slash=False)

    app.aboutToQuit.connect(hook_bridge.stop)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
