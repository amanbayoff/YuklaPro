"""Klaviaturadagi media tugmalari (▶︎⏸, ⏭, ⏮): dastur kichraytirilgan yoki orqada bo'lsa ham ishlaydi.

Windows: RegisterHotKey (WM_HOTKEY oynaga keladi, QAbstractNativeEventFilter orqali ushlanadi). Boshqa dastur
(masalan Spotify) tugmani band qilgan bo'lsa ro'yxatdan o'tmaydi - u holda faqat oyna faol bo'lganda (QShortcut)
ishlaydi.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut, QWindow

WM_HOTKEY = 0x0312
VK = {"toggle": 0xB3, "next": 0xB0, "prev": 0xB1}   # VK_MEDIA_PLAY_PAUSE, NEXT_TRACK, PREV_TRACK
_IDS = {0x5950: "toggle", 0x5951: "next", 0x5952: "prev"}
_KEYS = {"toggle": (Qt.Key.Key_MediaTogglePlayPause, Qt.Key.Key_MediaPlay), "next": (Qt.Key.Key_MediaNext,),
         "prev": (Qt.Key.Key_MediaPrevious,)}


class _Filter(QAbstractNativeEventFilter):
    def __init__(self, fire):
        super().__init__()
        self.fire = fire

    def nativeEventFilter(self, event_type, message):
        if event_type in (b"windows_generic_MSG", "windows_generic_MSG"):
            import ctypes.wintypes
            msg = ctypes.wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and int(msg.wParam) in _IDS:
                self.fire(_IDS[int(msg.wParam)])
                return True, 0
        return False, 0


class MediaKeys(QObject):
    pressed = Signal(str)          # "toggle" | "next" | "prev"

    def __init__(self, window):
        super().__init__(window)
        self._filter = _Filter(self._fire)
        self.registered: list[str] = []
        self._hwnd = 0
        for name, keys in _KEYS.items():
            for k in keys:
                sc = QShortcut(QKeySequence(k), window)
                sc.setContext(Qt.ShortcutContext.ApplicationShortcut)
                sc.activated.connect(lambda n=name: self._fire(n))
        if os.name == "nt":
            self._register()

    def _register(self):
        import ctypes
        from PySide6.QtCore import QCoreApplication
        try:
            self._win = QWindow()        # ko'rinmas: asosiy oyna hali yaratilmagan (trayda ochilgan) bo'lsa ham ishlaydi
            self._hwnd = int(self._win.winId())
            user32 = ctypes.windll.user32
            for hid, name in _IDS.items():
                if user32.RegisterHotKey(self._hwnd, hid, 0, VK[name]):
                    self.registered.append(name)
            QCoreApplication.instance().installNativeEventFilter(self._filter)
        except (OSError, AttributeError):
            pass

    def unregister(self):
        if os.name == "nt" and self._hwnd:
            import ctypes
            from PySide6.QtCore import QCoreApplication
            for hid in _IDS:
                ctypes.windll.user32.UnregisterHotKey(self._hwnd, hid)
            QCoreApplication.instance().removeNativeEventFilter(self._filter)
            self._hwnd = 0

    def _fire(self, name: str):
        self.pressed.emit(name)
