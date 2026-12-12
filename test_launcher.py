"""Automated unit and integration tests for Antigravity Skill Launcher."""

from __future__ import annotations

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
