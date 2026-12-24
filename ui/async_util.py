"""Fon vazifalari: oyna qotmasligi uchun tarmoq so'rovlari QThreadPool da bajariladi."""
from __future__ import annotations

import traceback

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal

_active: set = set()
_pool = QThreadPool()
_pool.setMaxThreadCount(8)


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(object)
    progress = Signal(object)


class _Task(QRunnable):
    def __init__(self, fn, args, kwargs, with_progress):
        super().__init__()
        self.setAutoDelete(False)
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.with_progress = with_progress
        self.signals = _Signals()

    def run(self):
        try:
            if self.with_progress:
                self.kwargs["progress"] = self.signals.progress.emit
            res = self.fn(*self.args, **self.kwargs)
        except Exception as e:  # noqa: BLE001
            e._tb = traceback.format_exc()
            self.signals.failed.emit(e)
        else:
            self.signals.done.emit(res)


def _owner_alive(cb) -> bool:
    """Qayta chaqiruv o'chirilgan QObject'ning usuli bo'lsa (oyna/vidjet yopilgan) - False."""
    owner = getattr(cb, "__self__", None)
    if isinstance(owner, QObject):
        try:
            import shiboken6
            return shiboken6.isValid(owner)
        except ImportError:  # pragma: no cover
            return True
    return True


def _safe(cb):
    """Fon vazifasi tugaguncha vidjet o'chirilgan bo'lishi mumkin: "Internal C++ object (...) already deleted"
    xatosi yutiladi (jurnalga qisqa yoziladi), boshqa xatolar avvalgidek chiqadi."""
    def wrapper(arg):
        if not _owner_alive(cb):
            return None
        try:
            return cb(arg)
        except RuntimeError as e:
            if "already deleted" not in str(e):
                raise
            try:
                from app.paths import append_log
                append_log(f"async: callback skipped (widget deleted): {e}")
            except Exception:  # noqa: BLE001
                pass
            return None
    return wrapper


def run_async(fn, *args, on_done=None, on_error=None, on_progress=None, priority: int = 0, **kwargs) -> _Task:
    task = _Task(fn, args, kwargs, with_progress=on_progress is not None)
    _active.add(task)

    def _finish(*_):
        _active.discard(task)
        # ulanishlar task'ni (va oynani) abadiy ushlab turmasin; kechikish - fon oqimi emit'dan chiqib bo'lsin
        QTimer.singleShot(1000, task.signals.deleteLater)

    if on_done:
        task.signals.done.connect(_safe(on_done))
    if on_error:
        task.signals.failed.connect(_safe(on_error))
    if on_progress:
        task.signals.progress.connect(_safe(on_progress))
    task.signals.done.connect(_finish)
    task.signals.failed.connect(_finish)
    _pool.start(task, priority)
    return task


def stop_all(ms: int) -> bool:
    """Dastur yopilmoqda: boshlanmagan vazifalar tashlanadi, ishlayotganlarga ms gacha vaqt beriladi."""
    _pool.clear()
    return wait_all(ms)


def wait_all(ms: int = 30000) -> bool:
    return _pool.waitForDone(ms)
