"""Haqiqiy YuklaPro (main.main) ni ishga tushirib, haqiqiy tugmalarni bosadi.

Foydalanish: app_driver.py <amal> [--resume ...]
  pause_close:<p>   - birinchi element progress >= p bo'lganda uning ⏸ tugmasini bosadi, to'xtagach oynani yopadi
  resume_click      - 3 s dan keyin to'xtatilgan elementlarning ▶ tugmasini bosadi, hammasi tugagach yopadi
  restart_at:<p>    - progress >= p bo'lganda yt-dlp yangilangan holatini beradi va "Qayta ishga tushirish" ni bosadi
  close_done:<n>    - n ta element tugagach oynani (foydalanuvchi "Ha" degandek) yopadi
"""
import json
import os
import sys
import time

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, PROJ)
action = sys.argv[1]
LOG = os.path.join(os.environ["APPDATA"], "driver_log.jsonl")
sys.argv = [os.path.join(PROJ, "main.py")] + [a for a in sys.argv[2:]]

import main  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

orig = QApplication.exec
st = {"t0": time.time(), "phase": 0}


def log(**kw):
    kw["t"] = round(time.time() - st["t0"], 2)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(kw, ensure_ascii=False) + "\n")


def win():
    ws = [w for w in QApplication.instance().topLevelWidgets() if type(w).__name__ == "MainWindow" and w.isVisible()]
    return ws[0] if ws else None


def close(w):
    log(event="close")
    w._force_close = True  # foydalanuvchi "Ha (keyin davom etadi)" degandek
    w.close()


def tick():
    w = win()
    if w is None:
        return
    m = w.manager
    items = [(b, it) for b in m.batches for it in b.items]
    if not items:
        return
    name, _, arg = action.partition(":")
    b, it = items[0]
    if name == "pause_close":
        if st["phase"] == 0 and it.status == "run" and it.progress >= float(arg):
            card = w.downloads.cards[b.id]
            btn = card.toggles[it.track.video_id]
            log(event="click_pause", progress=it.progress, accessible=btn.accessibleName())
            btn.click()
            st["phase"] = 1
        elif st["phase"] == 1 and it.status == "pause":
            log(event="paused")
            st["phase"] = 2
            close(w)
    elif name == "resume_click":
        if st["phase"] == 0 and time.time() - st["t0"] > 3:
            log(event="before_resume", statuses=[x.status for _, x in items])
            for bb, x in items:
                if x.status == "pause":
                    w.downloads.cards[bb.id].toggles[x.track.video_id].click()
            log(event="clicked_resume")
            st["phase"] = 1
        elif st["phase"] == 1 and all(x.status == "done" for _, x in items):
            log(event="all_done", paths=[x.path for _, x in items])
            st["phase"] = 2
            close(w)
    elif name == "restart_at":
        if st["phase"] == 0 and it.status == "run" and it.progress >= float(arg):
            log(event="restart_click", progress=it.progress, statuses=[x.status for _, x in items])
            w.ytdlp_updated("2099.01.01")
            st["phase"] = 1
            w.update_bar.btn_restart.click()
    elif name == "close_done":
        done = sum(1 for _, x in items if x.status == "done")
        if st["phase"] == 0 and done >= int(arg):
            log(event="close_after_done", done=done, statuses=[x.status for _, x in items])
            st["phase"] = 1
            close(w)


def patched(*_):
    t = QTimer()
    t.timeout.connect(tick)
    t.start(100)
    st["timer"] = t
    return orig()


QApplication.exec = staticmethod(patched)
rc = main.main()
import faulthandler
_fh = open(os.path.join(os.environ['APPDATA'], 'exit_stacks.txt'), 'w')
faulthandler.dump_traceback_later(8, exit=True, file=_fh)
log(event='main_returned', rc=rc)
sys.exit(rc)
