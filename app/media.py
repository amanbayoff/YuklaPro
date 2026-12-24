"""YouTube qidiruvi, havola tahlili (yt-dlp qo'llaydigan barcha saytlar) va video/audio/rasm yuklash."""
from __future__ import annotations

import datetime
import html
import os
import re
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field, replace
from urllib.parse import urlparse

from .i18n import language, t
from .models import Track
from .paths import cache_dir
from .rate import report_bytes
from .textutil import clean_title, make_filename, sanitize_filename

# testlar uchun qo'shimcha yt-dlp sozlamalari (masalan enable_file_urls)
EXTRA_OPTS: dict = {}

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")

PLATFORMS = ["YouTube", "TikTok", "Instagram", "Pinterest", "VK", "Odnoklassniki", "Facebook",
             "X (Twitter)", "Snapchat", "SoundCloud", "Likee", "Twitch", "Vimeo", "Dailymotion",
             "Rutube", "Reddit", "Threads", "Bilibili"]

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


# ====================================================================== model
@dataclass
class Media(Track):
    url: str = ""
    base: str = ""            # "youtube:abc" — format qo'shilmagan id
    kind: str = "video"       # video | audio | image
    extractor: str = ""
    uploader: str = ""
    view_count: int = 0
    timestamp: int = 0
    image_url: str = ""
    playlist: str = ""
    opts: dict = field(default_factory=dict)

    def __post_init__(self):
        super().__post_init__()
        self.key = "media|" + self.video_id

    @property
    def badges(self) -> list[str]:
        out = []
        if self.kind == "image":
            out.append(t("kind_image"))
        elif self.kind == "audio":
            out.append(t("kind_audio"))
        return out


def fmt_signature(opts: dict) -> str:
    mode = opts.get("mode", "video")
    if mode == "video":
        return f"v{opts.get('height') or 'best'}{opts.get('container', 'mp4')}"
    if mode == "audio":
        return f"a{opts.get('kbps', 320)}{opts.get('afmt', 'mp3')}"
    return "orig"


def with_opts(m: Media, opts: dict) -> Media:
    """Yuklash uchun nusxa: id ga format qo'shiladi (bir video turli formatda yuklanishi mumkin)."""
    sig = "img" if m.kind == "image" else fmt_signature(opts)
    n = replace(m, opts=dict(opts), checked=False)
    n.video_id = f"{m.base}|{sig}"
    n.key = "media|" + n.video_id
    return n


# ====================================================================== formatlash
def fmt_count(n: int) -> str:
    if not n:
        return ""
    ru = language() == "ru"
    for lim, uz, rus in ((1e9, "mlrd", "млрд"), (1e6, "mln", "млн"), (1e3, "ming", "тыс.")):
        if n >= lim:
            v = n / lim
            s = f"{v:.1f}".rstrip("0").rstrip(".") if v < 10 else str(int(v))
            return f"{s.replace('.', ',')} {rus if ru else uz}"
    return str(n)


def fmt_duration(sec: int) -> str:
    if not sec:
        return ""
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def time_ago(ts: int) -> str:
    if not ts:
        return ""
    d = max(0, time.time() - ts)
    for sec, key in ((31536000, "ago_y"), (2592000, "ago_mo"), (604800, "ago_w"), (86400, "ago_d"),
                     (3600, "ago_h"), (60, "ago_min")):
        if d >= sec:
            return t(key, n=int(d // sec))
    return t("ago_now")


# ====================================================================== yt-dlp
def _ydl_opts(**extra) -> dict:
    from .downloader import ytdlp_base_opts
    o = ytdlp_base_opts()
    o.update(EXTRA_OPTS)
    o.update(extra)
    return o


def _best_thumb(info: dict) -> str:
    thumbs = [x for x in (info.get("thumbnails") or []) if isinstance(x, dict) and x.get("url")]
    if thumbs:
        thumbs.sort(key=lambda x: ((x.get("width") or 0) * (x.get("height") or 0), x.get("preference") or 0))
        return thumbs[-1]["url"]
    return info.get("thumbnail") or ""


def _yt_thumb(vid: str) -> str:
    return f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"


def _kind(info: dict) -> str:
    fmts = info.get("formats") or []
    if fmts:
        if any((f.get("vcodec") or "none") != "none" or (f.get("ext") in ("mp4", "webm", "mov", "mkv")
                                                          and f.get("acodec") is None) for f in fmts):
            return "video"
        if all((f.get("vcodec") == "none") for f in fmts):
            return "audio"
        return "video"
    ext = (info.get("ext") or "").lower()
    if "." + ext in IMG_EXT:
        return "image"
    if ext in ("mp3", "m4a", "opus", "ogg", "wav", "flac", "aac"):
        return "audio"
    if not info.get("url") and _best_thumb(info):
        return "image"
    return "video"


def media_from_info(info: dict, playlist: str = "") -> Media | None:
    vid = str(info.get("id") or "")
    url = info.get("webpage_url") or info.get("original_url") or info.get("url") or ""
    if not vid and not url:
        return None
    extractor = (info.get("extractor_key") or info.get("ie_key") or info.get("extractor") or "web").lower()
    if extractor.startswith("youtube"):
        extractor = "youtube"
    title = info.get("title") or info.get("fulltitle") or vid or url
    uploader = info.get("channel") or info.get("uploader") or info.get("creator") or info.get("artist") or ""
    kind = _kind(info) if info.get("formats") is not None or info.get("ext") else (
        "video" if extractor == "youtube" else info.get("_kind", "video"))
    thumb = _best_thumb(info)
    if extractor == "youtube" and vid:
        thumb = _yt_thumb(vid)
        if not url.startswith("http"):
            url = f"https://www.youtube.com/watch?v={vid}"
    ts = info.get("timestamp") or info.get("release_timestamp") or 0
    if not ts and info.get("upload_date"):
        try:
            ts = int(datetime.datetime.strptime(info["upload_date"], "%Y%m%d").timestamp())
        except ValueError:
            ts = 0
    base = f"{extractor}:{vid or url}"
    m = Media(video_id=base, title=str(title), artists=[uploader] if uploader else [],
              thumb=thumb, cover=thumb, views="", duration=fmt_duration(info.get("duration") or 0),
              is_video=False, source="link", url=url, base=base, kind=kind, extractor=extractor,
              uploader=uploader, view_count=int(info.get("view_count") or 0),
              timestamp=int(ts or 0), playlist=playlist,
              image_url=(info.get("url") if kind == "image" and info.get("url") else thumb))
    m.views = fmt_count(m.view_count)
    if m.views:
        m.views = t("views_n", n=m.views)
    return m


_CH_JUNK = re.compile(r"\s*(-\s*topic|official|vevo|music|channel|tv|uz|rasmiy|kanali|records)\s*$", re.I)


# ---------------------------------------------------------------- havola tahlili
URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)


def find_urls(text: str) -> list[str]:
    seen, out = set(), []
    for u in URL_RE.findall(text or ""):
        u = u.rstrip(").,;!?»”")
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


_GENERIC_IMG = re.compile(r"s\.pinimg\.com/images/|facebook_share_image|static\.cdninstagram\.com/rsrc|"
                          r"/rsrc\.php/|default_(share|og)|/logo[^/]*\.(png|jpe?g|svg)", re.I)


def _og_image(url: str) -> dict | None:
    """yt-dlp video topmasa: sahifadagi og:image (Instagram/Pinterest rasmlari)."""
    import requests  # kechiktirilgan import: ilova tezroq ochiladi
    r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "en"}, timeout=20)
    if r.status_code != 200:
        return None
    page = r.text
    img = None
    for prop in ("og:image:secure_url", "og:image", "twitter:image"):
        m = re.search(r'<meta[^>]+(?:property|name)=["\']%s["\'][^>]+content=["\']([^"\']+)' % re.escape(prop), page, re.I) \
            or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']%s["\']' % re.escape(prop), page, re.I)
        if m:
            img = html.unescape(m.group(1))
            break
    if not img or _GENERIC_IMG.search(img):
        return None  # sayt logotipi (post topilmadi) - rasm sifatida yuklanmasin
    tm = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']*)', page, re.I)
    title = html.unescape(tm.group(1)) if tm else ""
    host = re.sub(r"^www\.", "", urlparse(url).netloc)
    return {"id": re.sub(r"\W+", "_", url)[-60:], "title": title or host, "url": img, "ext": "jpg",
            "webpage_url": url, "extractor_key": host.split(".")[0] or "web", "thumbnail": img,
            "uploader": host}


INFO_TTL = 1800      # YouTube havolalari ~6 soat yashaydi; yarim soatdan keyin baribir qayta tahlil qilinadi
_analyzed: dict[str, tuple[float, dict]] = {}   # base -> (vaqt, yt-dlp javobi)


def _remember(base: str, info: dict) -> None:
    """Hozirgina tahlil qilingan YouTube videosi: yuklashda ikkinchi marta tahlil qilinmaydi (~5-10 s tejaladi)."""
    import yt_dlp
    info = {k: v for k, v in info.items() if k not in ("automatic_captions", "subtitles", "heatmap")}
    while len(_analyzed) >= 20:
        _analyzed.pop(next(iter(_analyzed)), None)
    _analyzed[base] = (time.time(), yt_dlp.YoutubeDL.sanitize_info(info, True))


def _fetch(ydl, m: Media, cancel) -> None:
    ts, info = _analyzed.pop(m.base, (0, None))
    if info and time.time() - ts < INFO_TTL:
        try:
            ydl.process_ie_result(info, download=True)
            return
        except Exception:  # noqa: BLE001 - havola eskirgan bo'lishi mumkin: quyida odatdagidek qayta olinadi
            if cancel is not None and cancel.is_set():
                raise
    ydl.extract_info(m.url, download=True)


def analyze(url: str) -> dict:
    """Qaytaradi: {"title", "items": [Media], "playlist": bool}."""
    import yt_dlp
    opts = _ydl_opts(extract_flat="in_playlist", skip_download=True, ignore_no_formats_error=True)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:
        low = str(e).lower()
        if any(w in low for w in ("no video", "unsupported url", "no media", "there is no video",
                                  "requested format is not available")):
            og = _og_image(url)
            if og:
                m = media_from_info(og)
                m.kind = "image"
                m.image_url = og["url"]
                return {"title": m.title, "items": [m], "playlist": False}
        raise
    if info.get("_type") in ("playlist", "multi_video") or info.get("entries") is not None:
        title = info.get("title") or info.get("id") or "Playlist"
        items = []
        for e in info.get("entries") or []:
            if not e:
                continue
            m = media_from_info(e, playlist=title)
            if m:
                if not m.url.startswith("http") and e.get("url", "").startswith("http"):
                    m.url = e["url"]
                items.append(m)
        return {"title": title, "items": items, "playlist": True}
    m = media_from_info(info)
    if m is None:
        raise RuntimeError("no media")
    if m.kind == "image" and not m.image_url:
        m.image_url = _best_thumb(info)
    if m.extractor == "youtube" and info.get("formats"):
        _remember(m.base, info)
    return {"title": m.title, "items": [m], "playlist": False}


# ====================================================================== yuklash
def _video_format(h: int, container: str) -> tuple[str, str]:
    hf = f"[height<={h}]" if h else ""
    if container == "mp4":
        # TikTok va boshqalarda faqat birlashgan oqimlar bor: avval H.264 (HEVC ko'p pleerlarda ochilmaydi)
        h264 = "[vcodec~='^(avc|h264)']"
        return (f"bv*{hf}[vcodec^=avc1]+ba[ext=m4a]/bv*{hf}[ext=mp4]+ba[ext=m4a]/b{hf}{h264}"
                f"/bv*{hf}+ba/b{hf}/b{h264}/bv*+ba/b", "mp4")
    if container == "webm":
        return f"bv*{hf}[ext=webm]+ba[ext=webm]/bv*{hf}+ba/b{hf}/bv*+ba/b", "webm/mkv"
    return f"bv*{hf}+ba/b{hf}/bv*+ba/b", "mkv"


def _pick_output(workdir: str) -> str | None:
    files = []
    for f in os.listdir(workdir):
        p = os.path.join(workdir, f)
        ext = os.path.splitext(f)[1].lower()
        if os.path.isfile(p) and ext not in (".part", ".ytdl", ".json", ".temp") and not f.endswith(".part"):
            files.append(p)
    media = [p for p in files if os.path.splitext(p)[1].lower() not in IMG_EXT]
    pool = media or files
    return max(pool, key=os.path.getsize) if pool else None


def _download_image(m: Media, workdir: str, cancel, progress) -> str:
    url = m.image_url or m.thumb
    if not url:
        raise RuntimeError("no image url")
    import requests
    r = requests.get(url, headers={"User-Agent": UA, "Referer": m.url}, timeout=30, stream=True)
    r.raise_for_status()
    ctype = r.headers.get("content-type", "")
    ext = {"image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}.get(ctype.split(";")[0], "")
    if not ext:
        ext = os.path.splitext(url.split("?")[0])[1].lower()
        ext = ext if ext in IMG_EXT else ".jpg"
    path = os.path.join(workdir, "image" + ext)
    total = int(r.headers.get("content-length") or 0)
    got = 0
    with open(path, "wb") as f:
        for chunk in r.iter_content(65536):
            if cancel is not None and cancel.is_set():
                from .downloader import Cancelled
                raise Cancelled()
            f.write(chunk)
            got += len(chunk)
            report_bytes(progress, got, total or got)
            if progress and total:
                progress(0.05 + 0.9 * got / total)
    return path


def process_media(m: Media, dest_dir: str, *, kbps: int = 320, number: int | None = None,
                  total: int | None = None, width: int = 2, translit: bool = False, max_len: int = 100,
                  force: bool = False, cancel: threading.Event | None = None, progress=None,
                  workdir: str | None = None, normalize: bool = False) -> tuple[str, bool]:
    """workdir berilsa (navbat elementi papkasi): .part dan davom etadi, xatoda chala fayllar qoladi.
    normalize: audio rejimida ikki o'tishli loudnorm (videolarga qo'llanmaydi)."""
    from .downloader import (Cancelled, claim_path, encode_audio, fetch_cover, fit_name, network_done, place,
                             write_audio_tags)
    import yt_dlp

    o = m.opts or {}
    mode = "image" if m.kind == "image" else o.get("mode", "video")
    if m.kind == "audio" and mode == "video":
        mode = "audio"
    title = clean_title(m.title, [m.uploader])[0] if m.extractor == "youtube" else m.title
    title = title or m.title or "media"
    artist = m.uploader if (mode == "audio" and m.uploader and " - " not in title) else ""
    os.makedirs(dest_dir, exist_ok=True)
    own = workdir is None
    work = workdir or os.path.join(cache_dir(), "work", f"m-{uuid.uuid4().hex[:8]}")
    os.makedirs(work, exist_ok=True)
    ok = False

    def p(x):
        if progress:
            progress(max(0.01, min(1.0, x)))
    p.bytes = getattr(progress, "bytes", None)

    try:
        if mode == "image":
            src = _download_image(m, work, cancel, p)
        else:
            parts: dict[str, tuple[int, int]] = {}  # video va audio alohida fayl: hajmlar jamlanadi

            def hook(d):
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                if d.get("status") in ("downloading", "finished"):
                    tot = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                    got = d.get("downloaded_bytes", 0) or (tot if d.get("status") == "finished" else 0)
                    parts[d.get("filename") or ""] = (int(got or 0), int(tot or got or 0))
                    report_bytes(progress, sum(x[0] for x in parts.values()), sum(x[1] for x in parts.values()))
                if d.get("status") == "downloading":
                    tot = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                    if tot:
                        # video+audio alohida yuklanadi: har biri progressning yarmi
                        p(0.02 + 0.8 * min(1.0, d.get("downloaded_bytes", 0) / tot))

            ydl_o = _ydl_opts(outtmpl=os.path.join(work, "media.%(ext)s"), progress_hooks=[hook],
                              overwrites=False, continuedl=True, noplaylist=True)
            afmt = o.get("afmt", "mp3")
            akbps = int(o.get("kbps") or kbps)
            if mode == "video":
                fmt, merge = _video_format(int(o.get("height") or 0), o.get("container", "mp4"))
                ydl_o.update(format=fmt, merge_output_format=merge)
                if o.get("container", "mp4") == "mp4":
                    ydl_o["postprocessors"] = [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}]
            elif mode == "audio":
                ydl_o["format"] = "ba/b"
                if afmt != "mp3" and not normalize:
                    # tenglash o'chiq: yt-dlp o'zi o'giradi (opus->opus kabi holatlarda qayta kodlamasdan)
                    pq = "0" if afmt in ("flac", "wav") else str(akbps)
                    ydl_o["postprocessors"] = [
                        {"key": "FFmpegExtractAudio", "preferredcodec": afmt, "preferredquality": pq},
                        {"key": "FFmpegMetadata", "add_metadata": True}]
                    if afmt in ("m4a", "opus", "flac"):
                        ydl_o["writethumbnail"] = True
                        ydl_o["postprocessors"].append({"key": "EmbedThumbnail", "already_have_thumbnail": False})
            else:  # original
                ydl_o["format"] = "b/bv*+ba"
            src = None
            from .downloader import rate_tracked
            with rate_tracked(ydl_o), yt_dlp.YoutubeDL(ydl_o) as ydl:
                try:
                    _fetch(ydl, m, cancel)
                except Exception as e:
                    if cancel is not None and cancel.is_set():
                        raise Cancelled() from e
                    from .downloader import _chain
                    if any(isinstance(x, Cancelled) for x in _chain(e)):
                        raise Cancelled() from e
                    # video yo'q (masalan Pinterest/Instagram rasm posti) -> rasm sifatida
                    if "no video" in str(e).lower() or "no media" in str(e).lower():
                        res = analyze(m.url)
                        img = next((x for x in res["items"] if x.kind == "image"), None)
                        if img is None:
                            raise
                        mode = "image"
                        artist = ""
                        src = _download_image(img, work, cancel, p)
                    else:
                        raise
            src = src or _pick_output(work)
            if not src:
                raise RuntimeError("downloaded file not found")
            if mode == "audio" and (afmt == "mp3" or normalize):
                # o'zimiz o'giramiz (tenglash bilan), teglar va muqova mutagen orqali
                p(0.86)
                network_done(progress)
                conv = os.path.join(work, "conv")  # uzilsa faqat konvertatsiya qayta bajariladi
                os.makedirs(conv, exist_ok=True)
                from .downloader import _AUDIO_CODECS
                out = os.path.join(conv, "out" + _AUDIO_CODECS[afmt][1])
                encode_audio(src, out, afmt, akbps, cancel, normalize=normalize)
                covers = [m.thumb, m.image_url]
                if m.extractor == "youtube" and m.base.startswith("youtube:"):
                    covers.insert(0, f"https://i.ytimg.com/vi/{m.base.split(':', 1)[1]}/maxresdefault.jpg")
                cover = fetch_cover(covers)
                write_audio_tags(out, afmt, title, m.uploader or "", m.playlist or "", cover, number, total)
                src = out
        p(0.97)
        ext = os.path.splitext(src)[1].lower() or ".bin"
        name = make_filename(artist, title, number, width=width, max_len=fit_name(dest_dir, max_len),
                             translit=translit, ext=ext)
        final = claim_path(os.path.join(dest_dir, name), m.key, m.video_id)
        from .downloader import resolve_existing
        final, skip = resolve_existing(final, force, "rename")
        if skip:
            p(1.0)
            ok = True
            return final, False
        place(src, claim_path(final, m.key, m.video_id))
        p(1.0)
        ok = True
        return final, True
    finally:
        if own or ok:
            shutil.rmtree(work, ignore_errors=True)


def batch_name_for(items: list[Media], fallback: str) -> str:
    pls = {m.playlist for m in items if m.playlist}
    if len(pls) == 1:
        return sanitize_filename(pls.pop(), 80) or fallback
    return fallback
