"""O'z ramkamiz: Windows tizim sarlavhasi o'rniga ilova uslubidagi tugmalar, sudrash va chetdan o'lcham o'zgartirish.

Oynani siljitish/o'lchamini o'zgartirish Qt'ning startSystemMove/startSystemResize orqali tizimga topshiriladi:
Windows'da ekran chetiga yopishtirish (Snap) va animatsiyalar ishlayveradi.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from app.i18n import t

from . import icons
from .scale import px
from .theme import C

GRIP = 6  # chetdagi o'lcham o'zgartirish zonasi (px)


def frameless_flags() -> Qt.WindowType:
    # Min/Max belgilar qoldiriladi: Windows panelidagi bosish oynani yig'adi/yoyadi, Win+Arrow ishlaydi
    return (Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinMaxButtonsHint)


def toggle_maximized(win: QWidget):
    if win.isMaximized():
        win.showNormal()
    else:
        win.showMaximized()


def start_move(w: QWidget) -> bool:
    h = w.window().windowHandle()
    return bool(h and h.startSystemMove())


class DragArea(QWidget):
    """Bo'sh joyidan oynani sudrab bo'ladigan panel (sarlavha o'rnida); ikki marta bosish - yoyish/tiklash."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and start_move(self):
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            toggle_maximized(self.window())
            e.accept()
            return
        super().mouseDoubleClickEvent(e)


class WinButton(QPushButton):
    def __init__(self, icon_name: str, tooltip: str, close: bool = False):
        super().__init__()
        self.setObjectName("WinClose" if close else "WinBtn")
        self.setProperty("win_icon", icon_name)
        self.setToolTip(tooltip)
        self.setFixedSize(46, 34)
        self.setIconSize(QSize(18, 18))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._close = close
        self._hover = False
        self.refresh()

    def set_icon_name(self, name: str):
        self.setProperty("win_icon", name)
        self.refresh()

    def refresh(self):
        col = "#ffffff" if (self._close and self._hover) else C["text"]
        self.setIcon(icons.icon(self.property("win_icon"), col, 18))

    def enterEvent(self, e):
        self._hover = True
        self.refresh()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.refresh()
        super().leaveEvent(e)


class WindowButtons(QWidget):
    """Mini-pleer / yig'ish / yoyish-tiklash / yopish."""

    def __init__(self, win: QWidget, parent=None):
        super().__init__(parent)
        self.win = win
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.btn_mini = WinButton("mini", t("mini_open"))    # MainWindow ulaydi; ijro yo'q bo'lsa yashirin
        self.btn_mini.hide()
        self.btn_min = WinButton("win_min", t("win_min"))
        self.btn_max = WinButton("win_max", t("win_max"))
        self.btn_close = WinButton("win_close", t("close"), close=True)
        for b in (self.btn_mini, self.btn_min, self.btn_max, self.btn_close):
            lay.addWidget(b)
        self.btn_min.clicked.connect(win.showMinimized)
        self.btn_max.clicked.connect(lambda: toggle_maximized(win))
        self.btn_close.clicked.connect(win.close)

    def apply_scale(self):
        for b in (self.btn_mini, self.btn_min, self.btn_max, self.btn_close):
            b.setFixedSize(px(46), px(33))

    def sync(self):
        maxed = self.win.isMaximized()
        self.btn_max.set_icon_name("win_restore" if maxed else "win_max")
        self.btn_max.setToolTip(t("win_restore") if maxed else t("win_max"))

    def refresh(self):
        for b in (self.btn_mini, self.btn_min, self.btn_max, self.btn_close):
            b.refresh()


class _Grip(QWidget):
    def __init__(self, win: QWidget, edges: Qt.Edge, cursor: Qt.CursorShape):
        super().__init__(win)
        self.edges = edges
        self.setCursor(cursor)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

    def mousePressEvent(self, e):
        h = self.window().windowHandle()
        if e.button() == Qt.MouseButton.LeftButton and h and h.startSystemResize(self.edges):
            e.accept()
            return
        super().mousePressEvent(e)


class ResizeGrips:
    """Ramkasiz oynaning chetlari va burchaklarida ko'rinmas tutqichlar."""

    def __init__(self, win: QWidget):
        E, Cu = Qt.Edge, Qt.CursorShape
        self.win = win
        self.grips = {
            "l": _Grip(win, E.LeftEdge, Cu.SizeHorCursor),
            "r": _Grip(win, E.RightEdge, Cu.SizeHorCursor),
            "t": _Grip(win, E.TopEdge, Cu.SizeVerCursor),
            "b": _Grip(win, E.BottomEdge, Cu.SizeVerCursor),
            "tl": _Grip(win, E.TopEdge | E.LeftEdge, Cu.SizeFDiagCursor),
            "br": _Grip(win, E.BottomEdge | E.RightEdge, Cu.SizeFDiagCursor),
            "tr": _Grip(win, E.TopEdge | E.RightEdge, Cu.SizeBDiagCursor),
            "bl": _Grip(win, E.BottomEdge | E.LeftEdge, Cu.SizeBDiagCursor),
        }

    def update(self):
        w, h, g = self.win.width(), self.win.height(), GRIP
        free = not (self.win.isMaximized() or self.win.isFullScreen())
        geo = {"l": (0, g, g, h - 2 * g), "r": (w - g, g, g, h - 2 * g), "t": (g, 0, w - 2 * g, g),
               "b": (g, h - g, w - 2 * g, g), "tl": (0, 0, g, g), "tr": (w - g, 0, g, g),
               "bl": (0, h - g, g, g), "br": (w - g, h - g, g, g)}
        for k, grip in self.grips.items():
            grip.setGeometry(*geo[k])
            grip.setVisible(free)
            grip.raise_()


def round_corners(win: QWidget):
    """Windows 11: ramkasiz oynaga ham tizimning yumaloq burchaklari (eski Windows'da hech narsa qilmaydi)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        pref = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(int(win.winId()), 33, ctypes.byref(pref), ctypes.sizeof(pref))
    except Exception:  # noqa: BLE001 - faqat bezak
        pass
