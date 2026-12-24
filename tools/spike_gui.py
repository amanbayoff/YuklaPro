"""Vaqtinchalik (relizdan oldin o'chiriladi): haqiqiy dastur (main.main) Windows'da, haqiqiy YouTube va virtual ovoz kartasi."""
import array, os, sys, time, traceback, subprocess
sys.path.insert(0, os.getcwd()); OUT = os.path.abspath("shots"); os.makedirs(OUT, exist_ok=True)
os.environ["MUSICYUKLA_NO_FIRSTRUN"] = "1"; T0 = time.time(); sys.argv = ["main.py"]
import main
from PySide6.QtCore import QBuffer, QTimer
from PySide6.QtMultimedia import QAudioSource, QMediaDevices
from PySide6.QtWidgets import QApplication
from app.models import Track
from ui.stream_audio import _format
R = []
def say(n, ok, *x): R.append(bool(ok)); print("OK  " if ok else "XATO", n, *x, flush=True)
def win(): return next((w for w in QApplication.topLevelWidgets() if type(w).__name__ == "MainWindow" and w.isVisible()), None)
class Rec:
    def __enter__(s): s.b = QBuffer(); s.b.open(QBuffer.OpenModeFlag.ReadWrite); s.m = QAudioSource(QMediaDevices.audioInputs()[0], _format()); s.m.start(s.b); return s
    def __exit__(s, *a): s.m.stop(); d = bytes(s.b.data()); a = array.array("h", d[:len(d) // 2 * 2])[::50]; s.rms = round((sum(x * x for x in a) / max(1, len(a))) ** .5)
def scenario():
    w = None
    while w is None: w = win(); yield .05
    say("oyna ochildi", True, f"{time.time()-T0:.2f}s"); shot = lambda n: w.grab().save(f"{OUT}/{n}.jpg", "JPG", 72)
    h = w.home
    def wait(f, s):
        e = time.time() + s
        while time.time() < e and not f(): yield .05
    yield 6; shot("home_start")
    for i in range(h.cmb_country.count()):
        h.cmb_country.setCurrentIndex(i); h.cmb_country.activated.emit(i)
        j = h.cmb_top.count() - 1; h.cmb_top.setCurrentIndex(j); h.cmb_top.activated.emit(j);
        yield .3; yield from wait(lambda: h.panel.model.rowCount() > 0, 30); yield 2; n = h.panel.model.rowCount()
        say(f"trend {h.country}", n >= 15, n, h.src.text()); shot(f"trend_{h.country}")
    w.resize(800, 550); yield .7; shot("home_800"); w.resize(1280, 800); yield .5
    import socket, yt_dlp, threading; res = []
    def probe():
        try:
            u = yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "extractor_args": {"youtube": {"player_client": ["android"]}}}).extract_info("https://www.youtube.com/watch?v=dQw4w9WgXcQ", download=False)["url"].split("/")[2]
            for _ in range(3):
                t = time.time()
                try: socket.create_connection((u, 443), 8).close(); res.append(f"{u} ulanish {time.time()-t:.2f}s")
                except OSError as e: res.append(f"{u} ULANMADI {e}")
        except Exception as e: res.append("probe " + ascii(str(e))[:150])
        res.append("tamom")
    threading.Thread(target=probe, daemon=True).start(); yield from wait(lambda: "tamom" in res, 45); print("TARMOQ", res, flush=True)
    t1 = Track("dQw4w9WgXcQ", "Never Gonna Give You Up", ["Rick Astley"], duration="3:33"); t = time.time(); w.play(t1, [t1]); band = time.time() - t
    p = w.player; eng = lambda: p.engine
    yield from wait(lambda: eng() and eng().playing and eng().position() > .1, 40)
    say("pleer: ovoz boshlandi", eng() and eng().playing, f"{time.time()-t:.2f}s, oyna band {band:.2f}s")
    with Rec() as r: yield 3
    say("pleer: ovoz karta orqali chiqdi", r.rms > 500, "RMS", r.rms); shot("player")
    p.toggle(); yield 1
    with Rec() as r: yield 1.5
    say("pauza", r.rms < 20, r.rms); p.toggle(); yield 1.5; say("davom", eng().playing)
    t = time.time(); p.btn_dl.click(); yield 1; m = w.manager
    say("pleerdan yuklash boshlandi", m.batches and m.batches[-1].items); it = m.batches[-1].items[0]
    pos = eng().position() if eng() else 0; yield from wait(lambda: it.status in ("done", "error"), 90)
    say("MP3 yuklandi", it.status == "done", f"{time.time()-t:.1f}s", it.status, ascii(it.message), ascii(it.path)); say("yuklash paytida ijro uzilmadi", eng() and eng().playing and eng().position() > pos)
    if it.status == "done":
        from mutagen.mp3 import MP3; x = MP3(it.path); say("MP3 to'g'ri", x.info.bitrate == 320000 and x.tags.version[:2] == (2, 3) and x.tags.getall("APIC"), x.info.bitrate, x.info.length, str(x.tags.get("TIT2")), str(x.tags.get("TPE1")))
        out = subprocess.run(["bin/ffmpeg.exe", "-hide_banner", "-i", it.path, "-af", "loudnorm=print_format=json", "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr; l = [q for q in out.splitlines() if "input_i" in q]; say("balandlik", l and abs(float(l[0].split('"')[3]) + 14) < 1.5, l)
        os.remove(it.path); w.check_files(); yield 1.5; say("o'chirilgan fayl belgisi", w.file_state(t1) == "missing", w.file_state(t1))
        n = len(m.batches); w.download([t1], "x", False, False, False); yield 1; it = m.batches[-1].items[0]; t = time.time(); yield from wait(lambda: it.status in ("done", "error"), 90)
        say("o'chirilgan fayl qayta yuklandi", len(m.batches) > n and it.status == "done", f"{time.time()-t:.1f}s", ascii(it.message))
    from ui import main_window as mw
    for name in ("LINKS", "DOWNLOADS", "SETTINGS"):
        w.show_page(getattr(mw, name)); yield 1; shot(name.lower())
    w.show_page(mw.LINKS); lp = w.stack.currentWidget(); lp.input.setPlainText("https://www.youtube.com/watch?v=dQw4w9WgXcQ"); lp.analyze(); yield from wait(lambda: lp.items, 40); say("havola tahlili", lp.items); yield 1; shot("links_result")
    if lp.items:
        n = len(m.batches); lp._download([lp.items[0]], False, False, True); yield 1
        if len(m.batches) > n: it = m.batches[-1].items[0]; t = time.time(); yield from wait(lambda: it.status in ("done", "error"), 120); say("havoladan video yuklandi", it.status == "done", f"{time.time()-t:.1f}s", ascii(it.message), ascii(it.path), it.path and os.path.exists(it.path) and os.path.getsize(it.path))
        else: say("havoladan video yuklandi", False, "navbatga tushmadi")
    t2 = Track("ikkinchi", "Ikkinchi", ["Test"], duration="3:33"); t2.url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    w.play(t1, [t1, t2]); yield from wait(lambda: eng().playing and eng().position() > .5, 40); e = eng(); d = e.src.duration
    e.seek(d - 25); yield from wait(lambda: e._pre is not None and e._pre[1].buffered > 0, 24); say("keyingi qo'shiq oldindan tayyorlandi", e._pre is not None and e._pre[1].buffered > 0, f"qolgan {d - e.position():.0f}s", e._pre and (e._pre[0].client or "default"))
    e.seek(d - 3); yield from wait(lambda: e.vid == t1.video_id and not e.want or e.vid == "ikkinchi", 12); t = time.time(); yield from wait(lambda: e.vid == "ikkinchi" and e.playing and e.position() > .05, 30)
    say("keyingisiga o'tdi", e.vid == "ikkinchi" and e.playing, f"tanaffus {time.time()-t:.2f}s")
    with Rec() as r: yield 2
    say("keyingisi eshitildi", r.rms > 300, r.rms)
    e.seek(d - 3); yield from wait(lambda: not e.want, 15); say("navbat oxiri", not e.want)
    import ctypes
    from ctypes import wintypes as wt
    class PMC(ctypes.Structure): _fields_ = [("cb", wt.DWORD), ("pf", wt.DWORD)] + [(f"s{i}", ctypes.c_size_t) for i in range(8)]
    c = PMC(); c.cb = ctypes.sizeof(c); k = ctypes.windll.kernel32; k.GetCurrentProcess.restype = wt.HANDLE; f = ctypes.windll.psapi.GetProcessMemoryInfo; f.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD]; f(k.GetCurrentProcess(), ctypes.byref(c), c.cb)
    print("xotira MB", round(c.s1 / 1048576))
    w._force_close = True; w.close(); yield .2
g = scenario()
def step():
    try: d = next(g)
    except StopIteration: QApplication.quit(); return
    except Exception: traceback.print_exc(); R.append(False); QApplication.quit(); return
    QTimer.singleShot(int(d * 1000), step)
orig = QApplication.exec
def ex(*a): QTimer.singleShot(0, step); QTimer.singleShot(540000, QApplication.quit); return orig()
QApplication.exec = staticmethod(ex)
main.main(); time.sleep(1)
say("ffmpeg jarayoni qolmadi", "ffmpeg.exe" not in subprocess.run(["tasklist"], capture_output=True, text=True).stdout)
import base64
for f in sorted(os.listdir(OUT)):
    b = base64.b64encode(open(os.path.join(OUT, f), "rb").read()).decode()
    for i in range(0, len(b), 4000): print("@@" + f, b[i:i + 4000])
print("NATIJA", sum(R), "/", len(R)); sys.stdout.flush(); os._exit(0 if all(R) else 1)
