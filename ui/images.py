"""Rasmlarni asinxron yuklash va keshlash (QNetworkAccessManager, disk keshi bilan)."""
from __future__ import annotations

import os
import time
from collections import OrderedDict

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkDiskCache, QNetworkReply, QNetworkRequest

from app.paths import cache_dir


class ImageLoader(QObject):
    loaded = Signal(str)

    _inst = None
    RETRY_S = 30      # internet uzilgan paytda ochilmagan rasmlar keyin qayta so'raladi

    @classmethod
    def instance(cls) -> "ImageLoader":
        if cls._inst is None:
            cls._inst = ImageLoader()
        return cls._inst

    def __init__(self):
        super().__init__()
        self.nam = QNetworkAccessManager(self)
        disk = QNetworkDiskCache(self)
        disk.setCacheDirectory(os.path.join(cache_dir(), "img"))
        disk.setMaximumCacheSize(200 * 1024 * 1024)
        self.nam.setCache(disk)
        self.cache: OrderedDict[str, QPixmap] = OrderedDict()
        self.pending: set[str] = set()
        self.failed: dict[str, float] = {}     # ochilmagan rasm -> qachongacha qayta so'ralmaydi
        self.limit = 800
        self.hook = None  # testlar uchun: url -> QPixmap|None

    def get(self, url: str) -> QPixmap | None:
        if not url:
            return None
        pm = self.cache.get(url)
        if pm is not None:
            self.cache.move_to_end(url)
            return pm
        if url in self.pending or time.monotonic() < self.failed.get(url, 0):
            return None
        if self.hook is not None:
            pm = self.hook(url)
            if pm is not None:
                self._store(url, pm)
                return pm
            self.failed[url] = time.monotonic() + self.RETRY_S
            return None
        self.pending.add(url)
        req = QNetworkRequest(QUrl(url))
        req.setAttribute(QNetworkRequest.Attribute.CacheLoadControlAttribute,
                         QNetworkRequest.CacheLoadControl.PreferCache)
        req.setRawHeader(b"User-Agent", b"Mozilla/5.0 (Windows NT 10.0; Win64; x64)")
        reply = self.nam.get(req)
        reply.finished.connect(lambda r=reply, u=url: self._done(r, u))
        return None

    def trim(self):
        """Fonda: xotiradagi rasmlar bo'shatiladi (disk keshi qoladi, kerak bo'lsa tez qayta o'qiladi)."""
        self.cache.clear()
        self.failed.clear()

    def _store(self, url, pm):
        self.cache[url] = pm
        while len(self.cache) > self.limit:
            self.cache.popitem(last=False)

    def _done(self, reply: QNetworkReply, url: str):
        self.pending.discard(url)
        ok = False
        if reply.error() == QNetworkReply.NetworkError.NoError:
            pm = QPixmap()
            if pm.loadFromData(bytes(reply.readAll().data())):
                self._store(url, pm)
                ok = True
        if not ok:
            self.failed[url] = time.monotonic() + self.RETRY_S
        reply.deleteLater()
        if ok:
            self.loaded.emit(url)
