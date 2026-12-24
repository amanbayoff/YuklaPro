"""Tungi/kunduzgi mavzu: ranglar, palitra, QSS."""
from __future__ import annotations

import os
import re
import sys

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette

# text/text2/text3/accent/ok/warn/err - hamma fonlarda (bg, surface, surface2, accent_soft) WCAG AA (>= 4.5),
# accent_fg - accent ustidagi yozuv (>= 4.5). "off" - faqat o'chiq (disabled) elementlar.
DARK = {
    "name": "dark",
    "bg": "#171a1e", "surface": "#20252b", "surface2": "#252b32", "surface3": "#2d343c", "press": "#3b444e",
    "text": "#edf0f3", "text2": "#a8b1bb", "text3": "#98a2ad", "off": "#66707b", "border": "#39414a",
    "accent": "#f5813f", "accent_hover": "#ff9a5c", "accent_press": "#db6a2a", "accent_fg": "#1d0f09",
    "accent_soft": "#432a1c", "focus": "#7db7ff", "ok": "#65c69a", "err": "#ff7777", "warn": "#e8b45e",
}
LIGHT = {
    "name": "light",
    "bg": "#f3f4f6", "surface": "#ffffff", "surface2": "#f8f9fb", "surface3": "#edf0f3", "press": "#dfe3e8",
    "text": "#20252b", "text2": "#59636d", "text3": "#626c76", "off": "#98a1aa", "border": "#d9dee4",
    "accent": "#bf4500", "accent_hover": "#a83c00", "accent_press": "#8f3300", "accent_fg": "#ffffff",
    "accent_soft": "#fdeee4", "focus": "#2878d0", "ok": "#187049", "err": "#b83232", "warn": "#8f590c",
}

C: dict = dict(DARK)


def qc(key_or_value: str) -> QColor:
    """C dagi rang (yoki to'g'ridan-to'g'ri qiymat) -> QColor."""
    return QColor(C.get(key_or_value, key_or_value))


def _indicator_images(c: dict) -> dict:
    """QSS uchun kichik PNG strelka/belgilar (mavzu rangida)."""
    from app.paths import cache_dir
    from . import icons
    out = {}
    for name, col in (("down", c["text2"]), ("up", c["text2"]), ("check", c["accent_fg"])):
        path = os.path.join(cache_dir(), f"qss_v2_{name}_{c['name']}.png").replace("\\", "/")
        if not os.path.isfile(path):
            icons.pixmap(name, col, 16).save(path)
        out[name] = path
    return out


def ui_font_family() -> str:
    return "Segoe UI" if sys.platform == "win32" else "Inter"


def system_is_dark() -> bool:
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        return True


def resolve(mode: str) -> dict:
    if mode == "dark":
        return DARK
    if mode == "light":
        return LIGHT
    return DARK if system_is_dark() else LIGHT


class ThemeManager(QObject):
    changed = Signal()

    def __init__(self, app, settings):
        super().__init__()
        self.app = app
        self.settings = settings
        try:
            app.styleHints().colorSchemeChanged.connect(self._on_system)
        except Exception:
            pass
        self.apply()

    def _on_system(self, *_):
        if self.settings.get("theme") == "system":
            self.apply()

    def is_dark(self) -> bool:
        return C["name"] == "dark"

    def toggle(self):
        self.settings.set("theme", "light" if self.is_dark() else "dark")
        self.apply()

    def set_scale(self, f: float) -> bool:
        """Moslashuvchan oyna: masshtab o'zgarsa uslublar qayta qo'llanadi. Qaytaradi: o'zgardimi."""
        from . import scale
        if not scale.set_factor(f):
            return False
        self.app.setStyleSheet(qss(C))
        self.changed.emit()
        return True

    def set_mode(self, mode: str):
        self.settings.set("theme", mode)
        self.apply()

    def apply(self):
        C.clear()
        C.update(resolve(self.settings.get("theme")))
        pal = QPalette()
        role = QPalette.ColorRole
        for r, key in ((role.Window, "surface"), (role.WindowText, "text"), (role.Base, "surface"),
                       (role.AlternateBase, "surface2"), (role.Text, "text"), (role.Button, "surface"),
                       (role.ButtonText, "text"), (role.Highlight, "accent"), (role.HighlightedText, "accent_fg"),
                       (role.ToolTipBase, "surface"), (role.ToolTipText, "text"), (role.PlaceholderText, "text3"),
                       (role.Mid, "border"), (role.Light, "surface3"), (role.Dark, "border"), (role.Link, "accent")):
            pal.setColor(r, QColor(C[key]))
        for r in (role.Text, role.ButtonText, role.WindowText):
            pal.setColor(QPalette.ColorGroup.Disabled, r, QColor(C["off"]))
        self.app.setPalette(pal)
        self.app.setStyleSheet(qss(C))
        self.changed.emit()


MIN_FONT = 11     # kichik oynada ham matn shundan mayda bo'lmaydi


def fpx(n: float) -> int:
    """Shrift o'lchami joriy masshtabda (MIN_FONT dan kichik emas)."""
    from .scale import px
    return max(MIN_FONT, px(n))


def qss(c: dict) -> str:
    """Uslublar jadvali joriy masshtabda (ui/scale.py): barcha "Npx" o'lchamlar masshtabga ko'paytiriladi
    (1px chiziqlar o'zgarmaydi)."""
    from .scale import px

    def repl(m):
        n = float(m.group(2))
        if m.group(1):
            return f"{m.group(1)}{fpx(n)}px"
        return f"{m.group(2) if n <= 1 else px(n)}px"
    # slayder dastagi aniq doira bo'lsin: diametr = yo'lak + 2 x chiqib turish (yaxlitlashda farq qilsa Qt kvadrat chizadi)
    d = px(4) + 2 * px(4)
    return re.sub(r"(font-size: )?(?<![\w.#])(\d+(?:\.\d+)?)px", repl, _qss(c)).replace(
        "@handle", f"width: {d}px; height: {d}px; border-radius: {d // 2}px")


def _qss(c: dict) -> str:
    img = _indicator_images(c)
    return f"""
* {{ font-family: "{ui_font_family()}"; font-size: 13px; color: {c['text']}; }}
QMainWindow, #Root {{ background: {c['bg']}; }}
QMainWindow#MainWin {{ background: {c['border']}; }}
QDialog, QMessageBox {{ background: {c['surface']}; }}
QToolTip {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 4px 8px; }}

#TitleBar {{ background: {c['surface']}; border-bottom: 1px solid {c['border']}; }}
#TitleBar QLabel {{ font-weight: 600; }}
QPushButton#WinBtn, QPushButton#WinClose {{ background: transparent; border: none; border-radius: 0;
    padding: 0; min-height: 0; }}
QPushButton#WinBtn:hover {{ background: {c['surface3']}; }}
QPushButton#WinBtn:pressed {{ background: {c['press']}; }}
QPushButton#WinClose:hover {{ background: #c83e3e; }}
QPushButton#WinClose:pressed {{ background: #a93030; }}

#Sidebar {{ background: {c['surface']}; border-right: 1px solid {c['border']}; }}
#Logo {{ font-size: 18px; font-weight: 700; }}
QPushButton#Nav {{ text-align: left; padding: 9px 11px; min-height: 22px; border: 1px solid transparent;
    border-radius: 9px; background: transparent; color: {c['text2']}; font-weight: 600; }}
QPushButton#Nav:hover {{ background: {c['surface3']}; color: {c['text']}; }}
QPushButton#Nav:pressed {{ background: {c['press']}; }}
QPushButton#Nav:checked {{ background: {c['accent_soft']}; color: {c['accent']}; font-weight: 700; }}
QPushButton#Nav[rail="true"] {{ text-align: center; padding: 9px 0; }}
#TopBar {{ background: {c['surface']}; border-bottom: 1px solid {c['border']}; }}
QFrame#Notice {{ background: {c['accent_soft']}; border-bottom: 1px solid {c['border']}; }}

QLabel#H1 {{ font-size: 21px; font-weight: 700; }}
QLabel#H2 {{ font-size: 17px; font-weight: 700; }}
QLabel#H3 {{ font-size: 14px; font-weight: 700; }}
QLabel#RowName {{ font-weight: 600; min-height: 34px; }}
QLabel#Muted {{ color: {c['text2']}; }}
QLabel#Small {{ color: {c['text2']}; font-size: 12px; }}
QLabel[state="ok"], QLabel#Small[state="ok"], QLabel#Muted[state="ok"] {{ color: {c['ok']}; }}
QLabel[state="err"], QLabel#Small[state="err"], QLabel#Muted[state="err"] {{ color: {c['err']}; }}
QLabel#Tag {{ background: {c['surface3']}; color: {c['text2']}; font-size: 11px; font-weight: 600;
    border-radius: 5px; padding: 3px 7px; }}
QLabel#Pill {{ color: {c['text2']}; font-size: 11px; border: 1px solid {c['border']}; border-radius: 12px;
    padding: 4px 9px; }}
QLabel#Toast {{ background: {c['surface']}; border: 1px solid {c['border']}; border-left: 4px solid {c['ok']};
    border-radius: 9px; padding: 11px 14px; }}
QLabel#Toast[error="true"] {{ border-left-color: {c['err']}; }}

QPushButton {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 9px;
    padding: 6px 12px; min-height: 20px; font-weight: 600; }}
QPushButton:hover {{ background: {c['surface3']}; border-color: {c['text3']}; }}
QPushButton:pressed {{ background: {c['press']}; }}
QPushButton:disabled {{ color: {c['off']}; background: transparent; border-color: {c['border']}; }}
QPushButton:focus {{ border: 2px solid {c['focus']}; padding: 5px 11px; }}
QPushButton#Primary {{ background: {c['accent']}; border-color: {c['accent']}; color: {c['accent_fg']};
    font-weight: 700; }}
QPushButton#Primary:hover {{ background: {c['accent_hover']}; border-color: {c['accent_hover']}; }}
QPushButton#Primary:pressed {{ background: {c['accent_press']}; border-color: {c['accent_press']}; }}
QPushButton#Primary:disabled {{ background: {c['surface3']}; border-color: {c['surface3']}; color: {c['off']}; }}
QPushButton#Primary:focus {{ border: 2px solid {c['focus']}; }}
QPushButton#Compact {{ padding: 3px 10px; min-height: 20px; font-size: 12px; border-radius: 8px; }}
QPushButton#Compact:focus {{ padding: 2px 9px; }}
QPushButton#Tab, QPushButton#SetTab {{ background: transparent; border: none; color: {c['text2']}; }}
QPushButton#Tab {{ border-radius: 0; border-bottom: 2px solid transparent; padding: 7px 13px 6px 13px; }}
QPushButton#Tab:hover, QPushButton#SetTab:hover {{ color: {c['text']}; background: {c['surface3']}; }}
QPushButton#Tab:checked {{ color: {c['accent']}; border-bottom: 2px solid {c['accent']}; font-weight: 700; }}
QPushButton#SetTab {{ text-align: left; padding: 7px 12px; border: 1px solid transparent; }}
QPushButton#SetTab:checked {{ background: {c['accent_soft']}; color: {c['accent']}; font-weight: 700; }}
QPushButton#Tab:focus, QPushButton#SetTab:focus, QPushButton#Nav:focus {{ border: 2px solid {c['focus']}; }}
QPushButton#Icon, QPushButton#Box {{ padding: 0; min-width: 34px; max-width: 34px; min-height: 34px;
    max-height: 34px; }}
QPushButton#Icon {{ background: transparent; border: 1px solid transparent; }}
QPushButton#Icon:hover {{ background: {c['surface3']}; }}
QPushButton#Icon:pressed {{ background: {c['press']}; }}
QPushButton#Icon:focus, QPushButton#Box:focus, QPushButton#Play:focus {{ border: 2px solid {c['focus']}; }}
QPushButton#Play {{ background: {c['accent']}; border: 1px solid {c['accent']}; border-radius: 21px; padding: 0;
    min-width: 40px; max-width: 40px; min-height: 40px; max-height: 40px; }}
QPushButton#Play:hover {{ background: {c['accent_hover']}; border-color: {c['accent_hover']}; }}
QPushButton#Play:pressed {{ background: {c['accent_press']}; }}

QCheckBox {{ spacing: 7px; color: {c['text']}; border: 1px solid transparent; border-radius: 5px; padding: 2px; }}
QCheckBox:focus {{ border-color: {c['focus']}; }}
QCheckBox:disabled {{ color: {c['off']}; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border-radius: 4px; border: 1px solid {c['text3']};
    background: {c['surface']}; }}
QCheckBox::indicator:hover {{ border-color: {c['accent']}; }}
QCheckBox::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']}; image: url({img['check']}); }}
QComboBox, QSpinBox, QLineEdit, QPlainTextEdit, QTextBrowser {{ background: {c['surface']};
    border: 1px solid {c['border']}; border-radius: 9px; selection-background-color: {c['accent']};
    selection-color: {c['accent_fg']}; }}
QComboBox, QSpinBox, QLineEdit {{ padding: 6px 10px; min-height: 20px; }}
QPlainTextEdit {{ padding: 5px 7px; }}
QTextBrowser {{ padding: 8px 12px; }}
QLineEdit#Search {{ background: {c['surface2']}; padding: 6px 10px 6px 4px; }}
QToolButton#SearchIcon {{ background: transparent; border: none; padding: 0; }}
QComboBox:hover, QSpinBox:hover, QLineEdit:hover, QPlainTextEdit:hover {{ border-color: {c['text3']}; }}
QComboBox:focus, QSpinBox:focus, QLineEdit:focus, QPlainTextEdit:focus, QTextBrowser:focus,
    QLineEdit#Search:focus {{ border-color: {c['focus']}; }}
QComboBox:disabled, QSpinBox:disabled, QLineEdit:disabled {{ color: {c['off']}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url({img['down']}); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {c['surface']}; border: 1px solid {c['border']};
    selection-background-color: {c['accent_soft']}; selection-color: {c['accent']}; outline: 0; }}
QSpinBox::up-button, QSpinBox::down-button {{ border: none; background: transparent; width: 24px; }}
QSpinBox::up-arrow {{ image: url({img['up']}); width: 11px; height: 11px; }}
QSpinBox::down-arrow {{ image: url({img['down']}); width: 11px; height: 11px; }}

QFrame#Player {{ background: {c['surface']}; border-top: 1px solid {c['border']}; }}
#MiniPlayer {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 13px; }}
QFrame#Card {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 13px; }}
QFrame#ActionBar {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 9px; }}
QFrame#ActionBar QCheckBox {{ font-size: 12px; color: {c['text2']}; }}
QFrame#Sep {{ background: {c['border']}; border: none; max-height: 1px; min-height: 1px; }}
QListView#Tracks, QTreeWidget#DlHistory {{ background: {c['surface']}; border: 1px solid {c['border']};
    border-radius: 13px; padding: 3px 2px; outline: 0; }}
QScrollArea, QScrollArea > QWidget > QWidget#ScrollBody {{ background: transparent; border: none; }}
QTreeWidget {{ background: transparent; border: none; outline: 0; }}
QTreeWidget::item {{ padding: 5px 4px; border-bottom: 1px solid {c['border']}; }}
QTreeWidget#DlTree::item {{ padding: 0 4px; height: 30px; }}
QTreeWidget#DlTree QPushButton {{ min-height: 24px; max-height: 24px; margin: 2px 0; }}
QTreeWidget::item:hover {{ background: {c['surface2']}; }}
QTreeWidget::item:selected {{ background: {c['accent_soft']}; color: {c['text']}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: transparent; color: {c['text2']}; border: none; font-size: 12px;
    border-bottom: 1px solid {c['border']}; padding: 6px 6px; font-weight: 600; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: {c['press']}; border-radius: 3px; }}
QScrollBar::handle:hover {{ background: {c['text3']}; }}
QScrollBar::handle:vertical {{ min-height: 36px; }}
QScrollBar::handle:horizontal {{ min-width: 36px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QProgressBar {{ background: {c['surface3']}; border: none; border-radius: 2px; min-height: 4px;
    max-height: 4px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {c['accent']}; border-radius: 2px; }}
QSlider {{ min-height: 18px; }}
QSlider::groove:horizontal {{ height: 4px; background: {c['press']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c['accent']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {c['accent']}; margin: -4px 0; @handle; }}
QSlider::handle:horizontal:hover {{ background: {c['accent_hover']}; }}
QSlider::handle:horizontal:focus {{ background: {c['focus']}; }}
QSlider::handle:horizontal:disabled {{ background: {c['off']}; }}
QMenu {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 9px; padding: 5px; }}
QMenu::item {{ padding: 7px 20px 7px 10px; border-radius: 6px; }}
QMenu::item:selected {{ background: {c['surface3']}; }}
QMenu::item:disabled {{ color: {c['text2']}; }}
QMenu::icon {{ padding-left: 8px; }}
QMenu::separator {{ height: 1px; background: {c['border']}; margin: 4px 6px; }}
"""


def app_font() -> QFont:
    f = QFont(ui_font_family(), 10)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f
