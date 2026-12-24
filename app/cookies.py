"""YouTube kukilari: brauzerdan yoki cookies.txt (Netscape formati) faylidan.

Windows'da Chromium asosidagi brauzerlar (Brave, Chrome, Edge, Opera) 2024-yildan beri kukilarni "App-Bound
Encryption" bilan shifrlaydi - yt-dlp ularni ocha olmaydi ("Failed to decrypt with DPAPI"). Shuning uchun
ishonchli yo'l: Firefox yoki brauzer kengaytmasi bilan saqlangan cookies.txt fayli.
"""
from __future__ import annotations

import http.cookiejar
import os
import shutil
import threading

from .paths import cache_dir

FILE_MODE = "file"
CHROMIUM = ("brave", "chrome", "edge", "opera", "chromium", "vivaldi")
# YouTube hisobiga kirilganini bildiruvchi kukilar (bittasi bo'lsa yetarli)
LOGIN_NAMES = {"SAPISID", "__Secure-3PAPISID", "__Secure-3PSID", "__Secure-1PSID", "SID", "LOGIN_INFO"}


def _copies_dir() -> str:
    d = os.path.join(cache_dir(), "cookies")
    os.makedirs(d, exist_ok=True)
    return d


def thread_copy(src: str) -> str:
    """Har oqim uchun cookies.txt nusxasi: yt-dlp yopilishda kukilarni faylga qayta yozadi, parallel yuklashlar
    bitta faylni bir vaqtda yozsa buzilishi mumkin. Asl fayl yangilansa, nusxa ham yangilanadi."""
    dst = os.path.join(_copies_dir(), f"{threading.get_ident()}.txt")
    try:
        if not os.path.isfile(dst) or os.path.getmtime(src) > os.path.getmtime(dst):
            shutil.copyfile(src, dst)
    except OSError:
        return src
    return dst


def drop_copy(path: str | None):
    """Oqim tugadi: nusxasi kerak emas. Qolsa, id'si takrorlangan yangi oqim eski (chiqilgan) hisobni olardi."""
    if path and os.path.dirname(path) == _copies_dir():
        try:
            os.remove(path)
        except OSError:
            pass


def clear_copies():
    shutil.rmtree(os.path.join(cache_dir(), "cookies"), ignore_errors=True)


def _summary(cookies) -> dict:
    yt = [c for c in cookies if (c.domain or "").lstrip(".").endswith("youtube.com")]
    return {"ok": bool(yt), "count": len(yt), "login": any(c.name in LOGIN_NAMES for c in yt), "error": ""}


def load_file(path: str) -> http.cookiejar.MozillaCookieJar:
    jar = http.cookiejar.MozillaCookieJar(path)
    jar.load(ignore_discard=True, ignore_expires=False)
    return jar


def status(browser: str, path: str = "") -> dict:
    """Kukilarni tekshiradi (qiymatlari hech qayerga chiqarilmaydi). Qaytaradi:
    {"ok": YouTube kukilari bormi, "count": soni, "login": hisobga kirilganmi, "error": xato kaliti yoki ''}."""
    if not browser:
        return {"ok": False, "count": 0, "login": False, "error": "none"}
    if browser == FILE_MODE:
        if not path or not os.path.isfile(path):
            return {"ok": False, "count": 0, "login": False, "error": "file_missing"}
        try:
            return _summary(load_file(path))
        except (http.cookiejar.LoadError, OSError, UnicodeDecodeError, ValueError):
            return {"ok": False, "count": 0, "login": False, "error": "file_bad"}
    try:
        from yt_dlp.cookies import extract_cookies_from_browser

        class _Quiet:
            def debug(self, *a, **k): pass
            def info(self, *a, **k): pass
            def warning(self, *a, **k): pass
            def error(self, *a, **k): pass

        return _summary(extract_cookies_from_browser(browser, logger=_Quiet()))
    except Exception as e:  # noqa: BLE001
        text = str(e).lower()
        if "dpapi" in text or "app-bound" in text or "could not copy" in text:
            return {"ok": False, "count": 0, "login": False, "error": "encrypted"}
        if "could not find" in text:
            return {"ok": False, "count": 0, "login": False, "error": "not_installed"}
        return {"ok": False, "count": 0, "login": False, "error": "other"}
