"""Vaqtinchalik tajriba 4 (relizdan oldin o'chiriladi): qaysi client kutmasdan beradi; YouTube -> xotira -> ffmpeg stdin -> karta."""
import array, glob, os, shutil, subprocess, time
import yt_dlp; from yt_dlp.networking import Request
FF = os.path.abspath("bin/ffmpeg.exe"); DENO = os.path.abspath("bin/deno.exe"); VID = "dQw4w9WgXcQ"; data = b""
for c in (None, ["android_vr"], ["web_music"], ["web_safari"], ["tv_simply"], ["mweb"], ["web_embedded"], ["android"], ["ios"]):
    o = {"quiet": True, "no_warnings": True, "noprogress": True, "format": "bestaudio/worst", "socket_timeout": 15, "js_runtimes": {"deno": {"path": DENO}},
         "remote_components": ["ejs:github"], "cachedir": os.path.abspath("cache")}
    if c: o["extractor_args"] = {"youtube": {"player_client": c}}
    t0 = time.time()
    try:
        y = yt_dlp.YoutubeDL(o); i = y.extract_info("https://www.youtube.com/watch?v=" + VID, download=False); t1 = time.time()
        av = [(f["format_id"], round((f.get("available_at") or 0) - t1, 1) if f.get("available_at") else None) for f in i["formats"] if f.get("acodec") not in (None, "none")]
        print(c, "sel", i["format_id"], i["protocol"], f"extract {t1-t0:.1f}s avail", av[:8], flush=True)
        if i["protocol"] != "https": continue
        hd = i.get("http_headers") or {}; n = 0; size = i.get("filesize") or 0
        while time.time() - t1 < 14:
            try: b = y.urlopen(Request(i["url"], headers={**hd, "Range": "bytes=0-524287"})).read(); print("   birinchi bayt", f"{time.time()-t0:.1f}s jami, urinish", n + 1, len(b), flush=True); break
            except Exception as e: n += 1; err = str(e)[:60]; time.sleep(.5)
        else: print("   ochilmadi", err, flush=True); continue
        if not data and i["format_id"] != "18":
            t = time.time(); data = b
            while len(data) < size: data += y.urlopen(Request(i["url"], headers={**hd, "Range": f"bytes={len(data)}-{min(size, len(data) + 1048576) - 1}"})).read()
            print("   hammasi", len(data), f"{time.time()-t:.1f}s", i["ext"], flush=True)
    except Exception as e: print(c, "XATO", ascii(str(e))[:110], f"{time.time()-t0:.1f}s", flush=True)
import PySide6; P = os.path.dirname(PySide6.__file__)
shutil.rmtree(os.path.join(P, "plugins", "multimedia"), ignore_errors=True)
for x in glob.glob(P + "/av*-*.dll") + glob.glob(P + "/sw*-*.dll"): os.remove(x)
from PySide6.QtCore import QCoreApplication, QBuffer, QByteArray, QTimer
from PySide6.QtMultimedia import QMediaDevices, QAudioSink, QAudioSource, QAudioFormat
app = QCoreApplication([]); f = QAudioFormat(); f.setSampleRate(48000); f.setChannelCount(2); f.setSampleFormat(QAudioFormat.SampleFormat.Int16)
for ss in (0, 100):
    if not data: print("data yo'q"); break
    t = time.time(); r = subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-ss", str(ss), "-t", "8", "-vn", "-f", "s16le", "-ac", "2", "-ar", "48000", "-"], input=data, capture_output=True)
    print("ss", ss, f"{time.time()-t:.2f}s", len(r.stdout) / 192000, r.stderr[-120:], flush=True)
    rec = QBuffer(); rec.open(QBuffer.OpenModeFlag.ReadWrite); mic = QAudioSource(QMediaDevices.audioInputs()[0], f); mic.start(rec)
    s = QAudioSink(QMediaDevices.defaultAudioOutput(), f); io = s.start(); st = {"p": 0}
    def feed():
        n = min(s.bytesFree(), len(r.stdout) - st["p"])
        if n > 0: st["p"] += io.write(r.stdout[st["p"]:st["p"] + n])
    tm = QTimer(); tm.timeout.connect(feed); tm.start(20); QTimer.singleShot(4000, app.quit); app.exec(); us = s.processedUSecs(); s.stop(); mic.stop(); tm.stop()
    raw = bytes(rec.data()); a = array.array("h", raw[:len(raw) // 2 * 2])[::50]
    print("OVOZ youtube processed", us / 1e6, "rec", len(raw), "RMS", round((sum(x * x for x in a) / max(1, len(a))) ** .5), flush=True)
