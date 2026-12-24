"""Onlayn tinglash: qo'shiq diskka yozilmaydi. yt-dlp (havola + tarmoq) -> siqilgan oqim xotirada -> ffmpeg -> PCM.

Hammasi fon oqimlarida; Qt'dan foydalanmaydi. Ovoz chiqarish va boshqaruv - ui/stream_audio.py.
"""
from __future__ import annotations

import subprocess
import threading
import time
from collections import deque
from contextlib import closing
from urllib.parse import urlparse

from .cookies import drop_copy
from .errors import is_network
from .paths import subprocess_flags

RATE = 48000 * 2 * 2           # PCM: 48 kHz, stereo, 16 bit - bayt/soniya
PCM_MAX = 30 * RATE            # oldindan dekod qilinadigan eng ko'p ovoz (30 s, ~5.8 MB)
BLOCK = 64 * 1024              # siqilgan oqim xotirada shu bo'laklarda turadi
REQ_BLOCKS = 64                # bitta so'rov: 4 MB (YouTube uzun so'rovni sekinlashtiradi)
AHEAD = 256                    # o'qilayotgan joydan oldinga: 16 MB (odatda butun qo'shiq)
KEEP = 768                     # xotirada jami: 48 MB; uzun miksda eskilari o'chadi (kerak bo'lsa qayta olinadi)
LONG_SEEK_S = 600              # bundan uzoqqa o'tishda ffmpeg havolani o'zi ochadi (stdin'da boshidan o'qish sekin)
NET_WAIT_S = 180.0             # internet yo'q bo'lsa shuncha kutiladi
NET_DELAYS = (1.0, 2.0, 4.0)   # internet bor, lekin ketma-ket xato: shuncha marta, shuncha kutib qayta uriniladi
MAX_FAILS = len(NET_DELAYS)
FORMAT = ("bestaudio[protocol^=http][protocol!*=dash]/worst[protocol^=http][protocol!*=dash]"
          "/bestaudio/worst/best")

_SLOTS = threading.BoundedSemaphore(3)     # tez-tez almashtirilganda bir vaqtda ko'pi bilan 3 ta havola tahlili


class _Closed(Exception):
    pass


def clients_for(url: str) -> tuple[str, ...]:
    """Urinishlar tartibi (yt-dlp player_client; "" - standart). android tez ochiladi (~1.3 s), standart - ~5 s."""
    host = (urlparse(url).hostname or "").lower()
    if host == "youtu.be" or f".{host}".endswith(".youtube.com"):
        return "android", "", "android"
    return "", ""


def _online() -> bool:
    from .downloader import net_available
    return net_available("www.youtube.com", 443, 4.0)


class Source:
    """Bitta qo'shiqning siqilgan oqimi xotirada: bo'laklab, oldindan olinadi, uzilsa o'sha joydan davom etadi."""

    def __init__(self, url: str, client: str = "", vid: str = ""):
        self.page_url, self.client, self.vid = url, client, vid
        self.cond = threading.Condition()
        self.blocks: dict[int, bytes] = {}
        self.pos = 0                       # dekoder so'ragan oxirgi bo'lak
        self.size: int | None = None
        self.ready = False                 # havola tayyor
        self.closed = False
        self.net = False                   # internet kutilmoqda
        self.error: Exception | None = None
        self.url, self.headers, self.duration, self.direct = "", {}, 0.0, False
        self._format, self._available_at, self._cookie = "", 0.0, ""
        self._fails, self._net_since, self._refreshed = 0, 0.0, False
        threading.Thread(target=self._run, daemon=True, name="stream-src").start()

    def close(self):
        with self.cond:
            self.closed = True
            self.blocks.clear()
            self.cond.notify_all()

    def block(self, i: int, alive) -> bytes | None:
        """i-bo'lak (kelguncha kutadi). b"" - oqim oxiri, None - xato yoki alive() endi False."""
        with self.cond:
            self.pos = i
            self.cond.notify_all()
            while alive() and not self.closed:
                if i in self.blocks:
                    return self.blocks[i]
                if self.size is not None and i * BLOCK >= self.size:
                    return b""
                if self.error is not None:
                    return None
                self.cond.wait(1)
            return None

    # ------------------------------------------------------------------ fon oqimi
    def _run(self):
        cookies = None
        try:
            import yt_dlp
            opts = self._opts()
            cookies = opts.get("cookiefile")
            with yt_dlp.YoutubeDL(opts) as ydl:
                self._open(ydl)
                with self.cond:
                    self.ready = True
                    self.cond.notify_all()
                if not self.direct:
                    self._fetch(ydl)
        except _Closed:
            pass
        except Exception as e:  # noqa: BLE001 - dvigatel boshqa usul bilan urinadi yoki xabar beradi
            self.error = e
        drop_copy(cookies)
        with self.cond:
            self.net = False
            self.cond.notify_all()

    def _opts(self) -> dict:
        from .downloader import ytdlp_base_opts
        o = ytdlp_base_opts()
        o.update(format=FORMAT, socket_timeout=10, extractor_retries=1)
        if self.client:
            o["extractor_args"] = {"youtube": {"player_client": [self.client]}}
            drop_copy(o.pop("cookiefile", None))     # android hisob bilan ishlamaydi (yt-dlp uni o'tkazib yuboradi)
            o.pop("cookiesfrombrowser", None)
        return o

    def _sleep(self, sec: float):
        with self.cond:
            self.cond.wait_for(lambda: self.closed, sec)
        self._check()

    def _check(self):
        if self.closed:
            raise _Closed

    def _net_or_raise(self, e: Exception):
        """Tarmoq uzilishi bo'lsa kutib qaytadi (chaqiruvchi yana urinadi), boshqa xato yoki muddat tugasa - raise."""
        self._check()
        if not is_network(e):
            raise e
        if _online():
            self._fails += 1               # faqat internet borida: oflayn kutish urinishlarni sarflamasin
            if self._fails > MAX_FAILS:
                raise e
            delay = NET_DELAYS[self._fails - 1]
        else:
            self.net = True
            now = time.monotonic()
            self._net_since = self._net_since or now
            if now - self._net_since > NET_WAIT_S:
                raise e
            delay = 2.0
        self._sleep(delay)

    def _open(self, ydl):
        while True:
            while not _SLOTS.acquire(timeout=0.2):
                self._check()
            try:
                self._check()
                info = ydl.extract_info(self.page_url, download=False)
                break
            except _Closed:
                raise
            except Exception as e:  # noqa: BLE001
                err = e
            finally:
                _SLOTS.release()
            self._net_or_raise(err)
        self._check()
        if info.get("entries"):          # bir nechta videoli post: so'ralgani, bo'lmasa birinchisi
            entries = [x for x in info["entries"] if x]
            info = next((x for x in entries if str(x.get("id")) in self.vid), entries[0])
        self.url = info["url"]
        self.headers = dict(info.get("http_headers") or {})
        self.duration = float(info.get("duration") or 0)
        proto = info.get("protocol") or ""
        self.direct = not proto.startswith("http") or "dash" in proto        # m3u8: ffmpeg o'zi ochadi
        self._format = info.get("format_id") or ""
        self._available_at = float(info.get("available_at") or 0)
        self._cookie = ydl.cookiejar.get_cookie_header(self.url) or ""
        self.net = False

    def _next(self) -> int:
        """Keyingi olinadigan bo'lak; hammasi olingan bo'lsa kutadi (seek eski joyni so'rashi mumkin)."""
        with self.cond:
            while not self.closed:
                end = self.pos + AHEAD
                if self.size is not None:
                    end = min(end, -(-self.size // BLOCK))
                for i in range(self.pos, end):
                    if i not in self.blocks:
                        return i
                self.cond.wait()
        raise _Closed

    def _fetch(self, ydl):
        from yt_dlp.networking.exceptions import HTTPError
        while True:
            i = self._next()
            try:
                self._request(ydl, i)
            except _Closed:
                raise
            except HTTPError as e:
                if e.status == 403 and time.time() < self._available_at + 5:
                    self._sleep(0.5)           # YouTube havolani bir necha soniyadan keyin ochadi
                    continue
                self._refresh(ydl, e)
            except Exception as e:  # noqa: BLE001
                self._net_or_raise(e)

    def _refresh(self, ydl, e: Exception):
        """O'rtada 403 (havola eskirgan): yangi havola olinadi. U ham ma'lumot bermasa yoki fayl boshqa bo'lsa - xato
        (dvigatel keyingi client bilan ochadi)."""
        if self.size is None or self._refreshed:
            raise e
        self._refreshed = True
        old = self._format
        self._open(ydl)
        if self._format != old:
            raise e

    def _request(self, ydl, i: int):
        from yt_dlp.networking import Request
        start = i * BLOCK
        end = start + REQ_BLOCKS * BLOCK
        if self.size is not None:
            end = min(end, self.size)
        headers = {**self.headers, "Range": f"bytes={start}-{end - 1}", "Accept-Encoding": "identity"}
        with closing(ydl.urlopen(Request(self.url, headers=headers))) as r:
            if r.status == 206:
                total = (r.headers.get("Content-Range") or "").rpartition("/")[2]
                total = int(total) if total.isdigit() else None
                if self.size is not None and total != self.size:
                    raise RuntimeError("stream changed")       # yangi havolada boshqa fayl
                end = min(end, total or end)
            else:                              # server Range'ni tushunmaydi: butun fayl boshidan keladi
                total = end = int(r.headers.get("Content-Length") or 0) or None
                self._read(r, start)
            self.size = total
            at = start
            while end is None or at < end:
                data = self._read(r, BLOCK if end is None else min(BLOCK, end - at))
                at += len(data)
                last = len(data) < BLOCK
                if last and total and at < total:
                    raise ConnectionError("connection reset: short read")
                if data:
                    self._store(i, data)
                    i += 1
                if last:
                    self.size = at             # hajmi aytilmagan bo'lsa shu yerda ma'lum bo'ladi
                    break

    def _read(self, r, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            self._check()
            data = r.read(n - len(buf))
            if not data:
                break
            buf += data
        return bytes(buf)

    def _store(self, i: int, data: bytes):
        with self.cond:
            # Range'siz serverda oqim to'xtovsiz keladi: juda oldinga ketsa kutiladi
            self.cond.wait_for(lambda: self.closed or i < self.pos + AHEAD + REQ_BLOCKS)
            self._check()
            self.blocks[i] = data
            if len(self.blocks) > KEEP:
                old = min(self.blocks)
                if old < self.pos:
                    del self.blocks[old]
            self.net, self._net_since, self._fails, self._refreshed = False, 0.0, 0, False
            self.cond.notify_all()


def _kill(p: subprocess.Popen | None):
    if p is not None:
        try:
            p.kill()
        except OSError:       # shu lahzada o'zi tugadi
            pass


class Decoder:
    """Source'dan start soniyasidan boshlab PCM: ffmpeg alohida jarayon, stdin va stdout alohida oqimlarda."""

    def __init__(self, src: Source, start: float = 0.0):
        self.src, self.start = src, max(0.0, start)
        self.cond = threading.Condition()
        self.pcm: deque[bytes] = deque()
        self.buffered = 0                  # navbatdagi PCM (bayt)
        self.total = 0                     # jami dekod qilingan (bayt)
        self.done = False                  # boshqa PCM kelmaydi (error None bo'lsa - qo'shiq tugadi)
        self.error: Exception | None = None
        self.closed = False
        self.proc: subprocess.Popen | None = None
        threading.Thread(target=self._run, daemon=True, name="stream-dec").start()

    def close(self):
        """Darhol qaytadi; ffmpeg o'ldiriladi (jarayonni oqimlar yig'ishtiradi)."""
        with self.cond:
            self.closed = True
            self.pcm.clear()
            self.buffered = 0
            _kill(self.proc)
            self.cond.notify_all()
        with self.src.cond:
            self.src.cond.notify_all()

    def untouched(self, start: float) -> bool:
        """start dan boshlangan va hali o'qilmagan (oldindan tayyorlangan) - boshidan ishlatsa bo'ladi."""
        with self.cond:
            return self.start == start and self.total == self.buffered

    def read(self, n: int) -> bytes:
        """Ko'pi bilan n bayt, kutmaydi."""
        out = bytearray()
        with self.cond:
            while self.pcm and len(out) < n:
                b = self.pcm.popleft()
                need = n - len(out)
                if len(b) > need:
                    self.pcm.appendleft(b[need:])
                    b = b[:need]
                out += b
            self.buffered -= len(out)
            self.cond.notify_all()
        return bytes(out)

    # ------------------------------------------------------------------ fon oqimlari
    def _run(self):
        try:
            self._decode()
        except Exception as e:  # noqa: BLE001
            self.error = e
        with self.cond:
            self.done = True

    def _decode(self):
        src = self.src
        with src.cond:
            src.cond.wait_for(lambda: src.ready or src.error or src.closed or self.closed)
        if not src.ready and src.error is not None:
            raise src.error
        if src.direct:
            modes = (True,)
        else:       # stdin'dan ochilmasa (masalan mp4 indeksi fayl oxirida) - havolani ffmpeg o'zi ochadi
            modes = (True, False) if self.start > LONG_SEEK_S else (False, True)
        for direct in modes:
            if self.closed or src.closed:
                return
            code, err = self._ffmpeg(direct)
            if self.closed:
                return
            if self._cut:
                raise src.error
            if direct and self.total and src.duration - self.start - self.total / RATE > 5:
                raise ConnectionError("connection reset: stream ended early")
            if self.total or (code == 0 and not err and self.start):    # start oxirida bo'lsa ovoz bo'lmaydi
                if direct and modes[0] is False:
                    src.direct = True          # stdin yaramadi: keyingi seek uni qayta sinamasin
                return
        raise RuntimeError(f"ffmpeg: {err or code}")

    def _ffmpeg(self, direct: bool) -> tuple[int, str]:
        """Bir marta dekod qiladi. Qaytaradi: (chiqish kodi, xato matni)."""
        from .downloader import _ffmpeg
        src, ss = self.src, ["-ss", f"{self.start:.2f}"] if self.start else []
        cmd = [_ffmpeg(), "-hide_banner", "-loglevel", "error", "-threads", "1"]
        if direct:
            head = {**src.headers, **({"Cookie": src._cookie} if src._cookie else {})}
            cmd += ["-nostdin", "-rw_timeout", "15000000", "-reconnect", "1", "-reconnect_delay_max", "5",
                    "-headers", "".join(f"{k}: {v}\r\n" for k, v in head.items()), *ss, "-i", src.url]
        else:
            cmd += ["-i", "pipe:0", *ss]
        cmd += ["-vn", "-sn", "-dn", "-f", "s16le", "-ac", "2", "-ar", "48000", "-"]
        self._cut = False                  # oqim o'rtada uzildi (src.error)
        # qulfsiz: Windows'da jarayon ochilishi sekin bo'lishi mumkin, interfeys close() da kutib qolmasin
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL if direct else subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, creationflags=subprocess_flags())
        with self.cond:
            self.proc = p
            if self.closed:
                _kill(p)
        tail: list[bytes] = []
        threads = [threading.Thread(target=lambda: tail.append(p.stderr.read()[-300:]), daemon=True)]
        if not direct:
            threads.append(threading.Thread(target=self._feed, args=(p,), daemon=True, name="stream-feed"))
        for th in threads:
            th.start()
        try:
            while True:
                data = p.stdout.read(BLOCK)
                if not data:
                    break
                with self.cond:
                    self.cond.wait_for(lambda: self.closed or self.buffered < PCM_MAX)
                    if self.closed:
                        break
                    self.pcm.append(data)
                    self.buffered += len(data)
                    self.total += len(data)
            if self.closed:
                _kill(p)
            code = p.wait(10)
        finally:
            _kill(p)
            p.wait()
            for th in threads:
                th.join(2)
            p.stdout.close()
            p.stderr.close()
        return code, b"".join(tail).decode("utf-8", "replace").strip()

    def _feed(self, p: subprocess.Popen):
        i = 0
        try:
            while True:
                data = self.src.block(i, lambda: not self.closed and p.poll() is None)
                if not data:
                    self._cut = data is None and self.src.error is not None
                    break
                p.stdin.write(data)
                i += 1
        except OSError:       # ffmpeg yopildi
            pass
        finally:
            try:
                p.stdin.close()
            except OSError:
                pass
