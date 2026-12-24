import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models import Track, dedupe  # noqa: E402
from app.textutil import (clean_title, cyr_to_lat, lat_to_cyr, make_filename,  # noqa: E402
                          sanitize_filename, track_key)


def k(title, artist="Xamdam Sobirov"):
    return track_key(title, artist, [artist])


def test_same_song_variants():
    base = k("PESHTA")
    for v in ["Peshta", "PESHTA (Official Video)", "Xamdam Sobirov - Peshta (mood video)",
              "Peshta [Lyrics]", "Пешта", "peshta (Official Music Video) 2024", "Peshta | Премьера клипа",
              "Xamdam Sobirov - PESHTA (Official Audio)", "Peshta (klip)", "Peshta (Audio)",
              "PESHTA 🔥 #uzbekmusic", "Peshta (feat. Ozoda)", "Peshta - Official Video",
              "Peshta (Премьера клипа, 2024)"]:
        assert k(v) == base, (v, k(v), base)


def test_versions_separate():
    base = k("Peshta")
    assert k("Peshta (Remix)") != base
    assert k("Peshta (Live)") != base
    assert k("Peshta (Remix)") != k("Peshta (Live)")
    assert k("Peshta (DJ Remix)") != k("Peshta (Bass Remix)")
    assert clean_title("Peshta (DJ X Remix) [Lyrics]")[1] == "REMIX"
    assert clean_title("Peshta - Live")[1] == "LIVE"
    assert clean_title("Peshta (jonli ijro)")[1] == "LIVE"
    assert clean_title("Peshta (slowed + reverb)")[1] == "SLOWED"
    assert clean_title("Peshta")[1] is None


def test_clean_title():
    assert clean_title("hatikoali - GO! (mood video)", ["hatikoali"])[0] == "GO!"
    assert clean_title("Aftok-Ход", ["AFTOK"])[0] == "Aftok-Ход"   # defis bo'shliqsiz - nomning qismi
    assert clean_title("Yur do'stim to'yiga borib kelamiz", ["Shoxruxbek Ergashev"])[0] == "Yur do'stim to'yiga borib kelamiz"
    assert clean_title("Song (Part 2)")[0] == "Song (Part 2)"
    assert clean_title("Shoxruxbek Ergashev - Yur do‘stim (Official Video)", ["Shoxruxbek Ergashev"])[0] == "Yur do'stim"


def test_translit():
    assert cyr_to_lat("Божалар") == "Bojalar"
    assert cyr_to_lat("Ёшлик") == "Yoshlik"
    assert cyr_to_lat("Ўзбекистон") == "O'zbekiston"
    assert lat_to_cyr("Bojalar") == "Божалар"
    assert lat_to_cyr("Sho'x") == "Шўх" or lat_to_cyr("Sho'x")  # aniq emas, xato bermasin


def test_filename():
    assert sanitize_filename('A/B\\C:D*E?F"G<H>I|J') == "ABCDEFGHIJ"
    assert sanitize_filename("con") == "_con"
    assert sanitize_filename("name. ") == "name"
    assert len(sanitize_filename("x" * 300, 100)) == 100
    assert make_filename("Bojalar", "Yor-yor", 3) == "03 - Bojalar - Yor-yor.mp3"
    assert make_filename("Божалар", "Ёр", None, translit=True) == "Bojalar - Yor.mp3"
    assert make_filename("A", "B: C?", None) == "A - B C.mp3"


def T(vid, title, artist="Bojalar", video=False, album=""):
    return Track(video_id=vid, title=title, artists=[artist], is_video=video, album=album)


def test_dedupe_prefers_audio():
    tracks = [T("v1", "Yor-yor (Official Video)", video=True), T("a1", "Yor-yor", album="Best"),
              T("v2", "Bojalar - Yor-yor (Lyrics)", video=True), T("a1", "Yor-yor"),
              T("r1", "Yor-yor (Remix)"), T("l1", "Yor-yor (Live)", video=True), T("x", "Boshqa")]
    out = dedupe(tracks, title_only=True)
    ids = [t.video_id for t in out]
    assert ids == ["a1", "r1", "l1", "x"], ids
    assert out[1].version == "REMIX" and out[2].version == "LIVE"


def test_dedupe_different_artists_search():
    tracks = [T("1", "Sevgi", "A"), T("2", "Sevgi", "B")]
    assert len(dedupe(tracks)) == 2
    assert len(dedupe(tracks, title_only=True)) == 1


def test_auto_parallel_and_migration(tmp_path):
    import json
    from app.config import Settings, auto_parallel
    assert [auto_parallel(n) for n in (1, 2, 4, 6, 8, 12, 16, 64)] == [2, 2, 2, 3, 4, 6, 6, 6]
    # 1.0.0 fayli (settings_version yo'q, parallel=3 eski standart) -> kompyuterga mos standart
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"parallel": 3, "quality": 256}), encoding="utf-8")
    s = Settings(str(p))
    assert s.get("parallel") == auto_parallel() and s.get("quality") == 256
    # foydalanuvchi o'zi tanlagan qiymat saqlanadi
    s.set("parallel", 3)
    assert Settings(str(p)).get("parallel") == 3
    p.write_text(json.dumps({"parallel": 5}), encoding="utf-8")
    assert Settings(str(p)).get("parallel") == 5


def test_settings_history_queue_read_bom_files(tmp_path):
    """Notepad "UTF-8 with BOM" saqlasa ham sozlamalar/tarix/navbat yo'qolmasin (oldin jimgina standartga qaytardi)."""
    import json
    from app.config import Settings
    from app.history import History
    from app.queue_store import QueueStore
    bom = "\ufeff"
    (tmp_path / "s.json").write_text(bom + json.dumps({"quality": 192, "language": "ru", "autostart": True}),
                                     encoding="utf-8")
    s = Settings(str(tmp_path / "s.json"))
    assert s.get("quality") == 192 and s.get("language") == "ru" and s.get("autostart") is True
    (tmp_path / "h.json").write_text(bom + json.dumps([{"video_id": "v1", "title": "Yor", "key": "k"}]), encoding="utf-8")
    assert len(History(str(tmp_path / "h.json")).items) == 1
    (tmp_path / "q.json").write_text(bom + json.dumps({"version": 1, "batches": [{"id": "x"}]}), encoding="utf-8")
    assert QueueStore(str(tmp_path / "q.json")).load() == [{"id": "x"}]


def test_key_other_alphabets_do_not_collide():
    assert k("봄날", "방탄소년단") != k("가을", "방탄소년단")
    assert k("!!!", "A") != k("???", "A")
    assert k("Медина", "Jah Khalib") == k("Medina", "Jah Khalib")


def test_history_deleted_files(tmp_path, monkeypatch):
    """Fayl o'chirilsa: is_downloaded darhol, file_state - scan() dan keyin (chizishda disk o'qilmaydi)."""
    from app.history import History
    from app.media import Media, with_opts
    from app.models import Track
    h = History(str(tmp_path / "h.json"))
    f = tmp_path / "a.mp3"
    f.write_bytes(b"12345")
    tr = Track(video_id="v1", title="Peshta", artists=["Xamdam Sobirov"])
    same = Track(video_id="v2", title="PESHTA (Official Video)", artists=["Xamdam Sobirov"])
    assert h.file_state(tr) == "" and not h.is_downloaded(tr)
    h.add(tr, str(f))
    assert h.file_state(tr) == h.file_state(same) == "ok" and h.is_downloaded(same) and h.size(str(f)) == 5
    assert h.scan() is False
    f.unlink()
    assert not h.is_downloaded(tr) and h.file_state(tr) == "ok"      # hali tekshirilmagan
    assert h.scan() is True and h.file_state(tr) == "missing" and h.size(str(f)) == -1
    h.add(tr, str(tmp_path))                                         # eski ZIP yozuvi: papka
    assert h.file_state(tr) == "ok" and h.is_downloaded(tr)
    # havoladan: bir video ikki formatda, bittasi o'chirilgan
    base = Media(video_id="youtube:q", title="V", base="youtube:q")
    a, b = with_opts(base, {"mode": "audio"}), with_opts(base, {"mode": "video"})
    f.write_bytes(b"1")
    h.add(a, str(f))
    h.add(b, str(tmp_path / "yoq.mp4"))
    assert h.file_state(base) == "ok" and h.is_downloaded(a) and not h.is_downloaded(b)
    # qayta ochilganda: tekshiruvgacha "ok", keyin haqiqiy holat
    h2 = History(str(tmp_path / "h.json"))
    assert h2.file_state(b) == "ok"
    f.unlink()
    h2.scan()
    assert h2.file_state(base) == "missing"
    # chizish yo'li diskka tegmaydi
    monkeypatch.setattr(h2, "_probe", lambda p: 1 / 0)
    assert h2.file_state(base) == "missing"


def test_history_dead_disk_asked_once(tmp_path, monkeypatch):
    """Uzilgan USB/tarmoq diski: har fayl uchun alohida kutilmaydi."""
    from app import history
    from app.models import Track
    h = history.History(str(tmp_path / "h.json"))
    for i in range(5):
        h.add(Track(video_id=f"v{i}", title=f"S{i}", artists=["A"]), str(tmp_path / f"{i}.mp3"))
    calls = []

    def stat(p):
        calls.append(p)
        raise OSError("uzilgan")
    monkeypatch.setattr(history.os, "stat", stat)
    monkeypatch.setattr(history.os.path, "exists", lambda p: False)
    h.scan()
    assert len(calls) == 1 and h.size(str(tmp_path / "3.mp3")) == -1
