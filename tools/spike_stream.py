"""Vaqtinchalik tajriba: YouTube oqimi -> ffmpeg -> PCM -> QAudioSink (Windows). Relizdan oldin o'chiriladi."""
import os, shutil, subprocess, sys, threading, time
import yt_dlp
FF = os.path.abspath("bin/ffmpeg.exe"); DENO = os.path.abspath("bin/deno.exe")
print("tools", os.path.isfile(FF), os.path.isfile(DENO), "yt-dlp", yt_dlp.version.__version__, flush=True)
good = None
for vid in ("dQw4w9WgXcQ", "kJQP7kiw5Fk", "JGwWNGJdvx8"):
    for client in (None, ["android_vr"], ["tv"], ["web_safari"]):
        t = time.time()
        o = {"quiet": True, "noprogress": True, "format": "bestaudio/best", "socket_timeout": 15,
             "js_runtimes": {"deno": {"path": DENO}}, "remote_components": ["ejs:github"]}
        if client:
            o["extractor_args"] = {"youtube": {"player_client": client}}
        try:
            with yt_dlp.YoutubeDL(o) as y:
                i = y.extract_info("https://www.youtube.com/watch?v=" + vid, download=False)
            dt = time.time() - t
            hd = "".join(f"{k}: {v}\r\n" for k, v in (i.get("http_headers") or {}).items())
            t = time.time()
            p = subprocess.Popen([FF, "-hide_banner", "-loglevel", "error", "-headers", hd, "-ss", "30", "-i", i["url"],
                                  "-t", "20", "-f", "s16le", "-ac", "2", "-ar", "48000", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            first = p.stdout.read(4096); tf = time.time() - t
            pcm = first + p.stdout.read(); err = p.stderr.read()[-300:]
            print(vid, client, i.get("format_id"), i.get("protocol"), f"extract {dt:.1f}s first {tf:.2f}s pcm {len(pcm)/192000:.1f}s", err, flush=True)
            if len(pcm) > 192000 * 10: good = pcm; break
        except Exception as e:
            print(vid, client, "XATO", f"{time.time()-t:.1f}s", str(e)[:220], flush=True)
    if good: break
from PySide6.QtCore import QCoreApplication, QBuffer, QByteArray, QTimer
from PySide6.QtMultimedia import QMediaDevices, QAudioSink, QAudioFormat
app = QCoreApplication([])
f = QAudioFormat(); f.setSampleRate(48000); f.setChannelCount(2); f.setSampleFormat(QAudioFormat.SampleFormat.Int16)
outs = QMediaDevices.audioOutputs(); print("audio outputs", [d.description() for d in outs], flush=True)
import math, struct
pcm = (good or b"".join(struct.pack("<hh", *(int(8000*math.sin(n*.0576)),)*2) for n in range(48000*4)))[:192000*4]
s = QAudioSink(outs[0] if outs else QMediaDevices.defaultAudioOutput(), f); b = QBuffer(); b.setData(QByteArray(pcm)); b.open(QBuffer.OpenModeFlag.ReadOnly)
s.stateChanged.connect(lambda st: print("state", st, s.error(), s.processedUSecs(), flush=True)); s.start(b)
QTimer.singleShot(6000, app.quit); app.exec(); print("processed s", s.processedUSecs()/1e6, s.error())
