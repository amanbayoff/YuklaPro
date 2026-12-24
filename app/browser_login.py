""""YouTube'ga kirish": foydalanuvchining o'z brauzeri orqali kukilarni olish (cookies.txt qo'lda kerak emas).

- Firefox: kukilari shifrlanmagan - asosiy profildan to'g'ridan-to'g'ri o'qiladi (kirilmagan bo'lsa Firefox'da
  kirish sahifasi ochiladi va kirilguncha kutiladi).
- Chrome / Edge / Brave / Opera / Yandex / Vivaldi: Windows'da kukilar shifrlangan (App-Bound Encryption) va asosiy
  profilni boshqarish rejimida ochish taqiqlangan. Shuning uchun o'sha brauzer YuklaPro uchun alohida profilda
  ochiladi (--user-data-dir, --remote-debugging-port). Foydalanuvchi bir marta kiradi, kukilar DevTools protokoli
  orqali (shifrlanmagan holda) olinadi, brauzer yopiladi. Profil saqlanadi: keyingi safar qayta kirish shart emas.

Natija: %APPDATA%\\YuklaPro\\youtube_cookies.txt (Netscape formati) - yt-dlp shu faylni ishlatadi.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import threading
import time

from .paths import data_dir

LOGIN_URL = ("https://accounts.google.com/ServiceLogin?service=youtube&uilel=3&passive=true"
             "&continue=https%3A%2F%2Fwww.youtube.com%2Fsignin%3Faction_handle_signin%3Dtrue"
             "%26app%3Ddesktop%26next%3Dhttps%253A%252F%252Fwww.youtube.com%252F")
# YouTube hisobiga kirilganini bildiradi (youtube.com domenida)
LOGIN_COOKIES = {"LOGIN_INFO", "SAPISID", "__Secure-3PAPISID"}
TIMEOUT = 600  # 10 daqiqa ichida kirilmasa - to'xtatiladi


class LoginError(Exception):
    """key: i18n kaliti qo'shimchasi (yt_err_<key>)."""

    def __init__(self, key: str, detail: str = ""):
        super().__init__(detail or key)
        self.key = key
        self.detail = detail


# ------------------------------------------------------------------ brauzerlar
# id, nomi, turi, exe yo'llari (%VAR% bilan), Windows ProgId boshlanishi
_BROWSERS = [
    ("chrome", "Google Chrome", "chromium", [r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
                                             r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
                                             r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"], "chromehtml"),
    ("edge", "Microsoft Edge", "chromium", [r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
                                            r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"], "msedgehtm"),
    ("firefox", "Firefox", "firefox", [r"%ProgramFiles%\Mozilla Firefox\firefox.exe",
                                       r"%ProgramFiles(x86)%\Mozilla Firefox\firefox.exe",
                                       r"%LOCALAPPDATA%\Mozilla Firefox\firefox.exe"], "firefoxurl"),
    ("brave", "Brave", "chromium", [r"%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe",
                                    r"%ProgramFiles(x86)%\BraveSoftware\Brave-Browser\Application\brave.exe",
                                    r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe"], "bravehtml"),
    ("opera", "Opera", "chromium", [r"%LOCALAPPDATA%\Programs\Opera\opera.exe",
                                    r"%ProgramFiles%\Opera\opera.exe"], "opera"),
    ("yandex", "Yandex Browser", "chromium", [r"%LOCALAPPDATA%\Yandex\YandexBrowser\Application\browser.exe"],
     "yandexhtml"),
    ("vivaldi", "Vivaldi", "chromium", [r"%LOCALAPPDATA%\Vivaldi\Application\vivaldi.exe",
                                        r"%ProgramFiles%\Vivaldi\Application\vivaldi.exe"], "vivaldihtm"),
]


def detect_browsers() -> list[dict]:
    """O'rnatilgan brauzerlar: [{"id", "name", "kind", "exe"}], asosiy (standart) brauzer birinchi."""
    if os.name != "nt":
        return []
    found = []
    for bid, name, kind, cands, _prog in _BROWSERS:
        for c in cands:
            path = os.path.expandvars(c)
            if "%" not in path and os.path.isfile(path):
                found.append({"id": bid, "name": name, "kind": kind, "exe": path})
                break
    default = default_browser()
    found.sort(key=lambda b: b["id"] != default)
    return found


def default_browser() -> str:
    """Windows'dagi standart brauzer id si (https havolalari uchun tanlangan dastur)."""
    if os.name != "nt":
        return ""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations"
                            r"\UrlAssociations\https\UserChoice") as k:
            prog = str(winreg.QueryValueEx(k, "ProgId")[0]).lower()
    except OSError:
        return ""
    for bid, _n, _k, _c, prefix in _BROWSERS:
        if prog.startswith(prefix):
            return bid
    return ""


# ------------------------------------------------------------------ kukilar
def cookies_path() -> str:
    return os.path.join(data_dir(), "youtube_cookies.txt")


def profile_dir(browser_id: str) -> str:
    return os.path.join(data_dir(), "browser", browser_id)


def is_logged_in(cookies: list[dict]) -> bool:
    return any(c["name"] in LOGIN_COOKIES and c["domain"].lstrip(".").endswith("youtube.com") for c in cookies)


def write_netscape(cookies: list[dict], path: str) -> int:
    """cookies.txt (Netscape) formatida yozadi. cookies: {name, value, domain, path, expires, secure, httpOnly}."""
    lines = ["# Netscape HTTP Cookie File", "# YuklaPro: YouTube'ga kirish (brauzerdan olingan)", ""]
    n = 0
    for c in cookies:
        domain = c["domain"]
        if not domain or "\t" in c["value"] or "\n" in c["value"]:
            continue
        prefix = "#HttpOnly_" if c.get("httpOnly") else ""
        exp = int(c.get("expires") or 0)
        exp = 0 if exp < 0 else exp
        lines.append("\t".join([prefix + domain, "TRUE" if domain.startswith(".") else "FALSE",
                                c.get("path") or "/", "TRUE" if c.get("secure") else "FALSE",
                                str(exp), c["name"], c["value"]]))
        n += 1
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, path)
    return n


# ------------------------------------------------------------------ Firefox
def firefox_profile() -> str | None:
    """Firefox'ning asosiy profili (profiles.ini dagi [Install...] Default= yoki Default=1)."""
    base = os.path.join(os.environ.get("APPDATA") or "", "Mozilla", "Firefox")
    ini = os.path.join(base, "profiles.ini")
    if not os.path.isfile(ini):
        return None
    import configparser
    cp = configparser.RawConfigParser()
    cp.read(ini, encoding="utf-8")
    rel = None
    for sec in cp.sections():
        if sec.startswith("Install") and cp.has_option(sec, "Default"):
            rel = cp.get(sec, "Default")
            break
    if rel is None:
        for sec in cp.sections():
            if sec.startswith("Profile") and cp.get(sec, "Default", fallback="0") == "1":
                rel = cp.get(sec, "Path", fallback=None)
                break
    if not rel:
        return None
    path = rel if os.path.isabs(rel) else os.path.join(base, rel.replace("/", os.sep))
    return path if os.path.isdir(path) else None


def read_firefox(profile: str, domains=("youtube.com", "google.com")) -> list[dict]:
    """cookies.sqlite nusxasidan (WAL bilan - yangi kirish ham ko'rinadi) kukilarni o'qiydi."""
    src = os.path.join(profile, "cookies.sqlite")
    if not os.path.isfile(src):
        return []
    tmp = tempfile.mkdtemp(prefix="yp_ff_")
    try:
        for suffix in ("", "-wal", "-shm"):
            if os.path.isfile(src + suffix):
                shutil.copyfile(src + suffix, os.path.join(tmp, "c.sqlite" + suffix))
        con = sqlite3.connect(os.path.join(tmp, "c.sqlite"))
        try:
            rows = con.execute("SELECT host, name, value, path, expiry, isSecure, isHttpOnly FROM moz_cookies").fetchall()
        finally:
            con.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out = []
    for host, name, value, path, expiry, secure, http_only in rows:
        if not any(host.lstrip(".") == d or host.endswith("." + d) for d in domains):
            continue
        exp = int(expiry or 0)
        if exp > 10 ** 11:  # yangi Firefox: millisekund
            exp //= 1000
        out.append({"name": name, "value": value or "", "domain": host, "path": path or "/", "expires": exp,
                    "secure": bool(secure), "httpOnly": bool(http_only)})
    return out


def login_firefox(exe: str, progress=None, cancel: threading.Event | None = None, timeout: float = TIMEOUT,
                  profile: str | None = None, popen=subprocess.Popen, interval: float = 3.0) -> list[dict]:
    profile = profile or firefox_profile()
    if not profile:
        raise LoginError("firefox_profile")
    cookies = read_firefox(profile)
    if is_logged_in(cookies):
        return cookies
    try:
        popen([exe, LOGIN_URL])
    except OSError as e:
        raise LoginError("start", str(e)) from e
    if progress:
        progress("wait")
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cancel is not None and cancel.wait(interval):
            raise LoginError("cancelled")
        if cancel is None:
            time.sleep(interval)
        cookies = read_firefox(profile)
        if is_logged_in(cookies):
            return cookies
    raise LoginError("timeout")


# ------------------------------------------------------------------ Chromium (DevTools protokoli)
def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _ws_url(port: int, wait: float, cancel) -> str:
    import requests
    end = time.monotonic() + wait
    while time.monotonic() < end:
        if cancel is not None and cancel.is_set():
            raise LoginError("cancelled")
        try:
            r = requests.get(f"http://127.0.0.1:{port}/json/version", timeout=2, proxies={"http": None})
            url = r.json().get("webSocketDebuggerUrl")
            if url:
                return url
        except (requests.RequestException, ValueError):
            pass
        time.sleep(0.5)
    raise LoginError("start", "DevTools javob bermadi")


def login_chromium(exe: str, profile: str, progress=None, cancel: threading.Event | None = None,
                   timeout: float = TIMEOUT, popen=subprocess.Popen, interval: float = 2.0,
                   start_wait: float = 30.0) -> list[dict]:
    from websockets.exceptions import ConnectionClosed
    from websockets.sync.client import connect
    os.makedirs(profile, exist_ok=True)
    port = free_port()
    args = [exe, f"--user-data-dir={profile}", f"--remote-debugging-port={port}", "--remote-allow-origins=*",
            "--no-first-run", "--no-default-browser-check", "--new-window", LOGIN_URL]
    try:
        popen(args)
    except OSError as e:
        raise LoginError("start", str(e)) from e
    ws_url = _ws_url(port, start_wait, cancel)
    if progress:
        progress("wait")
    end = time.monotonic() + timeout
    msg_id = 0
    try:
        with connect(ws_url, max_size=None, open_timeout=10, proxy=None) as ws:
            def call(method, **params):
                nonlocal msg_id
                msg_id += 1
                ws.send(json.dumps({"id": msg_id, "method": method, "params": params}))
                while True:
                    data = json.loads(ws.recv(timeout=15))
                    if data.get("id") == msg_id:
                        if "error" in data:
                            raise LoginError("start", str(data["error"]))
                        return data.get("result") or {}

            while True:
                cookies = [{"name": c["name"], "value": c.get("value", ""), "domain": c.get("domain", ""),
                            "path": c.get("path", "/"), "expires": c.get("expires", 0),
                            "secure": c.get("secure", False), "httpOnly": c.get("httpOnly", False)}
                           for c in call("Storage.getCookies").get("cookies", [])]
                if is_logged_in(cookies):
                    try:
                        call("Browser.close")
                    except (LoginError, ConnectionClosed, TimeoutError):
                        pass
                    return cookies
                if time.monotonic() > end:
                    raise LoginError("timeout")
                if cancel is not None and cancel.wait(interval):
                    raise LoginError("cancelled")
                if cancel is None:
                    time.sleep(interval)
    except (ConnectionClosed, OSError, TimeoutError) as e:
        if isinstance(e, LoginError):
            raise
        raise LoginError("closed") from e


# ------------------------------------------------------------------ umumiy
def login(browser: dict, progress=None, cancel: threading.Event | None = None, **kw) -> dict:
    """Kiradi va youtube_cookies.txt ni yozadi. Qaytaradi: {"browser", "count", "path"}."""
    if browser["kind"] == "firefox":
        cookies = login_firefox(browser["exe"], progress, cancel, **kw)
    else:
        cookies = login_chromium(browser["exe"], profile_dir(browser["id"]), progress, cancel, **kw)
    path = cookies_path()
    n = write_netscape(cookies, path)
    return {"browser": browser["id"], "name": browser["name"], "count": n, "path": path}


def logout(settings=None) -> None:
    path = cookies_path()
    if os.path.isfile(path):
        os.remove(path)
    shutil.rmtree(os.path.join(data_dir(), "browser"), ignore_errors=True)
    if settings is not None:
        if os.path.normcase(settings.get("cookies_file") or "") == os.path.normcase(path):
            settings.set("cookies_file", "")
            settings.set("cookies_browser", "")
        settings.set("yt_login", "")
