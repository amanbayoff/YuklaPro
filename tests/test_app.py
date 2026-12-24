"""Haqiqiy main.py alohida jarayonda: til almashganda oyna qayta quriladi, trayda ochilish, chiqish tezligi."""
import os
import subprocess
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

HEAD = """
import gc, os, sys, time
sys.path.insert(0, 'tests')
import shiboken6
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from ui.images import ImageLoader
ImageLoader.instance = classmethod(lambda c: c._inst or setattr(c, '_inst', c()) or setattr(c._inst, 'hook', lambda u: None) or c._inst)
from app import ytm
def offline(*a, **k):
    raise ConnectionError('timed out')
ytm.YTM.trending = ytm.YTM.charts = offline
real_exec = QApplication.exec
def windows():
    return [w for w in QApplication.topLevelWidgets() if type(w).__name__ == 'MainWindow' and shiboken6.isValid(w)]
def guard(fn):
    def run():
        try:
            fn()
        except BaseException:
            import traceback
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(3)
    return run
"""


def _run(tmp_path, code, *args, timeout=120, platform="offscreen"):
    env = dict(os.environ, APPDATA=str(tmp_path / "a"), LOCALAPPDATA=str(tmp_path / "l"), QT_QPA_PLATFORM=platform,
               MUSICYUKLA_NO_FIRSTRUN="1", MUSICYUKLA_RUN_KEY=r"Software\YuklaProTest\Run", PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-c", HEAD + code, *args], capture_output=True, text=True, timeout=timeout,
                       encoding="utf-8", errors="replace", cwd=ROOT, env=env)
    return r


def test_language_change_rebuilds_window(tmp_path):
    r = _run(tmp_path, """
from app.models import Track
state = {}
@guard
def step1():
    w = state['old'] = windows()[0]
    from app import downloader
    assert downloader.HISTORY is w.history
    w.player.current, w.player.queue = Track('v1', 'Q', ['A']), []
    w.player._dur = 200
    w.player.pos.setRange(0, 200)
    w.player.pos.setValue(95)
    w.settings_page.cmb_lang.setCurrentIndex(1 - w.settings_page.cmb_lang.currentIndex())
    QTimer.singleShot(2500, step2)
@guard
def step2():
    gc.collect()
    ws = windows()
    assert len(ws) == 1 and ws[0] is not state['old'], ws
    assert not shiboken6.isValid(state['old'])
    assert ws[0].player.current.video_id == 'v1' and ws[0].player._start == 95, ws[0].player._start
    m = ws[0].manager
    m.throttled.emit('x', 2)                 # eski oynaga ulangan signal xato bermasin
    m.history_changed.emit()
    assert ws[0].toast_w.isVisible()
    print('OK', flush=True)
    ws[0]._force_close = True
    ws[0].close()
QApplication.exec = staticmethod(lambda *a: (QTimer.singleShot(300, step1), real_exec())[1])
import main
main.main()
os._exit(0)
""")
    assert "OK" in r.stdout and "Traceback" not in r.stderr, r.stderr[-2500:]


def test_minimized_start_has_media_keys(tmp_path):
    r = _run(tmp_path, """
from ui.main_window import MainWindow
MainWindow.can_background = lambda self: True
@guard
def step():
    w = windows()[0]
    assert not w.isVisible() and w.bg.active and w.mediakeys is not None
    seen = []
    w._media_key, keys = seen.append, w.mediakeys
    keys.pressed.disconnect()
    keys.pressed.connect(seen.append)
    if os.name == 'nt':                      # ko'rinmas oynaga kelgan WM_HOTKEY
        import ctypes
        assert ctypes.windll.user32.IsWindow(ctypes.c_void_p(keys._hwnd))
        ctypes.windll.user32.PostMessageW(ctypes.c_void_p(keys._hwnd), 0x0312, ctypes.c_void_p(0x5950), None)
        end = time.time() + 5
        while not seen and time.time() < end:
            QApplication.processEvents()
        assert seen == ['toggle'], seen
    print('OK', flush=True)
    os._exit(0)
QApplication.exec = staticmethod(lambda *a: (QTimer.singleShot(300, step), real_exec())[1])
sys.argv.append('--minimized')
import main
main.main()
""", platform="windows" if os.name == "nt" else "offscreen")     # offscreen'da haqiqiy HWND yo'q
    assert "OK" in r.stdout, r.stderr[-2500:]


def _alive(pid: int) -> bool:
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


def test_exit_is_fast_and_leaves_nothing(tmp_path):
    """Osilib qolgan tarmoq so'rovi (20 s) chiqishni ushlamaydi, ffmpeg qolmaydi, navbat saqlangan."""
    r = _run(tmp_path, """
import runpy, subprocess
from app.paths import find_tool
from ui.async_util import run_async
@guard
def step():
    w = windows()[0]
    from app.models import Track
    def slow(track, dest, cancel=None, **k):
        from app.downloader import Cancelled
        cancel.wait(30)
        raise Cancelled()
    w.manager._processor = slow
    w.manager.enqueue([Track('v1', 'Q', ['A'])], 'Q', False, False)
    global ff
    ff = subprocess.Popen([find_tool('ffmpeg'), '-loglevel', 'quiet', '-i', '-', '-f', 'null', '-'], stdin=subprocess.PIPE)
    for _ in range(20):                       # 8 tasi ishlaydi, qolgani navbatda
        run_async(time.sleep, 30)
    QTimer.singleShot(300, close)
@guard
def close():
    print('PID', ff.pid, 'T', time.time(), flush=True)
    w = windows()[0]
    w._force_close = True
    w.close()
QApplication.exec = staticmethod(lambda *a: (QTimer.singleShot(300, step), real_exec())[1])
sys.argv[:] = ['main.py']
runpy.run_path('main.py', run_name='__main__')
""")
    now = time.time()
    line = next((x for x in r.stdout.splitlines() if x.startswith("PID")), "")
    assert line and r.returncode == 0, r.stderr[-2500:]
    _, pid, _, start = line.split()
    assert now - float(start) < 10, "chiqish sekin"
    end = time.time() + 5
    while _alive(int(pid)) and time.time() < end:
        time.sleep(0.1)
    assert not _alive(int(pid))
    import json
    with open(tmp_path / "a" / "YuklaPro" / "queue.json", encoding="utf-8") as f:
        items = [i for b in json.load(f)["batches"] for i in b["items"]]
    assert [i["status"] for i in items] == ["wait"]


def test_report_survives_exit_while_sending(tmp_path, monkeypatch):
    from app import report
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("YUKLAPRO_REPORT_TOKEN", "tok")
    seen = []

    def upload(path, body, tok, timeout=20):
        seen.append(sorted(os.path.splitext(f)[1] for f in os.listdir(report.outbox_dir())))
    monkeypatch.setattr(report, "_upload", upload)
    assert report.send("A", "x", False, images=[b"\xff\xd8a"]) == "sent"
    assert seen == [[".jpg", ".txt"]] * 2            # yuborish paytida diskda turibdi
    assert os.listdir(report.outbox_dir()) == []

    def full(*a, **k):
        raise OSError("disk to'la")
    monkeypatch.setattr(report, "_save_outbox", full)
    assert report.send("A", "x", False) == "sent"    # diskka yozilmasa ham yuboriladi
    monkeypatch.setenv("YUKLAPRO_REPORT_TOKEN", "")
    with pytest.raises(OSError):
        report.send("A", "x", False)
