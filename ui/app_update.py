"""Dastur yangilanishi holati (oyna qayta qurilsa ham saqlanadi): tekshirish -> yuklash -> tayyor.
Fayllar dastur yopilayotganda almashtiriladi (main.py -> selfupdate.finish)."""
from __future__ import annotations

import sys
import time

from PySide6.QtCore import QObject, Signal

from app import selfupdate
from app.errors import friendly
from app.i18n import t
from app.paths import APP_VERSION

from .async_util import run_async

IDLE, CHECKING, LATEST, AVAILABLE, DOWNLOADING, READY, ERROR, APPLY_FAILED = (
    "idle", "checking", "latest", "available", "downloading", "ready", "error", "apply_failed")


class AppUpdate(QObject):
    changed = Signal()

    def __init__(self, settings, supported: bool | None = None, fetch=None, stage=None, plan_args=None):
        super().__init__()
        self.settings = settings
        self.supported = bool(getattr(sys, "frozen", False)) if supported is None else supported
        self._fetch = fetch or selfupdate.fetch_info
        self._stage = stage or selfupdate.stage
        # (o'rnatilgan papka, portable?) - testda almashtiriladi
        self._plan_args = plan_args or (lambda: (selfupdate.install_dir(), selfupdate.is_portable()))
        self.state = IDLE
        self.plan: selfupdate.Plan | None = None
        self.staged = ""
        self.progress = 0
        self.error = ""
        self.silent = False
        # oldingi yangilanish qo'llanmagan (fayl band edi): tayyor fayllar turibdi - "Qayta urinish"
        failed = selfupdate.read_failed() if self.supported else None
        if failed:
            self.staged, self.error = failed
            self.state = APPLY_FAILED

    # ------------------------------------------------------------ amallar
    def check(self, silent: bool = False):
        if not self.supported or self.state in (CHECKING, DOWNLOADING, READY, APPLY_FAILED):
            return
        self.silent = silent
        self._set(CHECKING)

        def work():
            root, portable = self._plan_args()
            return selfupdate.make_plan(self._fetch(), root, portable)

        run_async(work, on_done=self._checked, on_error=self._failed)

    def _checked(self, plan):
        self.settings.set("app_update_last_check", time.time())
        self.plan = plan
        self._set(AVAILABLE if plan else LATEST)

    def _failed(self, e):
        self.error = friendly(e)
        self._set(IDLE if self.silent and self.state == CHECKING else ERROR)

    def download(self):
        if self.state != AVAILABLE or not self.plan:
            return
        self.silent = False
        self.progress = 0
        self._set(DOWNLOADING)
        root, _portable = self._plan_args()
        run_async(self._stage, self.plan, root, on_done=self._staged, on_error=self._failed,
                  on_progress=self._progress)

    def _progress(self, p):
        self.progress = int(p)
        self.changed.emit()

    def _staged(self, sdir):
        self.staged = sdir
        self._set(READY)

    def due(self) -> bool:
        """Avtomatik tekshirish vaqti keldimi (har 24 soatda)."""
        return (self.supported and bool(self.settings.get("check_app_update"))
                and self.state in (IDLE, LATEST, ERROR)
                and time.time() - float(self.settings.get("app_update_last_check") or 0) >= 24 * 3600)

    def _set(self, state):
        self.state = state
        self.changed.emit()

    # ------------------------------------------------------------ matnlar
    def size_text(self) -> str:
        if not self.plan:
            return ""
        size = t("size_mb", n=f"{self.plan.size / 1e6:.1f}")
        return size if self.plan.mode == "delta" else t("app_full", size=size)

    def text(self) -> str:
        if not self.supported:
            return t("app_dev")
        if self.state == CHECKING:
            return t("app_checking")
        if self.state == LATEST:
            return t("app_latest", v=APP_VERSION)
        if self.state == AVAILABLE:
            return t("app_available", v=self.plan.version, size=self.size_text())
        if self.state == DOWNLOADING:
            return t("app_downloading", p=self.progress)
        if self.state == READY:
            return t("app_ready", v=self.plan.version)
        if self.state == ERROR:
            return t("app_fail", e=self.error)
        if self.state == APPLY_FAILED:
            return t("app_apply_fail")
        return ""
