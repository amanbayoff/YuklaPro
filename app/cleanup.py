"""Sozlamalar -> "Tozalash": dastur yig'ib qoldirgan keraksiz fayllar (kesh, tashlab ketilgan chala yuklashlar,
eski yangilanish fayllari, %TEMP% qoldiqlari). Yuklangan fayllar, sozlamalar, tarix, kukilar va navbatdagi
elementlarning chala fayllari hech qachon o'chirilmaydi."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from dataclasses import dataclass, field

from .paths import APP_NAME, APP_VERSION, cache_dir, partial_dir, web_cache_dir, web_dir

KEYS = ("cache", "partial", "update", "temp")
# kesh ichida qoldiriladiganlar: mavzu strelkalari (ishlab turgan QSS ularga ishora qiladi), kukilar nusxalari
_CACHE_KEEP = ("cookies",)
_CACHE_KEEP_PREFIX = ("qss_",)


@dataclass
class Spot:
    key: str
    path: str                                          # foydalanuvchiga ko'rsatiladigan papka
    entries: list[str] = field(default_factory=list)   # o'chiriladigan fayl/papkalar
    size: int = 0


def _size(p: str) -> int:
    try:
        if os.path.isfile(p) or os.path.islink(p):
            return os.path.getsize(p)
    except OSError:
        return 0
    total = 0
    for dp, _ds, fs in os.walk(p):
        for f in fs:
            try:
                total += os.path.getsize(os.path.join(dp, f))
            except OSError:
                pass
    return total


def _list(folder: str) -> list[str]:
    try:
        return sorted(os.listdir(folder))
    except OSError:
        return []


def update_root() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, APP_NAME, "update")


def _is_our_mei(p: str) -> bool:
    """PyInstaller (portable) ochgan papka: bizning ma'lumot papkalarimiz bor."""
    return os.path.isdir(os.path.join(p, "ytmusicapi")) and os.path.isdir(os.path.join(p, "yt_dlp_ejs"))


def _temp_entries(tmp: str) -> list[str]:
    own = os.path.normcase(os.path.abspath(getattr(sys, "_MEIPASS", "") or "")) if getattr(sys, "frozen", False) else ""
    out = []
    for n in _list(tmp):
        p = os.path.join(tmp, n)
        if not os.path.isdir(p):
            continue
        if n.startswith("yp_ff_"):                         # Firefox kukilari nusxasi (browser_login)
            out.append(p)
        elif n.startswith("_MEI") and os.path.normcase(os.path.abspath(p)) != own and _is_our_mei(p):
            out.append(p)                                   # portable .exe yiqilganda qolgan ~400 MB
    return out


def scan(keep_uids: set[str] | None = None, busy: bool = False) -> list[Spot]:
    """Qaysi papkada nima o'chirilishi mumkinligi va hajmi. keep_uids - navbatdagi elementlar (chala fayllari
    saqlanadi), busy - yuklash ketyapti (keshdagi ish papkalariga tegilmaydi)."""
    keep_uids = keep_uids or set()
    spots = []

    c = cache_dir()
    ents = []
    for n in _list(c):
        if n in _CACHE_KEEP or n.startswith(_CACHE_KEEP_PREFIX) or (busy and n == "work"):
            continue
        ents.append(os.path.join(c, n))
    spots.append(Spot("cache", c, ents))

    pdir = partial_dir()
    spots.append(Spot("partial", pdir, [os.path.join(pdir, n) for n in _list(pdir) if n not in keep_uids]))

    from .selfupdate import ver_tuple
    udir = update_root()
    spots.append(Spot("update", udir, [os.path.join(udir, n) for n in _list(udir)
                                       if not (os.path.isdir(os.path.join(udir, n))
                                               and ver_tuple(n) > ver_tuple(APP_VERSION))]))

    tmp = tempfile.gettempdir()
    spots.append(Spot("temp", tmp, _temp_entries(tmp)))

    for s in spots:
        s.size = sum(_size(p) for p in s.entries)
    return spots


def _remove(p: str) -> str:
    """O'chiradi; qaytaradi: qoldiq tekshiriladigan yo'l."""
    if os.path.isdir(p) and not os.path.islink(p):
        if os.name == "nt" and os.path.basename(p).startswith("_MEI"):
            # boshqa ishlab turgan nusxaning papkasi bo'lsa, Windows uni qayta nomlashga yo'l qo'ymaydi
            moved = p + "~del"
            try:
                os.rename(p, moved)
            except OSError:
                return p
            p = moved
        shutil.rmtree(p, ignore_errors=True)
    else:
        try:
            os.remove(p)
        except OSError:
            pass
    return p


def clean(spot: Spot) -> int:
    """Spot ichidagi narsalarni o'chiradi. Qaytaradi: bo'shatilgan bayt (band fayllar qoladi)."""
    freed = 0
    for p in spot.entries:
        before = _size(p)
        left = _remove(p)
        freed += before - (_size(left) if os.path.exists(left) else 0)
    return freed


def drop_old_browser() -> None:
    """1.8.x dagi ichki brauzer (Chromium) profili va keshi - endi kerak emas (yuzlab MB). Band fayllar keyingi
    ochilishda o'chadi. Papka havola (symlink/junction) orqali boshqa joyga chiqsa, tegilmaydi."""
    for p in (web_dir(), web_cache_dir()):
        parent, name = os.path.split(p)
        if os.path.basename(parent) == APP_NAME and os.path.realpath(p) == os.path.join(os.path.realpath(parent), name):
            shutil.rmtree(p, ignore_errors=True)
