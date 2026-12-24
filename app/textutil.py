"""Matn bilan ishlash: transliteratsiya, nom normallashtirish, versiya aniqlash, fayl nomi."""
from __future__ import annotations

import re
import unicodedata

# ---------------------------------------------------------------- translit
_CYR2LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "ғ": "g'", "д": "d", "е": "e", "ё": "yo",
    "ж": "j", "з": "z", "и": "i", "й": "y", "к": "k", "қ": "q", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ў": "o'",
    "ф": "f", "х": "x", "ҳ": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "'",
    "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    # qozoqcha
    "ә": "a", "ө": "o", "ү": "u", "ұ": "u", "і": "i", "ң": "ng", "һ": "h",
}
_VOWELS = set("аеёиоуўэюяыәөүұі")


def cyr_to_lat(text: str) -> str:
    out = []
    prev = ""
    for ch in text:
        low = ch.lower()
        if low in _CYR2LAT:
            rep = _CYR2LAT[low]
            # "е" so'z boshida yoki unlidan keyin -> "ye"
            if low == "е" and (not prev or not prev.isalpha() or prev.lower() in _VOWELS):
                rep = "ye"
            if ch.isupper() and rep:
                rep = rep[0].upper() + rep[1:]
            out.append(rep)
        else:
            out.append(ch)
        prev = ch
    return "".join(out)


_LAT2CYR = [
    ("o'", "ў"), ("g'", "ғ"), ("sh", "ш"), ("ch", "ч"), ("yo", "ё"), ("yu", "ю"),
    ("ya", "я"), ("ye", "е"), ("ng", "нг"),
    ("a", "а"), ("b", "б"), ("d", "д"), ("e", "е"), ("f", "ф"), ("g", "г"), ("h", "ҳ"),
    ("i", "и"), ("j", "ж"), ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"), ("o", "о"),
    ("p", "п"), ("q", "қ"), ("r", "р"), ("s", "с"), ("t", "т"), ("u", "у"), ("v", "в"),
    ("x", "х"), ("y", "й"), ("z", "з"), ("c", "к"), ("w", "в"),
]


def lat_to_cyr(text: str) -> str:
    s = unify_apostrophes(text)
    out = []
    i = 0
    while i < len(s):
        for lat, cyr in _LAT2CYR:
            chunk = s[i:i + len(lat)]
            if chunk.lower() == lat:
                out.append(cyr.upper() if chunk[0].isupper() else cyr)
                i += len(lat)
                break
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def has_cyrillic(text: str) -> bool:
    return any("Ѐ" <= ch <= "ӿ" for ch in text)


def has_latin(text: str) -> bool:
    return any("a" <= ch.lower() <= "z" for ch in text)


def unify_apostrophes(text: str) -> str:
    return re.sub(r"[‘’ʻʼ`´′]", "'", text)


# ---------------------------------------------------------------- title cleaning
_JUNK = [
    r"official\s*(music\s*)?(video|audio|clip|visuali[sz]er|lyric\s*video)?", r"music\s*video",
    r"lyric(s)?(\s*video)?", r"audio", r"video", r"visuali[sz]er", r"mood\s*video",
    r"klip", r"clip", r"videoklip", r"videoclip", r"премьера(\s*клипа|\s*трека|\s*песни)?",
    r"клип", r"текст(\s*песни)?", r"аудио", r"видео", r"official", r"hd", r"hq", r"4k",
    r"full\s*hd", r"1080p", r"720p", r"new", r"yangi", r"премьера\s*\d{4}", r"\d{4}",
    r"prod\.?\s*(by)?\s*.*", r"муз\.?\s*.*", r"sl\.?\s*.*", r"official\s*m/?v", r"m/?v",
    r"uzbek\s*music", r"o'zbek\s*musiqa", r"music", r"ost", r"shorts", r"tiktok",
    r"премьера\s*клипа\s*\d{4}", r"official\s*video\s*\d{4}", r"video\s*\d{4}", r"\d{4}\s*video",
]
_JUNK_RE = re.compile(r"^\s*(?:" + "|".join(_JUNK) + r")(?:\s*[,/&+|-]\s*(?:" + "|".join(_JUNK) + r"))*\s*$", re.I)

# versiya kalit so'zlari -> belgi
_VERSIONS = [
    ("REMIX", r"remix|rmx|ремикс|bootleg|mashup|мэшап|club\s*mix|vip\s*mix|flip"),
    ("SLOWED", r"slowed|reverb|sped\s*up|speed\s*up|nightcore|8d|bass\s*boost(ed)?"),
    ("LIVE", r"live|jonli|концерт(е)?|konsert|concert|живое|жив(ой|ая)\s*звук|unplugged"),
    ("ACOUSTIC", r"acoustic|akustik|акустика|акустическ"),
    ("COVER", r"cover|кавер"),
    ("INSTR", r"instrumental|minus|минус|karaoke|караоке|backing"),
]
_VERSION_RES = [(lbl, re.compile(r"(?<![\w])(?:" + pat + r")(?![\w])", re.I)) for lbl, pat in _VERSIONS]

_FEAT_RE = re.compile(r"\s*[\(\[]?\s*(?:feat\.?|ft\.?|featuring|при\s*уч\.?)\s+[^\)\]]*[\)\]]?", re.I)
_BRACKET_RE = re.compile(r"[\(\[\{【「](.*?)[\)\]\}】」]")
_TRAIL_SEP_RE = re.compile(r"\s+[|│/]\s+(.*)$")
_HASHTAG_RE = re.compile(r"\s*#\S+")
_EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF☀-➿️]")


def detect_version(text: str) -> str | None:
    for label, rx in _VERSION_RES:
        if rx.search(text):
            return label
    return None


def _norm_simple(text: str) -> str:
    s = unify_apostrophes(cyr_to_lat(text)).lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.replace("&", " and ").replace("'", "")
    s = re.sub(r"[\W_]+", " ", s)      # boshqa alifbolar (봄날) qoladi: aks holda hammasi bir xil kalit bo'lardi
    return re.sub(r"\s+", " ", s).strip()


def strip_artist_prefix(title: str, artists: list[str]) -> str:
    """"Artist - Qo'shiq" -> "Qo'shiq" (chap qism artistga mos kelsa)."""
    m = re.match(r"^(.*?)\s+[-–—|]\s+(.+)$", title)
    if not m:
        return title
    left, right = m.group(1), m.group(2)
    left_n = _norm_simple(left)
    if not left_n:
        return title
    for a in artists:
        an = _norm_simple(a)
        if an and (an == left_n or an in left_n or left_n in an):
            return right
    # Artistni bilmasak ham "X ft Y - Title" ko'rinishi bo'lsa
    if re.search(r"\b(ft|feat|x|&)\b", left, re.I) and artists:
        first = _norm_simple(artists[0])
        if first and first.split()[0] in left_n.split():
            return right
    return title


def clean_title(title: str, artists: list[str] | None = None) -> tuple[str, str | None, str]:
    """Qaytaradi: (toza nom, versiya belgisi yoki None, versiya matni).

    Masalan: "Xamdam Sobirov - PESHTA (Official Video)" -> ("PESHTA", None, "")
             "Peshta (DJ Remix) [Lyrics]" -> ("Peshta", "REMIX", "dj remix")
    """
    artists = artists or []
    s = unify_apostrophes(title or "").strip()
    s = _EMOJI_RE.sub("", s)
    s = _HASHTAG_RE.sub("", s)
    version_label = None
    version_text = ""

    def _bracket(m: re.Match) -> str:
        nonlocal version_label, version_text
        inner = m.group(1).strip()
        if not inner:
            return " "
        lbl = detect_version(inner)
        if lbl:
            version_label = version_label or lbl
            version_text = (version_text + " " + inner).strip()
            return " "
        if _JUNK_RE.match(inner) or re.match(r"^(feat\.?|ft\.?|featuring)\s", inner, re.I):
            return " "
        return " (" + inner + ") "

    s = _BRACKET_RE.sub(_bracket, s)
    s = strip_artist_prefix(s.strip(), artists)
    # "Title | Official Video" / "Title / Премьера клипа"
    m = _TRAIL_SEP_RE.search(s)
    if m:
        tail = m.group(1)
        lbl = detect_version(tail)
        if lbl:
            version_label = version_label or lbl
            version_text = (version_text + " " + tail).strip()
        s = s[: m.start()]
    # "Title - Remix" / "Title - Official Video"
    m = re.search(r"\s+[-–—]\s+([^-–—]+)$", s)
    if m:
        tail = m.group(1).strip()
        lbl = detect_version(tail)
        if lbl:
            version_label = version_label or lbl
            version_text = (version_text + " " + tail).strip()
            s = s[: m.start()]
        elif _JUNK_RE.match(tail):
            s = s[: m.start()]
    # Qavssiz oxiridagi keraksiz so'zlar: "Title official video"
    s = re.sub(r"\s+(official\s*(music\s*)?(video|audio)|lyrics?|mood\s*video|klip|clip|премьера\s*клипа)\s*$", "", s, flags=re.I)
    s = _FEAT_RE.sub(" ", s)
    s = re.sub(r"\(\s*\)", " ", s)
    s = re.sub(r"(?<=\S)\s+(19|20)\d{2}\s*$", "", s.strip())  # oxiridagi yil: "Song 2024"
    s = re.sub(r"\s+", " ", s).strip(" -–—|,.")
    if not s:
        s = (title or "").strip()
    return s, version_label, version_text


def track_key(title: str, artist: str = "", artists: list[str] | None = None) -> str:
    """Dublikatlarni aniqlash kaliti: registr, alifbo, qo'shimchalarsiz."""
    clean, label, vtext = clean_title(title, artists or ([artist] if artist else []))
    key = _norm_simple(clean) or clean      # "!!!" kabi nom
    key = _norm_simple(artist) + "|" + key
    if label:
        key += "|" + label.lower() + ":" + _norm_simple(vtext)
    return key


# ---------------------------------------------------------------- filenames
_BAD_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def sanitize_filename(name: str, max_len: int = 100, translit: bool = False) -> str:
    s = unify_apostrophes(name or "")
    if translit:
        s = cyr_to_lat(s)
        s = unicodedata.normalize("NFKD", s)
        s = "".join(ch for ch in s if ord(ch) < 128)
    s = _EMOJI_RE.sub("", s)
    s = _BAD_CHARS.sub("", s)
    s = re.sub(r"\s+", " ", s).strip().rstrip(". ")
    if not s:
        s = "track"
    if len(s) > max_len:
        s = s[:max_len].rstrip(". -")
    if s.split(".")[0].upper() in _RESERVED:
        s = "_" + s
    return s


def make_filename(artist: str, title: str, number: int | None = None, width: int = 2,
                  max_len: int = 100, translit: bool = False, ext: str = ".mp3") -> str:
    base = f"{artist} - {title}" if artist else title
    if number is not None:
        base = f"{number:0{width}d} - {base}"
    return sanitize_filename(base, max_len=max_len, translit=translit) + ext
