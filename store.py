"""Persistent configuration store for Antigravity Skill Launcher."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

DEFAULT_FAVORITES = ["plan", "academic-paper", "deep-research", "browser"]


def default_state_path() -> Path:
    return Path.home() / ".gemini" / "config" / "skill-launcher" / "state.json"


def _default_state() -> dict[str, Any]:
    return {
        "version": 1,
        "enabled": True,
        "triggerMode": "double_slash",
        "favorites": list(DEFAULT_FAVORITES),
        "disabledSkills": [],
        "skillCategoryOverrides": {},
        "customCategories": [],
        "usageCounts": {},
        "extraDirs": [],
    }


def _normalize_state(raw: Any) -> dict[str, Any]:
    base = _default_state()
    if not isinstance(raw, dict):
        return base

    def uniq_str_list(val: Any, fallback: list[str]) -> list[str]:
        if not isinstance(val, list):
            return list(fallback)
        out: list[str] = []
        seen: set[str] = set()
        for item in val:
            s = str(item).strip()
            if s and s not in seen:
                seen.add(s)
                out.append(s)
        return out

    overrides_raw = raw.get("skillCategoryOverrides")
    overrides: dict[str, str] = {}
    if isinstance(overrides_raw, dict):
        for k, v in overrides_raw.items():
            ks, vs = str(k).strip(), str(v).strip()
            if ks and vs:
                overrides[ks] = vs

    custom_raw = raw.get("customCategories")
    custom_cats: list[dict[str, str]] = []
    if isinstance(custom_raw, list):
        for c in custom_raw:
            if isinstance(c, dict) and c.get("id") and c.get("name"):
                custom_cats.append(
                    {
                        "id": str(c["id"]).strip(),
                        "name": str(c["name"]).strip()[:24],
                        "icon": str(c.get("icon") or "folder").strip(),
                    }
                )

    usage_raw = raw.get("usageCounts")
    usage: dict[str, int] = {}
    if isinstance(usage_raw, dict):
        for k, v in usage_raw.items():
            if isinstance(v, (int, float)) and v >= 0:
                usage[str(k)] = int(v)

    trigger_mode = raw.get("triggerMode")
    if trigger_mode not in ("double_slash", "alt_slash"):
        trigger_mode = "double_slash"

    return {
        "version": 1,
        "enabled": raw["enabled"] if isinstance(raw.get("enabled"), bool) else True,
        "triggerMode": trigger_mode,
        "favorites": uniq_str_list(raw.get("favorites"), base["favorites"]),
        "disabledSkills": uniq_str_list(raw.get("disabledSkills"), []),
        "skillCategoryOverrides": overrides,
        "customCategories": custom_cats,
        "usageCounts": usage,
        "extraDirs": uniq_str_list(raw.get("extraDirs"), []),
    }


class LauncherStore:
    """Thread-safe atomic JSON state persistence."""

    def __init__(self, state_path: Path | str | None = None) -> None:
        self.state_path = Path(state_path) if state_path else default_state_path()
        self._state: dict[str, Any] | None = None

    def load(self) -> dict[str, Any]:
        if self._state is not None:
            return self._state
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.state_path.exists():
            self._state = _default_state()
            self.save()
            return self._state
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
            self._state = _normalize_state(raw)
        except Exception:
            self._state = _default_state()
            self.save()
        return self._state

    def get_state(self) -> dict[str, Any]:
        return self.load()

    def save(self) -> None:
        if self._state is None:
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self._state, ensure_ascii=False, indent=2)
        tmp = self.state_path.with_suffix(".tmp")
        try:
            tmp.write_text(payload, encoding="utf-8")
            os.replace(tmp, self.state_path)
        except Exception:
            self.state_path.write_text(payload, encoding="utf-8")
            if tmp.exists():
                try:
                    tmp.unlink()
                except Exception:
                    pass

    def set_enabled(self, enabled: bool) -> dict[str, Any]:
        s = self.load()
        s["enabled"] = bool(enabled)
        self.save()
        return s

    def toggle_favorite(self, skill_id: str) -> dict[str, Any]:
        s = self.load()
        favs: list[str] = s["favorites"]
        if skill_id in favs:
            favs.remove(skill_id)
        else:
            favs.insert(0, skill_id)
        self.save()
        return s

    def toggle_skill_disabled(self, skill_id: str) -> dict[str, Any]:
        s = self.load()
        dis: list[str] = s["disabledSkills"]
        if skill_id in dis:
            dis.remove(skill_id)
        else:
            dis.append(skill_id)
        self.save()
        return s

    def set_skill_category(self, skill_id: str, category_id: str) -> dict[str, Any]:
        s = self.load()
        cat = category_id.strip()
        if not cat:
            s["skillCategoryOverrides"].pop(skill_id, None)
        else:
            s["skillCategoryOverrides"][skill_id] = cat
        self.save()
        return s

    def create_category(self, name: str, icon: str = "folder") -> str:
        s = self.load()
        clean = name.strip()[:24]
        if not clean:
            raise ValueError("分类名称不能为空")
        slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in clean).strip("-")
        cat_id = f"custom-{slug or 'group'}-{int(time.time() * 1000) % 100000:05d}"
        s["customCategories"].append({"id": cat_id, "name": clean, "icon": icon or "folder"})
        self.save()
        return cat_id

    def delete_category(self, category_id: str) -> None:
        s = self.load()
        s["customCategories"] = [c for c in s["customCategories"] if c["id"] != category_id]
        s["skillCategoryOverrides"] = {
            k: v for k, v in s["skillCategoryOverrides"].items() if v != category_id
        }
        self.save()

    def record_use(self, skill_id: str) -> dict[str, Any]:
        s = self.load()
        s["usageCounts"][skill_id] = int(s["usageCounts"].get(skill_id, 0)) + 1
        self.save()
        return s

    def set_extra_dirs(self, dirs: list[str]) -> dict[str, Any]:
        s = self.load()
        cleaned: list[str] = []
        seen: set[str] = set()
        for d in dirs:
            val = d.strip()
            if val and val not in seen:
                seen.add(val)
                cleaned.append(val)
        s["extraDirs"] = cleaned
        self.save()
        return s
