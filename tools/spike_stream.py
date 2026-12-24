"""Vaqtinchalik tajriba 2 (relizdan oldin o'chiriladi): tezlik, xotiradan stdin orqali ijro, virtual ovoz kartasi, Apple RSS."""
import array, json, os, shutil, subprocess, sys, time, urllib.request
t0 = time.time(); import yt_dlp; from yt_dlp.networking import Request; print(f"import {time.time()-t0:.1f}s", flush=True)
FF = os.path.abspath("bin/ffmpeg.exe"); DENO = os.path.abspath("bin/deno.exe")
for host in ("rss.marketingtools.apple.com", "rss.applemarketingtools.com"):
    for cc in ("uz", "kz", "ru"):
        try:
            u = f"https://{host}/api/v2/{cc}/music/most-played/50/songs.json"
            d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=15))["feed"]
            print("APPLE", host, cc, d.get("title"), d.get("updated"), len(d["results"]), ascii([(r["artistName"], r["name"]) for r in d["results"][:6]]), flush=True)
        except Exception as e: print("APPLE", host, cc, "XATO", str(e)[:120], flush=True)
def opts(client=None, skip=None):
    o = {"quiet": True, "noprogress": True, "format": "bestaudio/worst", "socket_timeout": 15, "noplaylist": True,
         "js_runtimes": {"deno": {"path": DENO}}, "remote_components": ["ejs:github"], "cachedir": os.path.abspath("cache")}
    a = {}
    if client: a["player_client"] = client
    if skip: a["player_skip"] = skip
    if a: o["extractor_args"] = {"youtube": a}
    return o
src = None
for vid in ("dQw4w9WgXcQ", "kJQP7kiw5Fk"):
    for name, c, sk in (("default", None, None), ("default2", None, None), ("android_vr", ["android_vr"], None),
                        ("android_vr-skip", ["android_vr"], ["webpage", "configs"]), ("tv", ["tv"], None), ("web_music", ["web_music"], None)):
        t = time.time()
        try:
            y = yt_dlp.YoutubeDL(opts(c, sk)); i = y.extract_info("https://www.youtube.com/watch?v=" + vid, download=False); dt = time.time() - t
            t = time.time(); r = y.urlopen(Request(i["url"], headers={**(i.get("http_headers") or {}), "Range": "bytes=0-1048575"})); b = r.read(); d1 = time.time() - t
            t = time.time(); r = y.urlopen(Request(i["url"], headers={**(i.get("http_headers") or {}), "Range": "bytes=1048576-3145727"})); b2 = r.read(); d2 = time.time() - t
            print(vid, name, i["format_id"], i["ext"], i.get("filesize"), f"extract {dt:.1f}s 1MB {d1:.2f}s 2MB {d2:.2f}s", flush=True)
            src = src or b + b2
        except Exception as e: print(vid, name, "XATO", f"{time.time()-t:.1f}s", ascii(str(e))[:200], flush=True)
if src:
    for ss in ("0", "60"):
        t = time.time(); p = subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-ss", ss, "-t", "8", "-f", "s16le", "-ac", "2", "-ar", "48000", "-"], input=src, capture_output=True)
        print("stdin ss", ss, f"{time.time()-t:.2f}s", len(p.stdout)/192000, p.stderr[-150:], flush=True); pcm = p.stdout or b""
import PySide6
shutil.rmtree(os.path.join(os.path.dirname(PySide6.__file__), "plugins", "multimedia"), ignore_errors=True)
import glob
for f in glob.glob(os.path.join(os.path.dirname(PySide6.__file__), "av*-*.dll")) + glob.glob(os.path.join(os.path.dirname(PySide6.__file__), "sw*-*.dll")): os.remove(f)
from PySide6.QtCore import QCoreApplication, QBuffer, QByteArray, QTimer
from PySide6.QtMultimedia import QMediaDevices, QAudioSink, QAudioSource, QAudioFormat
app = QCoreApplication([])
f = QAudioFormat(); f.setSampleRate(48000); f.setChannelCount(2); f.setSampleFormat(QAudioFormat.SampleFormat.Int16)
print("outputs", [d.description() for d in QMediaDevices.audioOutputs()], "inputs", [d.description() for d in QMediaDevices.audioInputs()], flush=True)
rec = QBuffer(); rec.open(QBuffer.OpenModeFlag.ReadWrite); mic = None
if QMediaDevices.audioInputs():
    mic = QAudioSource(QMediaDevices.audioInputs()[0], f); mic.start(rec)
s = QAudioSink(QMediaDevices.defaultAudioOutput(), f); b = QBuffer(); b.setData(QByteArray(pcm)); b.open(QBuffer.OpenModeFlag.ReadOnly)
s.stateChanged.connect(lambda st: print("state", st, s.error(), flush=True)); s.setVolume(0.8); s.start(b)
QTimer.singleShot(6000, app.quit); app.exec()
raw = bytes(rec.data()); a = array.array("h", raw[:len(raw)//2*2]); rms = (sum(x*x for x in a[::50]) / max(1, len(a[::50]))) ** .5
print("processed s", s.processedUSecs()/1e6, s.error(), "recorded bytes", len(raw), "RMS", round(rms), flush=True)
