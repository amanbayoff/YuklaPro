"""Yuklashlar tarixi (lokal JSON). videoId yoki normallashtirilgan kalit bo'yicha tekshiriladi."""
from __future__ import annotations

import json
import os
import stat
import threading
import time

from .paths import data_dir
from .queue_store import atomic_write_json, keep_bad


class History:
    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(data_dir(), "history.json")
        self._lock = threading.RLock()
        self.items: list[dict] = []
        self._files: dict[str, int] = {}     # yo'l -> hajm (papka - 0, fayl yo'q - -1); scan() va add() to'ldiradi
        self._dead: dict[str, float] = {}    # uzilgan disk -> qachongacha qayta so'ralmaydi
        self.load()

    def load(self):
        with self._lock:
            try:
                with open(self.path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                self.items = [x for x in data if isinstance(x, dict) and x.get("video_id")]
            except FileNotFoundError:
                self.items = []
            except (OSError, ValueError, TypeError):
                keep_bad(self.path)
                self.items = []
            self._reindex()

    def _reindex(self):
        self._paths: dict[tuple, list[str]] = {}
        self._owners = {os.path.normcase(x["path"]): x for x in self.items if x.get("path")}
        for x in self.items:
            for k in ("video_id", "key", "base"):
                if x.get(k):
                    self._paths.setdefault((k, x[k]), []).append(x.get("path") or "")

    def save(self):
        with self._lock:
            try:
                atomic_write_json(self.path, self.items)
            except OSError:
                pass

    def _probe(self, path: str) -> int:
        """Diskdan o'qiydi: hajm, papka - 0, yo'q - -1. Uzilgan USB/tarmoq diski sekin javob beradi: shu diskdagi
        qolgan fayllar uchun 5 soniya qayta so'ralmaydi."""
        root = os.path.splitdrive(path)[0] + os.sep
        if time.monotonic() < self._dead.get(root, 0):
            return -1
        try:
            st = os.stat(path)
            return 0 if stat.S_ISDIR(st.st_mode) else st.st_size
        except (OSError, ValueError):
            if not os.path.exists(root):
                self._dead[root] = time.monotonic() + 5
            return -1

    def _find(self, track, *fields) -> list[str]:
        with self._lock:
            return [p for f in fields for p in self._paths.get((f, getattr(track, f, "")), [])]

    def owner(self, path: str) -> dict | None:
        """Shu yo'lga oxirgi yozilgan qo'shiq yozuvi (diskka tegmaydi)."""
        with self._lock:
            return self._owners.get(os.path.normcase(path))

    def is_downloaded(self, track) -> bool:
        """Avval yuklangan va fayli hozir joyida (diskdan tekshiriladi - chizishda chaqirilmasin)."""
        return any(self._probe(p) >= 0 for p in self._find(track, "video_id", "key"))

    def file_state(self, track) -> str:
        """Ro'yxat belgisi uchun, diskka tegmaydi: "" (yuklanmagan) | "ok" | "missing" (fayli yo'q).
        Havoladan yuklangan video (base) biror formatda bo'lsa ham "ok"."""
        paths = self._find(track, "video_id", "key", "base")
        if not paths:
            return ""
        return "ok" if any(self.size(p) >= 0 for p in paths) else "missing"

    def size(self, path: str) -> int:
        """Oxirgi tekshiruvdagi hajm (yo'q fayl - -1, hali tekshirilmagan - 0)."""
        return self._files.get(path, 0)

    def scan(self) -> bool:
        """Hamma yozuvlar fayllarini tekshiradi (fon oqimida chaqiriladi). Qaytaradi: biror narsa o'zgardimi."""
        with self._lock:
            paths = {x.get("path") or "" for x in self.items}
        changed = False
        for p in paths:         # natija darhol yoziladi: shu payt add() yozgan yangi holat eskisi bilan almashmasin
            n = self._probe(p)
            changed |= self.size(p) != n
            self._files[p] = n
        return changed

    def add(self, track, path: str):
        self._files[path] = self._probe(path)
        with self._lock:
            self.items = [x for x in self.items if x["video_id"] != track.video_id]
            self.items.append({
                "video_id": track.video_id, "key": track.key, "title": track.file_title,
                "artist": track.artist_text, "path": path, "time": int(time.time()),
                "base": getattr(track, "base", ""),
            })
            self._reindex()
            self.save()

    def recent(self, n: int = 300) -> list[dict]:
        with self._lock:
            return list(reversed(self.items[-n:]))

    def clear(self):
        with self._lock:
            self.items = []
            self._reindex()
            self.save()
