"""1.6.2: versiyali error.log, yangilanish qo'llanmasa "Qayta urinish", "Nima yangi" (CHANGELOG uz/ru),
hisobotga rasm va aloqa, yon panel surish, aylanuvchi belgi."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import changelog, report, selfupdate  # noqa: E402
from app.paths import APP_VERSION  # noqa: E402


@pytest.fixture
def appdata(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("COMPUTERNAME", "TEST-PC")
    monkeypatch.setenv("YUKLAPRO_REPORT_TOKEN", "")
    monkeypatch.setattr(report, "_last_send", 0.0)
    return tmp_path


# ---------------------------------------------------------------- error.log
def test_log_lines_have_version(appdata):
    from app import paths
    paths.log_session_start()
    paths.append_log("player failed: x")
    with open(os.path.join(appdata, "YuklaPro", "error.log"), encoding="utf-8") as f:
        lines = f.read().splitlines()
    assert f"[{APP_VERSION}] ===== YuklaPro {APP_VERSION} ishga tushdi" in lines[0]
    assert lines[1].endswith(f"[{APP_VERSION}] player failed: x")


# ---------------------------------------------------------------- yangilanish
def test_helper_waits_others_and_writes_marker():
    s = selfupdate.helper_script(1, [("a", "b")], [], "C:\\st", "C:\\Y\\YuklaPro.exe", None, "log",
                                 fail_marker="C:\\m.txt", wait_others=60)
    assert "AddSeconds(60)" in s and "Get-Process" in s and "StartsWith" in s
    assert "$fail = 'C:\\m.txt'" in s and "Set-Content -LiteralPath $fail" in s
    assert "Remove-Item -LiteralPath $fail" in s


def test_read_failed_and_apply_failed_state(appdata):
    from ui.app_update import APPLY_FAILED, IDLE, AppUpdate
    assert selfupdate.read_failed() is None
    sdir = appdata / "staged"
    sdir.mkdir()
    os.makedirs(os.path.dirname(selfupdate.failed_marker_path()), exist_ok=True)
    with open(selfupdate.failed_marker_path(), "w", encoding="utf-8") as f:
        f.write(f"{sdir}\nfile in use\n")
    assert selfupdate.read_failed() == (str(sdir), "file in use")

    class S(dict):
        def get(self, k, d=None):
            return super().get(k, d)

        def set(self, k, v):
            self[k] = v
    u = AppUpdate(S(), supported=True)
    assert u.state == APPLY_FAILED and u.staged == str(sdir)
    u.check()
    assert u.state == APPLY_FAILED           # qayta tekshirmaydi: tayyor fayllar bor
    selfupdate.clear_failed()
    assert AppUpdate(S(), supported=True).state == IDLE
    # papka yo'qolgan bo'lsa belgi o'chiriladi
    with open(selfupdate.failed_marker_path(), "w", encoding="utf-8") as f:
        f.write(str(appdata / "yoq") + "\nx\n")
    assert selfupdate.read_failed() is None and not os.path.exists(selfupdate.failed_marker_path())


# ---------------------------------------------------------------- CHANGELOG
def test_changelog_parse_between_and_ru():
    text = ("# Tarix\n\n## 1.6.2 — 2026-12-08\n### Yangi\n- Bir\n  davomi\n- Ikki\n\n"
            "## 1.6.1 — 2026-12-07\n- Uch\n\n## 1.5.0\n- To'rt\n")
    e = changelog.parse(text)
    assert [x["version"] for x in e] == ["1.6.2", "1.6.1", "1.5.0"]
    assert e[0]["date"] == "2026-12-08" and e[0]["sections"][0] == ("Yangi", ["Bir davomi", "Ikki"])
    assert [x["version"] for x in changelog.between(e, "1.5.0", "1.6.2")] == ["1.6.2", "1.6.1"]
    assert changelog.between(e, "1.6.2", "1.6.2") == []
    html = changelog.to_html(e[:1])
    assert "<h2>YuklaPro 1.6.2" in html and "<li>Bir davomi</li>" in html


def test_changelog_files_have_current_version():
    for lang in ("uz", "ru"):
        assert os.path.isfile(changelog.path(lang)), lang
        entries = changelog.load(lang)
        assert entries and entries[0]["version"] == APP_VERSION, lang
    # ruscha haqiqatan ruscha
    ru = changelog.load("ru")[0]
    assert any("а" <= ch <= "я" for sec in ru["sections"] for i in sec[1] for ch in i.lower())


def test_whats_new_entries():
    from ui.whats_new import entries_to_show
    assert [e["version"] for e in entries_to_show("", APP_VERSION, "uz")] == [APP_VERSION]
    many = entries_to_show("1.5.0", APP_VERSION, "uz")
    assert many[0]["version"] == APP_VERSION and len(many) >= 3
    assert entries_to_show(APP_VERSION, APP_VERSION, "uz") == []


# ---------------------------------------------------------------- hisobot: aloqa, rasmlar
def test_valid_contact():
    for ok in ("", "+998 90 123-45-67", "a.b@mail.uz", "(90) 1234567"):
        assert report.valid_contact(ok), ok
    for bad in ("salom", "123", "a@b", "x" * 30):
        assert not report.valid_contact(bad), bad


def test_report_with_contact_and_images_goes_to_outbox(appdata, monkeypatch):
    assert report.send("Ali", "matn", False, "uz", "+998901234567", [b"\xff\xd8a", b"\xff\xd8b"]) == "queued"
    d = report.outbox_dir()
    files = sorted(os.listdir(d))
    txt = [f for f in files if f.endswith(".txt")]
    assert len(txt) == 1 and len([f for f in files if f.endswith(".jpg")]) == 2
    body = open(os.path.join(d, txt[0]), encoding="utf-8").read()
    assert "Aloqa: +998901234567" in body and "=== Rasmlar ===" in body and txt[0][:-4] + "_2.jpg" in body
    # token paydo bo'ldi: avval rasmlar, keyin matn yuboriladi va navbat bo'shaydi
    sent = []
    monkeypatch.setenv("YUKLAPRO_REPORT_TOKEN", "t")
    monkeypatch.setattr(report, "_upload", lambda p, b, tok, timeout=20: sent.append((p, type(b))))
    assert report.flush_outbox() == 1 and not os.listdir(d)
    assert [p.rsplit(".", 1)[-1] for p, _ in sent] == ["jpg", "jpg", "txt"] and sent[0][1] is bytes


# ---------------------------------------------------------------- vidjetlar (alohida jarayon)
def test_widgets_in_subprocess(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", APPDATA=str(tmp_path),
               LOCALAPPDATA=str(tmp_path))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--noconftest",
                        os.path.join(ROOT, "tests", "widgets_162.py")], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
    assert " passed" in r.stdout
