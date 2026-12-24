"""Foydalanuvchi hisobotlari: "Muammo haqida xabar" -> private repo (YuklaPro-reports/user-errors/*.txt).

Token faqat shu repoga (Contents: write) ruxsatli fine-grained token. U kodda yo'q: reliz yig'ilayotganda
GitHub Actions `REPORTS_TOKEN` secret'idan `app/_report_token.py` ni yozadi (gitignore'da). Token bo'lmasa yoki
internet yo'q bo'lsa, hisobot `%APPDATA%\\YuklaPro\\reports_outbox` ga tushadi va keyin yuboriladi.
"""
from __future__ import annotations

import base64
import contextlib
import os
import platform
import re
import secrets
import socket
import time

from .paths import APP_VERSION, data_dir

REPO = "amanbayoff/YuklaPro-reports"
FOLDER = "user-errors"
API = "https://api.github.com/repos/{repo}/contents/{path}"
MAX_TEXT = 5000
MAX_NAME = 60
LOG_TAIL = 200_000
MIN_INTERVAL = 60  # soniya: bir daqiqada bittadan ko'p yuborilmaydi
MAX_IMAGES = 3
MAX_IMAGE_BYTES = 1_000_000
MAX_CONTACT = 80

_last_send = 0.0


def token() -> str:
    env = os.environ.get("YUKLAPRO_REPORT_TOKEN")
    if env is not None:
        return env.strip()
    try:
        from . import _report_token  # type: ignore[attr-defined]
    except ImportError:
        return ""
    raw = getattr(_report_token, "TOKEN", "")
    key = getattr(_report_token, "KEY", "")
    if key:  # oddiy XOR: .exe ichida token ochiq matn ko'rinishida turmasin
        data = base64.b64decode(raw)
        k = key.encode()
        return bytes(b ^ k[i % len(k)] for i, b in enumerate(data)).decode()
    return raw


def encode_token(tok: str, key: str) -> str:
    """tools/make_report_token.py va testlar uchun: token() ning teskarisi."""
    k = key.encode()
    return base64.b64encode(bytes(b ^ k[i % len(k)] for i, b in enumerate(tok.encode()))).decode()


def computer_name() -> str:
    return os.environ.get("COMPUTERNAME") or socket.gethostname() or "PC"


def log_path() -> str:
    return os.path.join(data_dir(), "error.log")


def has_log() -> bool:
    p = log_path()
    return os.path.isfile(p) and os.path.getsize(p) > 0


_SECRET_RES = [
    (re.compile(r"(?i)(authorization|cookie|set-cookie)\s*[:=]\s*\S.*"), r"\1: ***"),
    (re.compile(r"(?i)\b(token|access_token|api[_-]?key|password|passwd|sapisid|__secure-[\w-]+|sid|hsid|ssid)"
                r"\s*[=:]\s*[^\s&;,'\"]+"), r"\1=***"),
    (re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"), "***"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "***@***"),
]


def sanitize(text: str) -> str:
    """Shaxsiy ma'lumotlarni yashirish: foydalanuvchi papkasi nomi, tokenlar, kukilar, e-pochta."""
    users = {os.environ.get("USERNAME", ""), os.environ.get("USER", "")}
    home = os.path.expanduser("~")
    users.add(os.path.basename(home.rstrip("\\/")))
    # C:\Users\Ism\... va /home/ism/... -> ***
    text = re.sub(r"(?i)([A-Z]:[\\/]+(?:Users|Documents and Settings)[\\/]+)[^\\/\s\"']+", r"\1***", text)
    text = re.sub(r"(/(?:home|Users)/)[^/\s\"']+", r"\1***", text)
    for u in users:
        if u and len(u) >= 3 and u.lower() not in ("root", "user", "admin", "users"):
            text = re.sub(re.escape(u), "***", text, flags=re.IGNORECASE)
    for rx, rep in _SECRET_RES:
        text = rx.sub(rep, text)
    return text


def read_log_tail(limit: int = LOG_TAIL) -> str:
    p = log_path()
    try:
        with open(p, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - limit))
            data = f.read()
    except OSError:
        return ""
    text = data.decode("utf-8", "replace")
    if size > limit:  # birinchi chala qatorni tashlaymiz
        text = "…\n" + text.split("\n", 1)[-1]
    return sanitize(text)


def safe_part(s: str, limit: int = 40) -> str:
    s = re.sub(r"[^\w.-]+", "_", s.strip(), flags=re.UNICODE).strip("._")
    return (s or "nomsiz")[:limit]


_PHONE = re.compile(r"^\+?[\d\s()\-]{7,20}$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def valid_contact(s: str) -> bool:
    """Bo'sh (ixtiyoriy) yoki telefon raqami / e-pochta."""
    s = (s or "").strip()
    return not s or bool(_PHONE.match(s) or _EMAIL.match(s))


def build(name: str, text: str, include_log: bool, lang: str = "uz", contact: str = "",
          images: int = 0) -> tuple[str, str]:
    """(fayl yo'li repoda, matn). Fayl nomi har safar yangi: ism bir xil bo'lsa ham ustiga yozilmaydi.
    Rasmlar shu nom bilan: <nom>_1.jpg, <nom>_2.jpg ... (image_paths)."""
    name = (name or "").strip()[:MAX_NAME] or computer_name()
    contact = (contact or "").strip()[:MAX_CONTACT]
    text = (text or "").strip()[:MAX_TEXT]
    pc = computer_name()
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
    fname = f"{stamp}_{safe_part(name)}_{safe_part(pc, 24)}_{secrets.token_hex(3)}.txt"
    lines = [
        f"Ism: {name}",
        f"Kompyuter: {pc}",
        f"Vaqt: {time.strftime('%Y-%m-%d %H:%M:%S %z')}",
        f"Versiya: YuklaPro {APP_VERSION}",
        f"Tizim: {platform.platform()}",
        f"Til: {lang}",
    ]
    if contact:
        lines.append(f"Aloqa: {contact}")
    lines += [
        "",
        "=== Muammo ===",
        text or "(matn yozilmagan)",
    ]
    if images:
        base = fname[:-4]
        lines += ["", "=== Rasmlar ==="] + [f"{base}_{i}.jpg" for i in range(1, images + 1)]
    if include_log:
        lines += ["", "=== error.log (oxiri) ===", read_log_tail() or "(log bo'sh)"]
    return f"{FOLDER}/{fname}", "\n".join(lines) + "\n"


def image_paths(path: str, n: int) -> list[str]:
    base = path[:-4]
    return [f"{base}_{i}.jpg" for i in range(1, n + 1)]


def can_send_now() -> int:
    """0 - yuborish mumkin, aks holda necha soniya kutish kerak."""
    left = MIN_INTERVAL - (time.time() - _last_send)
    return max(0, int(left + 0.999)) if _last_send else 0


def outbox_dir() -> str:
    p = os.path.join(data_dir(), "reports_outbox")
    os.makedirs(p, exist_ok=True)
    return p


def _save_outbox(path: str, body: str, images: list[bytes] = ()) -> None:
    """Rasmlar avval (keyin .txt): flush .txt ni ko'rganda rasmlari allaqachon joyida bo'ladi."""
    d = outbox_dir()
    for ip, data in zip(image_paths(path, len(images)), images):
        with open(os.path.join(d, ip.rsplit("/", 1)[-1]), "wb") as f:
            f.write(data)
    fn = os.path.join(d, path.rsplit("/", 1)[-1])
    with open(fn, "w", encoding="utf-8") as f:
        f.write(body)


def _upload(path: str, body: str | bytes, tok: str, timeout: float = 20) -> None:
    import requests
    url = API.format(repo=REPO, path=path)
    raw = body if isinstance(body, bytes) else body.encode("utf-8")
    r = requests.put(url, timeout=timeout, headers={
        "Authorization": f"Bearer {tok}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "YuklaPro",
    }, json={"message": "Hisobot: " + path.rsplit("/", 1)[-1],
             "content": base64.b64encode(raw).decode()})
    if r.status_code == 422 and "sha" in r.text:  # shu nomli fayl allaqachon bor - avval yuborilgan
        return
    if r.status_code not in (200, 201):
        raise RuntimeError(f"GitHub {r.status_code}: {r.text[:200]}")


def send(name: str, text: str, include_log: bool, lang: str = "uz", contact: str = "",
         images: list[bytes] = ()) -> str:
    """Yuboradi. Natija: 'sent' yoki 'queued' (token yo'q / tarmoq xatosi - keyin yuboriladi).
    images - tayyor JPEG baytlari (prepare_image), MAX_IMAGES tagacha."""
    global _last_send
    images = list(images)[:MAX_IMAGES]
    path, body = build(name, text, include_log, lang, contact, len(images))
    _last_send = time.time()
    unsaved = None
    try:
        _save_outbox(path, body, images)       # avval diskka: yuborilayotganda dastur yopilsa ham hisobot yo'qolmaydi
    except OSError as e:
        unsaved = e
    tok = token()
    if tok:
        try:
            for ip, data in zip(image_paths(path, len(images)), images):   # avval rasmlar, keyin matn
                _upload(ip, data, tok)
            _upload(path, body, tok)
        except Exception:  # noqa: BLE001 - tarmoq yoki GitHub: keyinroq qayta urinamiz
            pass
        else:
            for p in (*image_paths(path, len(images)), path):
                with contextlib.suppress(OSError):
                    os.remove(os.path.join(outbox_dir(), p.rsplit("/", 1)[-1]))
            flush_outbox()
            return "sent"
    if unsaved is not None:
        raise unsaved
    return "queued"


def pending() -> int:
    d = os.path.join(data_dir(), "reports_outbox")
    return len([f for f in os.listdir(d) if f.endswith(".txt")]) if os.path.isdir(d) else 0


def flush_outbox() -> int:
    """Navbatdagi hisobotlarni yuboradi (ochilishda va har muvaffaqiyatli yuborishdan keyin). Nechtasi ketdi."""
    tok = token()
    if not tok or not pending():
        return 0
    d = outbox_dir()
    sent = 0
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".txt"):
            continue
        full = os.path.join(d, fn)
        imgs = sorted(x for x in os.listdir(d) if x.startswith(fn[:-4] + "_") and x.endswith(".jpg"))
        try:
            for im in imgs:
                with open(os.path.join(d, im), "rb") as f:
                    _upload(f"{FOLDER}/{im}", f.read(), tok)
            with open(full, encoding="utf-8") as f:
                body = f.read()
            _upload(f"{FOLDER}/{fn}", body, tok)
        except Exception:  # noqa: BLE001
            break
        for x in imgs + [fn]:
            try:
                os.remove(os.path.join(d, x))
            except OSError:
                pass
        sent += 1
    return sent
