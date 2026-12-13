"""PySide6 floating dual-pane command palette (Scheme D) and system tray UI."""

from __future__ import annotations

import time
from typing import Any, Callable

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QCursor,
    QFont,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from scanner import build_catalog, read_skill_detail
from store import LauncherStore
from win_hook import (
    KeyboardHookBridge,
    VK_BACK,
    VK_TAB,
    activate_hwnd,
    compute_overlay_rect,
    find_antigravity_hwnd,
    is_foreground_hwnd,
    send_ctrl_v,
    send_unicode_text,
    send_vk,
)

_PIXMAP_CACHE: dict[tuple[str, str, int], QPixmap] = {}
_ICON_CACHE: dict[tuple[str, str, int], QIcon] = {}
_SKILL_NAME_FONT: QFont | None = None

_POPUP_MENU_QSS = """
QMenu {
    background-color: #1E1E22;
    color: #F4F4F5;
    border: 1px solid #3A3A42;
    border-radius: 8px;
    padding: 5px;
    font-size: 12px;
}
QMenu::item {
    padding: 6px 14px 6px 10px;
    border-radius: 5px;
}
QMenu::item:selected {
    background-color: #2E2E36;
    color: #FFFFFF;
}
QMenu::separator {
    height: 1px;
    background: #2E2E34;
    margin: 4px 6px;
}
"""


def _get_skill_name_font() -> QFont:
    global _SKILL_NAME_FONT
    if _SKILL_NAME_FONT is None:
        font = QFont("Consolas", 10)
        font.setBold(True)
        _SKILL_NAME_FONT = font
    return _SKILL_NAME_FONT


def get_vector_pixmap(kind: str, color: str = "#A1A1AA", size: int = 14) -> QPixmap:
    """Render and cache crisp monochrome 2x vector pixmap."""
    key = (kind, color, size)
    cached = _PIXMAP_CACHE.get(key)
    if cached is not None:
        return cached

    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    scale = (size * 2) / 16.0
    p.scale(scale, scale)
    pen = QPen(QColor(color), 1.35, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)

    if kind == "grid":
        p.drawRoundedRect(2.5, 2.5, 4.5, 4.5, 1, 1)
        p.drawRoundedRect(9.0, 2.5, 4.5, 4.5, 1, 1)
        p.drawRoundedRect(2.5, 9.0, 4.5, 4.5, 1, 1)
        p.drawRoundedRect(9.0, 9.0, 4.5, 4.5, 1, 1)
    elif kind in ("star", "star_filled"):
        pts = [
            (8.0, 2.0),
            (9.8, 5.7),
            (13.8, 6.3),
            (10.9, 9.1),
            (11.6, 13.1),
            (8.0, 11.2),
            (4.4, 13.1),
            (5.1, 9.1),
            (2.2, 6.3),
            (6.2, 5.7),
        ]
        path = QPainterPath()
        path.moveTo(*pts[0])
        for x, y in pts[1:]:
            path.lineTo(x, y)
        path.closeSubpath()
        if kind == "star_filled":
            p.setBrush(QColor(color))
        p.drawPath(path)
    elif kind == "slash":
        p.drawRoundedRect(2.0, 2.0, 12.0, 12.0, 2.5, 2.5)
        p.drawLine(10.0, 4.0, 6.0, 12.0)
    elif kind == "pen":
        p.drawLine(3.0, 13.0, 12.5, 3.5)
        p.drawLine(10.5, 2.5, 13.5, 5.5)
        p.drawLine(3.0, 13.0, 6.0, 12.2)
    elif kind == "book":
        p.drawRoundedRect(2.5, 2.5, 5.5, 11.0, 1, 1)
        p.drawRoundedRect(8.0, 2.5, 5.5, 11.0, 1, 1)
    elif kind == "globe":
        p.drawEllipse(2.5, 2.5, 11.0, 11.0)
        p.drawLine(2.5, 8.0, 13.5, 8.0)
        p.drawEllipse(5.5, 2.5, 5.0, 11.0)
    elif kind == "wrench":
        p.drawLine(4.0, 12.0, 11.5, 4.5)
        p.drawEllipse(9.0, 2.5, 4.5, 4.5)
        p.drawEllipse(2.5, 9.5, 3.5, 3.5)
    elif kind == "layers":
        p.drawLine(3.0, 5.0, 8.0, 2.5)
        p.drawLine(8.0, 2.5, 13.0, 5.0)
        p.drawLine(3.0, 8.0, 8.0, 10.5)
        p.drawLine(8.0, 10.5, 13.0, 8.0)
        p.drawLine(3.0, 11.0, 8.0, 13.5)
        p.drawLine(8.0, 13.5, 13.0, 11.0)
    elif kind == "folder":
        p.drawRoundedRect(2.0, 3.5, 12.0, 9.5, 1.5, 1.5)
        p.drawLine(2.0, 6.0, 14.0, 6.0)
    elif kind == "ban":
        p.drawEllipse(2.5, 2.5, 11.0, 11.0)
        p.drawLine(4.2, 4.2, 11.8, 11.8)
    elif kind == "refresh":
        p.drawArc(2.5, 2.5, 11.0, 11.0, 35 * 16, 285 * 16)
        p.drawLine(13.2, 3.0, 13.2, 6.2)
        p.drawLine(13.2, 6.2, 10.2, 6.2)
    elif kind == "terminal":
        p.drawLine(3.5, 4.5, 7.0, 8.0)
        p.drawLine(7.0, 8.0, 3.5, 11.5)
        p.drawLine(8.0, 11.5, 12.5, 11.5)
    else:
        p.drawRoundedRect(3.5, 2.0, 9.0, 12.0, 1.2, 1.2)
        p.drawLine(5.5, 5.5, 10.5, 5.5)
        p.drawLine(5.5, 8.5, 10.5, 8.5)

    p.end()
    pm.setDevicePixelRatio(2.0)
    _PIXMAP_CACHE[key] = pm
    return pm


def make_vector_icon(kind: str, color: str = "#A1A1AA", size: int = 16) -> QIcon:
    key = (kind, color, size)
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached
    icon = QIcon(get_vector_pixmap(kind, color, size))
    _ICON_CACHE[key] = icon
    return icon


def make_tray_icon() -> QIcon:
    """Create a 64x64 dual-pane command palette icon for the system tray."""
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setBrush(QColor("#18181B"))
    p.setPen(QPen(QColor("#A1A1AA"), 3.0))
    p.drawRoundedRect(4, 8, 56, 48, 8, 8)
    p.drawLine(4, 21, 60, 21)
    p.drawLine(24, 21, 24, 56)
    p.setPen(QPen(QColor("#F4F4F5"), 3.0, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(14, 12, 11, 18)
    p.drawLine(29, 30, 51, 30)
    p.setPen(QPen(QColor("#71717A"), 2.5, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(10, 29, 18, 29)
    p.drawLine(10, 38, 18, 38)
    p.drawLine(29, 40, 48, 40)
    p.drawLine(29, 49, 44, 49)
    p.end()
    return QIcon(pm)


def _repolish(widget: QWidget) -> None:
    st = widget.style()
    st.unpolish(widget)
    st.polish(widget)


class CategoryRowWidget(QWidget):
    def __init__(self, cat: dict[str, Any], active: bool) -> None:
        super().__init__()
        self.icon_name = cat.get("icon", "folder")
        self._active = active
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 5, 8, 5)
        layout.setSpacing(7)

        self.icon_lbl = QLabel()
        self.icon_lbl.setFixedSize(16, 16)

        self.name_lbl = QLabel(cat["name"])
        self.name_lbl.setObjectName("CatName")

        self.cnt_lbl = QLabel(str(cat["count"]))
        self.cnt_lbl.setObjectName("CatCount")

        layout.addWidget(self.icon_lbl)
        layout.addWidget(self.name_lbl, 1)
        layout.addWidget(self.cnt_lbl)
        self.set_active(active, force=True)

    def set_active(self, active: bool, force: bool = False) -> None:
        if not force and self._active == active:
            return
        self._active = active
        self.icon_lbl.setPixmap(get_vector_pixmap(self.icon_name, "#F4F4F5" if active else "#8E8E93", 14))
        self.name_lbl.setProperty("active", active)
        self.cnt_lbl.setProperty("active", active)
        if not force or active:
            _repolish(self.name_lbl)
            _repolish(self.cnt_lbl)


class SkillRowWidget(QWidget):
    action_clicked = Signal(str, str, object)  # (skill_id, action, source_widget)

    def __init__(self, skill: dict[str, Any], selected: bool) -> None:
        super().__init__()
        self.skill_id = skill["id"]
        self._is_disabled = bool(skill["isDisabled"])
        self._selected = selected
        self._actions_built = False
        self.actions_wrap: QWidget | None = None
        self.cat_btn: QPushButton | None = None
        self.setCursor(Qt.PointingHandCursor)

        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(9, 5, 8, 5)
        self._layout.setSpacing(8)

        icon_name = (
            "terminal"
            if skill["kind"] == "slash_command"
            else {
                "academic-writing": "pen",
                "literature-research": "book",
                "browser-debug": "globe",
                "system-tools": "wrench",
            }.get(skill["category"], "file")
        )

        icon_lbl = QLabel()
        icon_lbl.setPixmap(get_vector_pixmap(icon_name, "#A1A1AA", 14))
        icon_lbl.setFixedSize(16, 16)

        name_lbl = QLabel(skill["name"])
        name_lbl.setObjectName("SkillName")
        name_lbl.setFont(_get_skill_name_font())
        name_lbl.setProperty("disabledSkill", self._is_disabled)

        self.desc_lbl = QLabel(skill["shortDesc"])
        self.desc_lbl.setObjectName("SkillDesc")
        self.desc_lbl.setToolTip(skill["description"])
        self.desc_lbl.setMinimumWidth(40)

        self._layout.addWidget(icon_lbl)
        self._layout.addWidget(name_lbl)
        self._layout.addWidget(self.desc_lbl, 1)

        fav_btn = QPushButton("★" if skill["isFavorite"] else "☆")
        fav_btn.setObjectName("FavBtn")
        fav_btn.setProperty("fav", bool(skill["isFavorite"]))
        fav_btn.setFixedSize(22, 22)
        fav_btn.setCursor(Qt.PointingHandCursor)
        fav_btn.setToolTip("设为/取消常用 (F)")
        fav_btn.clicked.connect(lambda: self.action_clicked.emit(self.skill_id, "fav", fav_btn))
        self._layout.addWidget(fav_btn)

        self.set_selected(selected, force=True)

    def _ensure_actions(self) -> None:
        if self._actions_built:
            return
        self._actions_built = True
        self.actions_wrap = QWidget()
        actions_layout = QHBoxLayout(self.actions_wrap)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(4)

        for label, act, tip in [
            ("分类", "cat", "更改分类"),
            ("预览", "preview", "预览文档 (Space)"),
            ("恢复" if self._is_disabled else "停用", "disable", "启用/停用此 Skill"),
        ]:
            btn = QPushButton(label)
            btn.setObjectName("RowActionBtn")
            btn.setFixedHeight(20)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(tip)
            btn.clicked.connect(lambda _=False, a=act, b=btn: self.action_clicked.emit(self.skill_id, a, b))
            actions_layout.addWidget(btn)
            if act == "cat":
                self.cat_btn = btn

        self._layout.addWidget(self.actions_wrap)

    def set_selected(self, selected: bool, force: bool = False) -> None:
        if not force and self._selected == selected:
            return
        self._selected = selected
        if selected:
            self._ensure_actions()
        if self.actions_wrap is not None:
            self.actions_wrap.setVisible(selected)
        self.desc_lbl.setProperty("selectedRow", selected)
        if not force or selected:
            _repolish(self.desc_lbl)


class _TopmostDialog(QDialog):
    """Dark dialog guaranteed to stay above the topmost command palette."""

    def __init__(self, parent: QWidget, title: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.setStyleSheet(
            "QDialog { background: #18181B; color: #F4F4F5; }"
            "QLabel { color: #A1A1AA; font-size: 12px; }"
            "QLineEdit, QPlainTextEdit { background: #121214; color: #F4F4F5; border: 1px solid #34343A; "
            "border-radius: 6px; padding: 6px; font-size: 12.5px; }"
            "QPushButton { height: 28px; padding: 0 12px; border-radius: 6px; border: 1px solid #34343A; "
            "background: #25252A; color: #F4F4F5; }"
            "QPushButton:hover { background: #32323A; }"
        )

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.raise_()
        self.activateWindow()


class NewCategoryDialog(_TopmostDialog):
    def __init__(self, parent: QWidget, title: str = "新建分类") -> None:
        super().__init__(parent, title)
        self.resize(320, 120)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("请输入分类名称（最多 24 个字符）："))
        self.edit = QLineEdit()
        self.edit.setMaxLength(24)
        self.edit.setPlaceholderText("例如：论文润色、常用开发")
        v.addWidget(self.edit)
        row = QHBoxLayout()
        row.addStretch()
        cancel_btn = QPushButton("取消")
        ok_btn = QPushButton("确定")
        ok_btn.setDefault(True)
        cancel_btn.clicked.connect(self.reject)
        ok_btn.clicked.connect(self.accept)
        row.addWidget(cancel_btn)
        row.addWidget(ok_btn)
        v.addLayout(row)

    def category_name(self) -> str:
        return self.edit.text().strip()


class ExtraDirsDialog(_TopmostDialog):
    def __init__(self, parent: QWidget, current_dirs: list[str]) -> None:
        super().__init__(parent, "配置额外工作区扫描目录")
        self.resize(440, 230)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("每行填写一个项目/工作区路径（将扫描其 .agents/skills 与 skills 目录）："))
        self.editor = QPlainTextEdit("\n".join(current_dirs))
        self.editor.setFont(QFont("Consolas", 10))
        v.addWidget(self.editor, 1)
        row = QHBoxLayout()
        row.addStretch()
        cancel_btn = QPushButton("取消")
        ok_btn = QPushButton("保存并刷新")
        cancel_btn.clicked.connect(self.reject)
        ok_btn.clicked.connect(self.accept)
        row.addWidget(cancel_btn)
        row.addWidget(ok_btn)
        v.addLayout(row)

    def dirs(self) -> list[str]:
        return [line.strip() for line in self.editor.toPlainText().splitlines() if line.strip()]


class SkillPaletteWindow(QWidget):
    """Scheme D dual-pane floating command palette anchored over Antigravity."""

    def __init__(self, store: LauncherStore, hook_bridge: KeyboardHookBridge | None = None) -> None:
        super().__init__()
        self.store = store
        self.hook_bridge = hook_bridge
        self._raw_skills: list[dict[str, Any]] | None = None
        self.catalog: dict[str, Any] = {}
        self.active_category = "favorites"
        self._catalog_dirty = True
        self.target_hwnd = 0
        self._suppress_deactivate = False
        self._drag_offset: QPoint | None = None
        self._saved_clipboard: str | None = None
        self._shown_at: float = 0.0
        self._insert_gen: int = 0
        self._last_hover_pos: QPoint | None = None

        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(700, 440)

        self._build_ui()
        self._build_tray()
        self.refresh_catalog(toast=False, rescan=True)

        if self.hook_bridge is not None:
            self.hook_bridge.triggered.connect(self._on_hook_triggered)

    def paintEvent(self, event) -> None:
        """Lightweight 3-layer rounded shadow replacing slow QGraphicsDropShadowEffect."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        r = self.rect()
        for inset, y_off, alpha in ((5, 3, 24), (7, 2, 42), (9, 1, 68)):
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(r.adjusted(inset, inset + y_off, -inset, -inset + y_off), 14, 14)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)

        self.card = QFrame()
        self.card.setObjectName("PaletteCard")
        self.card.setStyleSheet(
            """
            #PaletteCard {
                background-color: #18181B;
                border: 1px solid #2E2E32;
                border-radius: 12px;
            }
            QListWidget {
                background: transparent;
                border: none;
                outline: none;
            }
            QListWidget::item {
                border-radius: 6px;
                margin: 1px 0px;
            }
            QListWidget::item:selected {
                background-color: #2B2B30;
            }
            QListWidget::item:hover:!selected {
                background-color: #212126;
            }
            QLabel#CatName {
                color: #A1A1AA;
                font-size: 12.5px;
                font-weight: 400;
                background: transparent;
            }
            QLabel#CatName[active="true"] {
                color: #F4F4F5;
                font-weight: 600;
            }
            QLabel#CatCount {
                color: #71717A;
                font-size: 11px;
                background: transparent;
            }
            QLabel#CatCount[active="true"] {
                color: #D4D4D8;
            }
            QLabel#SkillName {
                color: #F4F4F5;
                background: transparent;
            }
            QLabel#SkillName[disabledSkill="true"] {
                color: #71717A;
            }
            QLabel#SkillDesc {
                color: #71717A;
                font-size: 12px;
                background: transparent;
            }
            QLabel#SkillDesc[selectedRow="true"] {
                color: #A1A1AA;
            }
            QPushButton#FavBtn {
                border: none;
                border-radius: 4px;
                color: #71717A;
                background: transparent;
                font-size: 13px;
                padding: 0;
            }
            QPushButton#FavBtn[fav="true"] {
                color: #FBBF24;
            }
            QPushButton#FavBtn:hover {
                background: #34343A;
                color: #F4F4F5;
            }
            QPushButton#RowActionBtn {
                border: 1px solid #3A3A42;
                border-radius: 4px;
                color: #D4D4D8;
                background: #232328;
                font-size: 10.5px;
                padding: 0 5px;
            }
            QPushButton#RowActionBtn:hover {
                background: #34343D;
                color: #FFFFFF;
            }
            QScrollBar:vertical {
                width: 6px;
                background: transparent;
            }
            QScrollBar::handle:vertical {
                background: #34343A;
                border-radius: 3px;
                min-height: 24px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            """
        )
        outer.addWidget(self.card)

        root = QVBoxLayout(self.card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Top command bar
        self.topbar = QFrame()
        self.topbar.setObjectName("TopBar")
        self.topbar.setFixedHeight(44)
        self.topbar.setStyleSheet(
            "#TopBar { border-bottom: 1px solid #2A2A2E; background: #1D1D21; "
            "border-top-left-radius: 12px; border-top-right-radius: 12px; }"
        )
        top_layout = QHBoxLayout(self.topbar)
        top_layout.setContentsMargins(12, 6, 12, 6)
        top_layout.setSpacing(8)

        slash_lbl = QLabel("/")
        slash_lbl.setFixedSize(22, 22)
        slash_lbl.setAlignment(Qt.AlignCenter)
        slash_lbl.setStyleSheet(
            "background: #27272C; border: 1px solid #34343A; border-radius: 5px; "
            "color: #A1A1AA; font-family: Consolas; font-size: 13px; font-weight: bold;"
        )

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("输入命令或筛选 Skill...")
        self.search_input.setStyleSheet(
            "QLineEdit { border: none; background: transparent; color: #F4F4F5; font-size: 13.5px; }"
        )
        self.search_input.textChanged.connect(self._on_search_changed)
        self.search_input.installEventFilter(self)

        self.refresh_btn = QPushButton(" 刷新")
        self.refresh_btn.setIcon(make_vector_icon("refresh", "#A1A1AA", 14))
        self.refresh_btn.setIconSize(QSize(13, 13))
        self.refresh_btn.setFixedHeight(26)
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setToolTip("重新扫描磁盘上的 Skill 目录 (R)")
        self.refresh_btn.setStyleSheet(
            "QPushButton { background: #161618; border: 1px solid #34343A; border-radius: 6px; "
            "color: #D4D4D8; font-size: 12px; padding: 0 9px; }"
            "QPushButton:hover { background: #2B2B30; color: #FFFFFF; }"
        )
        self.refresh_btn.clicked.connect(lambda: self.refresh_catalog(toast=True, rescan=True))

        self.toggle_btn = QPushButton()
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.setFixedHeight(26)
        self.toggle_btn.setCursor(Qt.PointingHandCursor)
        self.toggle_btn.setToolTip("开启或关闭双击 // 呼出面板功能")
        self.toggle_btn.clicked.connect(self._on_master_toggle)

        close_btn = QPushButton("×")
        close_btn.setFixedSize(24, 24)
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setToolTip("关闭面板 (Esc)")
        close_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; border-radius: 5px; color: #71717A; font-size: 16px; }"
            "QPushButton:hover { background: #2B2B30; color: #F4F4F5; }"
        )
        close_btn.clicked.connect(self.hide_palette)

        top_layout.addWidget(slash_lbl)
        top_layout.addWidget(self.search_input, 1)
        top_layout.addWidget(self.refresh_btn)
        top_layout.addWidget(self.toggle_btn)
        top_layout.addWidget(close_btn)
        root.addWidget(self.topbar)

        # Body stack: index 0 = dual-pane active, index 1 = disabled notice
        self.body_stack = QStackedWidget()
        root.addWidget(self.body_stack, 1)

        split_page = QWidget()
        split_layout = QHBoxLayout(split_page)
        split_layout.setContentsMargins(0, 0, 0, 0)
        split_layout.setSpacing(0)

        # Left sidebar
        sidebar = QFrame()
        sidebar.setObjectName("SidebarPane")
        sidebar.setFixedWidth(198)
        sidebar.setStyleSheet("#SidebarPane { border-right: 1px solid #2A2A2E; background: #161618; }")
        side_v = QVBoxLayout(sidebar)
        side_v.setContentsMargins(6, 6, 6, 6)
        side_v.setSpacing(6)

        self.cat_list = QListWidget()
        self.cat_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.cat_list.setUniformItemSizes(True)
        self.cat_list.currentItemChanged.connect(self._on_category_item_changed)
        self.cat_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.cat_list.customContextMenuRequested.connect(self._on_category_context_menu)
        side_v.addWidget(self.cat_list, 1)

        side_btns = QHBoxLayout()
        side_btns.setSpacing(4)
        new_cat_btn = QPushButton("+ 新建分类")
        dirs_btn = QPushButton("目录")
        for b in (new_cat_btn, dirs_btn):
            b.setFixedHeight(25)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(
                "QPushButton { background: transparent; border: 1px solid #2A2A2E; border-radius: 5px; "
                "color: #A1A1AA; font-size: 11.5px; padding: 0 6px; }"
                "QPushButton:hover { background: #232328; color: #F4F4F5; }"
            )
        new_cat_btn.clicked.connect(self._create_category)
        dirs_btn.clicked.connect(self._edit_extra_dirs)
        side_btns.addWidget(new_cat_btn, 2)
        side_btns.addWidget(dirs_btn, 1)
        side_v.addLayout(side_btns)
        split_layout.addWidget(sidebar)

        # Right pane stack: 0 = skill list, 1 = markdown preview
        self.right_stack = QStackedWidget()
        split_layout.addWidget(self.right_stack, 1)

        list_wrap = QWidget()
        list_v = QVBoxLayout(list_wrap)
        list_v.setContentsMargins(6, 6, 6, 6)
        self.skill_list = QListWidget()
        self.skill_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.skill_list.setUniformItemSizes(True)
        self.skill_list.setMouseTracking(True)
        self.skill_list.viewport().setCursor(Qt.PointingHandCursor)
        self.skill_list.currentItemChanged.connect(self._on_skill_item_changed)
        self.skill_list.itemEntered.connect(self._on_skill_item_entered)
        self.skill_list.itemClicked.connect(self._on_skill_item_clicked)
        self.empty_lbl = QLabel("当前分类下没有匹配的 Skill（可按 Tab 切换分类或点击刷新）")
        self.empty_lbl.setAlignment(Qt.AlignCenter)
        self.empty_lbl.setStyleSheet("color: #71717A; font-size: 12px; padding: 24px;")
        self.empty_lbl.hide()
        list_v.addWidget(self.skill_list, 1)
        list_v.addWidget(self.empty_lbl, 1)
        self.right_stack.addWidget(list_wrap)

        preview_wrap = QWidget()
        prev_v = QVBoxLayout(preview_wrap)
        prev_v.setContentsMargins(10, 8, 10, 8)
        prev_v.setSpacing(6)
        prev_head = QHBoxLayout()
        self.preview_title_lbl = QLabel("")
        self.preview_title_lbl.setStyleSheet(
            "color: #F4F4F5; font-family: Consolas; font-weight: bold; font-size: 13px;"
        )
        back_btn = QPushButton("← 返回列表 (Esc)")
        back_btn.setFixedHeight(24)
        back_btn.setCursor(Qt.PointingHandCursor)
        back_btn.setStyleSheet(
            "QPushButton { background: #232328; border: 1px solid #34343A; border-radius: 5px; "
            "color: #D4D4D8; font-size: 11.5px; padding: 0 8px; }"
            "QPushButton:hover { background: #2E2E35; color: #FFFFFF; }"
        )
        back_btn.clicked.connect(self._close_preview)
        prev_head.addWidget(self.preview_title_lbl, 1)
        prev_head.addWidget(back_btn)
        prev_v.addLayout(prev_head)

        self.preview_edit = QPlainTextEdit()
        self.preview_edit.setReadOnly(True)
        self.preview_edit.setStyleSheet(
            "QPlainTextEdit { background: #141416; color: #D4D4D8; border: 1px solid #2A2A2E; "
            "border-radius: 6px; padding: 8px; font-family: Consolas; font-size: 11.5px; }"
        )
        prev_v.addWidget(self.preview_edit, 1)
        self.right_stack.addWidget(preview_wrap)

        self.body_stack.addWidget(split_page)

        # Disabled state page
        disabled_page = QWidget()
        dis_v = QVBoxLayout(disabled_page)
        dis_v.setAlignment(Qt.AlignCenter)
        dis_v.setSpacing(10)
        t1 = QLabel("Skill 双栏命令面板已关闭")
        t1.setStyleSheet("color: #F4F4F5; font-size: 14px; font-weight: 600;")
        t2 = QLabel("双击 // 呼出监听已暂停；点击下方按钮或右上角开关可立即开启。")
        t2.setStyleSheet("color: #A1A1AA; font-size: 12px;")
        re_btn = QPushButton("立即开启")
        re_btn.setFixedHeight(30)
        re_btn.setCursor(Qt.PointingHandCursor)
        re_btn.setStyleSheet(
            "QPushButton { background: #F4F4F5; color: #18181B; border: none; border-radius: 6px; "
            "font-weight: 600; padding: 0 16px; }"
            "QPushButton:hover { background: #FFFFFF; }"
        )
        re_btn.clicked.connect(lambda: self._set_master_enabled(True))
        dis_v.addWidget(t1, 0, Qt.AlignCenter)
        dis_v.addWidget(t2, 0, Qt.AlignCenter)
        dis_v.addWidget(re_btn, 0, Qt.AlignCenter)
        self.body_stack.addWidget(disabled_page)

        # Footer bar
        footer = QFrame()
        footer.setObjectName("FooterBar")
        footer.setFixedHeight(30)
        footer.setStyleSheet(
            "#FooterBar { border-top: 1px solid #2A2A2E; background: #1D1D21; "
            "border-bottom-left-radius: 12px; border-bottom-right-radius: 12px; }"
        )
        foot_l = QHBoxLayout(footer)
        foot_l.setContentsMargins(12, 0, 12, 0)
        hints = QLabel(
            "↑↓/悬停选择   单击/Enter 插入   Tab 切分类   空搜索 Backspace 关闭   Space 预览   F 常用   R 刷新"
        )
        hints.setStyleSheet("color: #71717A; font-size: 11px;")
        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet("color: #A1A1AA; font-size: 11px;")
        foot_l.addWidget(hints, 1)
        foot_l.addWidget(self.status_lbl)
        root.addWidget(footer)

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(make_tray_icon(), self)
        self.tray.setToolTip("Antigravity Skill 目录（在 Antigravity 内双击 // 呼出）")
        menu = QMenu()
        menu.setStyleSheet(_POPUP_MENU_QSS)
        act_open = menu.addAction("打开 Skill 面板")
        act_open.triggered.connect(lambda: self.show_above_antigravity(clear_slash=False))

        self.tray_enable_action = QAction("启用双击 // 呼出", menu)
        self.tray_enable_action.setCheckable(True)
        self.tray_enable_action.triggered.connect(lambda checked: self._set_master_enabled(checked))
        menu.addAction(self.tray_enable_action)

        act_refresh = menu.addAction("刷新 Skill 列表")
        act_refresh.triggered.connect(lambda: self.refresh_catalog(toast=True, rescan=True))
        menu.addSeparator()
        act_quit = menu.addAction("退出")
        act_quit.triggered.connect(QApplication.instance().quit)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            if self.isVisible():
                self.hide_palette()
            else:
                self.show_above_antigravity(clear_slash=False)

    def _on_hook_triggered(self, hwnd: int, mode: str) -> None:
        if not self.store.get_state().get("enabled", True):
            return
        self.target_hwnd = hwnd
        if mode == "double_slash":
            QTimer.singleShot(25, lambda: self._finish_double_slash_open(hwnd))
        else:
            self.show_above_antigravity(hwnd=hwnd, clear_slash=False)

    def _finish_double_slash_open(self, hwnd: int) -> None:
        # Never send VK_ESCAPE here: when Chinese IME turned the first '/' into '、',
        # no native popup is open so Escape blurs Antigravity's Message input.
        # Single Backspace deletes both '、' and '/' (closing the popup) while keeping DOM focus.
        send_vk(VK_BACK)
        QTimer.singleShot(35, lambda: self.show_above_antigravity(hwnd=hwnd, clear_slash=False))

    def show_above_antigravity(self, hwnd: int = 0, clear_slash: bool = False) -> None:
        if not hwnd:
            hwnd = find_antigravity_hwnd()
        self.target_hwnd = hwnd
        self._insert_gen += 1
        self._shown_at = time.monotonic()
        self._last_hover_pos = QCursor.pos()
        rect = compute_overlay_rect(hwnd, panel_w=700, panel_h=440)
        if self.geometry() != rect:
            self.setGeometry(rect)
        had_text = bool(self.search_input.text())
        self.search_input.blockSignals(True)
        self.search_input.clear()
        self.search_input.blockSignals(False)
        self._close_preview()
        if self._catalog_dirty:
            self.refresh_catalog(toast=False, rescan=False)
        elif had_text:
            self._apply_search_filter(keep_row=0)
            self.skill_list.scrollToTop()
        self.show()
        self.raise_()
        self.activateWindow()
        self.search_input.setFocus(Qt.ActiveWindowFocusReason)

    def hide_palette(self, restore_target: bool = False) -> None:
        self._close_preview()
        if restore_target and self.target_hwnd:
            activate_hwnd(self.target_hwnd)
        self.hide()

    def _can_backspace_close(self) -> bool:
        return (not self.search_input.text()) and ((time.monotonic() - self._shown_at) >= 0.15)

    def refresh_catalog(self, toast: bool = True, rescan: bool = True, keep_row: int = 0) -> None:
        state = self.store.get_state()
        raw = None if (rescan or self._raw_skills is None) else self._raw_skills
        self.catalog = build_catalog(state, raw_items=raw)
        self._raw_skills = self.catalog.get("rawItems")
        self._sync_toggle_ui(self.catalog["enabled"])
        self._render_categories()
        self._render_skills(keep_row=keep_row)
        self._catalog_dirty = False
        if toast:
            self.status_lbl.setText(f"已刷新 · 共 {self.catalog['stats']['active']} 项")
        else:
            self.status_lbl.setText(f"{self.catalog['stats']['active']} 项可用 · {self.catalog['refreshedAt']}")

    def _sync_toggle_ui(self, enabled: bool) -> None:
        self.toggle_btn.blockSignals(True)
        self.toggle_btn.setChecked(enabled)
        self.toggle_btn.setText("● 已开启" if enabled else "○ 已关闭")
        if enabled:
            self.toggle_btn.setStyleSheet(
                "QPushButton { background: rgba(52, 211, 153, 0.16); border: 1px solid rgba(52, 211, 153, 0.5); "
                "border-radius: 13px; color: #34D399; font-size: 11.5px; font-weight: 600; padding: 0 10px; }"
                "QPushButton:hover { background: rgba(52, 211, 153, 0.24); }"
            )
        else:
            self.toggle_btn.setStyleSheet(
                "QPushButton { background: #161618; border: 1px solid #34343A; border-radius: 13px; "
                "color: #A1A1AA; font-size: 11.5px; padding: 0 10px; }"
                "QPushButton:hover { color: #F4F4F5; }"
            )
        self.toggle_btn.blockSignals(False)

        if hasattr(self, "tray_enable_action"):
            self.tray_enable_action.blockSignals(True)
            self.tray_enable_action.setChecked(enabled)
            self.tray_enable_action.blockSignals(False)

        self.body_stack.setCurrentIndex(0 if enabled else 1)

    def _on_master_toggle(self) -> None:
        self._set_master_enabled(self.toggle_btn.isChecked())

    def _set_master_enabled(self, enabled: bool) -> None:
        self.store.set_enabled(enabled)
        self.refresh_catalog(toast=False, rescan=False)
        self.status_lbl.setText("已开启双击 // 呼出" if enabled else "已关闭双击 // 呼出")

    def _render_categories(self) -> None:
        cats = self.catalog.get("categories", [])
        if not any(c["id"] == self.active_category for c in cats):
            self.active_category = "all"

        self.cat_list.setUpdatesEnabled(False)
        self.cat_list.blockSignals(True)
        try:
            self.cat_list.clear()
            selected_row = 0
            for idx, cat in enumerate(cats):
                item = QListWidgetItem()
                item.setData(Qt.UserRole, cat)
                item.setSizeHint(QSize(176, 30))
                is_active = cat["id"] == self.active_category
                if is_active:
                    selected_row = idx
                self.cat_list.addItem(item)
                self.cat_list.setItemWidget(item, CategoryRowWidget(cat, is_active))
            self.cat_list.setCurrentRow(selected_row)
        finally:
            self.cat_list.blockSignals(False)
            self.cat_list.setUpdatesEnabled(True)

    def _category_skills(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for s in self.catalog.get("skills", []):
            if self.active_category == "disabled":
                if not s["isDisabled"]:
                    continue
            else:
                if s["isDisabled"]:
                    continue
                if self.active_category == "favorites":
                    if not s["isFavorite"]:
                        continue
                elif self.active_category != "all":
                    if s["category"] != self.active_category:
                        continue
            out.append(s)
        return out

    def _render_skills(self, keep_row: int = 0) -> None:
        skills = self._category_skills()
        self.skill_list.setUpdatesEnabled(False)
        self.skill_list.blockSignals(True)
        try:
            self.skill_list.clear()
            for skill in skills:
                item = QListWidgetItem()
                item.setData(Qt.UserRole, skill)
                item.setSizeHint(QSize(440, 34))
                self.skill_list.addItem(item)
                w = SkillRowWidget(skill, False)
                w.action_clicked.connect(self._on_row_action)
                self.skill_list.setItemWidget(item, w)
        finally:
            self.skill_list.blockSignals(False)
            self.skill_list.setUpdatesEnabled(True)
        self._apply_search_filter(keep_row=keep_row)

    def _apply_search_filter(self, keep_row: int = 0) -> None:
        q = self.search_input.text().strip().lower()
        cnt = self.skill_list.count()
        visible_indices: list[int] = []
        self.skill_list.setUpdatesEnabled(False)
        try:
            for i in range(cnt):
                item = self.skill_list.item(i)
                skill = item.data(Qt.UserRole)
                matched = bool(skill) and ((not q) or (q in skill.get("searchBlob", "")))
                item.setHidden(not matched)
                if matched:
                    visible_indices.append(i)
        finally:
            self.skill_list.setUpdatesEnabled(True)

        has_visible = bool(visible_indices)
        self.skill_list.setVisible(has_visible)
        self.empty_lbl.setVisible(not has_visible)
        if not has_visible:
            self.skill_list.blockSignals(True)
            self.skill_list.setCurrentItem(None)
            self.skill_list.blockSignals(False)
            return

        target_row = visible_indices[max(0, min(keep_row, len(visible_indices) - 1))]
        prev_row = self.skill_list.currentRow()
        if prev_row == target_row:
            item = self.skill_list.item(target_row)
            w = self.skill_list.itemWidget(item) if item else None
            if isinstance(w, SkillRowWidget):
                w.set_selected(True)
        else:
            self.skill_list.setCurrentRow(target_row)

    def _on_category_item_changed(
        self,
        current: QListWidgetItem | None,
        previous: QListWidgetItem | None,
    ) -> None:
        if previous is not None:
            pw = self.cat_list.itemWidget(previous)
            if isinstance(pw, CategoryRowWidget):
                pw.set_active(False)
        if current is None:
            return
        cw = self.cat_list.itemWidget(current)
        if isinstance(cw, CategoryRowWidget):
            cw.set_active(True)
        cat = current.data(Qt.UserRole)
        if not cat:
            return
        self.active_category = cat["id"]
        self._close_preview()
        self._render_skills(keep_row=0)

    def _on_skill_item_changed(
        self,
        current: QListWidgetItem | None,
        previous: QListWidgetItem | None,
    ) -> None:
        if previous is not None:
            pw = self.skill_list.itemWidget(previous)
            if isinstance(pw, SkillRowWidget):
                pw.set_selected(False)
        if current is not None:
            cw = self.skill_list.itemWidget(current)
            if isinstance(cw, SkillRowWidget):
                cw.set_selected(True)

    def _on_skill_item_entered(self, item: QListWidgetItem) -> None:
        if item is None or item.isHidden() or not (item.flags() & Qt.ItemIsEnabled):
            return
        cur_pos = QCursor.pos()
        if self._last_hover_pos is not None and cur_pos == self._last_hover_pos:
            return
        self._last_hover_pos = cur_pos
        self.skill_list.setCurrentItem(item)

    def _on_skill_item_clicked(self, item: QListWidgetItem) -> None:
        if item is None or item.isHidden() or not (item.flags() & Qt.ItemIsEnabled):
            return
        skill = item.data(Qt.UserRole)
        if skill:
            shift = bool(QApplication.keyboardModifiers() & Qt.ShiftModifier)
            self._insert_selected(shift=shift, skill_override=skill)

    def _on_search_changed(self) -> None:
        self._close_preview()
        self._apply_search_filter(keep_row=0)

    def _move_selection(self, delta: int) -> None:
        cnt = self.skill_list.count()
        if cnt <= 0:
            return
        self._last_hover_pos = QCursor.pos()
        cur = self.skill_list.currentRow()
        if cur < 0:
            cur = 0 if delta < 0 else -1
        for step in range(1, cnt + 1):
            idx = (cur + delta * step) % cnt
            item = self.skill_list.item(idx)
            if item is not None and not item.isHidden() and bool(item.flags() & Qt.ItemIsEnabled):
                self.skill_list.setCurrentRow(idx)
                return

    def _current_skill(self) -> dict[str, Any] | None:
        item = self.skill_list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _on_row_action(self, skill_id: str, action: str, source_widget: Any = None) -> None:
        if action == "fav":
            self.store.toggle_favorite(skill_id)
            cur = self.skill_list.currentRow()
            self.refresh_catalog(toast=False, rescan=False, keep_row=max(0, cur))
        elif action == "disable":
            self.store.toggle_skill_disabled(skill_id)
            self.refresh_catalog(toast=False, rescan=False)
        elif action == "preview":
            self._open_preview(skill_id)
        elif action == "cat":
            self._assign_category(skill_id, anchor=source_widget)

    def _insert_selected(self, shift: bool = False, skill_override: dict[str, Any] | None = None) -> None:
        skill = skill_override or self._current_skill()
        if not skill:
            return
        skill_id = skill["id"]
        hwnd = self.target_hwnd or find_antigravity_hwnd()
        self._insert_gen += 1
        gen = self._insert_gen

        if hwnd:
            activate_hwnd(hwnd)
        self.hide_palette(restore_target=False)
        QTimer.singleShot(600, lambda sid=skill_id: self._record_use_deferred(sid))

        if shift and skill["kind"] != "slash_command":
            text = f"请使用技能 `{skill['name']}`（参考 {skill['filePath']}）来协助处理当前任务："
            if not hwnd:
                QApplication.clipboard().setText(text)
                return
            cb = QApplication.clipboard()
            self._saved_clipboard = cb.text()
            cb.setText(text)
            self._wait_foreground_then(hwnd, gen, self._fire_paste_and_restore, settle_ms=70)
            return

        if not hwnd:
            QApplication.clipboard().setText(f"/{skill['name']} ")
            return

        skill_name = skill["name"]
        self._wait_foreground_then(
            hwnd,
            gen,
            lambda: self._send_pill_sequence(hwnd, gen, skill_name),
            settle_ms=75,
        )

    def _record_use_deferred(self, skill_id: str) -> None:
        self.store.record_use(skill_id)
        skills = self.catalog.get("skills", [])
        if not skills:
            self._catalog_dirty = True
            return
        fav_order = {sid: idx for idx, sid in enumerate(self.store.get_state().get("favorites", []))}
        before_ids = [s["id"] for s in skills]
        for s in skills:
            if s["id"] == skill_id:
                s["useCount"] = int(s.get("useCount", 0)) + 1
                break
        after_ids = [
            s["id"]
            for s in sorted(
                skills,
                key=lambda s: (
                    0 if s["isFavorite"] else 1,
                    fav_order.get(s["id"], 999999) if s["isFavorite"] else 0,
                    -int(s.get("useCount", 0)),
                    s["name"].lower(),
                ),
            )
        ]
        if after_ids != before_ids:
            self._catalog_dirty = True

    def _wait_foreground_then(
        self,
        hwnd: int,
        gen: int,
        callback: Callable[[], None],
        settle_ms: int = 75,
        retries: int = 12,
    ) -> None:
        if gen != self._insert_gen:
            return
        if is_foreground_hwnd(hwnd):
            QTimer.singleShot(
                settle_ms,
                lambda: callback() if (gen == self._insert_gen and is_foreground_hwnd(hwnd)) else None,
            )
            return
        if retries > 0:
            activate_hwnd(hwnd)
            QTimer.singleShot(
                20,
                lambda: self._wait_foreground_then(
                    hwnd, gen, callback, settle_ms=settle_ms, retries=retries - 1
                ),
            )

    def _send_pill_sequence(self, hwnd: int, gen: int, skill_name: str) -> None:
        if gen != self._insert_gen or not is_foreground_hwnd(hwnd):
            return
        # Send '/' + skill_name atomically in a single SendInput call so Antigravity
        # creates one full-length mention match instead of resizing a length-1 '/' range.
        send_unicode_text(f"/{skill_name}")
        QTimer.singleShot(360, lambda: self._confirm_native_blue_pill(hwnd, gen))

    def _confirm_native_blue_pill(self, hwnd: int, gen: int) -> None:
        if gen != self._insert_gen or not is_foreground_hwnd(hwnd):
            return
        send_vk(VK_TAB)

    def _fire_paste_and_restore(self) -> None:
        send_ctrl_v()
        prev = self._saved_clipboard
        self._saved_clipboard = None
        if prev is not None:
            QTimer.singleShot(180, lambda: QApplication.clipboard().setText(prev))

    def _open_preview(self, skill_id: str) -> None:
        skill_obj = next((s for s in self.catalog.get("skills", []) if s["id"] == skill_id), None)
        detail = read_skill_detail(
            skill_id,
            self.store.get_state().get("extraDirs", []),
            skill_obj=skill_obj,
        )
        if not detail:
            return
        self.preview_title_lbl.setText(f"{detail['name']}  ({detail['filePath'] or '内置命令'})")
        self.preview_edit.setPlainText(detail["markdown"])
        self.right_stack.setCurrentIndex(1)

    def _close_preview(self) -> None:
        if self.right_stack.currentIndex() != 0:
            self.right_stack.setCurrentIndex(0)

    def _restore_palette_focus(self) -> None:
        if self.isVisible():
            self.raise_()
            self.activateWindow()
            self.search_input.setFocus(Qt.ActiveWindowFocusReason)

    def _create_category(self) -> None:
        self._suppress_deactivate = True
        try:
            dlg = NewCategoryDialog(self)
            accepted = dlg.exec() == QDialog.Accepted
            name = dlg.category_name()
        finally:
            self._suppress_deactivate = False
            self._restore_palette_focus()
        if accepted and name:
            cat_id = self.store.create_category(name)
            self.active_category = cat_id
            self.refresh_catalog(toast=False, rescan=False)
            self.status_lbl.setText(f"已新建分类「{name}」")

    def _build_assign_category_menu(self, skill_id: str) -> QMenu:
        skill_obj = next((s for s in self.catalog.get("skills", []) if s["id"] == skill_id), None)
        current_cat = skill_obj["category"] if skill_obj else ""
        cats = [
            c
            for c in self.catalog.get("categories", [])
            if c["id"] not in ("all", "favorites", "disabled")
        ]

        menu = QMenu(self)
        menu.setWindowFlags(menu.windowFlags() | Qt.WindowStaysOnTopHint)
        menu.setStyleSheet(_POPUP_MENU_QSS)

        cat_actions: dict[QAction, str] = {}
        for cat in cats:
            prefix = "✓ " if cat["id"] == current_cat else "   "
            act = menu.addAction(f"{prefix}{cat['name']}")
            cat_actions[act] = cat["id"]

        menu.addSeparator()
        act_auto = menu.addAction("恢复自动分类")
        act_new = menu.addAction("+ 新建分类并移入...")
        menu._cat_actions = cat_actions  # type: ignore[attr-defined]
        menu._act_auto = act_auto  # type: ignore[attr-defined]
        menu._act_new = act_new  # type: ignore[attr-defined]
        return menu

    def _assign_category(self, skill_id: str, anchor: Any = None) -> None:
        menu = self._build_assign_category_menu(skill_id)
        if isinstance(anchor, QWidget):
            pos = anchor.mapToGlobal(QPoint(0, anchor.height() + 4))
        else:
            pos = self.mapToGlobal(self.rect().center())

        self._suppress_deactivate = True
        try:
            menu.raise_()
            chosen = menu.exec(pos)
        finally:
            self._suppress_deactivate = False
            self._restore_palette_focus()

        if chosen is None:
            return
        if chosen == menu._act_auto:  # type: ignore[attr-defined]
            self.store.set_skill_category(skill_id, "")
            self.refresh_catalog(toast=False, rescan=False)
        elif chosen == menu._act_new:  # type: ignore[attr-defined]
            self._suppress_deactivate = True
            try:
                dlg = NewCategoryDialog(self, title=f"新建分类并移入「{skill_id}」")
                accepted = dlg.exec() == QDialog.Accepted
                name = dlg.category_name()
            finally:
                self._suppress_deactivate = False
                self._restore_palette_focus()
            if accepted and name:
                new_cat_id = self.store.create_category(name)
                self.store.set_skill_category(skill_id, new_cat_id)
                self.refresh_catalog(toast=False, rescan=False)
                self.status_lbl.setText(f"已移入新分类「{name}」")
        elif chosen in menu._cat_actions:  # type: ignore[attr-defined]
            target_id = menu._cat_actions[chosen]  # type: ignore[attr-defined]
            self.store.set_skill_category(skill_id, target_id)
            self.refresh_catalog(toast=False, rescan=False)

    def _edit_extra_dirs(self) -> None:
        self._suppress_deactivate = True
        try:
            dlg = ExtraDirsDialog(self, self.store.get_state().get("extraDirs", []))
            if dlg.exec() == QDialog.Accepted:
                self.store.set_extra_dirs(dlg.dirs())
                self.refresh_catalog(toast=True, rescan=True)
        finally:
            self._suppress_deactivate = False
            self._restore_palette_focus()

    def _on_category_context_menu(self, pos: QPoint) -> None:
        item = self.cat_list.itemAt(pos)
        if not item:
            return
        cat = item.data(Qt.UserRole)
        if not cat or cat.get("kind") != "custom":
            return
        menu = QMenu(self)
        menu.setWindowFlags(menu.windowFlags() | Qt.WindowStaysOnTopHint)
        menu.setStyleSheet(_POPUP_MENU_QSS)
        act_del = menu.addAction(f"删除分类「{cat['name']}」")
        self._suppress_deactivate = True
        try:
            menu.raise_()
            chosen = menu.exec(self.cat_list.mapToGlobal(pos))
        finally:
            self._suppress_deactivate = False
            self._restore_palette_focus()
        if chosen == act_del:
            self.store.delete_category(cat["id"])
            if self.active_category == cat["id"]:
                self.active_category = "all"
            self.refresh_catalog(toast=False, rescan=False)

    def _cycle_category(self, delta: int) -> None:
        cnt = self.cat_list.count()
        if cnt <= 0:
            return
        cur = self.cat_list.currentRow()
        if cur < 0:
            cur = 0
        self.cat_list.setCurrentRow((cur + delta) % cnt)

    def _handle_return_key(self, mods: Qt.KeyboardModifiers) -> None:
        self._insert_selected(shift=bool(mods & Qt.ShiftModifier))

    def eventFilter(self, obj: Any, event: QEvent) -> bool:
        if obj is self.search_input and event.type() == QEvent.KeyPress:
            key = event.key()
            mods = event.modifiers()
            if key == Qt.Key_Down:
                self._move_selection(1)
                return True
            if key == Qt.Key_Up:
                self._move_selection(-1)
                return True
            if key == Qt.Key_Backspace and self._can_backspace_close():
                if self.right_stack.currentIndex() == 1:
                    self._close_preview()
                else:
                    self.hide_palette(restore_target=True)
                return True
            if key == Qt.Key_Tab:
                self._cycle_category(-1 if (mods & Qt.ShiftModifier) else 1)
                return True
            if key == Qt.Key_Backtab:
                self._cycle_category(-1)
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter):
                self._handle_return_key(mods)
                return True
            if key == Qt.Key_Escape:
                if self.right_stack.currentIndex() == 1:
                    self._close_preview()
                else:
                    self.hide_palette(restore_target=True)
                return True
            if key == Qt.Key_Space and not self.search_input.text():
                skill = self._current_skill()
                if skill:
                    if self.right_stack.currentIndex() == 1:
                        self._close_preview()
                    else:
                        self._open_preview(skill["id"])
                return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event) -> None:
        key = event.key()
        mods = event.modifiers()
        if key == Qt.Key_Escape or (key == Qt.Key_Backspace and self._can_backspace_close()):
            if self.right_stack.currentIndex() == 1:
                self._close_preview()
            else:
                self.hide_palette(restore_target=True)
            return
        if key == Qt.Key_Tab:
            self._cycle_category(-1 if (mods & Qt.ShiftModifier) else 1)
            return
        if key == Qt.Key_Backtab:
            self._cycle_category(-1)
            return
        if key in (Qt.Key_Return, Qt.Key_Enter):
            self._handle_return_key(mods)
            return
        if key == Qt.Key_Space:
            skill = self._current_skill()
            if skill:
                if self.right_stack.currentIndex() == 1:
                    self._close_preview()
                else:
                    self._open_preview(skill["id"])
            return
        if key == Qt.Key_F and not self.search_input.hasFocus():
            skill = self._current_skill()
            if skill:
                self._on_row_action(skill["id"], "fav")
            return
        if key == Qt.Key_R and not self.search_input.hasFocus():
            self.refresh_catalog(toast=True, rescan=True)
            return
        super().keyPressEvent(event)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.ActivationChange and not self.isActiveWindow():
            if not self._suppress_deactivate and self.isVisible():
                QTimer.singleShot(80, self._hide_if_inactive)
        super().changeEvent(event)

    def _hide_if_inactive(self) -> None:
        if not self._suppress_deactivate and self.isVisible() and not self.isActiveWindow():
            self.hide_palette()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and event.position().y() <= 54:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)
