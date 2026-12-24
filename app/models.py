"""Qo'shiq modeli va ytmusicapi javoblarini o'girish, dublikat filtri."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .textutil import clean_title, track_key

# holatlar
ST_NONE, ST_WAIT, ST_RUN, ST_DONE, ST_ERR, ST_SKIP, ST_CANCEL = (
    "", "wait", "run", "done", "error", "skip", "cancel")
ST_PAUSE = "pause"   # foydalanuvchi to'xtatgan: o'zi boshlanmaydi, .part saqlanadi
ST_NET = "net"       # internet kutilmoqda: aloqa qaytgach o'zi davom etadi
ST_FINAL = (ST_DONE, ST_ERR, ST_SKIP, ST_CANCEL)       # tugagan
ST_PENDING = (ST_WAIT, ST_RUN, ST_NET)                  # hali ishlanadi


@dataclass
class Track:
    video_id: str
    title: str
    artists: list[str] = field(default_factory=list)
    artist_ids: list[str] = field(default_factory=list)
    album: str = ""
    album_id: str = ""
    thumb: str = ""          # ro'yxat uchun kichik rasm
    cover: str = ""          # ID3 uchun katta rasm
    views: str = ""
    duration: str = ""
    is_video: bool = False
    source: str = ""
    # hisoblanadigan
    clean: str = ""
    version: str | None = None
    version_text: str = ""
    key: str = ""
    # holat
    checked: bool = False
    downloaded: bool = False
    status: str = ST_NONE
    progress: float = 0.0
    error: str = ""

    def __post_init__(self):
        self.title = (self.title or "").strip()
        self.clean, self.version, self.version_text = clean_title(self.title, self.artists)
        self.key = track_key(self.title, self.main_artist, self.artists)

    @property
    def main_artist(self) -> str:
        return self.artists[0] if self.artists else ""

    @property
    def artist_text(self) -> str:
        return ", ".join(self.artists)

    @property
    def file_title(self) -> str:
        """Fayl nomi/teg uchun qo'shiq nomi: toza nom + versiya (Remix/Live)."""
        if self.version and self.version_text:
            return f"{self.clean} ({self.version_text})"
        return self.clean


def _thumbs(thumbnails) -> tuple[str, str]:
    if not thumbnails:
        return "", ""
    urls = [t.get("url", "") for t in thumbnails if isinstance(t, dict) and t.get("url")]
    if not urls:
        return "", ""
    small = next((t["url"] for t in thumbnails if isinstance(t, dict) and t.get("url")
                  and (t.get("width") or 0) >= 100), urls[-1])
    return small, big_cover(urls[-1])


def big_cover(url: str) -> str:
    if not url:
        return url
    if "googleusercontent.com" in url or "ggpht.com" in url:
        return re.sub(r"=w\d+-h\d+[^&]*$", "=w600-h600-l90-rj", url)
    return url


def video_thumb(video_id: str, size: str = "hqdefault") -> str:
    return f"https://i.ytimg.com/vi/{video_id}/{size}.jpg"


def _artists(d: dict) -> tuple[list[str], list[str]]:
    arts = d.get("artists") or []
    names, ids = [], []
    for a in arts:
        if isinstance(a, dict) and a.get("name"):
            name = a["name"].strip()
            # ytmusicapi ba'zan "2.3M views" ni artist deb oladi
            if re.match(r"^[\d.,]+\s*[KMBkmb]?\s*(views|plays|просмотр)", name):
                continue
            names.append(name)
            ids.append(a.get("id") or "")
    if not names and d.get("artist"):
        names = [str(d["artist"])]
    return names, ids


def track_from_item(d: dict, source: str = "", album: dict | None = None,
                    fallback_artist: str = "", fallback_artist_id: str = "") -> Track | None:
    vid = d.get("videoId")
    if not vid or not d.get("title"):
        return None
    if d.get("isAvailable") is False:
        return None
    names, ids = _artists(d)
    if not names and fallback_artist:
        names, ids = [fallback_artist], [fallback_artist_id]
    alb = d.get("album")
    alb_name, alb_id = "", ""
    if isinstance(alb, dict):
        alb_name, alb_id = alb.get("name") or "", alb.get("id") or ""
    elif isinstance(alb, str):
        alb_name = alb
    small, big = _thumbs(d.get("thumbnails"))
    if album:
        alb_name = album.get("title") or alb_name
        alb_id = album.get("browseId") or alb_id
        a_small, a_big = _thumbs(album.get("thumbnails"))
        small, big = small or a_small, a_big or big
    vtype = d.get("videoType") or ""
    rtype = d.get("resultType") or ""
    is_video = rtype == "video" or (vtype not in ("", "MUSIC_VIDEO_TYPE_ATV") and not album)
    if not small:
        small = video_thumb(vid, "mqdefault")
    if not big or "i.ytimg.com" in big:
        big = big if (big and not is_video) else video_thumb(vid, "hqdefault")
    views = d.get("views") or ""
    return Track(
        video_id=vid, title=d["title"], artists=names, artist_ids=ids, album=alb_name,
        album_id=alb_id, thumb=small, cover=big, views=str(views), duration=d.get("duration") or "",
        is_video=is_video, source=source,
    )


def title_key(t: Track) -> str:
    """Kalitning artistsiz qismi: artist sahifasida hamkor artistlar farqi bo'lmasin."""
    return t.key.split("|", 1)[-1]


def dedupe(tracks: list[Track], title_only: bool = False) -> list[Track]:
    """Bir xil qo'shiqni bittaga qisqartiradi. Afzallik: audio (ATV) > albomli > video.
    Tartib birinchi uchragan joy bo'yicha saqlanadi."""
    best: dict[str, Track] = {}
    order: list[str] = []
    seen_ids: set[str] = set()

    def score(t: Track) -> int:
        return (0 if t.is_video else 4) + (2 if t.album else 0) + (1 if t.views else 0)

    for t in tracks:
        if t.video_id in seen_ids:
            continue
        seen_ids.add(t.video_id)
        k = title_key(t) if title_only else t.key
        if k not in best:
            best[k] = t
            order.append(k)
        else:
            cur = best[k]
            if score(t) > score(cur):
                if not t.views and cur.views:
                    t.views = cur.views
                best[k] = t
            elif not cur.views and t.views:
                cur.views = t.views
    return [best[k] for k in order]
