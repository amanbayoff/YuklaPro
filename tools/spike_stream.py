"""Vaqtinchalik tajriba 3 (relizdan oldin o'chiriladi): 403 sababi va ovoz chiqishi (virtual karta orqali yozib olish)."""
import array, math, os, struct, subprocess, sys, time
import yt_dlp; from yt_dlp.networking import Request
FF = os.path.abspath("bin/ffmpeg.exe"); DENO = os.path.abspath("bin/deno.exe")
def opts(**kw): return {"quiet": True, "no_warnings": False, "noprogress": True, "format": "bestaudio/worst", "socket_timeout": 15, "js_runtimes": {"deno": {"path": DENO}}, "remote_components": ["ejs:github"], "cachedir": os.path.abspath("cache"), **kw}
pcm = b""
def ff(url, hd): 
    p = subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-headers", "".join(f"{k}: {v}\r\n" for k, v in hd.items()), "-i", url, "-t", "8", "-f", "s16le", "-ac", "2", "-ar", "48000", "-"], capture_output=True, timeout=40); return p.stdout, p.stderr[-160:]
for vid in ("dQw4w9WgXcQ", "fJ9rUzIMcZQ", "9bZkp7q19f0", "hT_nvWreIhg"):
    t = time.time()
    try: y = yt_dlp.YoutubeDL(opts()); i = y.extract_info("https://www.youtube.com/watch?v=" + vid, download=False)
    except Exception as e: print(vid, "EXTRACT XATO", ascii(str(e))[:160], flush=True); continue
    hd = i.get("http_headers") or {}; u = i["url"]
    print(vid, i["format_id"], i["ext"], i.get("protocol"), i.get("filesize"), f"extract {time.time()-t:.1f}s", "client", u.split("&c=")[-1].split("&")[0], "dopts", i.get("downloader_options"), "pot" , "pot=" in u, flush=True)
    def tryit(name, f):
        t = time.time()
        try: print("  ", name, f(), f"{time.time()-t:.2f}s", flush=True)
        except Exception as e: print("  ", name, "XATO", ascii(str(e))[:120], f"{time.time()-t:.2f}s", flush=True)
    def rd(h, n=1 << 20, url=u): return len(y.urlopen(Request(url, headers=h)).read(n))
    tryit("range 0-1M", lambda: rd({**hd, "Range": "bytes=0-1048575"}))
    tryit("range 0-", lambda: rd({**hd, "Range": "bytes=0-"}))
    tryit("range 10M", lambda: rd({**hd, "Range": f"bytes=0-{min(10485759, (i.get('filesize') or 10485760) - 1)}"}))
    tryit("norange", lambda: rd(dict(hd)))
    def f1():
        global pcm
        o, e = ff(u, hd); pcm = pcm or o; return len(o) / 192000, e
    tryit("ffmpeg", f1)
    tryit("ytdlp dl", lambda: os.path.getsize(yt_dlp.YoutubeDL(opts(outtmpl=f"dl_{vid}.%(ext)s")).extract_info("https://www.youtube.com/watch?v=" + vid)["requested_downloads"][0]["filepath"]))
from PySide6.QtCore import QCoreApplication, QBuffer, QByteArray, QTimer
from PySide6.QtMultimedia import QMediaDevices, QAudioSink, QAudioSource, QAudioFormat
app = QCoreApplication([])
f = QAudioFormat(); f.setSampleRate(48000); f.setChannelCount(2); f.setSampleFormat(QAudioFormat.SampleFormat.Int16)
tone = b"".join(struct.pack("<hh", *(int(9000 * math.sin(n * .0576)),) * 2) for n in range(48000 * 6))
for name, data in (("tone", tone), ("youtube", pcm[192000 * 2:])):
    if not data: print(name, "pcm yo'q"); continue
    rec = QBuffer(); rec.open(QBuffer.OpenModeFlag.ReadWrite); mic = QAudioSource(QMediaDevices.audioInputs()[0], f); mic.start(rec)
    b = QBuffer(); b.setData(QByteArray(data)); b.open(QBuffer.OpenModeFlag.ReadOnly); s = QAudioSink(QMediaDevices.defaultAudioOutput(), f); s.start(b)
    QTimer.singleShot(4000, app.quit); app.exec(); s.stop(); mic.stop()
    raw = bytes(rec.data()); a = array.array("h", raw[:len(raw) // 2 * 2])[::50]
    print("OVOZ", name, "processed", s.processedUSecs() / 1e6, s.error(), s.state(), "rec", len(raw), "RMS", round((sum(x * x for x in a) / max(1, len(a))) ** .5), flush=True)
