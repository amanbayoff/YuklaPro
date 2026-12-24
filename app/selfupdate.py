"""Dasturning o'zini yangilash (delta): faqat o'zgargan fayllar yuklanadi.

O'rnatilgan papkada `manifest.json` bor: har faylning yo'li, hajmi va SHA256 (build.bat yozadi).
Har relizda `update.json` (yangi manifest + patch'lar ro'yxati) va `YuklaPro-patch-from-<eski>.zip`
(faqat o'sha versiyadan beri o'zgargan fayllar) chiqadi (tools/make_update.py, GitHub Actions).

Yangilash: patch yuklanadi -> xeshlar tekshiriladi -> %LOCALAPPDATA%\\YuklaPro\\update\\ ga ochiladi
(stage) -> dastur yopilayotganda (Python import qilmaydigan oxirgi bosqich) fayllar almashtiriladi:
eski fayl `.old-update` ga qayta nomlanadi, yangisi o'rniga qo'yiladi; xato bo'lsa hammasi orqaga qaytariladi.
Windows'da buni dastur to'liq yopilgach PowerShell yordamchisi qiladi (ishlab turgan Python base_library.zip ni
band qilib turadi - 1.4.0 da shu sababli yangilanish qo'llanmasdi). Eski fayllar keyingi ochilishda o'chadi.
Patch bo'lmasa (yoki papkaga yozib bo'lmasa) - to'liq installer; portable - yangi Portable.exe.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import zipfile
from dataclasses import dataclass, field

from .paths import APP_NAME, APP_VERSION

REPO = "amanbayoff/YuklaPro"
RELEASES = f"https://github.com/{REPO}/releases"
# repo eski nomida (MusicYukla) bo'lsa ham ishlasin: GitHub nomi o'zgargan repoga o'zi yo'naltiradi, lekin teskarisiga emas
MIRRORS = (RELEASES, "https://github.com/amanbayoff/MusicYukla/releases")
MANIFEST = "manifest.json"
UPDATE_JSON = "update.json"
OLD_SUFFIX = ".old-update"
# manifestga kirmaydi: o'zi, selftest natijasi, installer qo'shadigan README, Inno uninstaller
_SKIP_ROOT = {MANIFEST, "selftest.txt", "readme.md"}


# ------------------------------------------------------------------ manifest (yig'ishda ham ishlatiladi)
def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _skipped(rel: str) -> bool:
    low = rel.lower()
    if "/" not in low and (low in _SKIP_ROOT or low.startswith("unins")):
        return True
    return low.endswith(OLD_SUFFIX)


def build_manifest(root: str, version: str) -> dict:
    files = {}
    for dirpath, _dirs, names in os.walk(root):
        for n in names:
            full = os.path.join(dirpath, n)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if _skipped(rel):
                continue
            files[rel] = {"sha256": sha256_file(full), "size": os.path.getsize(full)}
    return {"version": version, "files": dict(sorted(files.items()))}


def write_manifest(root: str, version: str) -> dict:
    man = build_manifest(root, version)
    with open(os.path.join(root, MANIFEST), "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, indent=0)
    return man


def changed_files(old_files: dict, new_files: dict) -> list[str]:
    """Yangi manifestdagi, eskisida yo'q yoki boshqacha fayllar."""
    return sorted(p for p, m in new_files.items()
                  if (old_files.get(p) or {}).get("sha256") != m["sha256"])


def make_patch(root: str, old_files: dict, new_files: dict, out_zip: str) -> list[str]:
    files = changed_files(old_files, new_files)
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in files:
            z.write(os.path.join(root, *rel.split("/")), rel)
    return files


def ver_tuple(v: str) -> tuple:
    return tuple(int(p) if p.isdigit() else 0 for p in v.lstrip("v").replace("-", ".").split("."))


# ------------------------------------------------------------------ ilova ichida
def _safe_rel(rel: str) -> bool:
    parts = rel.split("/")
    return bool(rel) and not rel.startswith("/") and ":" not in rel and ".." not in parts and "" not in parts


def install_dir() -> str | None:
    """Installer (papkali) versiya: exe yonida manifest.json. Aks holda None."""
    if not getattr(sys, "frozen", False):
        return None
    root = os.path.dirname(os.path.abspath(sys.executable))
    return root if os.path.isfile(os.path.join(root, MANIFEST)) else None


def is_portable() -> bool:
    """Bitta fayl (onefile): PyInstaller har ochilishda %TEMP% ga ochadi, _MEIPASS exe yonida emas."""
    if not getattr(sys, "frozen", False):
        return False
    meipass = os.path.normcase(os.path.abspath(getattr(sys, "_MEIPASS", "")))
    exe_dir = os.path.normcase(os.path.dirname(os.path.abspath(sys.executable)))
    return os.path.dirname(meipass) != exe_dir and meipass != exe_dir


def update_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
    path = os.path.join(base, APP_NAME, "update")
    os.makedirs(path, exist_ok=True)
    return path


def load_manifest(root: str) -> dict | None:
    try:
        with open(os.path.join(root, MANIFEST), encoding="utf-8") as f:
            man = json.load(f)
        return man if isinstance(man.get("files"), dict) else None
    except (OSError, ValueError, AttributeError):
        return None


def writable(root: str) -> bool:
    probe = os.path.join(root, ".write-test" + OLD_SUFFIX)
    try:
        with open(probe, "w") as f:
            f.write("1")
        os.remove(probe)
        return True
    except OSError:
        return False


def fetch_info(timeout: int = 20) -> dict:
    """Oxirgi relizning update.json fayli (GitHub "latest" yo'naltirishi, API limitisiz)."""
    import requests
    last = None
    for base in MIRRORS:
        try:
            r = requests.get(f"{base}/latest/download/{UPDATE_JSON}", timeout=timeout)
            r.raise_for_status()
            info = r.json()
            info["_releases"] = base
            break
        except (requests.RequestException, ValueError) as e:
            last = e
    else:
        raise last
    if not isinstance(info.get("files"), dict) or not info.get("version"):
        raise RuntimeError("update.json noto'g'ri")
    return info


@dataclass
class Plan:
    version: str
    mode: str                     # delta | full | portable
    asset: dict                   # {"name", "size", "sha256"} (delta'da bo'sh bo'lishi mumkin: hech narsa yuklanmaydi)
    need: list[str] = field(default_factory=list)
    remove: list[str] = field(default_factory=list)
    files: dict = field(default_factory=dict)
    releases: str = RELEASES

    @property
    def size(self) -> int:
        return int(self.asset.get("size") or 0)

    @property
    def url(self) -> str:
        return f"{self.releases}/download/v{self.version}/{self.asset['name']}"


def make_plan(info: dict, root: str | None, portable: bool = False, can_write: bool | None = None) -> Plan | None:
    plan = _make_plan(info, root, portable, can_write)
    if plan is not None:
        plan.releases = info.get("_releases") or RELEASES  # update.json qaysi manzildan olingan bo'lsa, o'sha yerdan
    return plan


def _make_plan(info: dict, root: str | None, portable: bool = False, can_write: bool | None = None) -> Plan | None:
    """Nimani yuklash kerak. Yangi versiya bo'lmasa None."""
    ver = str(info["version"])
    local = load_manifest(root) if root else None
    cur = (local or {}).get("version") or APP_VERSION
    if ver_tuple(ver) <= ver_tuple(cur):
        return None
    new_files = info["files"]
    if portable:
        return Plan(ver, "portable", dict(info.get("portable") or {}))
    full = Plan(ver, "full", dict(info.get("setup") or {}))
    if not root or local is None:
        return full
    if can_write is None:
        can_write = writable(root)
    if not can_write:
        return full
    if any(not _safe_rel(p) for p in new_files):
        return full
    need = []
    for rel, meta in new_files.items():
        lm = local["files"].get(rel)
        path = os.path.join(root, *rel.split("/"))
        if not lm or lm.get("sha256") != meta["sha256"] or not os.path.isfile(path) \
                or os.path.getsize(path) != meta["size"]:
            need.append(rel)
    remove = sorted(p for p in local["files"] if p not in new_files and _safe_rel(p))
    if not need:
        return Plan(ver, "delta", {}, [], remove, new_files)
    patch = (info.get("patches") or {}).get(cur)
    if not patch or not set(need) <= set(patch.get("files") or []):
        return full
    if full.size and patch.get("size", 0) >= full.size:
        return full
    asset = {k: patch[k] for k in ("name", "size", "sha256")}
    return Plan(ver, "delta", asset, sorted(need), remove, new_files)


def download(url: str, dest: str, size: int, sha256: str, progress=None, get=None) -> str:
    """Yuklab, hajm va SHA256 ni tekshiradi. Avval to'liq yuklangan to'g'ri fayl bo'lsa - qayta yuklanmaydi."""
    if os.path.isfile(dest) and os.path.getsize(dest) == size and sha256_file(dest) == sha256:
        return dest
    if get is None:
        import requests
        get = requests.get
    tmp = dest + ".part"
    h = hashlib.sha256()
    got = 0
    with get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        total = size or int(r.headers.get("content-length") or 0)
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(256 * 1024):
                f.write(chunk)
                h.update(chunk)
                got += len(chunk)
                if progress and total:
                    progress(min(99, got * 100 // total))
    if (size and got != size) or h.hexdigest() != sha256:
        os.remove(tmp)
        raise RuntimeError("yuklangan fayl buzilgan (SHA256 mos emas)")
    os.replace(tmp, dest)
    return dest


def stage(plan: Plan, root: str | None, progress=None, get=None) -> str:
    """Yuklaydi va tayyorlaydi. Qaytaradi: tayyor papka (ichida plan.json)."""
    sdir = os.path.join(update_dir(), plan.version)
    os.makedirs(sdir, exist_ok=True)
    data = {"version": plan.version, "mode": plan.mode, "root": root}
    if plan.mode in ("full", "portable"):
        if not plan.asset.get("name"):
            raise RuntimeError("relizda kerakli fayl yo'q")
        data["file"] = download(plan.url, os.path.join(sdir, plan.asset["name"]), plan.size,
                                plan.asset["sha256"], progress, get)
    else:
        files_dir = os.path.join(sdir, "files")
        shutil.rmtree(files_dir, ignore_errors=True)
        os.makedirs(files_dir)
        if plan.need:
            zpath = download(plan.url, os.path.join(sdir, plan.asset["name"]), plan.size,
                             plan.asset["sha256"], progress, get)
            with zipfile.ZipFile(zpath) as z:
                for rel in plan.need:
                    out = os.path.join(files_dir, *rel.split("/"))
                    os.makedirs(os.path.dirname(out), exist_ok=True)
                    with z.open(rel) as src, open(out, "wb") as dst:
                        shutil.copyfileobj(src, dst, 1024 * 1024)
                    meta = plan.files[rel]
                    if os.path.getsize(out) != meta["size"] or sha256_file(out) != meta["sha256"]:
                        raise RuntimeError(f"patch'dagi fayl mos emas: {rel}")
        with open(os.path.join(files_dir, MANIFEST), "w", encoding="utf-8") as f:
            json.dump({"version": plan.version, "files": plan.files}, f, ensure_ascii=False, indent=0)
        data["files"] = plan.need + [MANIFEST]
        data["remove"] = plan.remove
    with open(os.path.join(sdir, "plan.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    if progress:
        progress(100)
    return sdir


def apply_delta(sdir: str, root: str) -> None:
    """Fayllarni almashtiradi. Xato bo'lsa - hammasi oldingi holatiga qaytadi va xato ko'tariladi."""
    with open(os.path.join(sdir, "plan.json"), encoding="utf-8") as f:
        data = json.load(f)
    files_dir = os.path.join(sdir, "files")
    moved_old: list[str] = []   # nomi .old-update ga o'zgargan asl fayllar
    placed: list[str] = []      # o'rniga qo'yilgan yangi fayllar
    try:
        for rel in list(data.get("files") or []) + list(data.get("remove") or []):
            if not _safe_rel(rel):
                raise RuntimeError(f"noto'g'ri yo'l: {rel}")
        for rel in data.get("files") or []:
            target = os.path.join(root, *rel.split("/"))
            if os.path.exists(target):
                if os.path.exists(target + OLD_SUFFIX):
                    os.remove(target + OLD_SUFFIX)
                os.replace(target, target + OLD_SUFFIX)
                moved_old.append(target)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.move(os.path.join(files_dir, *rel.split("/")), target)
            placed.append(target)
        for rel in data.get("remove") or []:
            target = os.path.join(root, *rel.split("/"))
            if os.path.isfile(target):
                if os.path.exists(target + OLD_SUFFIX):
                    os.remove(target + OLD_SUFFIX)
                os.replace(target, target + OLD_SUFFIX)
                moved_old.append(target)
    except Exception:
        for target in reversed(placed):
            try:
                os.remove(target)
            except OSError:
                pass
        for target in reversed(moved_old):
            try:
                os.replace(target + OLD_SUFFIX, target)
            except OSError:
                pass
        raise
    shutil.rmtree(sdir, ignore_errors=True)


def apply_portable(sdir: str, exe: str) -> None:
    with open(os.path.join(sdir, "plan.json"), encoding="utf-8") as f:
        new = json.load(f)["file"]
    old = exe + OLD_SUFFIX
    if os.path.exists(old):
        os.remove(old)
    os.replace(exe, old)
    try:
        shutil.move(new, exe)
    except Exception:
        os.replace(old, exe)
        raise
    shutil.rmtree(sdir, ignore_errors=True)


def load_staged(sdir: str) -> dict:
    with open(os.path.join(sdir, "plan.json"), encoding="utf-8") as f:
        return json.load(f)


def cleanup(root: str | None, exe: str | None = None) -> None:
    """Oldingi yangilanishdan qolgan .old-update fayllar va eskirgan tayyor papkalar o'chiriladi."""
    if exe and os.path.isfile(exe + OLD_SUFFIX):
        try:
            os.remove(exe + OLD_SUFFIX)
        except OSError:
            pass
    man = load_manifest(root) if root else None
    if man and man["files"]:
        # yangilanish o'rtada uzilgan bo'lsa: eski versiyadan qolgan ortiqcha kutubxonalar (faqat _internal\\ - dasturniki)
        known = {os.path.normcase(os.path.join(root, *p.split("/"))) for p in man["files"]}
        inner = os.path.join(root, "_internal")
        for dirpath, _dirs, names in os.walk(root, topdown=False):
            ours = man.get("version") == APP_VERSION and (dirpath + os.sep).startswith(inner + os.sep)
            for n in names:
                p = os.path.join(dirpath, n)
                if n.endswith(OLD_SUFFIX) or (ours and os.path.normcase(p) not in known):
                    try:
                        os.remove(p)
                    except OSError:
                        pass  # eski jarayon hali yopilmagan - keyingi safar
            if ours:
                try:
                    os.rmdir(dirpath)       # faqat bo'sh qolgan papka o'chadi
                except OSError:
                    pass
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
    udir = os.path.join(base, APP_NAME, "update")
    if os.path.isdir(udir):
        for name in os.listdir(udir):
            if ver_tuple(name) <= ver_tuple(APP_VERSION):
                shutil.rmtree(os.path.join(udir, name), ignore_errors=True)


# ------------------------------------------------------------------ yordamchi (Windows)
# Ishlab turgan jarayon o'z fayllarining hammasini almashtira olmaydi: Windows'da exe/DLL ni qayta nomlash mumkin,
# lekin Python ochiq ushlab turgan `_internal\base_library.zip` ni emas (WinError 32). Shuning uchun fayllarni
# dastur to'liq yopilgach alohida PowerShell jarayoni almashtiradi, xatoda orqaga qaytaradi va dasturni qayta ochadi.
HELPER = "apply-update.ps1"
_CREATE_NO_WINDOW = 0x08000000
_CREATE_NEW_PROCESS_GROUP = 0x00000200


def _ps(s: str) -> str:
    """PowerShell bitta qo'shtirnoqli satr."""
    return "'" + str(s).replace("'", "''") + "'"


def helper_moves(sdir: str, data: dict, exe: str) -> tuple[list[tuple[str, str]], list[str]]:
    """(yangi fayl -> joyi) ro'yxati va o'chiriladigan fayllar."""
    if data["mode"] == "portable":
        return [(data["file"], exe)], []
    root, files_dir = data["root"], os.path.join(sdir, "files")
    for rel in list(data.get("files") or []) + list(data.get("remove") or []):
        if not _safe_rel(rel):
            raise RuntimeError(f"noto'g'ri yo'l: {rel}")
    moves = [(os.path.join(files_dir, *rel.split("/")), os.path.join(root, *rel.split("/")))
             for rel in data.get("files") or []]
    removes = [os.path.join(root, *rel.split("/")) for rel in data.get("remove") or []]
    return moves, removes


FAILED_MARKER = "update_failed.txt"   # data_dir ichida: 1-qator staged papka, 2-qator xato (keyingi ochilishda xabar)
WAIT_OTHERS_S = 60


def failed_marker_path() -> str:
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(appdata, APP_NAME, FAILED_MARKER)


def read_failed() -> tuple[str, str] | None:
    """Oldingi yangilanish qo'llanmagan bo'lsa: (staged papka, xato). Papka yo'qolgan bo'lsa None."""
    try:
        with open(failed_marker_path(), encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    sdir = lines[0].strip() if lines else ""
    # shu orada yangi versiya Setup bilan o'rnatilgan bo'lsa, eski tayyor fayllar uning ustiga qo'yilmasin
    if not sdir or not os.path.isdir(sdir) or (0,) < ver_tuple(os.path.basename(sdir)) <= ver_tuple(APP_VERSION):
        clear_failed()
        return None
    return sdir, (lines[1].strip() if len(lines) > 1 else "")


def clear_failed() -> None:
    try:
        os.remove(failed_marker_path())
    except OSError:
        pass


def helper_script(pid: int, moves, removes, sdir: str, exe: str, relaunch_args, log: str,
                  fail_marker: str = "", wait_others: int = WAIT_OTHERS_S) -> str:
    """Dastur (pid) yopilishini kutadi -> eski fayllar .old-update ga, yangilari o'rniga (band bo'lsa ~20 s qayta
    urinadi) -> xatoda hammasi orqaga -> natija jurnalga -> dastur qayta ochiladi."""
    mv = ",\n".join(f"  @({_ps(a)}, {_ps(b)})" for a, b in moves)
    rm = ",\n".join(f"  {_ps(x)}" for x in removes)
    from subprocess import list2cmdline
    start = ""
    if relaunch_args is not None:
        start = f"Start-Process -FilePath {_ps(exe)}"
        if os.path.dirname(exe):
            start += f" -WorkingDirectory {_ps(os.path.dirname(exe))}"
        if relaunch_args:
            # Start-Process argumentlarni qo'shtirnoqsiz qo'shadi: bo'sh joyli argumentlar uchun bitta tayyor satr
            start += f" -ArgumentList {_ps(list2cmdline(list(relaunch_args)))}"
    return f"""# YuklaPro yangilanishi: dastur yopilgach fayllarni almashtiradi (avtomatik yaratilgan)
$ErrorActionPreference = 'Stop'
$log = {_ps(log)}
$suffix = {_ps(OLD_SUFFIX)}
function Write-Log($m) {{
  try {{ New-Item -ItemType Directory -Force -Path (Split-Path -Parent $log) | Out-Null }} catch {{ }}
  try {{ Add-Content -LiteralPath $log -Value ((Get-Date -Format s) + ' ' + $m) -Encoding UTF8 }} catch {{ }}
}}
function Retry([scriptblock]$Do) {{
  for ($i = 1; ; $i++) {{
    try {{ & $Do; return }} catch {{ if ($i -ge 40) {{ throw }}; Start-Sleep -Milliseconds 500 }}
  }}
}}
try {{ Wait-Process -Id {int(pid)} -Timeout 60 -ErrorAction Stop }} catch {{ }}
# shu papkadagi boshqa YuklaPro jarayonlari (ikkinchi nusxa, brauzer jarayonlari) ham yopilishini kutamiz
$root = {_ps(os.path.dirname(exe) or ".")}
$deadline = (Get-Date).AddSeconds({int(wait_others)})
while ((Get-Date) -lt $deadline) {{
  $others = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {{
    $_.Id -ne $PID -and $_.Path -and $_.Path.StartsWith($root + '\', [StringComparison]::OrdinalIgnoreCase) }})
  if ($others.Count -eq 0) {{ break }}
  Start-Sleep -Milliseconds 500
}}
$fail = {_ps(fail_marker)}
Start-Sleep -Milliseconds 300
$moves = @(
{mv}
)
$removes = @(
{rm}
)
$moved = New-Object System.Collections.ArrayList
$placed = New-Object System.Collections.ArrayList
$ok = $true
try {{
  foreach ($m in $moves) {{
    $src = $m[0]; $dst = $m[1]; $old = $dst + $suffix
    if (Test-Path -LiteralPath $dst) {{
      if (Test-Path -LiteralPath $old) {{ Retry {{ Remove-Item -LiteralPath $old -Force }} }}
      Retry {{ Move-Item -LiteralPath $dst -Destination $old -Force }}
      [void]$moved.Add($dst)
    }}
    $dir = Split-Path -Parent $dst
    if (-not (Test-Path -LiteralPath $dir)) {{ New-Item -ItemType Directory -Force -Path $dir | Out-Null }}
    Retry {{ Move-Item -LiteralPath $src -Destination $dst -Force }}
    [void]$placed.Add($dst)
  }}
  foreach ($dst in $removes) {{
    if (Test-Path -LiteralPath $dst -PathType Leaf) {{
      $old = $dst + $suffix
      if (Test-Path -LiteralPath $old) {{ Retry {{ Remove-Item -LiteralPath $old -Force }} }}
      Retry {{ Move-Item -LiteralPath $dst -Destination $old -Force }}
      [void]$moved.Add($dst)
    }}
  }}
}} catch {{
  $ok = $false
  Write-Log ("Yangilanish qo'llanmadi: " + $_.Exception.Message)
  if ($fail) {{ try {{ Set-Content -LiteralPath $fail -Value @({_ps(sdir)}, $_.Exception.Message) -Encoding UTF8 }} catch {{ }} }}
  for ($i = $placed.Count - 1; $i -ge 0; $i--) {{
    try {{ Remove-Item -LiteralPath $placed[$i] -Force }} catch {{ }}
  }}
  for ($i = $moved.Count - 1; $i -ge 0; $i--) {{
    try {{ Move-Item -LiteralPath ($moved[$i] + $suffix) -Destination $moved[$i] -Force }} catch {{ }}
  }}
}}
if ($ok) {{
  try {{ Remove-Item -LiteralPath {_ps(sdir)} -Recurse -Force }} catch {{ }}
  if ($fail) {{ try {{ Remove-Item -LiteralPath $fail -Force }} catch {{ }} }}
}}
{start}
"""


def spawn_helper(sdir: str, exe: str, relaunch_args, pid: int | None = None, popen=None) -> str:
    """Yordamchini yozadi va ishga tushiradi (dastur undan keyin darhol chiqishi kerak). Qaytaradi: skript yo'li."""
    import subprocess
    data = load_staged(sdir)
    moves, removes = helper_moves(sdir, data, exe)
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    log = os.path.join(appdata, APP_NAME, "error.log")
    script = os.path.join(os.path.dirname(sdir), HELPER)
    text = helper_script(os.getpid() if pid is None else pid, moves, removes, sdir, exe, relaunch_args, log,
                         fail_marker=failed_marker_path())
    with open(script, "w", encoding="utf-8-sig", newline="\r\n") as f:  # BOM: PowerShell 5.1 kirill/yo'llar uchun
        f.write(text)
    windir = os.environ.get("SystemRoot") or r"C:\Windows"
    ps = os.path.join(windir, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    if not os.path.isfile(ps):
        ps = "powershell.exe"
    (popen or subprocess.Popen)(
        [ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
         "-File", script],
        close_fds=True, creationflags=_CREATE_NO_WINDOW | _CREATE_NEW_PROCESS_GROUP,
        cwd=os.path.dirname(sdir))
    return script


def finish(sdir: str, exe: str, relaunch_args: list[str] | None, use_helper: bool | None = None) -> str:
    """Dastur yopilayotganda (oxirgi qadam) tayyor yangilanishni qo'llaydi va kerak bo'lsa qayta ochadi.
    relaunch_args=None - qayta ochilmaydi. Qaytaradi: "ok" | "helper" | "installer" | xato matni.
    Windows'da delta/portable fayllarni yordamchi jarayon (dastur yopilgach) almashtiradi.
    Bu yerdan keyin Python modul import qilmasligi kerak: exe almashgan, ichidagi arxiv boshqa."""
    import subprocess
    if use_helper is None:
        use_helper = os.name == "nt"
    result = "ok"
    try:
        data = load_staged(sdir)
        if use_helper and data["mode"] in ("delta", "portable"):
            try:
                spawn_helper(sdir, exe, relaunch_args)
                return "helper"
            except Exception as e:  # noqa: BLE001 - yordamchi ishga tushmasa: o'zimiz urinib ko'ramiz
                result = f"helper: {type(e).__name__}: {e}"
        if data["mode"] == "delta":
            apply_delta(sdir, data["root"])
        elif data["mode"] == "portable":
            apply_portable(sdir, exe)
        else:
            args = [data["file"], "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
            if relaunch_args is not None:
                args.append("/RELAUNCH")
            subprocess.Popen(args, close_fds=True)
            return "installer"
    except Exception as e:  # noqa: BLE001 - eski versiya ishlashda davom etadi
        result = f"{type(e).__name__}: {e}"
    if relaunch_args is not None:
        try:
            subprocess.Popen([exe] + list(relaunch_args), close_fds=True)
        except OSError as e:
            result = f"{type(e).__name__}: {e}"
    return result
