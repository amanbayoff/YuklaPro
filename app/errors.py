"""Xatolarni tushunarli xabarga aylantirish."""
from __future__ import annotations

import errno
import re
import socket

from .i18n import t


class UserError(Exception):
    """Foydalanuvchiga to'g'ridan-to'g'ri ko'rsatiladigan xato."""


def _chain(exc: BaseException):
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        yield exc
        # yt-dlp DownloadError asl xatoni exc_info ichida saqlaydi
        exc = exc.__cause__ or exc.__context__ or (getattr(exc, "exc_info", None) or [None, None])[1]


# yt-dlp ko'p xatolar oxiriga "kukilarni bering" maslahatini qo'shadi (bot tekshiruvi, 403 va h.k.).
# Bu kukilar kerakligini bildirmaydi: tasnif va xabardan olib tashlanadi.
_COOKIE_HINT = re.compile(
    r"\s*use --cookies-from-browser or --cookies for the authentication\.?"
    r"|\s*see\s+https://github\.com/yt-dlp/yt-dlp/wiki/faq#how-do-i-pass-cookies-to-yt-dlp\S*"
    r"(\s+for how to manually pass cookies)?\.?"
    r"|\s*also see\s+https://github\.com/yt-dlp/yt-dlp/wiki/extractors#exporting-youtube-cookies\S*"
    r"(\s+for tips on effectively exporting youtube cookies)?\.?",
    re.I)


def strip_cookie_hint(msg: str) -> str:
    return _COOKIE_HINT.sub("", msg).strip()


def error_text(exc: BaseException) -> str:
    return strip_cookie_hint(" | ".join(f"{type(e).__name__}: {e}" for e in _chain(exc)).lower())


# Faqat shu hollarda kukilar (akkaunt) haqiqatan kerak: yopiq, yosh cheklovli, faqat obunachilar uchun
# videolar va akkauntsiz ochilmaydigan sahifalar (Instagram va h.k.)
_LOGIN = ("private video", "this video is private", "members-only", "members only", "join this channel",
          "login required", "log in to", "sign in to view", "requires authentication", "confirm your age",
          "age-restricted", "age restricted", "inappropriate for some users", "rate-limit reached",
          "empty media response")


def needs_login(exc: BaseException) -> bool:
    """Xato akkaunt (kukilar) bilan hal bo'ladimi. Bot tekshiruvi, 403, 429 bu yerga kirmaydi."""
    if isinstance(exc, UserError):
        return False
    text = error_text(exc)
    return any(w in text for w in _LOGIN)


def login_site(exc: BaseException) -> str:
    """Xato YouTube'dan boshqa saytniki bo'lsa - sayt nomi (yt-dlp xabari: "[Instagram] ..."), aks holda ""."""
    m = re.search(r"\[([a-z][a-z0-9_.]*)(:[^\]\s]*)?\]", error_text(exc))
    return "" if not m or m[1].startswith("youtube") else m[1].capitalize()


# YouTube "sekinlashtiring" deydi: kutib, kamroq parallel bilan qayta urinish kerak
_THROTTLE = ("http error 429", "too many requests", "sign in to confirm", "not a bot")
# yt-dlp eskirgan bo'lishi mumkin (YouTube o'zgargan): yangilashni taklif qilish kerak
_OUTDATED = ("sign in to confirm", "nsig", "n challenge", "n-challenge", "signature extraction",
             "http error 403", "403: forbidden", "requested format is not available")


_NET_TEXT = ("getaddrinfo", "name resolution", "nodename nor servname", "network is unreachable",
             "connection refused", "connection reset", "connection aborted", "timed out", "timeout",
             "no route to host", "temporary failure", "remote end closed", "remotedisconnected",
             "incompleteread", "did not get any data blocks", "unable to connect", "failed to establish",
             "errno 11001", "errno 11002", "winerror 10051", "winerror 10053", "winerror 10054",
             "winerror 10060", "winerror 10061", "winerror 10065", "eof occurred in violation of protocol",
             "connection broken", "read error", "network error")
# server javob bergan: bu tarmoq uzilishi emas, haqiqiy xato
_HTTP_CODE = re.compile(r"http error \d{3}|status code \d{3}|\b(4\d\d|5\d\d): |\b(403|404|410)\b")
_REAL = ("video unavailable", "private video", "has been removed", "not available", "unsupported url",
         "no video formats", "requested format", "sign in", "copyright")


def is_network(exc: BaseException) -> bool:
    """Internet uzilishi (qaytgach o'zi davom etadi) - haqiqiy xatodan (havola yo'q, video o'chirilgan) farqli."""
    if isinstance(exc, UserError):
        return False
    text = error_text(exc)
    if _HTTP_CODE.search(text) or any(w in text for w in _REAL):
        return False
    net_types = (ConnectionError, socket.timeout, socket.gaierror, TimeoutError)
    try:
        import http.client
        net_types += (http.client.IncompleteRead, http.client.RemoteDisconnected)
    except Exception:  # pragma: no cover
        pass
    for e in _chain(exc):
        if isinstance(e, net_types):
            return True
        # urllib.error.URLError: asl ulanish xatosi .reason da (HTTPError bo'lsa yuqorida kod bilan ajratilgan)
        if isinstance(getattr(e, "reason", None), net_types):
            return True
    if "unable to download webpage" in text or "unable to download video data" in text:
        return True  # HTTP kodi yo'q (yuqorida tekshirildi) -> ulanish muammosi
    return any(w in text for w in _NET_TEXT)


def is_throttle(exc: BaseException) -> bool:
    if isinstance(exc, UserError):
        return False
    text = error_text(exc)     # "Sign in to confirm your age" - cheklov emas, akkaunt kerak (kutish foyda bermaydi)
    return any(w in text for w in _THROTTLE) and not needs_login(exc)


def is_outdated(exc: BaseException) -> bool:
    if isinstance(exc, UserError):
        return False
    text = error_text(exc)
    return any(w in text for w in _OUTDATED) and not needs_login(exc)


def friendly(exc: BaseException) -> str:
    if isinstance(exc, UserError):
        return str(exc)
    text = error_text(exc)

    # Brave/Chrome/Edge kukilari shifrlangan (App-Bound Encryption) yoki brauzer topilmadi
    if "failed to decrypt with dpapi" in text or "app-bound" in text or (
            "cookie" in text and ("could not copy" in text or "could not find" in text)):
        return t("err_cookies_read")
    # kod bo'yicha: Windows xabari ruscha/o'zbekcha bo'lishi mumkin ("Недостаточно места на диске")
    codes = {getattr(e, "errno", None) for e in _chain(exc)}
    if errno.ENOSPC in codes or "errno 28" in text:
        return t("err_disk")
    # "Unable to download webpage: HTTP Error 429" - tarmoq xatosi emas, server javobi
    if "http error 429" in text or "too many requests" in text:
        return t("err_429")
    if needs_login(exc):
        site = login_site(exc)
        return t("err_login_site", site=site) if site else t("err_login")
    if "sign in to confirm" in text or "not a bot" in text:
        return t("err_bot")
    if "http error 403" in text:
        return t("err_403")

    net_types = (ConnectionError, socket.timeout, socket.gaierror, TimeoutError)
    try:
        import requests
        net_types += (requests.ConnectionError, requests.Timeout)
    except Exception:
        pass
    if any(isinstance(e, net_types) for e in _chain(exc)) or any(w in text for w in (
            "getaddrinfo", "name resolution", "nodename nor servname", "network is unreachable",
            "connection refused", "connection reset", "connection aborted", "timed out",
            "max retries exceeded", "unable to download webpage", "no route to host",
            "temporary failure", "urlopen error", "remote end closed", "ssl")):
        return t("err_network")
    if "unsupported url" in text:
        return t("err_unsupported")
    if "sign in to confirm" in text or "not a bot" in text:
        return t("err_bot")
    if re.search(r"\b429\b", text) or "too many requests" in text:
        return t("err_429")
    if re.search(r"\b403\b", text) or "forbidden" in text:
        return t("err_403")
    if any(w in text for w in ("video unavailable", "has been removed",
                               "this video is not available", "copyright", "blocked it in your country",
                               "not available in your country")):
        return t("err_unavailable")
    if "no space left" in text:              # ffmpeg xabarida ham bo'ladi - "ffmpeg xatosi" dan oldin
        return t("err_disk")
    if "ffmpeg" in text:
        return t("err_ffmpeg")
    if errno.EACCES in codes or "permission denied" in text or "errno 13" in text or "access is denied" in text:
        return t("err_perm")
    if any(w in text for w in ("server returned http", "http error 5",
                               "keyerror", "invalid response", "server error", "unable to extract")):
        return t("err_youtube")
    msg = strip_cookie_hint(str(exc)) or type(exc).__name__
    return t("err_unknown", msg=msg[:200])
