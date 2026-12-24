"""Moslashuvchan oyna: hamma o'lchamlar (shrift, belgi, karta, panel kengligi) oyna o'lchamidan olingan bitta
masshtab koeffitsientiga ko'paytiriladi. Aylantirish (scroll) bilan "sig'dirish" yo'q - oyna kattalashsa hammasi
proporsional kattalashadi, kichraysa kichrayadi (MIN_SCALE dan pastga emas, shunda matn o'qiladigan qoladi).

- `px(n)` - asosiy (1.0 masshtabdagi) piksel o'lchamini joriy masshtabga o'tkazadi.
- `compute(w, h)` - oyna o'lchamidan koeffitsient (BASE_W x BASE_H da 1.0), SCALE_STEP qadam bilan
  (har piksel o'zgarishida butun interfeys qayta chizilmasin).
- `set_icon(btn, n)` / `apply_icons(root)` - tugma belgilari: asosiy o'lcham xususiyatda saqlanadi va masshtablanadi.
"""
from __future__ import annotations

from PySide6.QtCore import QSize

BASE_W, BASE_H = 1280, 800          # shu oyna o'lchamida masshtab 1.0 (avvalgi dizayn)
MIN_SCALE, MAX_SCALE = 0.85, 1.8
SCALE_STEP = 0.05
MIN_W, MIN_H = 800, 550             # eng kichik oyna (hamma narsa sig'adi, MIN_SCALE da)

_factor = 1.0


def factor() -> float:
    return _factor


def set_factor(f: float) -> bool:
    """Qaytaradi: o'zgardimi."""
    global _factor
    f = max(MIN_SCALE, min(MAX_SCALE, float(f)))
    if abs(f - _factor) < 1e-6:
        return False
    _factor = f
    return True


def compute(w: int, h: int) -> float:
    f = min(w / BASE_W, h / BASE_H)
    f = round(f / SCALE_STEP) * SCALE_STEP
    return round(max(MIN_SCALE, min(MAX_SCALE, f)), 2)


def px(n: float) -> int:
    return max(1, int(round(n * _factor)))


def fpx(n: float) -> float:
    return n * _factor


_BASE = "_base_icon"


def set_icon(btn, n: int, h: int | None = None):
    """Tugma belgisi o'lchami (asosiy n x h) - masshtab bilan; keyingi masshtab o'zgarishlarida ham saqlanadi."""
    btn.setProperty(_BASE, QSize(n, h if h is not None else n))
    btn.setIconSize(QSize(px(n), px(h if h is not None else n)))


def apply_icons(root):
    """root ichidagi barcha tugmalar belgilari joriy masshtabga (asosiy o'lcham birinchi marta eslab qolinadi)."""
    from PySide6.QtWidgets import QAbstractButton
    for b in root.findChildren(QAbstractButton):
        base = b.property(_BASE)
        if not isinstance(base, QSize):
            base = b.iconSize()
            b.setProperty(_BASE, base)
        want = QSize(px(base.width()), px(base.height()))
        if b.iconSize() != want:
            b.setIconSize(want)


def invalidate(root):
    """Yashirin sahifalarning joylashuv keshlari masshtab o'zgarganda o'zi yangilanmaydi (Qt yashirin vidjetda
    updateGeometry'ni uzatmaydi): minimal o'lchamlar eskirib qolmasin, barcha layoutlar bekor qilinadi."""
    from PySide6.QtWidgets import QWidget
    for w in [root, *root.findChildren(QWidget)]:
        lay = w.layout()
        if lay is not None:
            lay.invalidate()
        w.updateGeometry()
