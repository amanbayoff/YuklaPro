"""Yuklashlar tugagach kompyuterni uxlatish yoki o'chirish (sozlama: after_all = none | sleep | shutdown)."""
from __future__ import annotations

import os
import subprocess

from .models import ST_PAUSE, ST_PENDING


def queue_idle(batches) -> bool:
    """Navbatda ishlanadigan ham, to'xtatilgan (⏸) ham element qolmadimi. To'xtatilgan bo'lsa - foydalanuvchi
    keyin davom ettirmoqchi, kompyuterni o'chirmaymiz."""
    for b in batches:
        if not getattr(b, "finished", True):       # qo'shiqlar tayyor, lekin ZIP hali yasalyapti
            return False
        for it in b.items:
            if it.status in ST_PENDING or it.status == ST_PAUSE:
                return False
    return True


def _sleep_windows() -> bool:
    import ctypes
    # SetSuspendState(hibernate=False, force=False, wakeupEventsDisabled=False)
    return bool(ctypes.WinDLL("powrprof").SetSuspendState(False, False, False))


def run(action: str, runner=None) -> bool:
    """Amalni bajaradi. runner (testlar uchun) berilsa - buyruq o'rniga runner(action) chaqiriladi."""
    if action not in ("sleep", "shutdown"):
        return False
    if runner is not None:
        return bool(runner(action))
    if os.name != "nt":
        return False
    try:
        if action == "sleep":
            return _sleep_windows()
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(["shutdown", "/s", "/t", "0"], creationflags=flags)
        return True
    except Exception:
        return False
