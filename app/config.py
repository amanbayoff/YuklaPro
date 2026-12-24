"""Sozlamalar (JSON, %APPDATA%/YuklaPro/settings.json)."""
from __future__ import annotations

import json
import os
import threading

from .paths import data_dir

SETTINGS_VERSION = 2


def auto_parallel(cpu_count: int | None = None) -> int:
    """Standart parallel yuklashlar soni: mantiqiy yadrolar / 2, 2..6 oralig'ida.
    Yuklash asosan tarmoq (YouTube har oqimni sekinlashtiradi) + bir oqimli MP3 kodlash: har ish ~1 yadro."""
    n = cpu_count if cpu_count is not None else (os.cpu_count() or 4)
    return max(2, min(6, n // 2))


RATE_LIMITS = (0, 512, 1024, 2048, 5120, 10240)  # KB/s

DEFAULTS = {
    "download_dir": "",          # bo'sh bo'lsa: Music/YuklaPro
    "language": "uz",            # uz | ru
    "theme": "system",           # system | dark | light
    "quality": 320,              # kbps
    "parallel": auto_parallel(),
    "settings_version": SETTINGS_VERSION,
    "zip_default": False,
    "numbering_default": False,
    "hide_versions_default": False,
    "translit_filenames": False,  # kirill -> lotin (eski magnitolalar uchun)
    "max_name_len": 100,
    "first_run_done": False,
    "check_ytdlp_on_start": True,  # avtomatik jim tekshirish (har 24 soatda, ilova ochiq bo'lsa ham)
    "ytdlp_last_check": 0.0,
    "check_app_update": True,     # dastur yangilanishini avtomatik tekshirish (har 24 soatda, jim)
    "app_update_last_check": 0.0,
    "auto_resume": True,          # ochilganda tugallanmagan yuklashlar o'zi davom etadi
    "autostart": False,           # Windows bilan birga (kichraytirilgan) ishga tushish
    "normalize": True,            # ovozni tenglash (loudnorm -14 LUFS), faqat audio yuklashlarga
    "rate_limit_kbs": 0,          # umumiy tezlik chegarasi, KB/s (0 = cheklovsiz)
    "on_exists": "auto",          # fayl bor bo'lsa: auto | skip | overwrite | rename
    "after_all": "none",          # navbat tugagach: none | sleep | shutdown (faqat shu seansga, saqlanmaydi)
    "notify": True,               # partiya tugaganda Windows bildirishnomasi (oyna orqada bo'lsa)
    "home_country": "UZ",
    "home_top": 50,
    "volume": 80,
    "dl_sort": "new",             # Yuklashlar sahifasida saralash: new | old | big | small | name
    "cookies_browser": "",        # "", firefox, edge, chrome, brave..., "file" (cookies.txt)
    "yt_login": "",               # "YouTube'ga kirish" natijasi: JSON {browser, name, time} yoki ""
    "cookies_file": "",           # cookies.txt (Netscape formati) yo'li
    "fmt_mode": "video",          # video | audio | original
    "fmt_height": 0,              # 0 = eng yaxshi
    "fmt_container": "mp4",
    "fmt_afmt": "mp3",
    "fmt_kbps": 320,
    "last_track": "",             # mini-pleer: oxirgi qo'shiq, joyi va navbati (JSON)
    "last_seen_version": "",      # "Nima yangi" oynasi shu versiyagacha ko'rsatilgan ("" - 1.6.2 dan oldin)
    "sidebar_open": True,         # yon panel ochiq/yopiq (☰, surish)
    "report_contact": "",         # "Muammo haqida xabar": telefon yoki e-pochta (ixtiyoriy)
    "report_name": "",            # "Muammo haqida xabar": oxirgi yozilgan ism
    "run_in_background": True,    # oyna yopilganda dastur trayda ishlashda davom etadi (musiqa, yuklashlar)
    "bg_hint_shown": False,       # "Dastur fonda ishlayapti" bildirishnomasi bir marta
}


class Settings:
    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(data_dir(), "settings.json")
        self._lock = threading.Lock()
        self._data = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8-sig") as f:  # Notepad BOM qo'shishi mumkin
                stored = json.load(f)
            if isinstance(stored, dict):
                for k, v in stored.items():
                    if k in DEFAULTS and type(v) is type(DEFAULTS[k]):
                        self._data[k] = v
                # 1.0.0 sozlama fayli hamma kalitlarni yozardi: u yerdagi "parallel": 3 eski standart qiymat,
                # foydalanuvchi tanlovi emas -> yangi (kompyuterga mos) standart qo'llanadi
                if "settings_version" not in stored and stored.get("parallel") == 3:
                    self._data["parallel"] = DEFAULTS["parallel"]
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            from .queue_store import keep_bad
            keep_bad(self.path)
        self._data["settings_version"] = SETTINGS_VERSION
        self._data["parallel"] = max(1, min(8, int(self._data["parallel"])))
        if self._data["quality"] not in (128, 192, 256, 320):
            self._data["quality"] = 320
        if self._data["language"] not in ("uz", "ru"):
            self._data["language"] = "uz"
        if self._data["theme"] not in ("system", "dark", "light"):
            self._data["theme"] = "system"
        if self._data["rate_limit_kbs"] not in RATE_LIMITS:
            self._data["rate_limit_kbs"] = 0
        if self._data["on_exists"] not in ("auto", "skip", "overwrite", "rename"):
            self._data["on_exists"] = "auto"
        # kompyuterni o'chirish/uxlatish tanlovi xavfli: keyingi ochilishda o'z-o'zidan qayta yoqilmasin
        self._data["after_all"] = "none"

    def save(self) -> None:
        with self._lock:
            tmp = self.path + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8", errors="replace") as f:    # nomda yarimta emoji bo'lishi mumkin
                    json.dump(self._data, f, ensure_ascii=False, indent=2)
                os.replace(tmp, self.path)
            except OSError:
                pass

    def get(self, key: str):
        return self._data.get(key, DEFAULTS.get(key))

    def set(self, key: str, value) -> None:
        self._data[key] = value
        self.save()
