"""PySide6 floating dual-pane command palette (Scheme D) and system tray UI."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QIcon,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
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
    VK_TAB,
    activate_hwnd,
    compute_overlay_rect,
    find_antigravity_hwnd,
    send_ctrl_v,
    send_escape_and_backspace,
    send_unicode_text,
    send_vk,
)


def make_vector_icon(kind: str, color: str = "#A1A1AA", size: int = 16) -> QIcon:
    """Draw crisp monochrome icons via QPainter with zero font/emoji fallback."""
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.scale(2.0, 2.0)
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
    return QIcon(pm)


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


class CategoryRowWidget(QWidget):
    def __init__(self, cat: dict[str, Any], active: bool) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 5, 8, 5)
        layout.setSpacing(7)

        icon_lbl = QLabel()
        icon_color = "#F4F4F5" if active else "#8E8E93"
        icon_lbl.setPixmap(make_vector_icon(cat.get("icon", "folder"), icon_color, 14).pixmap(14, 14))
        icon_lbl.setFixedSize(16, 16)

        name_lbl = QLabel(cat["name"])
        name_lbl.setStyleSheet(
            f"color: {'#F4F4F5' if active else '#A1A1AA'}; font-size: 12.5px; "
            f"font-weight: {'600' if active else '400'}; background: transparent;"
        )

        cnt_lbl = QLabel(str(cat["count"]))
        cnt_lbl.setStyleSheet(
            f"color: {'#D4D4D8' if active else '#71717A'}; font-size: 11px; background: transparent;"
        )

        layout.addWidget(icon_lbl)
        layout.addWidget(name_lbl, 1)
        layout.addWidget(cnt_lbl)


class SkillRowWidget(QWidget):
    action_clicked = Signal(str, str)  # (skill_id, action)

    def __init__(self, skill: dict[str, Any], selected: bool) -> None:
        super().__init__()
        self.skill_id = skill["id"]
        layout = QHBoxLayout(self)
        layout.setContentsMargins(9, 6, 8, 6)
        layout.setSpacing(8)

        icon_name = "terminal" if skill["kind"] == "slash_command" else {
            "academic-writing": "pen",
            "literature-research": "book",
            "browser-debug": "globe",
            "system-tools": "wrench",
        }.get(skill["category"], "file")

        icon_lbl = QLabel()
        icon_lbl.setPixmap(make_vector_icon(icon_name, "#A1A1AA", 14).pixmap(14, 14))
        icon_lbl.setFixedSize(16, 16)

        name_lbl = QLabel(skill["name"])
        name_font = QFont("Consolas", 10)
        name_font.setBold(True)
        name_lbl.setFont(name_font)
        name_color = "#71717A" if skill["isDisabled"] else "#F4F4F5"
        name_lbl.setStyleSheet(f"color: {name_color}; background: transparent;")

        desc_lbl = QLabel(skill["shortDesc"])
        desc_color = "#A1A1AA" if selected else "#71717A"
        desc_lbl.setStyleSheet(f"color: {desc_color}; font-size: 12px; background: transparent;")
        desc_lbl.setToolTip(skill["description"])
        desc_lbl.setMinimumWidth(40)

        layout.addWidget(icon_lbl)
        layout.addWidget(name_lbl)
        layout.addWidget(desc_lbl, 1)

        fav_btn = QPushButton("★" if skill["isFavorite"] else "☆")
        fav_btn.setFixedSize(22, 22)
        fav_btn.setCursor(Qt.PointingHandCursor)
        fav_btn.setToolTip("设为/取消常用 (F)")
        fav_color = "#FBBF24" if skill["isFavorite"] else "#71717A"
        fav_btn.setStyleSheet(
            f"QPushButton {{ border: none; border-radius: 4px; color: {fav_color}; "
            f"background: transparent; font-size: 13px; padding: 0; }}"
            f"QPushButton:hover {{ background: #34343A; color: #F4F4F5; }}"
        )
        fav_btn.clicked.connect(lambda: self.action_clicked.emit(self.skill_id, "fav"))
        layout.addWidget(fav_btn)

        if selected:
            for label, act, tip in [
                ("分类", "cat", "更改分类"),
                ("预览", "preview", "预览文档 (Space)"),
                ("恢复" if skill["isDisabled"] else "停用", "disable", "启用/停用此 Skill"),
            ]:
                btn = QPushButton(label)
                btn.setFixedHeight(20)
                btn.setCursor(Qt.PointingHandCursor)
                btn.setToolTip(tip)
                btn.setStyleSheet(
                    "QPushButton { border: 1px solid #3A3A42; border-radius: 4px; "
                    "color: #D4D4D8; background: #232328; font-size: 10.5px; padding: 0 5px; }"
                    "QPushButton:hover { background: #34343D; color: #FFFFFF; }"
                )
                btn.clicked.connect(lambda _=False, a=act: self.action_clicked.emit(self.skill_id, a))
                layout.addWidget(btn)


class ExtraDirsDialog(QDialog):
    def __init__(self, parent: QWidget, current_dirs: list[str]) -> None:
        super().__init__(parent)
        self.setWindowTitle("配置额外工作区扫描目录")
        self.resize(440, 230)
        self.setStyleSheet(
            "QDialog { background: #18181B; color: #F4F4F5; }"
            "QLabel { color: #A1A1AA; font-size: 12px; }"
            "QPlainTextEdit { background: #121214; color: #F4F4F5; border: 1px solid #2E2E32; "
            "border-radius: 6px; padding: 6px; font-family: Consolas; font-size: 11.5px; }"
            "QPushButton { height: 28px; padding: 0 12px; border-radius: 6px; border: 1px solid #34343A; "
            "background: #25252A; color: #F4F4F5; }"
            "QPushButton:hover { background: #32323A; }"
        )
        v = QVBoxLayout(self)
        v.addWidget(QLabel("每行填写一个项目/工作区路径（将扫描其 .agents/skills 与 skills 目录）："))
        self.editor = QPlainTextEdit("\n".join(current_dirs))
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
        self.catalog: dict[str, Any] = {}
        self.active_category = "favorites"
        self.target_hwnd = 0
        self._suppress_deactivate = False
        self._drag_offset: QPoint | None = None
        self._saved_clipboard: str | None = None

        self.setWindowFlags(
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(700, 440)

        self._build_ui()
        self._build_tray()
        self.refresh_catalog(toast=False)

        if self.hook_bridge is not None:
            self.hook_bridge.triggered.connect(self._on_hook_triggered)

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
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 165))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)

        root = QVBoxLayout(self.card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Top command bar
        self.topbar = QFrame()
        self.topbar.setObjectName("TopBar")
        self.topbar.setFixedHeight(44)
        self.topbar.setStyleSheet("#TopBar { border-bottom: 1px solid #2A2A2E; background: #1D1D21; border-top-left-radius: 12px; border-top-right-radius: 12px; }")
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
        self.refresh_btn.clicked.connect(lambda: self.refresh_catalog(toast=True))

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
        self.cat_list.currentRowChanged.connect(self._on_category_row_changed)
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
        self.skill_list.currentRowChanged.connect(self._on_skill_row_changed)
        self.skill_list.itemDoubleClicked.connect(lambda _item: self._insert_selected(shift=False))
        list_v.addWidget(self.skill_list)
        self.right_stack.addWidget(list_wrap)

        preview_wrap = QWidget()
        prev_v = QVBoxLayout(preview_wrap)
        prev_v.setContentsMargins(10, 8, 10, 8)
        prev_v.setSpacing(6)
        prev_head = QHBoxLayout()
        self.preview_title_lbl = QLabel("")
        self.preview_title_lbl.setStyleSheet("color: #F4F4F5; font-family: Consolas; font-weight: bold; font-size: 13px;")
        back_btn = QPushButton("← 返回列表 (Esc)")
        back_btn.setFixedHeight(24)
        back_btn.setCursor(Qt.PointingHandCursor)
        back_btn.setStyleSheet(
            "QPushButton { background: #232328; border: 1px solid #34343A; border-radius: 5px; color: #D4D4D8; font-size: 11.5px; padding: 0 8px; }"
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
            "#FooterBar { border-top: 1px solid #2A2A2E; background: #1D1D21; border-bottom-left-radius: 12px; border-bottom-right-radius: 12px; }"
        )
        foot_l = QHBoxLayout(footer)
        foot_l.setContentsMargins(12, 0, 12, 0)
        hints = QLabel("↑↓ 选择   Tab 切分类   Enter 插入 /skill   Shift+Enter 插入引导   Space 预览   F 常用   R 刷新")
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
        act_open = menu.addAction("打开 Skill 面板")
        act_open.triggered.connect(lambda: self.show_above_antigravity(clear_slash=False))

        self.tray_enable_action = QAction("启用双击 // 呼出", menu)
        self.tray_enable_action.setCheckable(True)
        self.tray_enable_action.triggered.connect(lambda checked: self._set_master_enabled(checked))
        menu.addAction(self.tray_enable_action)

        act_refresh = menu.addAction("刷新 Skill 列表")
        act_refresh.triggered.connect(lambda: self.refresh_catalog(toast=True))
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
        send_escape_and_backspace()
        QTimer.singleShot(25, lambda: self.show_above_antigravity(hwnd=hwnd, clear_slash=False))

    def show_above_antigravity(self, hwnd: int = 0, clear_slash: bool = False) -> None:
        if not hwnd:
            hwnd = find_antigravity_hwnd()
        self.target_hwnd = hwnd
        rect = compute_overlay_rect(hwnd, panel_w=700, panel_h=440)
        self.setGeometry(rect)
        self.refresh_catalog(toast=False)
        self._close_preview()
        self.search_input.clear()
        self.show()
        self.raise_()
        self.activateWindow()
        self.search_input.setFocus(Qt.ActiveWindowFocusReason)

    def hide_palette(self) -> None:
        self._close_preview()
        self.hide()

    def refresh_catalog(self, toast: bool = True) -> None:
        state = self.store.get_state()
        self.catalog = build_catalog(state)
        self._sync_toggle_ui(self.catalog["enabled"])
        self._render_categories()
        self._render_skills()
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
        self.refresh_catalog(toast=False)
        self.status_lbl.setText("已开启双击 // 呼出" if enabled else "已关闭双击 // 呼出")

    def _render_categories(self) -> None:
        cats = self.catalog.get("categories", [])
        if not any(c["id"] == self.active_category for c in cats):
            self.active_category = "all"

        self.cat_list.blockSignals(True)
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
        self.cat_list.blockSignals(False)

    def _filtered_skills(self) -> list[dict[str, Any]]:
        q = self.search_input.text().strip().lower()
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
            if q:
                hay = f"{s['name']} {s['shortDesc']} {s['description']} {s.get('pluginName', '')}".lower()
                if q not in hay:
                    continue
            out.append(s)
        return out

    def _render_skills(self, keep_row: int = 0) -> None:
        skills = self._filtered_skills()
        self.skill_list.blockSignals(True)
        self.skill_list.clear()

        if not skills:
            empty_item = QListWidgetItem("当前分类下没有匹配的 Skill（可按 Tab 切换分类或点击刷新）")
            empty_item.setFlags(Qt.NoItemFlags)
            empty_item.setForeground(QColor("#71717A"))
            self.skill_list.addItem(empty_item)
            self.skill_list.blockSignals(False)
            return

        target_row = max(0, min(keep_row, len(skills) - 1))
        for idx, skill in enumerate(skills):
            item = QListWidgetItem()
            item.setData(Qt.UserRole, skill)
            item.setSizeHint(QSize(440, 34))
            self.skill_list.addItem(item)
            w = SkillRowWidget(skill, idx == target_row)
            w.action_clicked.connect(self._on_row_action)
            self.skill_list.setItemWidget(item, w)

        self.skill_list.setCurrentRow(target_row)
        self.skill_list.blockSignals(False)

    def _on_category_row_changed(self, row: int) -> None:
        if row < 0:
            return
        item = self.cat_list.item(row)
        if not item:
            return
        cat = item.data(Qt.UserRole)
        self.active_category = cat["id"]
        self._close_preview()
        self._render_categories()
        self._render_skills(keep_row=0)

    def _on_skill_row_changed(self, row: int) -> None:
        if row < 0:
            return
        skills = self._filtered_skills()
        if not skills:
            return
        for idx in range(self.skill_list.count()):
            item = self.skill_list.item(idx)
            skill = item.data(Qt.UserRole)
            if not skill:
                continue
            w = SkillRowWidget(skill, idx == row)
            w.action_clicked.connect(self._on_row_action)
            self.skill_list.setItemWidget(item, w)

    def _on_search_changed(self) -> None:
        self._close_preview()
        self._render_skills(keep_row=0)

    def _current_skill(self) -> dict[str, Any] | None:
        row = self.skill_list.currentRow()
        if row < 0:
            return None
        item = self.skill_list.item(row)
        return item.data(Qt.UserRole) if item else None

    def _on_row_action(self, skill_id: str, action: str) -> None:
        if action == "fav":
            self.store.toggle_favorite(skill_id)
            cur = self.skill_list.currentRow()
            self.refresh_catalog(toast=False)
            self._render_skills(keep_row=max(0, cur))
        elif action == "disable":
            self.store.toggle_skill_disabled(skill_id)
            self.refresh_catalog(toast=False)
        elif action == "preview":
            self._open_preview(skill_id)
        elif action == "cat":
            self._assign_category(skill_id)

    def _insert_selected(self, shift: bool = False) -> None:
        skill = self._current_skill()
        if not skill:
            return
        self.store.record_use(skill["id"])

        hwnd = self.target_hwnd or find_antigravity_hwnd()
        self.hide_palette()

        if shift and skill["kind"] != "slash_command":
            text = f"请使用技能 `{skill['name']}`（参考 {skill['filePath']}）来协助处理当前任务："
            if not hwnd:
                QApplication.clipboard().setText(text)
                return
            cb = QApplication.clipboard()
            self._saved_clipboard = cb.text()
            cb.setText(text)
            QTimer.singleShot(35, lambda: self._paste_prompt_to(hwnd))
            return

        if not hwnd:
            QApplication.clipboard().setText(f"/{skill['name']} ")
            return

        skill_name = skill["name"]
        QTimer.singleShot(35, lambda: self._trigger_native_blue_pill(hwnd, skill_name))

    def _trigger_native_blue_pill(self, hwnd: int, skill_name: str) -> None:
        activate_hwnd(hwnd)
        QTimer.singleShot(45, lambda: self._send_slash_prefix(skill_name))

    def _send_slash_prefix(self, skill_name: str) -> None:
        send_unicode_text("/")
        QTimer.singleShot(65, lambda: self._send_skill_name_for_pill(skill_name))

    def _send_skill_name_for_pill(self, skill_name: str) -> None:
        send_unicode_text(skill_name)
        QTimer.singleShot(165, lambda: send_vk(VK_TAB))

    def _paste_prompt_to(self, hwnd: int) -> None:
        activate_hwnd(hwnd)
        QTimer.singleShot(35, self._fire_paste_and_restore)

    def _fire_paste_and_restore(self) -> None:
        send_ctrl_v()
        prev = self._saved_clipboard
        self._saved_clipboard = None
        if prev is not None:
            QTimer.singleShot(200, lambda: QApplication.clipboard().setText(prev))

    def _open_preview(self, skill_id: str) -> None:
        detail = read_skill_detail(skill_id, self.store.get_state().get("extraDirs", []))
        if not detail:
            return
        self.preview_title_lbl.setText(f"{detail['name']}  ({detail['filePath'] or '内置命令'})")
        self.preview_edit.setPlainText(detail["markdown"])
        self.right_stack.setCurrentIndex(1)

    def _close_preview(self) -> None:
        if self.right_stack.currentIndex() != 0:
            self.right_stack.setCurrentIndex(0)

    def _create_category(self) -> None:
        self._suppress_deactivate = True
        try:
            name, ok = QInputDialog.getText(self, "新建分类", "请输入分类名称：")
        finally:
            self._suppress_deactivate = False
        if ok and name.strip():
            cat_id = self.store.create_category(name.strip())
            self.active_category = cat_id
            self.refresh_catalog(toast=False)
            self.status_lbl.setText(f"已新建分类「{name.strip()}」")

    def _assign_category(self, skill_id: str) -> None:
        cats = [
            c
            for c in self.catalog.get("categories", [])
            if c["id"] not in ("all", "favorites", "disabled")
        ]
        labels = ["恢复自动分类"] + [c["name"] for c in cats]
        self._suppress_deactivate = True
        try:
            choice, ok = QInputDialog.getItem(self, "更改分类", f"将「{skill_id}」移动到：", labels, 0, False)
        finally:
            self._suppress_deactivate = False
        if not ok:
            return
        if choice == "恢复自动分类":
            self.store.set_skill_category(skill_id, "")
        else:
            target = next((c for c in cats if c["name"] == choice), None)
            if target:
                self.store.set_skill_category(skill_id, target["id"])
        self.refresh_catalog(toast=False)

    def _edit_extra_dirs(self) -> None:
        self._suppress_deactivate = True
        try:
            dlg = ExtraDirsDialog(self, self.store.get_state().get("extraDirs", []))
            if dlg.exec() == QDialog.Accepted:
                self.store.set_extra_dirs(dlg.dirs())
                self.refresh_catalog(toast=True)
        finally:
            self._suppress_deactivate = False

    def _on_category_context_menu(self, pos: QPoint) -> None:
        item = self.cat_list.itemAt(pos)
        if not item:
            return
        cat = item.data(Qt.UserRole)
        if not cat or cat.get("kind") != "custom":
            return
        menu = QMenu(self)
        act_del = menu.addAction(f"删除分类「{cat['name']}」")
        self._suppress_deactivate = True
        try:
            chosen = menu.exec(self.cat_list.mapToGlobal(pos))
        finally:
            self._suppress_deactivate = False
        if chosen == act_del:
            self.store.delete_category(cat["id"])
            if self.active_category == cat["id"]:
                self.active_category = "all"
            self.refresh_catalog(toast=False)

    def _cycle_category(self, delta: int) -> None:
        cats = self.catalog.get("categories", [])
        if not cats:
            return
        idx = next((i for i, c in enumerate(cats) if c["id"] == self.active_category), 0)
        next_idx = (idx + delta) % len(cats)
        self.active_category = cats[next_idx]["id"]
        self._close_preview()
        self._render_categories()
        self._render_skills(keep_row=0)

    def eventFilter(self, obj: Any, event: QEvent) -> bool:
        if obj is self.search_input and event.type() == QEvent.KeyPress:
            key = event.key()
            mods = event.modifiers()
            if key == Qt.Key_Down:
                cnt = self.skill_list.count()
                if cnt > 0:
                    self.skill_list.setCurrentRow((self.skill_list.currentRow() + 1) % cnt)
                return True
            if key == Qt.Key_Up:
                cnt = self.skill_list.count()
                if cnt > 0:
                    self.skill_list.setCurrentRow((self.skill_list.currentRow() - 1) % cnt)
                return True
            if key == Qt.Key_Tab:
                self._cycle_category(-1 if (mods & Qt.ShiftModifier) else 1)
                return True
            if key == Qt.Key_Backtab:
                self._cycle_category(-1)
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter):
                self._insert_selected(shift=bool(mods & Qt.ShiftModifier))
                return True
            if key == Qt.Key_Escape:
                if self.right_stack.currentIndex() == 1:
                    self._close_preview()
                else:
                    self.hide_palette()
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
        if key == Qt.Key_Escape:
            if self.right_stack.currentIndex() == 1:
                self._close_preview()
            else:
                self.hide_palette()
            return
        if key == Qt.Key_Tab:
            self._cycle_category(-1 if (mods & Qt.ShiftModifier) else 1)
            return
        if key == Qt.Key_Backtab:
            self._cycle_category(-1)
            return
        if key in (Qt.Key_Return, Qt.Key_Enter):
            self._insert_selected(shift=bool(mods & Qt.ShiftModifier))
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
            self.refresh_catalog(toast=True)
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
