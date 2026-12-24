"""Sozlamalar -> Tozalash: nima o'chadi, nima qoladi."""
import os
import tempfile

import pytest

from app import cleanup
from app.paths import APP_VERSION


def _file(path, n=1000):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"x" * n)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    tmp = tmp_path / "temp"
    tmp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp))
    loc = tmp_path / "local" / "YuklaPro"
    _file(str(loc / "cache" / "img" / "a.bin"), 3000)
    _file(str(loc / "cache" / "work" / "x" / "t.webm"), 2000)
    _file(str(loc / "cache" / "qss_down_dark.png"), 10)
    _file(str(loc / "cache" / "cookies" / "1.txt"), 10)
    _file(str(loc / "web-cache" / "Cache" / "data_1"), 800)
    _file(str(loc / "web" / "Cookies"), 60)                 # "Tozalash" bu ikkisiga tegmaydi
    _file(str(loc / "partial" / "keepme" / "a.part"), 500)
    _file(str(loc / "partial" / "orphan" / "a.part"), 700)
    _file(str(loc / "update" / "1.0.0" / "f.bin"), 400)
    _file(str(loc / "update" / "apply-update.ps1"), 100)
    newer = ".".join(str(int(p) + (1 if i == 0 else 0)) for i, p in enumerate(APP_VERSION.split(".")))
    _file(str(loc / "update" / newer / "f.bin"), 400)
    _file(str(tmp / "yp_ff_abc" / "cookies.sqlite"), 300)
    _file(str(tmp / "_MEI123" / "ytmusicapi" / "x"), 900)
    os.makedirs(tmp / "_MEI123" / "yt_dlp_ejs")
    _file(str(tmp / "_MEI999" / "other.dll"), 900)          # boshqa dasturniki
    _file(str(tmp / "unrelated" / "f"), 50)
    return loc, tmp, newer


def test_scan_sizes_and_exclusions(env):
    loc, tmp, newer = env
    spots = {s.key: s for s in cleanup.scan({"keepme"})}
    assert list(spots) == list(cleanup.KEYS)
    assert spots["cache"].size == 5000            # qss_ va cookies hisobga kirmaydi
    assert spots["partial"].size == 700           # navbatdagi element saqlanadi
    assert spots["update"].size == 500            # kelgusi versiya saqlanadi
    assert spots["temp"].size == 1200             # yp_ff_ + bizning _MEI
    assert spots["cache"].path == str(loc / "cache")


def test_busy_keeps_work(env):
    spots = {s.key: s for s in cleanup.scan(set(), busy=True)}
    assert spots["cache"].size == 3000


def test_clean_removes_only_junk(env):
    loc, tmp, newer = env
    spots = {s.key: s for s in cleanup.scan({"keepme"})}
    freed = sum(cleanup.clean(s) for s in spots.values())
    assert freed == 5000 + 700 + 500 + 1200
    assert os.path.isfile(loc / "cache" / "qss_down_dark.png")
    assert os.path.isfile(loc / "cache" / "cookies" / "1.txt")
    assert os.path.isfile(loc / "partial" / "keepme" / "a.part") and os.path.isfile(loc / "web" / "Cookies")
    assert not os.path.exists(loc / "partial" / "orphan")
    assert os.path.isfile(loc / "update" / newer / "f.bin")
    assert not os.path.exists(loc / "update" / "1.0.0")
    assert not os.path.exists(tmp / "yp_ff_abc") and not os.path.exists(tmp / "_MEI123")
    assert os.path.isfile(tmp / "_MEI999" / "other.dll") and os.path.isfile(tmp / "unrelated" / "f")
    assert sum(s.size for s in cleanup.scan({"keepme"})) == 0
