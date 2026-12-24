"""yt-dlp ni yangilash: GitHub'dan rasmiy zipapp ("yt-dlp") yuklab, %APPDATA% ga qo'yiladi.
Keyingi ishga tushishda u ichki versiyadan oldin ulanadi (paths.setup_ytdlp_path)."""
from __future__ import annotations

import os
import sys
import zipfile

from .paths import ytdlp_update_zip

API = "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"
LATEST_ZIP = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp"


def current_version() -> str:
    try:
        from yt_dlp.version import __version__
        return __version__
    except Exception:
        return "?"


def latest_release() -> tuple[str, str]:
    """Oxirgi versiya tegi va zipapp manzili. Avval GitHub redirect (API limitsiz), keyin API."""
    import requests  # kechiktirilgan import: ilova tezroq ochiladi
    try:
        r = requests.head("https://github.com/yt-dlp/yt-dlp/releases/latest",
                          allow_redirects=False, timeout=20)
        loc = r.headers.get("location", "")
        if "/tag/" in loc:
            tag = loc.rstrip("/").rsplit("/tag/", 1)[1]
            return tag, f"https://github.com/yt-dlp/yt-dlp/releases/download/{tag}/yt-dlp"
    except requests.RequestException:
        pass
    r = requests.get(API, timeout=20, headers={"Accept": "application/vnd.github+json"})
    r.raise_for_status()
    data = r.json()
    tag = data.get("tag_name", "")
    url = next((a["browser_download_url"] for a in data.get("assets", []) if a.get("name") == "yt-dlp"), "")
    return tag, url or f"https://github.com/yt-dlp/yt-dlp/releases/download/{tag}/yt-dlp"


def _ver_tuple(v: str):
    out = []
    for p in v.replace("-", ".").split("."):
        out.append(int(p) if p.isdigit() else 0)
    return tuple(out)


def _zip_version(path: str) -> str:
    import re
    with zipfile.ZipFile(path) as z:
        if "yt_dlp/__init__.py" not in z.namelist():
            raise RuntimeError("yt-dlp arxivi noto'g'ri")
        src = z.read("yt_dlp/version.py").decode("utf-8", "replace")
    m = re.search(r"__version__\s*=\s*['\"]([^'\"]+)", src)
    return m.group(1) if m else "0"


def update(progress=None) -> tuple[bool, str]:
    """Qaytaradi: (yangilandi_mi, versiya)."""
    import requests
    try:
        tag, url = latest_release()
        if _ver_tuple(tag) <= _ver_tuple(current_version()):
            return False, tag
    except Exception:
        url = LATEST_ZIP  # tegni bilib bo'lmadi: yuklab olib, ichidagi versiyani solishtiramiz
    dest = ytdlp_update_zip()
    tmp = dest + ".part"
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length") or 0)
        got = 0
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(64 * 1024):
                f.write(chunk)
                got += len(chunk)
                if progress and total:
                    progress(got * 100 // total)
    try:
        ver = _zip_version(tmp)
    except Exception:
        os.remove(tmp)
        raise
    if _ver_tuple(ver) <= _ver_tuple(current_version()):
        os.remove(tmp)
        return False, ver
    if dest in sys.path:       # hozir shu arxivdan ishlayapmiz: ustiga yozilsa, hali o'qilmagan modullari ochilmay qoladi
        dest += ".new"         # keyingi ochilishda paths.setup_ytdlp_path o'rniga qo'yadi
    os.replace(tmp, dest)
    if os.path.exists(dest + ".bad"):
        os.remove(dest + ".bad")
    return True, ver
