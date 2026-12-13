"""Automated unit and integration tests for Antigravity Skill Launcher."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scanner import build_catalog, parse_frontmatter, read_skill_detail
from store import LauncherStore
from win_hook import DoubleSlashTracker, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE, build_unicode_inputs


class SkillLauncherTests(unittest.TestCase):
    def test_frontmatter_multiline(self) -> None:
        md = (
            "---\n"
            "name: demo-skill\n"
            "description: >-\n"
            "  Line one description.\n"
            "  Line two description.\n"
            "disable-slash-command: false\n"
            "---\n\n# Body\n"
        )
        fm, body = parse_frontmatter(md)
        self.assertEqual(fm["name"], "demo-skill")
        self.assertEqual(fm["description"], "Line one description. Line two description.")
        self.assertEqual(fm["disable-slash-command"], False)
        self.assertIn("# Body", body)

    def test_double_slash_tracker(self) -> None:
        t = DoubleSlashTracker(threshold_sec=0.38, colon_guard_sec=0.75)
        self.assertFalse(t.on_slash(1.00))
        self.assertTrue(t.on_slash(1.20))

        # Too slow -> should not trigger
        self.assertFalse(t.on_slash(2.00))
        self.assertFalse(t.on_slash(2.55))

        # URL protection: https:// should never trigger
        t.reset()
        t.on_colon(3.00)
        self.assertFalse(t.on_slash(3.10))
        self.assertFalse(t.on_slash(3.20))

        # Other key between slashes breaks double-slash
        t.reset()
        self.assertFalse(t.on_slash(4.00))
        t.on_other_key()
        self.assertFalse(t.on_slash(4.10))

    def test_store_and_scanner_refresh(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            state_file = tmp_path / "state.json"
            ws = tmp_path / "proj"
            skill_dir = ws / ".agents" / "skills" / "temp-added-skill"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "---\nname: temp-added-skill\ndescription: A fresh test skill.\n---\n\n# Temp\n",
                encoding="utf-8",
            )

            store = LauncherStore(state_file)
            state = store.load()
            self.assertTrue(state["enabled"])
            self.assertIn("plan", state["favorites"])

            store.set_extra_dirs([str(ws)])
            store.toggle_favorite("temp-added-skill")
            cat_id = store.create_category("自定义组")
            store.set_skill_category("temp-added-skill", cat_id)
            store.set_enabled(False)

            # Reload from disk to verify persistence
            store2 = LauncherStore(state_file)
            snap = build_catalog(store2.get_state())
            self.assertFalse(snap["enabled"])
            self.assertGreaterEqual(snap["stats"]["total"], 30)

            found = next((s for s in snap["skills"] if s["id"] == "temp-added-skill"), None)
            self.assertIsNotNone(found)
            self.assertTrue(found["isFavorite"])
            self.assertEqual(found["category"], cat_id)

            # Dynamically add another skill and refresh
            skill_dir2 = ws / ".agents" / "skills" / "dynamic-second-skill"
            skill_dir2.mkdir(parents=True)
            (skill_dir2 / "SKILL.md").write_text(
                "---\nname: dynamic-second-skill\ndescription: Added after first scan.\n---\n\n# Second\n",
                encoding="utf-8",
            )
            snap2 = build_catalog(store2.get_state())
            self.assertTrue(any(s["id"] == "dynamic-second-skill" for s in snap2["skills"]))

            detail = read_skill_detail("academic-paper")
            self.assertIsNotNone(detail)
            self.assertIn("academic-paper", detail["markdown"])

            cached_snap = build_catalog(store2.get_state(), raw_items=snap2["rawItems"])
            self.assertEqual(len(cached_snap["skills"]), len(snap2["skills"]))
            fast_detail = read_skill_detail("academic-paper", skill_obj=detail)
            self.assertEqual(fast_detail["id"], "academic-paper")

    def test_unicode_input_builder(self) -> None:
        slash_inputs = build_unicode_inputs("/")
        self.assertEqual(len(slash_inputs), 2)
        self.assertEqual(slash_inputs[0].iu.ki.wScan, ord("/"))
        self.assertEqual(slash_inputs[0].iu.ki.dwFlags, KEYEVENTF_UNICODE)
        self.assertEqual(slash_inputs[1].iu.ki.dwFlags, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)

        skill_inputs = build_unicode_inputs("docx-editor-cn")
        self.assertEqual(len(skill_inputs), len("docx-editor-cn") * 2)
        self.assertEqual(skill_inputs[0].iu.ki.wScan, ord("d"))
        self.assertEqual(skill_inputs[-1].iu.ki.wScan, ord("n"))

    def test_mcp_bridge_lifecycle(self) -> None:
        bridge_path = Path(__file__).resolve().parent / "mcp_bridge.py"
        env = dict(os.environ)
        env["SKILL_LAUNCHER_TEST_NO_HOOK"] = "1"
        proc = subprocess.Popen(
            [sys.executable, "-u", str(bridge_path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        assert proc.stdin is not None and proc.stdout is not None
        try:
            reqs = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                {"jsonrpc": "2.0", "id": 3, "method": "ping", "params": {}},
            ]
            for r in reqs:
                proc.stdin.write((json.dumps(r) + "\n").encode("utf-8"))
            proc.stdin.flush()

            r1 = json.loads(proc.stdout.readline().decode("utf-8"))
            r2 = json.loads(proc.stdout.readline().decode("utf-8"))
            r3 = json.loads(proc.stdout.readline().decode("utf-8"))

            self.assertEqual(r1["id"], 1)
            self.assertEqual(r1["result"]["serverInfo"]["name"], "skill-launcher-bridge")
            self.assertEqual(r2["id"], 2)
            self.assertEqual(r2["result"]["tools"], [])
            self.assertEqual(r3["id"], 3)
            self.assertEqual(r3["result"], {})

            proc.stdin.close()
            exit_code = proc.wait(timeout=4)
            self.assertEqual(exit_code, 0)
            self.assertEqual(proc.stderr.read(), b"")
        finally:
            for stream in (proc.stdout, proc.stderr):
                if stream is not None:
                    stream.close()
            if proc.poll() is None:
                proc.kill()

    def test_ui_zorder_backspace_close_and_o1_perf(self) -> None:
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from ui import ExtraDirsDialog, NewCategoryDialog, SkillPaletteWindow

        qt_app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            store = LauncherStore(Path(tmp) / "state.json")
            win = SkillPaletteWindow(store, None)
            try:
                win.active_category = "all"
                win.refresh_catalog(toast=False, rescan=False)
                win.show()
                qt_app.processEvents()

                # Verify lazy action-button creation and O(1) row widget reuse
                self.assertGreaterEqual(win.skill_list.count(), 10)
                first_item = win.skill_list.item(0)
                third_item = win.skill_list.item(2)
                first_widget = win.skill_list.itemWidget(first_item)
                third_widget = win.skill_list.itemWidget(third_item)
                self.assertIsNotNone(first_widget.actions_wrap)
                self.assertTrue(first_widget.actions_wrap.isVisible())
                self.assertIsNone(third_widget.actions_wrap)

                win.skill_list.setCurrentRow(1)
                qt_app.processEvents()
                self.assertIs(win.skill_list.itemWidget(first_item), first_widget)
                self.assertFalse(first_widget.actions_wrap.isVisible())

                # Verify topmost flags on dialogs and category menu
                cat_dlg = NewCategoryDialog(win)
                dirs_dlg = ExtraDirsDialog(win, [])
                cat_menu = win._build_assign_category_menu("plan")
                self.assertTrue(bool(cat_dlg.windowFlags() & Qt.WindowStaysOnTopHint))
                self.assertTrue(bool(dirs_dlg.windowFlags() & Qt.WindowStaysOnTopHint))
                self.assertTrue(bool(cat_menu.windowFlags() & Qt.WindowStaysOnTopHint))
                cat_dlg.close()
                dirs_dlg.close()
                cat_menu.close()

                # Verify in-place search filtering reuses rows & Down skips hidden items
                win.search_input.setText("a")
                qt_app.processEvents()
                self.assertIs(win.skill_list.itemWidget(first_item), first_widget)
                QTest.keyClick(win.search_input, Qt.Key_Down)
                qt_app.processEvents()
                cur_item = win.skill_list.currentItem()
                self.assertIsNotNone(cur_item)
                self.assertFalse(cur_item.isHidden())

                # Verify empty-state label toggle
                win.search_input.setText("zzzzzz_nonexistent_skill_xyz")
                qt_app.processEvents()
                self.assertTrue(win.empty_lbl.isVisible())
                self.assertFalse(win.skill_list.isVisible())

                # Verify Enter ALWAYS triggers insertion (both non-empty and empty search)
                inserted: list[tuple[bool, str | None]] = []
                win._insert_selected = (  # type: ignore[method-assign]
                    lambda shift=False, skill_override=None: inserted.append(
                        (shift, skill_override["id"] if skill_override else None)
                    )
                )
                win.search_input.setText("plan")
                qt_app.processEvents()
                self.assertTrue(win.skill_list.isVisible())
                QTest.keyClick(win.search_input, Qt.Key_Return)
                qt_app.processEvents()
                self.assertEqual(inserted, [(False, None)])

                win.search_input.clear()
                qt_app.processEvents()
                QTest.keyClick(win.search_input, Qt.Key_Return)
                qt_app.processEvents()
                self.assertEqual(inserted, [(False, None), (False, None)])
                self.assertTrue(win.isVisible())

                # Verify hover reveals lazy actions, stationary cursor is ignored, & clicking row inserts
                from PySide6.QtGui import QCursor

                hover_item = win.skill_list.item(3)
                hover_skill = hover_item.data(Qt.UserRole)
                hover_widget = win.skill_list.itemWidget(hover_item)
                self.assertIsNone(hover_widget.actions_wrap)
                win._last_hover_pos = QCursor.pos()
                win._on_skill_item_entered(hover_item)
                qt_app.processEvents()
                self.assertIsNone(hover_widget.actions_wrap)  # stationary cursor ignored

                win._last_hover_pos = None
                win._on_skill_item_entered(hover_item)
                qt_app.processEvents()
                self.assertIsNotNone(hover_widget.actions_wrap)
                self.assertIsNotNone(hover_widget.cat_btn)

                inserted.clear()
                QTest.mouseClick(hover_widget.desc_lbl, Qt.LeftButton)
                qt_app.processEvents()
                self.assertEqual(inserted, [(False, hover_skill["id"])])

                # Verify clicking fav_btn or cat_btn does NOT trigger row insertion
                from PySide6.QtWidgets import QPushButton

                fav_btn = hover_widget.findChild(QPushButton, "FavBtn")
                self.assertIsNotNone(fav_btn)
                inserted.clear()
                QTest.mouseClick(fav_btn, Qt.LeftButton)
                qt_app.processEvents()
                self.assertEqual(inserted, [])

                # Re-fetch item after fav toggle refreshed the list
                re_item = win.skill_list.item(0)
                re_widget = win.skill_list.itemWidget(re_item)
                win._last_hover_pos = None
                win._on_skill_item_entered(re_item)
                qt_app.processEvents()
                assigned: list[str] = []
                win._assign_category = lambda sid, anchor=None: assigned.append(sid)  # type: ignore[method-assign]
                QTest.mouseClick(re_widget.cat_btn, Qt.LeftButton)
                qt_app.processEvents()
                self.assertEqual(len(assigned), 1)
                self.assertEqual(inserted, [])

                # Verify Backspace 150ms post-open guard & empty Backspace close
                import time

                win._shown_at = time.monotonic()
                self.assertFalse(win._can_backspace_close())
                win._shown_at = time.monotonic() - 0.25
                self.assertTrue(win._can_backspace_close())

                # Verify Backspace deletes text when non-empty and closes palette only when empty
                win.search_input.setText("ab")
                qt_app.processEvents()
                QTest.keyClick(win.search_input, Qt.Key_Backspace)
                qt_app.processEvents()
                self.assertEqual(win.search_input.text(), "a")
                self.assertTrue(win.isVisible())

                win.search_input.clear()
                qt_app.processEvents()
                QTest.keyClick(win.search_input, Qt.Key_Backspace)
                qt_app.processEvents()
                self.assertFalse(win.isVisible())
            finally:
                win.tray.hide()
                win.close()

    def test_foreground_wait_and_cancel(self) -> None:
        from unittest.mock import patch
        from PySide6.QtWidgets import QApplication
        import ui

        qt_app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            store = LauncherStore(Path(tmp) / "state.json")
            win = ui.SkillPaletteWindow(store, None)
            try:
                calls: list[str] = []
                fg_seq = iter([False, False, True, True, True])
                with (
                    patch.object(ui, "activate_hwnd", return_value=False) as mock_act,
                    patch.object(ui, "is_foreground_hwnd", side_effect=lambda _h: next(fg_seq, True)),
                ):
                    win._insert_gen = 1
                    win._wait_foreground_then(12345, 1, lambda: calls.append("fired"), settle_ms=10, retries=5)
                    deadline = __import__("time").monotonic() + 0.6
                    while not calls and __import__("time").monotonic() < deadline:
                        qt_app.processEvents()
                        __import__("time").sleep(0.01)
                    self.assertEqual(calls, ["fired"])
                    self.assertGreaterEqual(mock_act.call_count, 2)

                # Verify generation bump cancels pending callback cleanly
                cancelled: list[str] = []
                with patch.object(ui, "is_foreground_hwnd", return_value=True):
                    win._insert_gen = 2
                    win._wait_foreground_then(12345, 2, lambda: cancelled.append("bad"), settle_ms=30, retries=2)
                    win._insert_gen = 3
                    __import__("time").sleep(0.06)
                    qt_app.processEvents()
                    self.assertEqual(cancelled, [])
            finally:
                win.tray.hide()
                win.close()

    def test_double_slash_open_sends_only_backspace(self) -> None:
        from unittest.mock import patch
        from PySide6.QtWidgets import QApplication
        import ui

        qt_app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            store = LauncherStore(Path(tmp) / "state.json")
            win = ui.SkillPaletteWindow(store, None)
            try:
                sent_vks: list[int] = []
                shown: list[int] = []
                with (
                    patch.object(ui, "send_vk", side_effect=lambda vk: sent_vks.append(vk)),
                    patch.object(
                        win,
                        "show_above_antigravity",
                        side_effect=lambda hwnd=0, clear_slash=False: shown.append(hwnd),
                    ),
                ):
                    win._finish_double_slash_open(99999)
                    deadline = __import__("time").monotonic() + 0.5
                    while not shown and __import__("time").monotonic() < deadline:
                        qt_app.processEvents()
                        __import__("time").sleep(0.01)
                self.assertEqual(sent_vks, [ui.VK_BACK])
                self.assertEqual(shown, [99999])
            finally:
                win.tray.hide()
                win.close()

    def test_pill_sequence_ordering_and_cancel(self) -> None:
        from unittest.mock import patch
        from PySide6.QtWidgets import QApplication
        import ui

        qt_app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            store = LauncherStore(Path(tmp) / "state.json")
            win = ui.SkillPaletteWindow(store, None)
            try:
                events: list[tuple[str, object]] = []
                with (
                    patch.object(ui, "is_foreground_hwnd", return_value=True),
                    patch.object(ui, "send_unicode_text", side_effect=lambda t: events.append(("text", t))),
                    patch.object(ui, "send_vk", side_effect=lambda vk: events.append(("vk", vk))),
                ):
                    win._insert_gen = 10
                    win._send_pill_sequence(12345, 10, "docx-editor-cn")
                    deadline = __import__("time").monotonic() + 0.65
                    while len(events) < 2 and __import__("time").monotonic() < deadline:
                        qt_app.processEvents()
                        __import__("time").sleep(0.01)
                    self.assertEqual(
                        events,
                        [("text", "/docx-editor-cn"), ("vk", ui.VK_TAB)],
                    )

                    # Verify generation bump aborts confirmation Tab cleanly
                    events.clear()
                    win._insert_gen = 11
                    win._send_pill_sequence(12345, 11, "chrome-devtools")
                    win._insert_gen = 12
                    deadline = __import__("time").monotonic() + 0.45
                    while __import__("time").monotonic() < deadline:
                        qt_app.processEvents()
                        __import__("time").sleep(0.01)
                    self.assertEqual(events, [("text", "/chrome-devtools")])
            finally:
                win.tray.hide()
                win.close()

    def test_smart_dirty_flag_and_single_fav_render(self) -> None:
        from PySide6.QtWidgets import QApplication
        import ui

        qt_app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            store = LauncherStore(Path(tmp) / "state.json")
            win = ui.SkillPaletteWindow(store, None)
            try:
                win.active_category = "all"
                win.refresh_catalog(toast=False, rescan=False)
                self.assertFalse(win._catalog_dirty)

                # Using top favorite keeps order identical -> _catalog_dirty stays False
                top_fav = next(s for s in win.catalog["skills"] if s["isFavorite"])
                win._record_use_deferred(top_fav["id"])
                self.assertFalse(win._catalog_dirty)

                # Using a non-top non-favorite item overtakes preceding items -> _catalog_dirty flips True
                non_favs = [s for s in win.catalog["skills"] if not s["isFavorite"] and not s["isDisabled"]]
                self.assertGreaterEqual(len(non_favs), 2)
                win._record_use_deferred(non_favs[1]["id"])
                self.assertTrue(win._catalog_dirty)

                # Toggling favorite renders skills exactly once
                render_calls: list[int] = []
                orig_render = win._render_skills

                def counted_render(keep_row: int = 0) -> None:
                    render_calls.append(keep_row)
                    orig_render(keep_row=keep_row)

                win._render_skills = counted_render  # type: ignore[method-assign]
                win.skill_list.setCurrentRow(2)
                win._on_row_action(non_favs[1]["id"], "fav")
                qt_app.processEvents()
                self.assertEqual(render_calls, [2])
            finally:
                win.tray.hide()
                win.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
