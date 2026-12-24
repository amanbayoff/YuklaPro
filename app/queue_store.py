"""Yuklash navbatini diskda saqlash: %APPDATA%\\YuklaPro\\queue.json.

Atomik yozish: avval vaqtinchalik faylga (flush + fsync), keyin os.replace. Shuning uchun dastur
majburan o'chirilsa yoki kompyuter o'chsa ham fayl yo eski, yo yangi to'liq holatda qoladi.
"""
from __future__ import annotations

import contextlib
import dataclasses
import json
import os
import shutil
import threading
import time

from .models import ST_NET, ST_PAUSE, ST_PENDING, ST_RUN, ST_WAIT, Track
from .paths import data_dir, partial_dir

VERSION = 1
PARTIAL_MAX_AGE = 7 * 24 * 3600

# Track/Media dan saqlanadigan maydonlar (hisoblanadigan va holat maydonlari emas)
_SKIP_FIELDS = {"clean", "version", "version_text", "key", "checked", "downloaded", "status", "progress", "error"}


def queue_path() -> str:
    return os.path.join(data_dir(), "queue.json")


def atomic_write_json(path: str, data) -> None:
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8", errors="replace") as f:     # nomda yarimta emoji bo'lishi mumkin
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except OSError:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise


def keep_bad(path: str) -> None:
    """O'qib bo'lmagan fayl ustiga yangisi yozilishidan oldin nusxasi qoladi (<nom>.bad)."""
    with contextlib.suppress(OSError):
        shutil.copy2(path, path + ".bad")


def track_to_dict(tr: Track) -> dict:
    kind = type(tr).__name__
    data = {f.name: getattr(tr, f.name) for f in dataclasses.fields(tr)
            if f.init and f.name not in _SKIP_FIELDS}
    return {"type": kind, "data": data}


def track_from_dict(d: dict) -> Track:
    if d.get("type") == "Media":
        from .media import Media
        cls = Media
    else:
        cls = Track
    names = {f.name for f in dataclasses.fields(cls) if f.init}
    data = {k: v for k, v in (d.get("data") or {}).items() if k in names}
    return cls(**data)


_BATCH_FIELDS = ("id", "name", "zip", "numbering", "force", "out_dir", "kbps", "translit", "max_len",
                 "parallel", "created", "zip_path", "target_dir", "staging", "normalize")


def batch_to_dict(b) -> dict:
    d = {k: getattr(b, k) for k in _BATCH_FIELDS}
    items = []
    for it in b.items:
        st = it.status
        if st in (ST_RUN, ST_NET):  # ishlayotgani to'xtagan bo'lsa ham keyingi safar davom etadi
            st = ST_WAIT
        items.append({"uid": it.uid, "status": st, "live": it.status, "progress": round(it.progress, 3),
                      "number": it.number, "path": it.path, "size": int(getattr(it, "size", 0) or 0),
                      "message": it.message if st not in (ST_WAIT,) else "",
                      "track": track_to_dict(it.track)})
    d["items"] = items
    return d


def is_open(b) -> bool:
    """Partiyada hali ishlanadigan yoki to'xtatilgan element (yoki yasalmagan ZIP) bormi - saqlashga arziydimi."""
    return b.unzipped or any(it.status in ST_PENDING or it.status == ST_PAUSE for it in b.items)


class QueueStore:
    """Navbatni fonda, tez-tez, lekin kamida 0.3 s oraliqda yozadi; flush() darhol yozadi."""

    def __init__(self, path: str | None = None, snapshot=None):
        self.path = path or queue_path()
        self._snapshot = snapshot          # () -> list[Batch]
        self._lock = threading.Lock()
        self._dirty = threading.Event()
        self._stop = False
        self._thread = threading.Thread(target=self._loop, daemon=True, name="queue-store")
        self._thread.start()

    def mark_dirty(self):
        self._dirty.set()

    def _loop(self):
        while not self._stop:
            self._dirty.wait()
            time.sleep(0.3)
            self._dirty.clear()
            try:
                self.flush()
            except OSError:
                pass

    def flush(self):
        if self._snapshot is None:
            return
        with self._lock:
            batches = [batch_to_dict(b) for b in self._snapshot() if is_open(b)]
            atomic_write_json(self.path, {"version": VERSION, "saved": time.time(), "batches": batches})

    def load(self) -> list[dict]:
        try:
            with open(self.path, encoding="utf-8-sig") as f:
                data = json.load(f)
        except FileNotFoundError:
            return []
        except (OSError, ValueError):
            keep_bad(self.path)
            return []
        if not isinstance(data, dict) or not isinstance(data.get("batches"), list):
            return []
        return [b for b in data["batches"] if isinstance(b, dict)]


def cleanup_partials(max_age: float = PARTIAL_MAX_AGE, now: float | None = None) -> int:
    """max_age dan eski chala yuklash papkalarini o'chiradi (eng yangi fayl vaqti bo'yicha). Qaytaradi: soni."""
    root = partial_dir()
    now = now or time.time()
    removed = 0
    for name in os.listdir(root):
        p = os.path.join(root, name)
        if not os.path.isdir(p):
            continue
        newest = os.path.getmtime(p)
        for dp, _, fs in os.walk(p):
            for f in fs:
                try:
                    newest = max(newest, os.path.getmtime(os.path.join(dp, f)))
                except OSError:
                    pass
        if now - newest > max_age:
            shutil.rmtree(p, ignore_errors=True)
            removed += 1
    return removed


def item_workdir(uid: str) -> str:
    return os.path.join(partial_dir(), uid)

