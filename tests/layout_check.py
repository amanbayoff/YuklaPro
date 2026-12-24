"""Moslashuvchan oyna tekshiruvi (smoke_ui.py va scratch skriptlar uchun): asosiy vidjetlar ko'rinadi, oyna ichida,
bir-birini bosmaydi, sahifada aylantirish paneli yo'q (faqat qo'shiqlar ro'yxati/navbat ichida bo'lishi mumkin)."""
from PySide6.QtCore import QRect
from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel, QLineEdit, QScrollArea, QScrollBar, QWidget


def rect_in(w: QWidget, top: QWidget) -> QRect:
    return QRect(w.mapTo(top, w.rect().topLeft()), w.size())


def allowed_scroll(sb: QScrollBar, page) -> bool:
    """Ruxsat etilgan aylantirish: qo'shiqlar ro'yxati, yuklashlar navbati/tarixi, sozlamalar bo'limi."""
    from ui.track_list import TrackListView
    w = sb.parentWidget()
    while w is not None and w is not page:
        if isinstance(w, TrackListView) or w.objectName() in ("DlQueue", "DlHistory", "DlTree") \
                or w.objectName().startswith("SettingsTab_"):
            return True
        w = w.parentWidget()
    return False


def problems(win, page) -> list[str]:
    """Joriy sahifa va oynaning doimiy qismlari bo'yicha muammolar ro'yxati (bo'sh - hammasi joyida)."""
    out = []
    root = win.centralWidget()
    W = root.rect()
    fixed = {"sidebar": win.side, "topbar": win.topw, "player": win.player, "page": page}
    for name, w in fixed.items():
        if not w.isVisible():
            out.append(f"{name} ko'rinmaydi")
            continue
        r = rect_in(w, root)
        if not W.contains(r):
            out.append(f"{name} oynadan chiqib ketgan: {r} / {W}")
    names = list(fixed)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if fixed[a].isVisible() and fixed[b].isVisible() and \
                    rect_in(fixed[a], root).intersected(rect_in(fixed[b], root)).height() > 1 and \
                    rect_in(fixed[a], root).intersected(rect_in(fixed[b], root)).width() > 1:
                out.append(f"{a} va {b} ustma-ust")
    # sahifa minimal o'lchami joydan katta bo'lsa - nimadir siqilib/kesilib qoladi
    msh = page.minimumSizeHint()
    if msh.height() > page.height() + 1 or msh.width() > page.width() + 1:
        out.append(f"sahifa sig'maydi: min {msh.width()}x{msh.height()} > {page.width()}x{page.height()}")
    for sb in page.findChildren(QScrollBar):
        if sb.isVisible() and sb.maximum() > 0 and not allowed_scroll(sb, page):
            out.append(f"sahifada aylantirish paneli: {sb.parentWidget().metaObject().className()}")
    # o'z ichida aylanadigan bo'lim: eniga sig'ishi shart (gorizontal aylantirish yo'q - kesilib qolardi)
    for sc in page.findChildren(QScrollArea):
        if sc.isVisible() and sc.objectName().startswith("SettingsTab_") and \
                sc.widget().minimumSizeHint().width() > sc.viewport().width():
            out.append(f"{sc.objectName()} eniga sig'maydi: {sc.widget().minimumSizeHint().width()} > {sc.viewport().width()}")
    # ko'rinib turgan boshqaruv elementlari sahifa ichida va nolga siqilmagan
    for w in page.findChildren(QWidget):
        if not isinstance(w, (QAbstractButton, QComboBox, QLineEdit, QLabel)) or not w.isVisible():
            continue
        if w.width() <= 0 or w.height() <= 0:
            continue
        if any(allowed_scroll(sb, page) for sb in [_scroll_of(w)] if sb is not None):
            continue
        r = rect_in(w, page)
        if not page.rect().adjusted(-1, -1, 1, 1).contains(r):
            out.append(f"{w.metaObject().className()} '{_txt(w)}' sahifadan chiqib ketgan: {r}")
        elif w.height() < w.minimumSizeHint().height() - 2 and not isinstance(w, QLabel):
            out.append(f"{w.metaObject().className()} '{_txt(w)}' siqilgan: {w.height()} < "
                       f"{w.minimumSizeHint().height()}")
    for w in win.topw.findChildren(QAbstractButton) + win.player.findChildren(QAbstractButton):
        if w.isVisible() and not rect_in(w, root).intersects(W):
            out.append(f"tugma ko'rinmaydi: {_txt(w)}")
        elif w.isVisible() and not W.contains(rect_in(w, root)):
            out.append(f"tugma kesilgan: {_txt(w)} {rect_in(w, root)}")
    return out


def _scroll_of(w):
    from PySide6.QtWidgets import QAbstractScrollArea
    p = w.parentWidget()
    while p is not None:
        if isinstance(p, QAbstractScrollArea):
            return p.verticalScrollBar()
        p = p.parentWidget()
    return None


def _txt(w) -> str:
    for attr in ("text", "currentText", "toolTip"):
        f = getattr(w, attr, None)
        if f is not None:
            try:
                v = f()
                if v:
                    return str(v)[:30]
            except TypeError:
                pass
    return w.objectName()
