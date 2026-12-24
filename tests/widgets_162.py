"""1.6.2 vidjet testlari: alohida jarayonda (tests/test_162.py ishga tushiradi), chunki boshqa test fayllari
QCoreApplication yaratadi, vidjetlarga esa QApplication kerak."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import report  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_prepare_image_jpeg_under_limit(qapp):
    from PySide6.QtGui import QColor, QImage
    from ui.report_dialog import prepare_image
    img = QImage(3000, 2000, QImage.Format.Format_ARGB32)
    img.fill(QColor(200, 30, 30, 128))
    data = prepare_image(img)
    assert data[:2] == b"\xff\xd8" and len(data) <= report.MAX_IMAGE_BYTES
    assert prepare_image(QImage()) == b""


# ---------------------------------------------------------------- yon panel
class _S(dict):
    def get(self, k, d=None):
        return super().get(k, d)

    def set(self, k, v):
        self[k] = v


def test_sidebar_toggle_and_touchpad(qapp):
    from PySide6.QtWidgets import QHBoxLayout, QWidget
    from ui.sidebar import WHEEL_PX, Sidebar
    root = QWidget()
    root.resize(800, 500)
    lay = QHBoxLayout(root)
    side = QWidget()
    lay.addWidget(side)
    lay.addWidget(QWidget(), 1)
    st = _S(sidebar_open=False)
    sb = Sidebar(side, root, st, 232)
    root.show()
    qapp.processEvents()
    assert not side.isVisible() and sb.edge.isVisible() and sb.edge.height() == root.height()
    sb.toggle()
    assert sb.open and st["sidebar_open"] is True and not sb.edge.isVisible()
    sb.set_open(False, animate=False)
    assert not side.isVisible() and side.width() == 0
    # touchpad: o'ngga surish ochadi (bir necha kichik qadam), vertikal aylantirish ta'sir qilmaydi
    assert not sb.wheel(0, 120, now=1.0)
    assert not sb.wheel(WHEEL_PX / 2, 0, now=1.0)
    assert sb.wheel(WHEEL_PX / 2, 0, now=1.1) and sb.open
    # uzoq tanaffusdan keyingi qadamlar qo'shilmaydi
    assert not sb.wheel(-WHEEL_PX / 2, 0, now=2.0)
    assert not sb.wheel(-WHEEL_PX / 2, 0, now=3.0) and sb.open
    assert sb.wheel(-WHEEL_PX, 0, now=3.1) and not sb.open
    assert sb.edge.isVisible()
    root.close()


# ---------------------------------------------------------------- aylanuvchi belgi
def test_spinner_timer_only_when_visible(qapp):
    from PySide6.QtWidgets import QWidget
    from ui.spinner import Spinner
    w = QWidget()
    s = Spinner(64, 4, w)
    w.show()
    assert not s.spinning
    s.start(42)
    qapp.processEvents()
    assert s.spinning and s.percent == 42
    s.stop()
    assert not s.spinning and not s.timer.isActive()
    w.close()
