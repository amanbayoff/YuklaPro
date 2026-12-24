"""Yuklash: yt-dlp (audio) -> ffmpeg (MP3) -> mutagen (ID3v2.3 + muqova) -> papka yoki ZIP.

Fon threadlarida ishlaydi, oyna qotmaydi. Bitta xato qolganlarini to'xtatmaydi.
"""
from __future__ import annotations

import contextlib
import itertools
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
import zipfile
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, Signal

from .errors import UserError, friendly, is_network, is_outdated, is_throttle, login_site, needs_login
from .i18n import t
from .models import (ST_CANCEL, ST_DONE, ST_ERR, ST_FINAL, ST_NET, ST_PAUSE, ST_PENDING, ST_RUN, ST_SKIP,
                     ST_WAIT, Track)
from .paths import append_log, cache_dir, find_tool, subprocess_flags
from .rate import RateMeter, report_bytes
from .textutil import cyr_to_lat, make_filename, sanitize_filename


class Cancelled(Exception):
    pass


# ====================================================================== yt-dlp
class _QuietLogger:
    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass


COOKIES_BROWSER = ""  # sozlamadan: "", "firefox", "edge", "chrome", ..., "file" (cookies.txt)
COOKIES_FILE = ""     # COOKIES_BROWSER == "file" bo'lsa: cookies.txt yo'li
RATE_LIMIT = 0        # bitta yuklash uchun bayt/s (0 = cheklovsiz); set_rate_limit() orqali
ON_EXISTS = "auto"    # fayl allaqachon bor bo'lsa: auto | skip | overwrite | rename


_live_opts: list[dict] = []    # hozir yuklayotgan yt-dlp sozlamalari (YoutubeDL.params - o'sha lug'atning o'zi)
_live_lock = threading.Lock()


def set_rate_limit(total_kbs: int, parallel: int) -> None:
    """Umumiy tezlik chegarasi (KB/s) parallel yuklashlar orasida teng bo'linadi. Ishlayotgan yuklashlarga ham
    darhol qo'llanadi: yt-dlp har bo'lakda params["ratelimit"] ni qayta o'qiydi."""
    global RATE_LIMIT
    total = max(0, int(total_kbs or 0)) * 1024
    RATE_LIMIT = total // max(1, int(parallel or 1)) if total else 0
    with _live_lock:
        for o in _live_opts:
            if RATE_LIMIT:
                o["ratelimit"] = RATE_LIMIT
            else:
                o.pop("ratelimit", None)


@contextlib.contextmanager
def rate_tracked(opts: dict):
    """Yuklash davomida opts "tirik" ro'yxatda: tezlik chegarasi o'zgarsa unga ham yoziladi."""
    with _live_lock:
        _live_opts.append(opts)
    try:
        yield opts
    finally:
        from .cookies import drop_copy
        drop_copy(opts.get("cookiefile"))       # shu oqim uchun olingan nusxa (YoutubeDL allaqachon yopilgan)
        with _live_lock:
            for i, o in enumerate(_live_opts):
                if o is opts:
                    del _live_opts[i]
                    break


def resolve_existing(final: str, force: bool, default: str) -> tuple[str, bool]:
    """Yakuniy fayl bor bo'lsa nima qilish. Qaytaradi: (yo'l, o'tkazib_yuborilsinmi).
    default - "auto" rejimidagi eski xatti-harakat: musiqa uchun "skip", video/havola uchun "rename"."""
    if force or not os.path.exists(final):
        return final, False
    mode = ON_EXISTS if ON_EXISTS in ("skip", "overwrite", "rename") else default
    if mode == "skip":
        return final, True
    if mode == "rename":
        return unique_path(final), False
    return final, False  # overwrite: os.replace eski faylni almashtiradi


_claims: dict[str, str] = {}      # shu seansda egallangan yo'l -> qo'shiq kaliti
HISTORY = None                    # oldingi seanslarda yozilgan fayllar egasi (main.py o'rnatadi)


def _owner(path: str, key: str, video_id: str) -> str:
    """Diskda turgan faylni tarix bo'yicha qaysi qo'shiq egallagan (noma'lum yoki fayl yo'q - so'rayotganining o'zi)."""
    rec = HISTORY.owner(path) if HISTORY is not None else None
    if not rec or rec["video_id"] == video_id or not os.path.exists(path):
        return key
    return rec.get("key") or key


def claim_path(final: str, key: str, video_id: str = "") -> str:
    """Nomi bir xil, lekin boshqa qo'shiqlar (parallel yoki ketma-ket) bir-birining ustiga yozilmasin yoki "bor" deb
    o'tkazilmasin: ikkinchisiga "nom (2)" beriladi. O'sha qo'shiqning o'zi doim o'z nomini oladi."""
    base, ext = os.path.splitext(final)
    for i in itertools.count(1):
        cand = final if i == 1 else f"{base} ({i}){ext}"
        k = os.path.normcase(cand)
        if (_claims.get(k) or _claims.setdefault(k, _owner(cand, key, video_id))) == key:      # setdefault atomik
            return cand


def fit_name(dest_dir: str, max_len: int) -> int:
    """Windows'da to'liq yo'l 260 belgidan oshmasin (" (2)", ".mp3", ".part" uchun ham joy qoladi)."""
    return max_len if os.name != "nt" else max(20, min(max_len, 235 - len(os.path.abspath(dest_dir))))


def place(src: str, final: str) -> None:
    """Tayyor faylni joyiga qo'yadi. Xatoda (disk to'ldi, fayl band) foydalanuvchi papkasida chala fayl qolmaydi."""
    tmp = final + ".part"
    try:
        shutil.move(src, tmp)
        os.replace(tmp, final)
    except OSError:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise


def ytdlp_base_opts() -> dict:
    opts = {
        "quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True,
        "retries": 5, "fragment_retries": 5, "extractor_retries": 3, "socket_timeout": 20,
        "logger": _QuietLogger(), "cachedir": os.path.join(cache_dir(), "yt-dlp"),
        "remote_components": ["ejs:github"],
    }
    deno = find_tool("deno")
    if deno:
        opts["js_runtimes"] = {"deno": {"path": deno}}
    ff = find_tool("ffmpeg")
    if ff:
        opts["ffmpeg_location"] = os.path.dirname(ff)  # ffprobe ham shu yerda
    if COOKIES_BROWSER == "file":
        if COOKIES_FILE and os.path.isfile(COOKIES_FILE):
            from .cookies import thread_copy
            opts["cookiefile"] = thread_copy(COOKIES_FILE)
    elif COOKIES_BROWSER:
        opts["cookiesfrombrowser"] = (COOKIES_BROWSER,)
    if RATE_LIMIT:
        opts["ratelimit"] = RATE_LIMIT
    return opts


def process_any(track, dest_dir, **kw):
    """Musiqa (Track) yoki havola/video (Media) - mos yuklovchini chaqiradi."""
    from .media import Media, process_media
    if isinstance(track, Media):
        return process_media(track, dest_dir, **kw)
    return process_track(track, dest_dir, **kw)


def file_size(path: str) -> int:
    try:
        return os.path.getsize(path) if path and os.path.isfile(path) else 0
    except OSError:
        return 0


def watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def fetch_audio(video_id: str, workdir: str, cancel: threading.Event | None = None,
                progress=None) -> tuple[str, dict]:
    """Eng yaxshi audio oqimini yuklaydi. Qaytaradi: (fayl yo'li, info)."""
    import yt_dlp

    def hook(d):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        if progress and d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            report_bytes(progress, d.get("downloaded_bytes", 0), total)
            if total:
                progress(min(1.0, d.get("downloaded_bytes", 0) / total))

    opts = ytdlp_base_opts()
    # overwrites=False + continuedl: chala .part qolgan joyidan davom etadi (har urinishda yangi, amaldagi
    # havola olinadi - eskirgan havola muammo emas); tugallangan fayl bo'lsa qayta yuklanmaydi.
    opts.update({
        "format": "bestaudio/best",
        # format nomda: keyingi urinishda boshqa format tanlansa, uning davomi eski .part ga ulanib qolmasin
        "outtmpl": os.path.join(workdir, "%(id)s.%(format_id)s.%(ext)s"),
        "progress_hooks": [hook], "overwrites": False, "continuedl": True,
    })
    with rate_tracked(opts), yt_dlp.YoutubeDL(opts) as ydl:
        try:
            info = ydl.extract_info(watch_url(video_id), download=True)
        except Cancelled:
            raise
        except Exception as e:
            if cancel is not None and cancel.is_set():
                raise Cancelled() from e
            if any(isinstance(x, Cancelled) for x in _chain(e)):
                raise Cancelled() from e
            raise
    path = None
    for rd in info.get("requested_downloads") or []:
        path = rd.get("filepath") or rd.get("_filename")
    if not path or not os.path.isfile(path):
        cands = [os.path.join(workdir, f) for f in os.listdir(workdir)
                 if f.startswith(video_id) and not f.endswith((".part", ".ytdl", ".temp"))]
        path = cands[0] if cands else None
    if not path:
        raise RuntimeError("audio file not found after download")
    return path, info


def _chain(exc):
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        yield exc
        exc = exc.__cause__ or exc.__context__ or getattr(exc, "exc_info", [None, None])[1]


# ====================================================================== ffmpeg/teglar
def _ffmpeg() -> str:
    ff = find_tool("ffmpeg")
    if not ff:
        raise UserError(t("err_no_ffmpeg"))
    return ff


def _run_ffmpeg(cmd: list[str], cancel: threading.Event | None) -> tuple[int, str]:
    """ffmpeg ni ishga tushiradi; cancel o'rnatilsa jarayon o'ldiriladi. Qaytaradi: (kod, stderr)."""
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            stdin=subprocess.DEVNULL, creationflags=subprocess_flags())
    while True:
        try:
            _, err = proc.communicate(timeout=0.5)
            break
        except subprocess.TimeoutExpired:
            if cancel is not None and cancel.is_set():
                proc.kill()
                proc.communicate()
                raise Cancelled()
    return proc.returncode, (err or b"").decode("utf-8", "replace")


# Ovozni tenglash (EBU R128 loudnorm, ikki o'tishli): striming servislari darajasi
LOUD_I, LOUD_TP, LOUD_LRA = -14.0, -1.0, 11.0


def measure_loudness(src: str, cancel: threading.Event | None = None) -> dict:
    """1-o'tish: EBU R128 integrated loudness (LUFS), true peak, LRA va threshold.
    ebur128 filtri loudnorm ning o'lchov o'tishidan ~5 barobar tez va bir xil qiymat beradi (o'lchandi)."""
    ff = _ffmpeg()
    cmd = [ff, "-hide_banner", "-nostats", "-threads", "1", "-i", src, "-vn", "-map", "0:a:0",
           "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"]
    code, err = _run_ffmpeg(cmd, cancel)
    summ = err.split("Summary:")[-1]

    def val(pattern):
        mm = re.search(pattern, summ)
        if not mm:
            raise RuntimeError("ffmpeg ebur128: " + err[-300:])
        v = mm.group(1)
        return float("-inf") if v.startswith("-inf") else float(v)

    if code != 0 or "Summary:" not in err:
        raise RuntimeError("ffmpeg ebur128: " + err[-300:])
    out = {"input_i": val(r"I:\s+(-?inf|-?[\d.]+) LUFS"), "input_thresh": val(r"Threshold:\s+(-?inf|-?[\d.]+) LUFS"),
           "input_lra": val(r"LRA:\s+(-?[\d.]+) LU"), "input_tp": val(r"Peak:\s+(-?inf|-?[\d.]+) dBFS"),
           "target_offset": 0.0}
    if out["input_i"] == float("-inf") or out["input_i"] < -70:  # deyarli jimjitlik: tenglab bo'lmaydi
        raise ValueError("silence")
    return out


def linear_ok(m: dict) -> bool:
    """Chiziqli kuchaytirish true peak'ni -1 dB dan oshirmaydimi (ko'pchilik qo'shiqlar -14 LUFS dan baland)."""
    return m["input_tp"] + (LOUD_I - m["input_i"]) <= LOUD_TP


def measure_loudnorm(src: str, cancel: threading.Event | None = None) -> dict:
    """loudnorm ning o'z o'lchov o'tishi (sekinroq): dinamik rejim uchun aniq qiymatlar beradi."""
    import json
    ff = _ffmpeg()
    cmd = [ff, "-hide_banner", "-nostats", "-threads", "1", "-i", src, "-vn", "-map", "0:a:0",
           "-af", f"loudnorm=I={LOUD_I}:TP={LOUD_TP}:LRA={LOUD_LRA}:print_format=json", "-f", "null", "-"]
    code, err = _run_ffmpeg(cmd, cancel)
    i, j = err.rfind("{"), err.rfind("}")
    if code != 0 or i < 0 or j < i:
        raise RuntimeError("ffmpeg loudnorm: " + err[-300:])
    data = json.loads(err[i:j + 1])
    return {k: float(data[k]) for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}


def loudnorm_filter(m: dict) -> str:
    """2-o'tish filtri. linear_ok bo'lsa - oddiy volume (loudnorm linear=true bilan bir xil natija, deyarli bepul).
    Aks holda (tinch, cho'qqili yozuv) - loudnorm cho'qqilarni boshqaradi (m - measure_loudnorm natijasi)."""
    if linear_ok(m):
        return f"volume={LOUD_I - m['input_i']:.2f}dB"
    return (f"loudnorm=I={LOUD_I}:TP={LOUD_TP}:LRA={LOUD_LRA}:measured_I={m['input_i']}:"
            f"measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:"
            f"offset={m['target_offset']}:linear=true:print_format=none")


# afmt -> (ffmpeg kodek argumentlari, kengaytma). Bitreyt tanlangan qiymatda qoladi.
_AUDIO_CODECS = {
    "mp3": (lambda k: ["-c:a", "libmp3lame", "-b:a", f"{k}k", "-ar", "44100"], ".mp3"),
    "m4a": (lambda k: ["-c:a", "aac", "-b:a", f"{k}k", "-ar", "48000"], ".m4a"),
    "opus": (lambda k: ["-c:a", "libopus", "-b:a", f"{k}k", "-vbr", "constrained", "-ar", "48000"], ".opus"),
    "flac": (lambda k: ["-c:a", "flac", "-ar", "48000"], ".flac"),
    "wav": (lambda k: ["-c:a", "pcm_s16le", "-ar", "48000"], ".wav"),
}


def encode_audio(src: str, dst: str, afmt: str, kbps: int, cancel: threading.Event | None = None,
                 normalize: bool = False) -> dict | None:
    """Audioni kerakli formatga o'giradi (normalize=True bo'lsa ikki o'tishli loudnorm bilan).
    Qaytaradi: o'lchov (normalize bo'lsa) yoki None."""
    ff = _ffmpeg()
    codec, _ = _AUDIO_CODECS[afmt]
    meas = None
    af = []
    if normalize:
        try:
            meas = measure_loudness(src, cancel)          # tez (ebur128)
            if not linear_ok(meas):                       # kam uchraydi: aniq qiymatlar kerak
                meas = measure_loudnorm(src, cancel)
            af = ["-af", loudnorm_filter(meas)]
        except ValueError:  # jimjitlik: o'zgartirmasdan
            meas = None
    # libmp3lame bir oqimli kodlovchi, opus/aac dekodlash yengil: ko'p oqim foyda bermaydi (o'lchandi: 2.29 s
    # -threads 1/0/standart uchun bir xil). Bir vaqtda 6 tagacha ffmpeg ishlaydi -> har biri 1 oqim, ortiqcha oqim yo'q.
    cmd = [ff, "-hide_banner", "-loglevel", "error", "-y", "-threads", "1", "-i", src, "-vn", "-map", "0:a:0",
           "-map_metadata", "-1", *af, *codec(kbps), dst]
    code, err = _run_ffmpeg(cmd, cancel)
    if code != 0 or not os.path.isfile(dst) or os.path.getsize(dst) < 1024:
        raise RuntimeError("ffmpeg: " + err[-300:])
    return meas


def to_mp3(src: str, dst: str, kbps: int, cancel: threading.Event | None = None, normalize: bool = False) -> None:
    encode_audio(src, dst, "mp3", kbps, cancel, normalize)


def fetch_cover(urls: list[str], size: int = 500) -> bytes | None:
    """Muqovani yuklab, kvadrat qilib qirqadi (video kadrlardagi qora chiziqlar ham olinadi)."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRect, Qt
    from PySide6.QtGui import QImage
    import requests  # kechiktirilgan import: ilova tezroq ochiladi

    for url in urls:
        if not url:
            continue
        try:
            r = requests.get(url, timeout=15)
            if r.status_code != 200 or len(r.content) < 1000:
                continue
            img = QImage()
            if not img.loadFromData(r.content):
                continue
            w, h = img.width(), img.height()
            if w < 50 or h < 50:
                continue
            if abs(w / h - 4 / 3) < 0.05:  # hqdefault: 16:9 kadr qora chiziqlar ichida
                bh = int(w * 9 / 16)
                img = img.copy(QRect(0, (h - bh) // 2, w, bh))
                w, h = img.width(), img.height()
            side = min(w, h)
            img = img.copy(QRect((w - side) // 2, (h - side) // 2, side, side))
            if side > size:
                img = img.scaled(size, size, Qt.AspectRatioMode.IgnoreAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
            img = img.convertToFormat(QImage.Format.Format_RGB888)
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            img.save(buf, "JPEG", 90)
            buf.close()
            return bytes(ba.data())
        except Exception:
            continue
    return None


def fetch_cover_async(urls: list[str]):
    """Muqovani fonda oladi (qo'shiq yuklanayotganda). Qaytaradi: natijani kutib beruvchi funksiya."""
    out = []
    th = threading.Thread(target=lambda: out.append(fetch_cover(urls)), daemon=True, name="cover")
    th.start()

    def result() -> bytes | None:
        th.join()
        return out[0] if out else None
    return result


def write_tags(path: str, title: str, artist: str, album: str, cover: bytes | None,
               track_no: int | None = None, total: int | None = None, v1: bool = False) -> None:
    from mutagen.id3 import APIC, ID3, TALB, TIT2, TPE1, TPE2, TRCK, ID3NoHeaderError

    try:
        tags = ID3(path)
        tags.delete(path)
    except ID3NoHeaderError:
        pass
    tags = ID3()
    tags.add(TIT2(encoding=1, text=title))
    tags.add(TPE1(encoding=1, text=artist))
    tags.add(TPE2(encoding=1, text=artist))
    if album:
        tags.add(TALB(encoding=1, text=album))
    if track_no:
        tags.add(TRCK(encoding=1, text=f"{track_no}/{total}" if total else str(track_no)))
    if cover:
        tags.add(APIC(encoding=0, mime="image/jpeg", type=3, desc="", data=cover))
    tags.save(path, v2_version=3, v1=2 if v1 else 0)


def write_audio_tags(path: str, afmt: str, title: str, artist: str, album: str, cover: bytes | None,
                     track_no: int | None = None, total: int | None = None) -> None:
    """M4A / OPUS / FLAC / WAV uchun teglar va muqova (MP3 uchun write_tags)."""
    if afmt == "mp3":
        return write_tags(path, title, artist, album, cover, track_no, total)
    if afmt == "m4a":
        from mutagen.mp4 import MP4, MP4Cover
        f = MP4(path)
        f["\xa9nam"], f["\xa9ART"], f["aART"] = [title], [artist], [artist]
        if album:
            f["\xa9alb"] = [album]
        if track_no:
            f["trkn"] = [(track_no, total or 0)]
        if cover:
            f["covr"] = [MP4Cover(cover, imageformat=MP4Cover.FORMAT_JPEG)]
        f.save()
        return
    if afmt in ("opus", "flac"):
        import base64
        from mutagen.flac import FLAC, Picture
        pic = None
        if cover:
            pic = Picture()
            pic.type, pic.mime, pic.data = 3, "image/jpeg", cover
        if afmt == "flac":
            f = FLAC(path)
        else:
            from mutagen.oggopus import OggOpus
            f = OggOpus(path)
        f["title"], f["artist"], f["albumartist"] = title, artist, artist
        if album:
            f["album"] = album
        if track_no:
            f["tracknumber"] = str(track_no)
        if pic is not None:
            if afmt == "flac":
                f.clear_pictures()
                f.add_picture(pic)
            else:
                f["metadata_block_picture"] = [base64.b64encode(pic.write()).decode("ascii")]
        f.save()
        return
    if afmt == "wav":
        from mutagen.id3 import APIC, TALB, TIT2, TPE1
        from mutagen.wave import WAVE
        f = WAVE(path)
        if f.tags is None:
            f.add_tags()
        f.tags.add(TIT2(encoding=3, text=title))
        f.tags.add(TPE1(encoding=3, text=artist))
        if album:
            f.tags.add(TALB(encoding=3, text=album))
        if cover:
            f.tags.add(APIC(encoding=0, mime="image/jpeg", type=3, desc="", data=cover))
        f.save()


# ====================================================================== bitta qo'shiq
def process_track(track: Track, dest_dir: str, *, kbps: int = 320, number: int | None = None,
                  total: int | None = None, width: int = 2, translit: bool = False,
                  max_len: int = 100, force: bool = False, cancel: threading.Event | None = None,
                  progress=None, workdir: str | None = None, normalize: bool = False) -> tuple[str, bool]:
    """Qaytaradi: (mp3 yo'li, rostdan_yuklandi_mi). Fayl allaqachon bor bo'lsa (va force yo'q) -
    qayta yuklanmaydi. workdir berilsa (navbat elementi papkasi) - u yerdagi .part dan davom etadi va
    muvaffaqiyatsizlikda chala fayllar o'chirilmaydi."""
    artist = track.artist_text or track.main_artist
    title = track.file_title
    if translit:
        artist, title = cyr_to_lat(artist), cyr_to_lat(title)
    fname = make_filename(artist, title, number, width=width, max_len=fit_name(dest_dir, max_len), translit=translit)
    os.makedirs(dest_dir, exist_ok=True)
    final = claim_path(os.path.join(dest_dir, fname), track.key, track.video_id)
    if os.path.isfile(final) and os.path.getsize(final) <= 10_000:
        pass  # chala/buzuq qoldiq: ustiga yoziladi
    else:
        final, skip = resolve_existing(final, force, "skip")
        if skip:
            return final, False
        final = claim_path(final, track.key, track.video_id)

    own = workdir is None
    work = workdir or os.path.join(cache_dir(), "work", f"{track.video_id}-{uuid.uuid4().hex[:6]}")
    os.makedirs(work, exist_ok=True)
    ok = False
    try:
        def p_dl(x):
            if progress:
                progress(0.02 + 0.80 * x)
        p_dl.bytes = getattr(progress, "bytes", None)

        covers = [track.cover]
        if "i.ytimg.com" in (track.cover or ""):
            covers = [f"https://i.ytimg.com/vi/{track.video_id}/maxresdefault.jpg", track.cover]
        cover_ready = fetch_cover_async(covers)
        src, info = fetch_audio(track.video_id, work, cancel, p_dl)
        network_done(progress)
        if progress:
            progress(0.85)
        # konvertatsiya alohida papkada: uzilsa faqat shu qadam qayta bajariladi, yuklangan audio qoladi
        conv = os.path.join(work, "conv")
        os.makedirs(conv, exist_ok=True)
        mp3 = os.path.join(conv, "out.mp3")
        to_mp3(src, mp3, kbps, cancel, normalize=normalize)
        if progress:
            progress(0.95)
        cover = cover_ready() or fetch_cover([info.get("thumbnail") or ""])
        album = track.album or ""
        if translit:
            album = cyr_to_lat(album)
        write_tags(mp3, title, artist, album, cover, number, total, v1=translit)
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        place(mp3, final)
        if progress:
            progress(1.0)
        ok = True
        return final, True
    finally:
        if own or ok:
            shutil.rmtree(work, ignore_errors=True)


def unique_path(path: str) -> str:
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    for i in itertools.count(2):
        cand = f"{base} ({i}){ext}"
        if not os.path.exists(cand):
            return cand
    return path


def make_zip(files: list[str], zip_path: str, append: bool = False) -> str:
    """MP3 allaqachon siqilgan, shuning uchun ZIP_STORED (tez). Nomlar UTF-8.
    Avval yonidagi .part ga yoziladi: disk to'lsa yoki dastur yopilsa, tayyor (avvalgi) arxiv buzilmaydi."""
    tmp = zip_path + ".part"
    try:
        append = append and os.path.isfile(zip_path)
        if append:
            shutil.copyfile(zip_path, tmp)
        with zipfile.ZipFile(tmp, "a" if append else "w", compression=zipfile.ZIP_STORED) as z:
            existing = set(z.namelist())
            for f in files:
                arc = os.path.basename(f)
                if arc in existing:
                    stem, ext = os.path.splitext(arc)
                    n = 2
                    while f"{stem} ({n}){ext}" in existing:
                        n += 1
                    arc = f"{stem} ({n}){ext}"
                z.write(f, arc)
                existing.add(arc)
        os.replace(tmp, zip_path)
    except Exception:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise
    return zip_path


# ====================================================================== navbat
# HTTP 429 / "Sign in to confirm": partiya parallel sonini shu qiymatga tushiradi, hamma ishchilar
# THROTTLE_WAIT oralig'idagi tasodifiy vaqt kutadi, qo'shiq THROTTLE_RETRIES martagacha qayta uriniladi.
THROTTLE_PARALLEL = 2
THROTTLE_WAIT = (30.0, 60.0)
THROTTLE_RETRIES = 3

# Internet uzilishi: element "Internet kutilmoqda" bo'ladi, shu oraliqda aloqa tekshiriladi, qaytgach o'zi davom
# etadi (urinishlar sarflanmaydi). Aloqa bor-u, xato tarmoqqa o'xshasa - NET_MAX_FALSE martadan keyin "xato".
NET_RETRY = (15.0, 30.0)
NET_MAX_FALSE = 3


def probe_target(track) -> tuple[str, int]:
    from urllib.parse import urlparse
    url = getattr(track, "url", "") or watch_url(track.video_id)
    p = urlparse(url)
    return p.hostname or "www.youtube.com", p.port or (80 if p.scheme == "http" else 443)


def net_available(host: str, port: int, timeout: float = 5.0) -> bool:
    import socket
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        pass
    # internetga faqat tizim proksisi (VPN dasturi) orqali chiqiladigan kompyuterda to'g'ridan-to'g'ri ulanish o'tmaydi
    import urllib.request
    if not {"http", "https", "all", "socks"} & set(urllib.request.getproxies()):
        return False
    import requests
    try:
        requests.head(f"{'http' if port == 80 else 'https'}://{host}:{port}/", timeout=timeout)
        return True
    except requests.RequestException:
        return False


NET_PROBE = net_available   # testlar almashtirishi mumkin


class _Gate:
    """O'zgaruvchan chegarali semafor + umumiy pauza (YouTube cheklovi paytida hech kim yangi so'rov boshlamaydi)."""

    def __init__(self, limit: int):
        self.limit = max(1, limit)
        self.active = 0
        self.pause_until = 0.0
        self._cv = threading.Condition()

    def lower(self, limit: int, pause: float) -> float:
        with self._cv:
            self.limit = max(1, min(self.limit, limit))
            self.pause_until = max(self.pause_until, time.monotonic() + pause)
            self._cv.notify_all()
            return self.pause_until

    def acquire(self, *cancels: threading.Event) -> bool:
        with self._cv:
            while not any(c.is_set() for c in cancels):
                now = time.monotonic()
                if now < self.pause_until:
                    self._cv.wait(min(0.5, self.pause_until - now))
                elif self.active >= self.limit:
                    self._cv.wait(0.5)
                else:
                    self.active += 1
                    return True
            return False

    def release(self):
        with self._cv:
            self.active -= 1
            self._cv.notify_all()


def log_error(what: str, exc: BaseException) -> None:
    """error.log ga bitta qisqa qator ("Muammo haqida xabar" tahlili uchun). Fayl yo'li va havola parametrlari yozilmaydi."""
    from .report import sanitize
    from .updater import current_version
    text = re.sub(r"\s+", " ", f"{type(exc).__name__}: {exc}")
    text = re.sub(r"(?<![A-Za-z])[A-Za-z]:[\\/].*|(?<![\w:/.])/(?!/).*", "<path>", text)
    text = re.sub(r"(https?://[^\s?]+)\?\S*", r"\1", text)
    append_log(f"download: {what} client=default yt-dlp={current_version()}: {sanitize(text)[:200]}")


def network_done(progress) -> None:
    """Qo'shiq yuklab bo'lindi, endi faqat kodlash: "bir vaqtda yuklash" joyi keyingi qo'shiqqa beriladi."""
    f = getattr(progress, "network_done", None)
    if f is not None:
        f()


@dataclass
class Item:
    track: Track
    number: int | None = None
    status: str = ST_WAIT
    progress: float = 0.0
    message: str = ""
    path: str = ""
    uid: str = field(default_factory=lambda: uuid.uuid4().hex[:12])   # chala fayllar papkasi nomi
    # ish vaqtidagi holat (saqlanmaydi)
    stop: threading.Event = field(default_factory=threading.Event, repr=False, compare=False)
    stop_reason: str = ""     # pause | cancel | shutdown
    owned: bool = False       # biror ishchi shu element bilan band (kutish paytida ham)
    meter: RateMeter = field(default_factory=RateMeter, repr=False, compare=False)  # tezlik/hajm/qolgan vaqt
    size: int = 0             # tayyor faylning hajmi (bayt), saralash uchun


@dataclass
class Batch:
    id: str
    name: str
    items: list[Item]
    zip: bool
    numbering: bool
    force: bool
    out_dir: str
    kbps: int
    translit: bool
    max_len: int
    parallel: int
    created: float = field(default_factory=time.time)
    cancel: threading.Event = field(default_factory=threading.Event)
    finished: bool = False
    zip_path: str = ""
    target_dir: str = ""
    staging: str = ""
    throttle_events: int = 0
    scheduled: bool = False   # navbatda yoki ishlamoqda
    normalize: bool = False   # ovozni tenglash (faqat audio)
    poke: threading.Event = field(default_factory=threading.Event, repr=False, compare=False)  # ish bor: qarab chiqilsin

    @property
    def total(self) -> int:
        return len(self.items)

    def counts(self) -> dict:
        c = {ST_WAIT: 0, ST_RUN: 0, ST_DONE: 0, ST_ERR: 0, ST_SKIP: 0, ST_CANCEL: 0, ST_PAUSE: 0, ST_NET: 0}
        for it in self.items:
            c[it.status] = c.get(it.status, 0) + 1
        return c

    @property
    def complete(self) -> bool:
        """Hamma element tugagan (to'xtatilgani ham yo'q)."""
        return all(it.status in ST_FINAL for it in self.items)

    @property
    def unzipped(self) -> bool:
        """Yuklangan qo'shiqlar vaqtinchalik papkada: ZIP hali yasalmagan (navbatda, xato bergan yoki dastur yopilgan)."""
        return self.zip and any(it.path and os.path.dirname(it.path) == self.staging for it in self.items)

    def overall(self) -> float:
        if not self.items:
            return 1.0
        s = 0.0
        for it in self.items:
            s += 1.0 if it.status in ST_FINAL else it.progress
        return s / len(self.items)


class DownloadManager(QObject):
    batch_added = Signal(object)
    item_changed = Signal(str, str)        # batch_id, video_id
    batch_changed = Signal(str)            # batch_id (umumiy progress)
    batch_finished = Signal(str)
    history_changed = Signal()
    ytdlp_outdated = Signal(str)          # YouTube o'zgargan bo'lishi mumkin -> yangilashni taklif qilish
    login_needed = Signal(str)            # video faqat akkaunt bilan ochiladi (nomi) -> kukilarni taklif qilish
    throttled = Signal(str, int)          # batch_id, yangi parallel soni

    def __init__(self, settings, history, processor=None, store=None):
        super().__init__()
        self.settings = settings
        self.history = history
        self.batches: list[Batch] = []
        self._queue: list[Batch] = []
        self._cv = threading.Condition()
        self._lock = threading.RLock()
        self._closing = False
        self._wake_gen = 0
        self._running = 0                  # hozir ishlayotgan partiyalar
        self._gates = (_Gate(1), _Gate(1))   # (yuklash, kodlash) joylari - hamma partiyaga umumiy
        self._processor = processor or process_any
        self._zip_lock = threading.Lock()    # bir xil nomli ikki partiya bir vaqtda bitta arxivga yozmasin
        self._last_emit: dict[tuple, float] = {}
        self._latest: dict[str, Item] = {}
        self._latest_base: dict[str, Item] = {}
        self.store = store                 # QueueStore yoki None (testlar)
        if store is not None:
            store._snapshot = lambda: list(self.batches)
        self._thread = threading.Thread(target=self._loop, daemon=True, name="dl-manager")
        self._thread.start()

    # ------------------------------------------------------------ public
    def out_dir(self) -> str:
        d = self.settings.get("download_dir")
        if not d:
            from PySide6.QtCore import QStandardPaths
            music = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation)
            base = music or os.path.expanduser("~")
            legacy = os.path.join(base, "MusicYukla")  # eski versiya yuklagan joy: o'sha papka davom etadi
            d = legacy if os.path.isdir(legacy) else os.path.join(base, "YuklaPro")
        return d

    def enqueue(self, tracks: list[Track], name: str, zip_: bool, numbering: bool,
                force: bool = False) -> Batch | None:
        items, seen = [], set()
        for tr in tracks:
            if tr.video_id in seen:
                continue
            seen.add(tr.video_id)
            items.append(Item(track=tr))
        if not items:
            return None
        # bitta partiya ichida bir xil kalitli qo'shiqlar ikki marta yuklanmasin
        keys = set()
        n = 0
        for it in items:
            k = it.track.key
            if k in keys:
                it.status, it.message = ST_SKIP, t("st_dup")
                continue
            keys.add(k)
            if not force and self.history.is_downloaded(it.track):
                it.status, it.message = ST_SKIP, t("st_already")
                continue
            n += 1
            it.number = n if numbering else None
        b = Batch(id=uuid.uuid4().hex[:10], name=name or "YuklaPro", items=items, zip=zip_,
                  numbering=numbering, force=force, out_dir=self.out_dir(),
                  kbps=int(self.settings.get("quality")), translit=bool(self.settings.get("translit_filenames")),
                  max_len=int(self.settings.get("max_name_len")), parallel=int(self.settings.get("parallel")),
                  normalize=bool(self.settings.get("normalize")))
        self._add_batch(b)
        self._schedule(b)
        return b

    def restore(self, resume: bool = True) -> int:
        """queue.json dagi tugallanmagan partiyalarni tiklaydi. resume=False: kutayotganlar to'xtatilgan
        holatda qoladi (foydalanuvchi ▶ bosadi). Qaytaradi: tiklangan elementlar soni."""
        if self.store is None:
            return 0
        from .queue_store import track_from_dict
        n = 0
        for bd in self.store.load():
            try:
                items = []
                for d in bd.get("items") or []:
                    st = d.get("status") or ST_WAIT
                    if st in (ST_RUN, ST_NET):
                        st = ST_WAIT
                    if st == ST_WAIT and not resume:
                        st = ST_PAUSE
                    items.append(Item(track=track_from_dict(d["track"]), number=d.get("number"), status=st,
                                      message=d.get("message") or "", path=d.get("path") or "",
                                      uid=d.get("uid") or uuid.uuid4().hex[:12], size=int(d.get("size") or 0)))
                if not items or any(b.id == bd.get("id") for b in self.batches):
                    continue
                b = Batch(id=bd["id"], name=bd.get("name") or "YuklaPro", items=items, zip=bool(bd.get("zip")),
                          numbering=bool(bd.get("numbering")), force=bool(bd.get("force")),
                          out_dir=bd.get("out_dir") or self.out_dir(), kbps=int(bd.get("kbps") or 320),
                          translit=bool(bd.get("translit")), max_len=int(bd.get("max_len") or 100),
                          parallel=int(bd.get("parallel") or self.settings.get("parallel")),
                          created=float(bd.get("created") or time.time()), zip_path=bd.get("zip_path") or "",
                          target_dir=bd.get("target_dir") or "", staging=bd.get("staging") or "",
                          normalize=bool(bd.get("normalize", self.settings.get("normalize"))))
            except (KeyError, TypeError, ValueError, AttributeError):
                continue  # bitta buzilgan yozuv qolganlarini to'xtatmasin
            n += sum(1 for it in items if it.status not in ST_FINAL)
            # hammasi yuklangan, lekin ZIP yasalayotganda dastur yopilgan bo'lsa - ZIP endi yasaladi
            b.finished = not (any(it.status == ST_WAIT for it in items)
                              or b.complete and b.unzipped and any(it.status == ST_DONE for it in items))
            self._add_batch(b)
            if not b.finished:
                self._schedule(b)
        self._persist()
        return n

    def retry_failed(self, batch_id: str) -> Batch | None:
        b = self.get(batch_id)
        if not b or not b.finished:
            return None
        failed = [it for it in b.items if it.status in (ST_ERR, ST_CANCEL)]
        if not failed:
            return None
        with self._lock:
            for it in failed:
                it.status, it.progress, it.message = ST_WAIT, 0.0, ""
        for it in failed:
            self.item_changed.emit(b.id, it.track.video_id)
        self._schedule(b)
        self._persist()
        return b

    def cancel(self, batch_id: str | None = None):
        """Bekor qilish: chala fayllar o'chiriladi."""
        for b in list(self.batches):
            if batch_id is None or b.id == batch_id:
                with self._lock:
                    b.cancel.set()
                    for it in b.items:
                        self._stop_item(b, it, "cancel")
        self._persist()

    def pause_item(self, batch_id: str, uid: str):
        b, it = self._find(batch_id, uid)
        if it is not None:
            with self._lock:
                self._stop_item(b, it, "pause")
            self._persist()

    def resume_item(self, batch_id: str, uid: str):
        b, it = self._find(batch_id, uid)
        if it is None or it.status != ST_PAUSE:
            return
        with self._lock:
            it.status, it.message = ST_WAIT, ""
        self._emit_item(b, it, True)
        self._schedule(b)

    def pause_all(self):
        for b in list(self.batches):
            with self._lock:
                for it in b.items:
                    self._stop_item(b, it, "pause")
        self._persist()

    def resume_all(self):
        for b in list(self.batches):
            changed = False
            with self._lock:
                for it in b.items:
                    if it.status == ST_PAUSE:
                        it.status, it.message = ST_WAIT, ""
                        changed = True
            if changed:
                for it in b.items:
                    self.item_changed.emit(b.id, it.track.video_id)
                self._schedule(b)
        self._persist()

    def shutdown(self, timeout: float = 6.0) -> bool:
        """Dastur yopilmoqda: ishlayotganlar to'xtatiladi, lekin keyingi ochilishda davom etish uchun
        "kutmoqda" bo'lib saqlanadi (.part qoladi). Qaytaradi: hammasi vaqtida to'xtadimi."""
        with self._lock:
            self._closing = True
            for b in self.batches:
                b.cancel.set()
                for it in b.items:
                    if it.owned or it.status in (ST_RUN, ST_NET):
                        it.stop_reason = "shutdown"
                        it.stop.set()
        end = time.monotonic() + timeout
        while time.monotonic() < end and any(it.owned for b in self.batches for it in b.items):
            time.sleep(0.05)
        stopped = not any(it.owned for b in self.batches for it in b.items)
        self.flush()
        return stopped

    def reopen(self):
        """shutdown() bekor qilindi (masalan qayta ishga tushirish muvaffaqiyatsiz): yuklashlar davom etadi."""
        with self._lock:
            self._closing = False
            for b in self.batches:
                b.cancel = threading.Event()
        for b in list(self.batches):
            if any(it.status == ST_WAIT for it in b.items):
                self._schedule(b)

    def flush(self):
        if self.store is not None:
            try:
                self.store.flush()
            except OSError:
                pass

    def get(self, batch_id: str) -> Batch | None:
        return next((b for b in self.batches if b.id == batch_id), None)

    def active(self) -> bool:
        """Hali yuklanayotgan yoki navbatda turgan element bormi (to'xtatilganlar hisobga olinmaydi)."""
        return any(it.status in ST_PENDING for b in self.batches for it in b.items)

    def has_paused(self) -> bool:
        return any(it.status == ST_PAUSE for b in self.batches for it in b.items)

    def track_state(self, video_id: str) -> tuple[str, float, str] | None:
        """Ro'yxatlarda ko'rsatish uchun oxirgi holat."""
        it = self._latest.get(video_id) or self._latest_base.get(video_id)
        return (it.status, it.progress, it.message) if it else None

    def clear_finished(self):
        self.batches = [b for b in self.batches if not (b.finished and b.complete)]
        alive = {id(it) for b in self.batches for it in b.items}
        self._latest = {k: v for k, v in self._latest.items() if id(v) in alive}
        self._latest_base = {k: v for k, v in self._latest_base.items() if id(v) in alive}
        self._persist()

    # ------------------------------------------------------------ ichki
    def _add_batch(self, b: Batch):
        for it in b.items:
            self._latest[it.track.video_id] = it
            base = getattr(it.track, "base", "")
            if base:
                self._latest_base[base] = it
        self.batches.append(b)
        self.batch_added.emit(b)

    def _find(self, batch_id: str, uid: str):
        b = self.get(batch_id)
        if b is None:
            return None, None
        return b, next((it for it in b.items if it.uid == uid), None)

    def _schedule(self, b: Batch):
        with self._lock:
            if self._closing:
                return
            b.finished = False
            if b.scheduled:
                b.poke.set()     # ishlab turgan partiya yangi "kutmoqda" elementlarni o'zi oladi
                return
            b.scheduled = True
            b.cancel = threading.Event()
        self.batch_changed.emit(b.id)
        with self._cv:
            self._queue.append(b)
            self._cv.notify()
        self._persist()

    def _stop_item(self, b: Batch, it: Item, reason: str):
        """_lock ostida chaqiriladi. Ishlayotgan bo'lsa - signal beradi, aks holda holatni darhol o'zgartiradi."""
        if it.status in ST_FINAL:
            return
        if reason == "pause" and it.status == ST_PAUSE:
            return
        if it.owned:
            it.stop_reason = reason
            it.stop.set()
            return
        if reason == "cancel":
            it.status, it.message, it.progress, it.path = ST_CANCEL, t("st_cancelled"), 0.0, ""
            self._remove_partial(it)
        elif reason == "pause" and it.status == ST_WAIT:
            it.status, it.message = ST_PAUSE, ""
        self._emit_item(b, it, True)

    @staticmethod
    def _remove_partial(it: Item):
        from .queue_store import item_workdir
        shutil.rmtree(item_workdir(it.uid), ignore_errors=True)

    def _persist(self):
        if self.store is not None:
            self.store.mark_dirty()

    def _emit_item(self, b: Batch, it: Item, force: bool = False):
        k = (b.id, it.track.video_id)
        now = time.monotonic()
        if force or now - self._last_emit.get(k, 0) > 0.2:
            self._last_emit[k] = now
            self.item_changed.emit(b.id, it.track.video_id)
            self.batch_changed.emit(b.id)
        if force:
            self._persist()

    def _loop(self):
        while True:
            with self._cv:
                while not self._queue:
                    self._cv.wait()
                b = self._queue.pop(0)
            idle = threading.Event()
            threading.Thread(target=self._run, args=(b, idle), daemon=True, name=f"dl-{b.id}").start()
            idle.wait()      # keyingi partiya bu partiyada boshlanmagan qo'shiq qolmagach boshlanadi (bo'sh joylarga)

    def _run(self, b: Batch, idle: threading.Event):
        with self._lock:
            if not self._running:
                self._gates = (_Gate(b.parallel), _Gate(b.parallel))
            self._running += 1
        try:
            self._run_batch(b, idle)
        except Exception as e:  # kutilmagan xato: partiya yopilsin, ilova ishlayversin
            log_error(f"batch of {b.total}", e)
            with self._lock:
                failed = [it for it in b.items if it.status in ST_PENDING]
                for it in failed:
                    it.status, it.message = ST_ERR, friendly(e)
                    it.owned = False
                b.scheduled = False
            for it in failed:
                self._emit_item(b, it, True)
        with self._lock:
            self._running -= 1
            b.finished = not any(it.status in ST_PENDING for it in b.items)
        idle.set()
        self._persist()
        self.batch_changed.emit(b.id)
        if not self._closing:
            self.batch_finished.emit(b.id)

    def _waiting(self, b: Batch) -> Item | None:
        """_lock ostida: navbatdagi boshlanmagan element."""
        if self._closing or b.cancel.is_set():
            return None
        return next((it for it in b.items if it.status == ST_WAIT and not it.owned), None)

    def _claim(self, b: Batch) -> Item | None:
        with self._lock:
            it = self._waiting(b)
            if it is not None:
                it.owned = True
                it.stop = threading.Event()
                it.stop_reason = ""
            return it

    def wake(self):
        """Kompyuter uyqudan uyg'ondi (yoki tarmoq o'zgardi): "Internet kutilmoqda" elementlari darhol tekshiradi."""
        self._wake_gen += 1

    def _net_wait(self, b: Batch, it: Item, host: tuple[str, int]):
        """Aloqa qaytguncha kutadi (NET_RETRY oralig'ida tekshirib). ⏸/bekor qilish darhol ishlaydi."""
        import random
        it.status, it.message = ST_NET, ""
        self._emit_item(b, it, True)
        while not it.stop.is_set():
            gen = self._wake_gen
            end = time.monotonic() + random.uniform(*NET_RETRY)
            while not it.stop.is_set() and time.monotonic() < end and gen == self._wake_gen:
                it.stop.wait(0.5)
            if it.stop.is_set():
                return
            if NET_PROBE(*host):
                return

    def _finish_stop(self, b: Batch, it: Item):
        reason = it.stop_reason or ("shutdown" if self._closing else "cancel")
        with self._lock:
            if reason == "pause":
                it.status, it.message = ST_PAUSE, ""
            elif reason == "shutdown":
                it.status, it.message = ST_WAIT, ""
            else:
                it.status, it.message, it.progress, it.path = ST_CANCEL, t("st_cancelled"), 0.0, ""
                self._remove_partial(it)

    def _run_batch(self, b: Batch, idle: threading.Event):
        from .queue_store import item_workdir
        safe_name = sanitize_filename(b.name, 80, b.translit) or "YuklaPro"
        if b.zip:
            if not b.staging:
                b.staging = os.path.join(b.out_dir, f".musicyukla_{b.id}")
            dest = b.staging
        else:
            dest = os.path.join(b.out_dir, safe_name)
        b.target_dir = b.out_dir if b.zip else dest
        try:
            os.makedirs(dest, exist_ok=True)
        except OSError as e:
            raise UserError(t("err_folder", path=dest, err=str(e))) from e

        total_numbered = sum(1 for it in b.items if it.number)
        width = max(2, len(str(total_numbered or 1)))
        gate, enc = self._gates
        outdated_sent = [False]
        login_sent = [False]

        def handle(it: Item):
            attempt = 0
            net_false = [0]
            slot = gate            # birinchi urinish uchun joy allaqachon olingan (pastdagi sikl)
            while True:
                if slot is None and gate.acquire(b.cancel, it.stop):
                    slot = gate
                if slot is None or it.stop.is_set():
                    if slot is not None:
                        slot.release()
                    return self._finish_stop(b, it)
                it.status, it.progress, it.message = ST_RUN, max(it.progress, 0.01), ""
                self._emit_item(b, it, True)

                def prog(x):
                    it.progress = x
                    self._emit_item(b, it)

                def prog_bytes(done, total):
                    it.meter.update(done, total)
                    self._emit_item(b, it)

                def net_done():
                    nonlocal slot
                    slot.release()
                    slot = None
                    if not enc.acquire(b.cancel, it.stop):
                        raise Cancelled()
                    slot = enc
                prog.bytes, prog.network_done = prog_bytes, net_done
                it.meter.reset()

                err = None
                stopped = False
                try:
                    if b.zip and it.path and os.path.isfile(it.path):   # yuklangan, faqat ZIP yasalmagan edi
                        path, fresh = it.path, True
                    else:
                        path, fresh = self._processor(
                            it.track, dest, kbps=b.kbps, number=it.number,
                            total=total_numbered or None, width=width, translit=b.translit,
                            max_len=b.max_len, force=b.force, cancel=it.stop, progress=prog,
                            workdir=item_workdir(it.uid), normalize=b.normalize)
                    it.path, it.progress = path, 1.0
                    it.size = file_size(path) or it.meter.total
                    it.meter.speed = 0.0
                    it.status = ST_DONE
                    it.message = "" if fresh else t("st_exists")
                    if not b.zip:          # ZIP bo'lsa - arxiv tayyor bo'lgach
                        self.history.add(it.track, path)
                        self.history_changed.emit()
                except Cancelled:
                    stopped = True
                except Exception as e:
                    if it.stop.is_set():
                        stopped = True
                    else:
                        err = e
                finally:
                    if slot is not None:
                        slot.release()
                        slot = None
                if stopped:
                    return self._finish_stop(b, it)

                if err is not None and is_throttle(err) and attempt < THROTTLE_RETRIES:
                    # YouTube cheklovi: hamma sekinlashadi, shu qo'shiq kutib qayta uriniladi
                    attempt += 1
                    import random
                    old = gate.limit
                    until = gate.lower(THROTTLE_PARALLEL, random.uniform(*THROTTLE_WAIT))
                    b.throttle_events += 1
                    if gate.limit != old:
                        self.throttled.emit(b.id, gate.limit)
                    it.status, it.progress = ST_WAIT, 0.0
                    while not it.stop.is_set() and time.monotonic() < until:
                        it.message = t("st_throttle", s=int(until - time.monotonic()) + 1, n=attempt,
                                       total=THROTTLE_RETRIES)
                        self._emit_item(b, it, True)
                        it.stop.wait(1.0)
                    continue
                if err is not None and is_network(err) and net_false[0] < NET_MAX_FALSE:
                    host = probe_target(it.track)
                    if NET_PROBE(*host):
                        # aloqa bor-u, ulanish uzildi (masalan uyg'ongandan keyin): qisqa kutib qayta urinish
                        net_false[0] += 1
                        it.stop.wait(2.0)
                        continue
                    self._net_wait(b, it, host)
                    continue
                if err is not None:
                    it.status, it.message = ST_ERR, friendly(err)
                    if is_outdated(err) and not outdated_sent[0]:
                        outdated_sent[0] = True
                        self.ytdlp_outdated.emit(it.message)
                    elif needs_login(err) and not login_site(err) and not login_sent[0]:
                        login_sent[0] = True
                        self.login_needed.emit(it.track.title or "")
                    log_error(it.track.video_id, err)
                return

        live = 0                 # ishlayotgan qo'shiqlar (yuklanayotgan + kodlanayotgan)

        def work(it: Item):
            nonlocal live
            try:
                handle(it)
            finally:
                with self._lock:
                    it.owned = False
                    live -= 1
                self._emit_item(b, it, True)
                b.poke.set()

        while True:
            b.poke.clear()
            with self._lock:
                more = self._waiting(b) is not None
                if not more and not live:
                    b.scheduled = False
                    break
            if not more:
                idle.set()
            elif live < 2 * max(1, b.parallel):     # yuklash - parallel ta, qolgani kodlashni kutayotganlar (ko'payib ketmasin)
                if gate.acquire(b.cancel):
                    it = self._claim(b)
                    if it is None:
                        gate.release()
                        continue
                    with self._lock:
                        live += 1
                    threading.Thread(target=work, args=(it,), daemon=True, name=f"dl-{b.id}-{it.uid}").start()
                continue
            b.poke.wait()

        if b.zip and b.complete:
            self._zip_batch(b, safe_name)

    def _zip_batch(self, b: Batch, safe_name: str):
        for it in b.items:
            if os.path.dirname(it.path) == b.staging and not os.path.isfile(it.path):
                it.path = ""         # vaqtinchalik papkadan o'chirilgan
        items = [it for it in b.items if it.status == ST_DONE and os.path.dirname(it.path) == b.staging]
        if items:
            files = [it.path for it in items]
            try:
                with self._zip_lock:
                    target = b.zip_path or unique_path(os.path.join(b.out_dir, safe_name + ".zip"))
                    make_zip(files, target, append=bool(b.zip_path))
            except Exception as e:  # noqa: BLE001 - qo'shiqlar vaqtinchalik papkada qoladi: "qayta urinish" faqat ZIP yasaydi
                log_error(f"zip of {len(files)}", e)
                for it in items:
                    it.status, it.message = ST_ERR, friendly(e)
                    self._emit_item(b, it, True)
                return
            b.zip_path = target
            for it in items:
                it.path = target
                self.history.add(it.track, target)
            self.history_changed.emit()
            for f in files:
                try:
                    os.remove(f)
                except OSError:
                    pass
        if not b.unzipped:
            shutil.rmtree(b.staging, ignore_errors=True)
