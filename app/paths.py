"""Fayl yo'llari: ilova ma'lumotlari, ichki ffmpeg/deno, yangilangan yt-dlp."""
from __future__ import annotations

import os
import shutil
import sys

APP_NAME = "YuklaPro"
LEGACY_NAME = "MusicYukla"  # 1.3.x gacha: sozlamalar shu papkalarda edi (migrate_legacy ko'chiradi)
APP_VERSION = "1.8.0"


def bundle_dir() -> str:
    """PyInstaller ichidagi papka yoki loyiha ildizi."""
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def data_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def cache_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
    path = os.path.join(base, APP_NAME, "cache")
    os.makedirs(path, exist_ok=True)
    return path


def partial_dir() -> str:
    """Chala yuklashlar (.part va oraliq fayllar) shu yerda, har element uchun alohida papka."""
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
    path = os.path.join(base, APP_NAME, "partial")
    os.makedirs(path, exist_ok=True)
    return path


def append_log(text: str) -> None:
    """error.log ga qisqa yozuv (diagnostika, masalan oqim nega ochilmagani)."""
    import time
    try:
        log = os.path.join(data_dir(), "error.log")
        if os.path.isfile(log) and os.path.getsize(log) > 1_000_000:
            os.remove(log)
        with open(log, "a", encoding="utf-8", errors="replace") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + f"[{APP_VERSION}] " + text.rstrip() + "\n")
    except OSError:
        pass


def log_session_start() -> None:
    """error.log ga ajratuvchi qator: hisobotda qaysi xato qaysi versiyada chiqqani ko'rinsin."""
    import platform
    try:
        system = f"{platform.system()} {platform.release()}".strip()
    except Exception:  # noqa: BLE001
        system = ""
    append_log(f"===== YuklaPro {APP_VERSION} ishga tushdi ({system}) =====")


def web_dir() -> str:
    """1.8.x dagi ichki brauzer profili (cleanup.drop_old_browser o'chiradi)."""
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, APP_NAME, "web")


def web_cache_dir() -> str:
    """1.8.x dagi ichki brauzer keshi (cleanup.drop_old_browser o'chiradi)."""
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, APP_NAME, "web-cache")


def _exe(name: str) -> str:
    return name + ".exe" if os.name == "nt" else name


def find_tool(name: str) -> str | None:
    """ffmpeg / deno: avval .exe ichidan, keyin loyiha bin/ papkasidan, keyin PATH dan."""
    for folder in (os.path.join(bundle_dir(), "bin"), os.path.join(data_dir(), "bin")):
        cand = os.path.join(folder, _exe(name))
        if os.path.isfile(cand):
            return cand
    return shutil.which(name)


def asset(name: str) -> str:
    return os.path.join(bundle_dir(), "assets", name)


def _bases() -> list[str]:
    out = []
    for var, fallback in (("APPDATA", ".config"), ("LOCALAPPDATA", ".cache")):
        out.append(os.environ.get(var) or os.path.join(os.path.expanduser("~"), fallback))
    return out


def _rewrite_json_paths(path: str, old: str, new: str) -> None:
    """JSON ichidagi eski papka yo'llarini (navbatdagi chala fayllar, sozlamalar) yangisiga almashtiradi."""
    import json
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return

    def fix(v):
        if isinstance(v, str):
            return new + v[len(old):] if os.path.normcase(v[:len(old)]) == os.path.normcase(old) else v
        if isinstance(v, list):
            return [fix(x) for x in v]
        if isinstance(v, dict):
            return {k: fix(x) for k, x in v.items()}
        return v

    new_data = fix(data)
    if new_data != data:
        tmp = path + ".migrate"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(new_data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)


def migrate_legacy() -> list[str]:
    """MusicYukla -> YuklaPro: %APPDATA% va %LOCALAPPDATA% dagi papkalar ko'chiriladi (bir marta, yangisi yo'q bo'lsa).
    Qaytaradi: ko'chirilgan papkalar."""
    moved = []
    for base in _bases():
        old, new = os.path.join(base, LEGACY_NAME), os.path.join(base, APP_NAME)
        if not os.path.isdir(old) or os.path.exists(new):
            continue
        try:
            os.replace(old, new)
        except OSError:
            try:
                shutil.copytree(old, new)
            except OSError:
                continue
        moved.append(new)
        for root in _bases():
            for name in ("queue.json", "settings.json"):
                _rewrite_json_paths(os.path.join(root, APP_NAME, name), old, new)
    return moved


def ytdlp_update_zip() -> str:
    folder = os.path.join(data_dir(), "ytdlp")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "yt-dlp.zip")


def setup_ytdlp_path() -> str:
    """Yangilangan yt-dlp (zipapp) bo'lsa, uni ichki versiyadan oldin ulaydi.

    Agar yangi versiya import bo'lmasa (masalan .exe ichida yo'q modul kerak bo'lsa),
    u chetga olinadi va ichki versiya ishlatiladi. Qaytaradi: 'updated' yoki 'bundled'.
    """
    zpath = ytdlp_update_zip()
    if os.path.isfile(zpath + ".new"):       # ishlab turganda yuklangan yangilanish (updater.update)
        try:
            os.replace(zpath + ".new", zpath)
        except OSError:
            pass
    if not os.path.isfile(zpath):
        return "bundled"
    sys.path.insert(0, zpath)
    # shu fayl shu dastur versiyasida bir marta sinalgan bo'lsa, qayta import qilinmaydi (ochilish ~0.5 s tezroq)
    st, mark = os.stat(zpath), zpath + ".ok"
    stamp = f"{APP_VERSION} {st.st_size} {st.st_mtime_ns}"
    try:
        with open(mark, encoding="utf-8") as f:
            if f.read() == stamp:
                return "updated"
    except (OSError, ValueError):
        pass
    try:
        import yt_dlp  # noqa: F401
        import yt_dlp.version  # noqa: F401
        try:
            with open(mark, "w", encoding="utf-8") as f:
                f.write(stamp)
        except OSError:
            pass
        return "updated"
    except Exception:
        sys.path.remove(zpath)
        for mod in [m for m in sys.modules if m == "yt_dlp" or m.startswith("yt_dlp.")]:
            del sys.modules[mod]
        try:
            os.replace(zpath, zpath + ".bad")
        except OSError:
            pass
        return "bundled"


def subprocess_flags() -> int:
    """Windows'da ffmpeg uchun qora oyna chiqmasin."""
    if os.name == "nt":
        return 0x08000000  # CREATE_NO_WINDOW
    return 0
