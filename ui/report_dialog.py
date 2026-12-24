""""Muammo haqida xabar" oynasi: ism, muammo matni, Yuborish / error.log bilan yuborish."""
from __future__ import annotations

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLineEdit, QPlainTextEdit, QToolButton,
                               QVBoxLayout)

from app import report
from app.i18n import language, t

from .async_util import run_async
from .scale import px
from .widgets import button, label


MAX_SIDE = 1920


def prepare_image(img: QImage) -> bytes:
    """JPEG, eng katta tomoni MAX_SIDE gacha, hajmi report.MAX_IMAGE_BYTES gacha (sifat/o'lcham kamaytiriladi)."""
    if img.isNull():
        return b""
    if img.hasAlphaChannel():
        img = img.convertToFormat(QImage.Format.Format_RGB32)
    side = MAX_SIDE
    for _ in range(6):
        im = img
        if max(im.width(), im.height()) > side:
            im = im.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        for q in (85, 70, 55):
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            im.save(buf, "JPG", q)
            buf.close()
            if ba.size() <= report.MAX_IMAGE_BYTES:
                return bytes(ba.data())
        side = int(side * 0.75)
    return bytes(ba.data())


class ReportDialog(QDialog):
    def __init__(self, parent=None, settings=None, toast=None):
        super().__init__(parent)
        self.settings = settings
        self.toast = toast
        self.setWindowTitle(t("report_title"))
        self.setMinimumWidth(px(520))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(px(22), px(20), px(22), px(18))
        lay.setSpacing(px(8))
        lay.addWidget(label(t("report_title"), "H2"))
        lay.addWidget(label(t("report_hint"), "Muted", wrap=True))
        lay.addWidget(label(t("report_name")))
        self.name = QLineEdit()
        self.name.setMaxLength(report.MAX_NAME)
        saved = (settings.get("report_name") if settings is not None else "") or ""
        self.name.setText(saved or report.computer_name())
        self.name.setPlaceholderText(report.computer_name())
        lay.addWidget(self.name)
        lay.addWidget(label(t("report_text")))
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(t("report_text_ph"))
        self.text.setMinimumHeight(px(80))
        lay.addWidget(self.text, 1)
        # ixtiyoriy: rasmlar (skrinshot) va aloqa
        self.images: list[bytes] = []
        img_row = QHBoxLayout()
        img_row.setSpacing(8)
        self.btn_img = button(t("report_add_image"), None, "folder")
        self.btn_shot = button(t("report_screenshot"), None, "fullscreen")
        self.btn_img.clicked.connect(self.choose_images)
        self.btn_shot.clicked.connect(self.take_screenshot)
        img_row.addWidget(self.btn_img)
        img_row.addWidget(self.btn_shot)
        img_row.addStretch(1)
        lay.addLayout(img_row)
        self.thumbs = QHBoxLayout()        # qo'shilgan rasmlar (bosilsa olib tashlanadi)
        self.thumbs.setSpacing(6)
        thumbs_row = QHBoxLayout()
        thumbs_row.addLayout(self.thumbs)
        thumbs_row.addStretch(1)
        lay.addLayout(thumbs_row)
        lay.addWidget(label(t("report_contact")))
        self.contact = QLineEdit()
        self.contact.setMaxLength(report.MAX_CONTACT)
        self.contact.setPlaceholderText(t("report_contact_ph"))
        if settings is not None:
            self.contact.setText(settings.get("report_contact") or "")
        lay.addWidget(self.contact)
        self.status = label("", "Small", wrap=True)
        lay.addWidget(self.status)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_cancel = button(t("cancel"))
        self.btn_log = button(t("report_send_log"), None, "folder")
        self.btn_log.setToolTip(t("report_send_log_tip"))
        self.btn_send = button(t("report_send"), "Primary", "report")
        self.btn_send.setDefault(True)      # maydonda Enter - yuborish (aks holda birinchi tugma: rasm tanlash)
        row.addWidget(self.btn_cancel)
        row.addStretch(1)
        row.addWidget(self.btn_log)
        row.addWidget(self.btn_send)
        lay.addLayout(row)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_send.clicked.connect(lambda: self.submit(False))
        self.btn_log.clicked.connect(lambda: self.submit(True))
        self.btn_log.setEnabled(report.has_log())
        if not report.has_log():
            self.btn_log.setToolTip(t("log_empty"))
        self.result_state = ""
        self.finished.connect(self._closed)
        self.resize(px(540), px(600))

    def submit(self, with_log: bool):
        text = self.text.toPlainText().strip()
        if not with_log and not text:
            self.status.setText(t("report_need_text"))
            return
        if with_log and not self.name.text().strip():
            self.name.setText(report.computer_name())
        wait = report.can_send_now()
        if wait:
            self.status.setText(t("report_wait", n=wait))
            return
        contact = self.contact.text().strip()
        if not report.valid_contact(contact):
            self.status.setText(t("report_bad_contact"))
            return
        name = self.name.text().strip() or report.computer_name()
        if self.settings is not None:
            self.settings.set("report_name", name)
            self.settings.set("report_contact", contact)
        self._busy(True)
        self.status.setText(t("report_sending"))
        run_async(report.send, name, text, with_log, language(), contact, list(self.images),
                  on_done=self._done, on_error=lambda e: self._done("queued"))

    # ---------------------------------------------------------------- rasmlar
    def add_image(self, img: QImage) -> bool:
        if len(self.images) >= report.MAX_IMAGES:
            self.status.setText(t("report_max_images", n=report.MAX_IMAGES))
            return False
        data = prepare_image(img)
        if not data:
            self.status.setText(t("report_bad_image"))
            return False
        self.images.append(data)
        self._refresh_thumbs()
        return True

    def choose_images(self):
        files, _ = QFileDialog.getOpenFileNames(self, t("report_add_image"), "",
                                                "Images (*.png *.jpg *.jpeg *.bmp *.webp *.gif)")
        for f in files:
            if not self.add_image(QImage(f)):
                break

    def take_screenshot(self):
        """Dastur oynasi rasmi (shu oyna emas): xato ko'rinib turgan holat."""
        win = self.parent()
        if win is not None:
            self.add_image(win.grab().toImage())

    def remove_image(self, i: int):
        if 0 <= i < len(self.images):
            del self.images[i]
            self._refresh_thumbs()

    def _refresh_thumbs(self):
        while self.thumbs.count():
            w = self.thumbs.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        for i, data in enumerate(self.images):
            pm = QPixmap()
            pm.loadFromData(data)
            b = QToolButton()
            b.setIcon(pm.scaled(96, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            b.setIconSize(QSize(48, 32))
            b.setToolTip(t("report_remove_image"))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=i: self.remove_image(k))
            self.thumbs.addWidget(b)
            b.show()
        full = len(self.images) >= report.MAX_IMAGES
        self.btn_img.setEnabled(not full)
        self.btn_shot.setEnabled(not full)
        self.layout().activate()            # kichik rasmlar darhol joylashsin (tugmalar matn ustiga chiqmasin)
        if self.height() < self.sizeHint().height():
            self.resize(self.width(), self.sizeHint().height())

    def _busy(self, on: bool):
        for b in (self.btn_send, self.btn_log, self.btn_cancel):
            b.setEnabled(not on)
        if not on:
            self.btn_log.setEnabled(report.has_log())

    def _closed(self, _r):
        if self.btn_cancel.isEnabled():      # yuborilayotgan paytda (Esc) - _done dagi accept() dan keyin
            self.deleteLater()

    def _done(self, state):
        self.result_state = state
        self._busy(False)
        msg = t("report_sent") if state == "sent" else t("report_queued")
        if self.toast:
            self.toast(msg)
        self.accept()
