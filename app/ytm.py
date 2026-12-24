"""YouTube Music bilan ishlash (ytmusicapi): qidiruv, artist, chartlar."""
from __future__ import annotations

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from .errors import UserError
from .i18n import t
from .models import Track, dedupe, title_key, track_from_item
from .textutil import cyr_to_lat, has_cyrillic, has_latin, lat_to_cyr, track_key
from .textutil import _norm_simple as norm

COUNTRIES = {"UZ": "Uzbekistan", "KZ": "Kazakhstan", "RU": "Russia"}
_FALLBACK_QUERIES = {
    "UZ": ["Top 50 Uzbekistan", "Uzbekistan Top 100", "O'zbekiston top qo'shiqlar", "Узбекистан топ"],
    "KZ": ["Top 50 Kazakhstan", "Kazakhstan Top 100", "Казахстан топ 50", "Қазақстан топ"],
    "RU": ["Top 50 Russia", "Россия топ 100", "Russia Top 100"],
}
TREND_N = 20
# Apple Music reytingi: UZ uchun (YouTube'da rasmiy trend yo'q) va YouTube ro'yxati ochilmasa. Ikkinchisi - zaxira host
_APPLE_URLS = ("https://rss.marketingtools.apple.com/api/v2/{cc}/music/most-played/50/songs.json",
               "https://rss.applemarketingtools.com/api/v2/{cc}/music/most-played/50/songs.json")
_NAME_SPLIT = re.compile(r",|&|\s(?:x|х|и|va|and|feat\.?|ft\.?)\s", re.I)


def _names(*artists: str) -> set[str]:
    """Ijrochilar nomlari solishtirish uchun: "Miyagi & Эндшпиль" -> {"miyagi", "endshpil"}."""
    return {norm(n) for a in artists for n in _NAME_SPLIT.split(a)} - {""}


def _apple_chart(country: str) -> list[tuple[str, str]]:
    """Apple Music'da eng ko'p tinglangan qo'shiqlar: [(ijrochi, nom)], reyting tartibida."""
    import requests  # kechiktirilgan import: ilova tezroq ochiladi
    err = None
    for url in _APPLE_URLS:
        try:
            r = requests.get(url.format(cc=country.lower()), timeout=15)
            r.raise_for_status()
            return [(x["artistName"], x["name"]) for x in r.json()["feed"]["results"]]
        except (requests.RequestException, ValueError, KeyError, TypeError) as e:
            err = e
    raise err


class YTM:
    """Har bir thread uchun alohida YTMusic obyekti (requests.Session thread-safe emas)."""

    def __init__(self, factory=None):
        self._local = threading.local()
        # doimiy oqimlar: har biridagi YTMusic (sessiya va tashrif id'si) keyingi qidiruvlarda ham ishlaydi
        self._pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="ytm")
        self._albums = ThreadPoolExecutor(max_workers=6, thread_name_prefix="ytm-alb")   # qidiruv albomlarni kutmasin
        self._factory = factory
        self._chart_cache: dict[tuple, tuple[float, dict]] = {}
        self._trend_cache: dict[str, tuple[float, dict]] = {}

    def api(self):
        inst = getattr(self._local, "inst", None)
        if inst is None:
            if self._factory:
                inst = self._factory()
            else:
                from ytmusicapi import YTMusic
                inst = YTMusic(language="en")
            self._local.inst = inst
        elif time.monotonic() - self._local.used > 60 and hasattr(inst, "_session"):
            inst._session.close()       # uyqudan keyin yoki uzoq tanaffusda eski ulanish osilib qolmasin (yangisi ochiladi)
        self._local.used = time.monotonic()
        return inst

    # ------------------------------------------------------------ qidiruv
    def search(self, query: str) -> dict:
        query = (query or "").strip()
        if not query:
            return {"artists": [], "tracks": []}
        alt = None
        if has_cyrillic(query) and not has_latin(query):
            alt = cyr_to_lat(query)
        elif has_latin(query) and not has_cyrillic(query):
            alt = lat_to_cyr(query)

        jobs = [("artists", query, 10), ("songs", query, 40), ("videos", query, 20)]
        if alt and alt.lower() != query.lower():
            jobs += [("artists", alt, 6), ("songs", alt, 20)]

        def run(job):
            flt, q, lim = job
            return flt, self.api().search(q, filter=flt, limit=lim)

        futures = [self._pool.submit(run, j) for j in jobs]
        results, errors = [], []
        for f in futures:
            try:
                results.append(f.result())
            except Exception as e:  # bitta so'rov xatosi hammasini buzmasin
                errors.append(e)
        if errors and not results:
            raise errors[0]

        artists, seen = [], set()
        tracks = []
        for flt, items in results:
            for it in items or []:
                if flt == "artists":
                    bid = it.get("browseId")
                    name = it.get("artist") or it.get("title") or ""
                    if bid and bid not in seen and name:
                        seen.add(bid)
                        thumbs = it.get("thumbnails") or []
                        artists.append({
                            "browseId": bid, "name": name,
                            "subtitle": it.get("subscribers") or "",
                            "thumb": thumbs[-1]["url"] if thumbs else "",
                        })
                else:
                    tr = track_from_item(it, source=flt)
                    if tr:
                        tracks.append(tr)
        # artistlar: so'rovga aniqroq moslari oldinga
        ql = cyr_to_lat(query).lower()
        artists.sort(key=lambda a: 0 if cyr_to_lat(a["name"]).lower() == ql else 1)
        return {"artists": artists, "tracks": dedupe(tracks)}

    # ------------------------------------------------------------ artist
    def artist(self, browse_id: str, progress=None) -> dict:
        """Artistning barcha qo'shiqlari: Songs + albomlar + singllar + videolar, dublikatsiz."""
        api = self.api()
        art = api.get_artist(browse_id)
        name = art.get("name") or ""
        thumbs = art.get("thumbnails") or []
        info = {
            "browseId": browse_id, "name": name,
            "subscribers": art.get("subscribers") or "",
            "views": art.get("views") or "",
            "thumb": thumbs[-1]["url"] if thumbs else "",
            "albums": [],
        }
        tracks: list[Track] = []

        def add(items, source, album=None):
            for it in items or []:
                tr = track_from_item(it, source=source, album=album,
                                     fallback_artist=name, fallback_artist_id=browse_id)
                if tr:
                    tracks.append(tr)

        # 1) Songs
        songs = art.get("songs") or {}
        if progress:
            progress(t("load_songs"))
        if songs.get("browseId"):
            try:
                pl = api.get_playlist(songs["browseId"], limit=None)
                add(pl.get("tracks"), "song")
            except Exception:
                add(songs.get("results"), "song")
        else:
            add(songs.get("results"), "song")

        # 2) Albomlar va singllar ro'yxati
        releases = []
        for kind in ("albums", "singles"):
            sec = art.get(kind) or {}
            items = sec.get("results") or []
            if sec.get("browseId") and sec.get("params"):
                try:
                    items = api.get_artist_albums(sec["browseId"], sec["params"], limit=None) or items
                except Exception:
                    pass
            for it in items:
                if it.get("browseId"):
                    releases.append((kind, it))
        seen_alb = set()
        releases = [r for r in releases if not (r[1]["browseId"] in seen_alb or seen_alb.add(r[1]["browseId"]))]

        def fetch_album(rel):
            kind, it = rel
            alb = self.api().get_album(it["browseId"])
            return kind, it, alb

        done = 0
        album_results = []
        for fut in [self._albums.submit(fetch_album, r) for r in releases]:
            try:
                album_results.append(fut.result())
            except Exception:
                pass
            done += 1
            if progress:
                progress(t("load_albums", n=done, total=len(releases)))
        for kind, it, alb in album_results:
            album_meta = {
                "title": alb.get("title") or it.get("title") or "",
                "browseId": it["browseId"],
                "thumbnails": alb.get("thumbnails") or it.get("thumbnails"),
            }
            th = album_meta["thumbnails"] or []
            info["albums"].append({
                "browseId": it["browseId"], "title": album_meta["title"],
                "year": alb.get("year") or it.get("year") or "",
                "type": alb.get("type") or ("Single" if kind == "singles" else "Album"),
                "thumb": th[-1]["url"] if th else "",
            })
            start = len(tracks)
            add(alb.get("tracks"), "single" if kind == "singles" else "album", album=album_meta)
            info["albums"][-1]["tracks"] = tracks[start:]

        # 3) Videolar (ko'p o'zbek artistlari qo'shiqni faqat klip qilib chiqaradi)
        vids = art.get("videos") or {}
        if progress:
            progress(t("load_videos"))
        if vids.get("browseId"):
            try:
                pl = api.get_playlist(vids["browseId"], limit=None)
                add(pl.get("tracks"), "video")
            except Exception:
                add(vids.get("results"), "video")
        else:
            add(vids.get("results"), "video")
        for tr in tracks:
            if tr.source == "video":
                tr.is_video = tr.is_video or not tr.album

        # faqat shu artistga tegishlilari (boshqa artistning videolari aralashmasin)
        def belongs(tr: Track) -> bool:
            if browse_id in tr.artist_ids or tr.source in ("album", "single", "song"):
                return True
            low = name.lower()
            return any(low in a.lower() or a.lower() in low for a in tr.artists) or low in tr.title.lower()

        tracks = [tr for tr in tracks if belongs(tr)]
        info["tracks"] = dedupe(tracks, title_only=True)
        # albom ro'yxati to'liq: qo'shig'i umumiy ro'yxatda boshqa albomdan olingan bo'lsa, o'sha yozuv ko'rsatiladi
        kept = {title_key(tr): tr for tr in info["tracks"]}
        for a in info["albums"]:
            a["tracks"] = list({title_key(tr): kept.get(title_key(tr), tr) for tr in a["tracks"]}.values())
        info["raw_count"] = len(tracks)
        return info

    # ------------------------------------------------------------ chartlar
    def charts(self, country: str, top: int = 50) -> dict:
        """Qaytaradi: {tracks, artists, source, method}. method: 'charts' yoki 'search'."""
        ck = (country, top)
        cached = self._chart_cache.get(ck)
        if cached and time.time() - cached[0] < 1800:
            return cached[1]
        api = self.api()
        result = None
        chart_error = None
        try:
            ch = api.get_charts(country=country)
            countries = ch.get("countries") or {}
            options = countries.get("options") or []
            selected = str((countries.get("selected") or {}).get("text") or "")
            pls = ch.get("videos") or ch.get("daily") or ch.get("weekly") or []
            # birinchisi endi "Trending 20 ..." bo'lishi mumkin: top uchun "Top 100 Music Videos ..."
            pls = ([p for p in pls if str(p.get("title")).startswith("Top 100 Music Videos")]
                   or [p for p in pls if not str(p.get("title")).startswith("Trending")])
            is_global = selected.lower() in ("global", "весь мир", "worldwide") or "global" in str(
                (pls[0].get("title") if pls else "")).lower()
            if pls and (country in options if options else not is_global):
                pl = api.get_playlist(pls[0]["playlistId"], limit=max(top, 50))
                tracks = [tr for tr in (track_from_item(x, "chart") for x in pl.get("tracks") or []) if tr]
                if len(tracks) >= 5:
                    artists = []
                    for a in ch.get("artists") or []:
                        th = a.get("thumbnails") or []
                        if a.get("browseId"):
                            artists.append({"browseId": a["browseId"], "name": a.get("title") or "",
                                            "subtitle": a.get("subscribers") or "",
                                            "thumb": th[-1]["url"] if th else ""})
                    result = {"tracks": dedupe(tracks)[:top], "artists": artists,
                              "source": pls[0].get("title") or "YouTube Music Charts", "method": "charts"}
        except Exception as e:
            chart_error = e

        if result is None:
            result = self._charts_fallback(country, top)
            if result is None:
                if chart_error:
                    raise chart_error
                raise UserError(t("err_no_chart"))
        elif len(result["tracks"]) < top and top > 50:
            # chart playlisti qisqa (masalan 50 ta): Top 100 ommabop playlistlar bilan to'ldiriladi
            extra = self._charts_fallback(country, top)
            if extra:
                result["tracks"] = dedupe(result["tracks"] + extra["tracks"])[:top]
        self._chart_cache[ck] = (time.time(), result)
        return result

    def _charts_fallback(self, country: str, top: int):
        api = self.api()
        result = None
        tried = 0
        for q in _FALLBACK_QUERIES.get(country, []):
            for flt in ("featured_playlists", "community_playlists"):
                try:
                    found = api.search(q, filter=flt, limit=5)
                except Exception:
                    continue
                for pl in found[:3]:
                    pid = pl.get("browseId") or pl.get("playlistId")
                    if not pid:
                        continue
                    try:
                        data = api.get_playlist(pid, limit=max(top, 50))
                    except Exception:
                        continue
                    tracks = [tr for tr in (track_from_item(x, "chart") for x in data.get("tracks") or []) if tr]
                    if len(tracks) < 10:
                        continue
                    if result is None:
                        result = {"tracks": dedupe(tracks)[:top], "artists": [],
                                  "source": data.get("title") or pl.get("title") or q, "method": "search"}
                    else:
                        result["tracks"] = dedupe(result["tracks"] + tracks)[:top]
                    if top <= 50:
                        return result
                    tried += 1   # Top 100: bir nechta playlistdan yig'iladi (4 tagacha)
                    if len(result["tracks"]) >= top or tried >= 4:
                        return result
        return result

    # ------------------------------------------------------------ trenddagi qo'shiqlar
    def trending(self, country: str, fresh: bool = False) -> dict:
        """Hozir trenddagi TREND_N ta qo'shiq. Qaytaradi: {tracks, artists, source, method}.
        method: 'trend' (YouTube Music'ning rasmiy ro'yxati) yoki 'apple' (Apple Music reytingi).
        fresh - 30 daqiqalik keshni chetlab."""
        cached = self._trend_cache.get(country)
        if cached and not fresh and time.time() - cached[0] < 1800:
            return cached[1]
        result = None
        if country != "UZ":
            try:
                result = self._trending_youtube(country)
            except Exception:  # noqa: BLE001 - ochilmasa Apple reytingi
                pass
        complete = True
        if result is None:
            result, complete = self._trending_apple(country)
        if complete:
            self._trend_cache[country] = (time.time(), result)
        return result

    def _trending_youtube(self, country: str) -> dict | None:
        title = f"Trending 20 {COUNTRIES[country]}"
        for pl in self.api().search(title, filter="featured_playlists"):
            pid = str(pl.get("browseId") or "").removeprefix("VL")
            # shu nomli eski (2019-yilgi, PLFgquLnL...) playlist ham chiqadi - joriysi faqat OLAK5uy_
            if pl.get("title") != title or not pid.startswith("OLAK5uy_"):
                continue
            items = self.api().get_playlist(pid, limit=TREND_N).get("tracks") or []
            tracks = dedupe([x for x in (track_from_item(i, "trend") for i in items) if x])[:TREND_N]
            if tracks:
                return {"tracks": tracks, "artists": [], "source": title, "method": "trend"}
        return None

    def _trending_apple(self, country: str) -> tuple[dict, bool]:
        """Reytingdagi qo'shiqlar YouTube Music'dan topiladi. Qaytaradi: (natija, hamma qidiruv xatosizmi)."""
        chart = _apple_chart(country)
        tracks: list[Track] = []
        errors = []

        def find(entry):
            try:
                return self._find_song(*entry)
            except Exception as e:  # noqa: BLE001 - bitta qidiruv xatosi ro'yxatni buzmasin
                errors.append(e)
                return None

        for i in range(0, len(chart), TREND_N):     # topilmaganlar o'rniga reytingdagi keyingilari
            tracks = dedupe(tracks + [x for x in self._pool.map(find, chart[i:i + TREND_N]) if x])
            if len(tracks) >= TREND_N or len(errors) >= TREND_N // 2:
                break
        if errors and len(tracks) < TREND_N // 2:       # chala ro'yxat ko'rsatilmasin (eskisi o'rnini olmasin)
            raise errors[0]
        if not tracks:
            raise UserError(t("err_no_trend"))
        return ({"tracks": tracks[:TREND_N], "artists": [], "source": "Apple Music", "method": "apple"},
                not errors)

    def _find_song(self, artist: str, name: str) -> Track | None:
        """Aynan shu qo'shiq (nomi, versiyasi va ijrochisi mos) yoki None - o'xshashi qo'yilmaydi."""
        want, who = track_key(name, "", [artist]), _names(artist)
        for it in self.api().search(f"{artist} {name}", filter="songs"):
            tr = track_from_item(it, "trend")
            if tr and track_key(tr.title, "", tr.artists) == want and who & _names(*tr.artists):
                return tr
        return None
