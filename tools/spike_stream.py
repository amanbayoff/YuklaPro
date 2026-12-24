"""Vaqtinchalik tajriba 6 (relizdan oldin o'chiriladi): StreamAudio haqiqiy Windows + YouTube + virtual ovoz kartasida."""
import array, os, sys, time, subprocess
sys.path.insert(0, os.getcwd())
from PySide6.QtCore import QCoreApplication, QBuffer, QTimer, QEventLoop
from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices
from ui.stream_audio import StreamAudio, _format
app = QCoreApplication([]); p = StreamAudio(); log = []; T0 = time.time()
p.state.connect(lambda s: log.append(("state", s))); p.failed.connect(lambda e: (log.append(("failed", e)), print("   FAILED", ascii(e)[:200], flush=True))); p.ended.connect(lambda: log.append(("ended",)))
def spin(s, cond=lambda: False):
    end = time.time() + s
    while time.time() < end and not cond(): app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20); time.sleep(.005)
    return cond()
def rms(sec=2):
    b = QBuffer(); b.open(QBuffer.OpenModeFlag.ReadWrite); m = QAudioSource(QMediaDevices.audioInputs()[0], _format()); m.start(b); spin(sec); m.stop()
    a = array.array("h", bytes(b.data())[:len(b.data()) // 2 * 2])[::50]; return round((sum(x * x for x in a) / max(1, len(a))) ** .5)
def ply(name, f, lim=30):
    t = time.time(); f(); block = time.time() - t; failed = lambda: any(x[0] == "failed" for x in log)
    log.clear(); a = p.position(); ok = spin(lim, lambda: failed() or (p.playing and p.position() > a + .05 if a else p.playing and p.position() > .05))
    print(name, "OVOZ CHIQDI" if p.playing else "YOQ", f"{time.time()-t:.2f}s (GUI band {block:.2f}s) pos {p.position():.1f} client {p.src and (p.src.client or 'default')} d {p.src and p.src.duration}", flush=True); return p.playing
V = "dQw4w9WgXcQ"
ply("load-1", lambda: p.load(V)); a = p.position(); t = time.time(); r = rms(4); print("   RMS", r, f"siljish {p.position()-a:.2f}s / {time.time()-t:.2f}s", flush=True)
ply("load-2", lambda: p.load(V)); 
ply("seek 100", lambda: p.seek(100)); print("   RMS", rms())
ply("seek 30", lambda: p.seek(30)); print("   RMS", rms())
p.pause(); spin(1.5); a = p.position(); r = rms(); print("pauza siljish", round(p.position() - a, 2), "RMS", r); p.play(); spin(1); a = p.position(); r = rms(); print("davom siljish", round(p.position() - a, 2), "RMS", r)
p.set_volume(.1); spin(1.2); print("ovoz 10% RMS", rms()); p.set_volume(1)
for v in ("jNQXAC9IVRw",):
    p.preload(v); ok = spin(25, lambda: p._pre is None or p._pre[1].buffered > 0 or p._pre[1].done); print("preload", v, "tayyor", bool(p._pre and p._pre[1].buffered)); 
    if ply("  otish", lambda: p.load(v), 25): print("   RMS", rms()); break
if ply("load qayta", lambda: p.load(V)):
    d = p.src.duration; log.clear(); p.seek(d - 5); print("tugadi", spin(15, lambda: ("ended",) in log), "ended soni", sum(x == ("ended",) for x in log))
for v in ():
    if ply("uzun " + v, lambda: p.load(v), 25) and (p.src.duration or 0) > 1500: ply("  seek 1200", lambda: p.seek(1200)); print("   RMS", rms()); break
p.stop(); p.preload(V); p.load("jNQXAC9IVRw") ; spin(.1); p._drop_pre(); p.pre_vid = ""; p.preload(V); print("preload V tayyor", spin(25, lambda: p._pre is not None and p._pre[1].buffered > 0))
pre, p._pre = p._pre, None; pv, p.pre_vid = p.pre_vid, ""; spin(20, lambda: any(x[0] == "failed" for x in log)); p._pre, p.pre_vid = pre, pv
ply("preload'dan o'tish", lambda: p.load(V)); print("   RMS", rms(), "format", getattr(p.src, "info", None) and p.src.info.get("format_id"))
p.stop(); spin(1); print("ffmpeg qoldi:", "ffmpeg.exe" in subprocess.run(["tasklist"], capture_output=True, text=True).stdout)
