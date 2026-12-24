"""Tungi/kunduzgi mavzu: ranglar, palitra, QSS."""
from __future__ import annotations

import os
import re
import sys

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette

DARK = {
    "name": "dark",
    "bg": "#030303", "bg2": "#0f0f0f", "side": "#030303", "card": "#1d1d1d", "hover": "#272727",
    "press": "#333333", "text": "#ffffff", "text2": "#aaaaaa", "text3": "#717171",
    "border": "#2e2e2e", "accent": "#ff0033", "ok": "#3ec46d", "err": "#ff5c5c", "warn": "#f2b84b",
    "chip": "rgba(255,255,255,0.10)", "chip_hover": "rgba(255,255,255,0.18)",
    "chip_on_bg": "#ffffff", "chip_on_fg": "#030303",
    "input": "rgba(255,255,255,0.10)", "grad_top": "#2b1c36", "grad_mid": "#120c18",
    "player": "#212121", "badge": "rgba(255,255,255,0.12)", "sel": "rgba(255,255,255,0.08)",
}
LIGHT = {
    "name": "light",
    "bg": "#ffffff", "bg2": "#f7f7f7", "side": "#ffffff", "card": "#f2f2f2", "hover": "#ececec",
    "press": "#e0e0e0", "text": "#0f0f0f", "text2": "#606060", "text3": "#909090",
    "border": "#e3e3e3", "accent": "#ff0033", "ok": "#1e9e4a", "err": "#d93025", "warn": "#b7791f",
    "chip": "rgba(0,0,0,0.05)", "chip_hover": "rgba(0,0,0,0.10)",
    "chip_on_bg": "#0f0f0f", "chip_on_fg": "#ffffff",
    "input": "rgba(0,0,0,0.05)", "grad_top": "#efe3f7", "grad_mid": "#faf6fc",
    "player": "#f4f4f4", "badge": "rgba(0,0,0,0.07)", "sel": "rgba(0,0,0,0.05)",
}

C: dict = dict(DARK)


def qc(key_or_value: str) -> QColor:
    """C dagi rang (yoki to'g'ridan-to'g'ri qiymat) -> QColor. 'rgba(r,g,b,a)' ni ham tushunadi."""
    v = C.get(key_or_value, key_or_value)
    m = re.match(r"rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([\d.]+)\s*\)", v)
    if m:
        r, g, b, a = m.groups()
        return QColor(int(r), int(g), int(b), int(float(a) * 255))
    return QColor(v)


def _indicator_images(c: dict) -> dict:
    """QSS uchun kichik PNG strelka/belgilar (mavzu rangida)."""
    from app.paths import cache_dir
    from . import icons
    out = {}
    for name, col in (("down", c["text2"]), ("up", c["text2"]), ("check", "#ffffff")):
        path = os.path.join(cache_dir(), f"qss_{name}_{c['name']}.png").replace("\\", "/")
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
        pal.setColor(role.Window, QColor(C["bg"]))
        pal.setColor(role.WindowText, QColor(C["text"]))
        pal.setColor(role.Base, QColor(C["bg2"]))
        pal.setColor(role.AlternateBase, QColor(C["card"]))
        pal.setColor(role.Text, QColor(C["text"]))
        pal.setColor(role.Button, QColor(C["card"]))
        pal.setColor(role.ButtonText, QColor(C["text"]))
        pal.setColor(role.Highlight, QColor(C["accent"]))
        pal.setColor(role.HighlightedText, QColor("#ffffff"))
        pal.setColor(role.ToolTipBase, QColor(C["card"]))
        pal.setColor(role.ToolTipText, QColor(C["text"]))
        pal.setColor(role.PlaceholderText, QColor(C["text3"]))
        pal.setColor(role.Mid, QColor(C["border"]))
        pal.setColor(role.Light, QColor(C["hover"]))
        pal.setColor(role.Dark, QColor(C["border"]))
        pal.setColor(QPalette.ColorGroup.Disabled, role.Text, QColor(C["text3"]))
        pal.setColor(QPalette.ColorGroup.Disabled, role.ButtonText, QColor(C["text3"]))
        pal.setColor(QPalette.ColorGroup.Disabled, role.WindowText, QColor(C["text3"]))
        self.app.setPalette(pal)
        self.app.setStyleSheet(qss(C))
        self.changed.emit()


def qss(c: dict) -> str:
    """Uslublar jadvali joriy masshtabda (ui/scale.py): barcha "Npx" o'lchamlar masshtabga ko'paytiriladi
    (1px chiziqlar o'zgarmaydi)."""
    from .scale import px
    return re.sub(r"(?<![\w.#])(\d+(?:\.\d+)?)px",
                  lambda m: f"{m.group(1) if float(m.group(1)) <= 1 else px(float(m.group(1)))}px", _qss(c))


def _qss(c: dict) -> str:
    img = _indicator_images(c)
    return f"""
* {{ font-family: "{ui_font_family()}"; font-size: 14px; color: {c['text']}; }}
QMainWindow, #Root {{ background: {c['bg']}; }}
QToolTip {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 4px 8px; }}
#Sidebar {{ background: {c['side']}; border-right: 1px solid {c['border']}; }}
#Logo {{ font-size: 21px; font-weight: 800; letter-spacing: -0.5px; }}
QPushButton#Nav {{ text-align: left; padding: 11px 16px; border: none; border-radius: 10px;
    background: transparent; font-size: 15px; font-weight: 600; }}
QPushButton#Nav:hover {{ background: {c['hover']}; }}
QPushButton#Nav:checked {{ background: {c['chip']}; }}
QPushButton#Nav[rail="true"] {{ text-align: center; padding: 11px 0; }}
#TopBar {{ background: transparent; }}
QMainWindow#MainWin {{ background: {c['border']}; }}
QPushButton#WinBtn, QPushButton#WinClose {{ background: transparent; border: none; border-radius: 0;
    padding: 0; min-height: 0; }}
QPushButton#WinBtn:hover {{ background: {c['hover']}; }}
QPushButton#WinBtn:pressed {{ background: {c['press']}; }}
QPushButton#WinClose:hover {{ background: #e81123; }}
QPushButton#WinClose:pressed {{ background: #f1707a; }}
QLineEdit#Search {{ background: {c['input']}; border: 1px solid transparent; border-radius: 8px;
    padding: 9px 14px 9px 6px; font-size: 15px; }}
QLineEdit#Search:focus {{ border: 1px solid {c['text3']}; background: {c['bg2']}; }}
QLabel#H1 {{ font-size: 30px; font-weight: 800; }}
QLabel#H2 {{ font-size: 22px; font-weight: 800; }}
QLabel#H3 {{ font-size: 16px; font-weight: 700; }}
QLabel#Muted {{ color: {c['text2']}; }}
QLabel#Small {{ color: {c['text2']}; font-size: 12px; }}
QLabel#Error {{ color: {c['err']}; }}
QLabel#Toast {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['border']};
    border-radius: 10px; padding: 10px 16px; }}
QPushButton {{ background: {c['chip']}; border: none; border-radius: 16px; padding: 7px 16px;
    min-height: 18px; font-weight: 600; }}
QPushButton:hover {{ background: {c['chip_hover']}; }}
QPushButton:pressed {{ background: {c['press']}; }}
QPushButton:disabled {{ color: {c['text3']}; }}
QPushButton#Primary {{ background: {c['chip_on_bg']}; color: {c['chip_on_fg']}; }}
QPushButton#Primary:hover {{ background: {c['text2']}; }}
QPushButton#Primary:disabled {{ background: {c['chip']}; color: {c['text3']}; }}
QPushButton#Accent {{ background: {c['accent']}; color: #ffffff; }}
QPushButton#Accent:hover {{ background: #e0002d; }}
QPushButton#Chip {{ border-radius: 8px; padding: 7px 14px; }}
QPushButton#Chip:checked {{ background: {c['chip_on_bg']}; color: {c['chip_on_fg']}; }}
QPushButton#Round {{ border-radius: 18px; padding: 0; min-width: 36px; max-width: 36px;
    min-height: 36px; max-height: 36px; background: transparent; border: 1px solid {c['border']}; }}
QPushButton#Round:hover {{ background: {c['hover']}; }}
QPushButton#Round:disabled {{ border-color: {c['bg2']}; }}
QPushButton#Icon {{ border-radius: 20px; padding: 0; min-width: 40px; max-width: 40px;
    min-height: 40px; max-height: 40px; background: transparent; }}
QPushButton#Icon:hover {{ background: {c['hover']}; }}
QPushButton#Link {{ background: transparent; padding: 4px 6px; color: {c['text2']}; border-radius: 6px; }}
QPushButton#Link:hover {{ color: {c['text']}; background: {c['hover']}; }}
QCheckBox {{ spacing: 8px; color: {c['text']}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 2px solid {c['text2']};
    background: transparent; }}
QCheckBox::indicator:hover {{ border-color: {c['text']}; }}
QCheckBox::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']}; image: url({img['check']}); }}
QComboBox::drop-down {{ border: none; width: 28px; }}
QComboBox::down-arrow {{ image: url({img['down']}); width: 14px; height: 14px; }}
QSpinBox::up-button, QSpinBox::down-button {{ border: none; background: transparent; width: 24px; }}
QSpinBox::up-arrow {{ image: url({img['up']}); width: 12px; height: 12px; }}
QSpinBox::down-arrow {{ image: url({img['down']}); width: 12px; height: 12px; }}
QFrame#ActionBar {{ background: {c['bg2']}; border-top: 1px solid {c['border']}; }}
QFrame#MiniPlayer {{ background: {c['player']}; border: 1px solid {c['border']}; border-radius: 10px; }}
QFrame#Player {{ background: {c['player']}; border-top: 1px solid {c['border']}; }}
QFrame#Card {{ background: {c['bg2']}; border: 1px solid {c['border']}; border-radius: 12px; }}
QFrame#Sep {{ background: {c['border']}; max-height: 1px; min-height: 1px; }}
QScrollArea, QScrollArea > QWidget > QWidget#ScrollBody {{ background: transparent; border: none; }}
QListView, QTreeWidget {{ background: transparent; border: none; outline: 0; }}
QTreeWidget::item {{ padding: 5px 2px; }}
QTreeWidget::item:selected {{ background: {c['sel']}; color: {c['text']}; }}
QHeaderView::section {{ background: transparent; color: {c['text2']}; border: none;
    border-bottom: 1px solid {c['border']}; padding: 6px 4px; font-weight: 600; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {c['press']}; border-radius: 5px; min-height: 40px; }}
QScrollBar::handle:vertical:hover {{ background: {c['text3']}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {c['press']}; border-radius: 5px; min-width: 40px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QProgressBar {{ background: {c['chip']}; border: none; border-radius: 3px; height: 6px;
    max-height: 6px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {c['accent']}; border-radius: 3px; }}
QSlider::groove:horizontal {{ height: 4px; background: {c['chip_hover']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c['accent']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {c['accent']}; width: 12px; height: 12px; margin: -4px 0;
    border-radius: 6px; }}
QComboBox, QSpinBox, QLineEdit {{ background: {c['input']}; border: 1px solid {c['border']};
    border-radius: 8px; padding: 6px 10px; min-height: 22px; }}
QComboBox QAbstractItemView {{ background: {c['card']}; border: 1px solid {c['border']};
    selection-background-color: {c['hover']}; selection-color: {c['text']}; outline: 0; }}
QMenu {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 8px 22px 8px 14px; border-radius: 6px; }}
QMenu::item:selected {{ background: {c['hover']}; }}
QMenu::separator {{ height: 1px; background: {c['border']}; margin: 4px 8px; }}
QMessageBox {{ background: {c['bg2']}; }}
"""


def app_font() -> QFont:
    f = QFont(ui_font_family(), 10)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f
