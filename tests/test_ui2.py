"""UI-2 vidjet testlari (tests/widgets_ui2.py) alohida jarayonda: boshqa test fayllari QCoreApplication yaratadi."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_widgets_ui2_in_subprocess(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", APPDATA=str(tmp_path),
               LOCALAPPDATA=str(tmp_path))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--noconftest",
                        os.path.join(ROOT, "tests", "widgets_ui2.py")], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
    assert " passed" in r.stdout


def test_scale_compute_and_clamp():
    import sys
    sys.path.insert(0, ROOT)
    from ui import scale
    assert scale.compute(1280, 800) == 1.0
    assert scale.compute(800, 550) == scale.MIN_SCALE            # eng kichik masshtabdan pastga tushmaydi
    assert scale.compute(5000, 3000) == scale.MAX_SCALE
    assert scale.compute(1920, 1080) == 1.35                      # balandlik bo'yicha (kichigi)
    assert scale.compute(1300, 810) == 1.0                        # qadam bilan: mayda o'zgarishda qayta chizilmaydi
    old = scale.factor()
    try:
        assert scale.set_factor(1.5) and scale.px(10) == 15 and not scale.set_factor(1.5)
    finally:
        scale.set_factor(old)


def _contrast(a: str, b: str) -> float:
    def lum(h):
        v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_theme_contrast_wcag_aa():
    from ui.theme import DARK, LIGHT
    assert round(_contrast("#000000", "#ffffff"), 1) == 21.0 and set(DARK) == set(LIGHT)
    low = [(c["name"], fg, bg) for c in (DARK, LIGHT)
           for fg in ("text", "text2", "text3", "accent", "ok", "warn", "err")
           for bg in ("bg", "surface", "surface2", "surface3", "accent_soft") if _contrast(c[fg], c[bg]) < 4.5]
    low += [(c["name"], "accent_fg", bg) for c in (DARK, LIGHT)
            for bg in ("accent", "accent_hover", "accent_press") if _contrast(c["accent_fg"], c[bg]) < 4.5]
    assert not low


def test_views_text_is_translated():
    from app.i18n import t
    from ui.track_list import views_text
    for v in ("470M", "470M plays", "470M views"):
        assert views_text(v) == f"470M {t('views')}"
    assert views_text("1,234 views") == f"1,234 {t('views')}"
    assert views_text("12 mln ko'rish") == "12 mln ko'rish"


def test_row_title_drops_repeated_artist():
    from app.models import Track
    from ui.track_list import row_title

    def title(name, *artists):
        return row_title(Track(video_id="a", title=name, artists=list(artists)))
    assert title("Қайрат Нұртас - Ауырмайды жүрек", "Қайрат Нұртас") == "Ауырмайды жүрек"
    assert title("BOJALAR — Yor-yor", "Bojalar", "Shahzoda") == "Yor-yor"          # asosiy ijrochi, tire boshqacha
    assert title("Yor-yor", "Bojalar") == "Yor-yor"
    assert title("Bojalar", "Bojalar") == "Bojalar"                                  # nomi ijrochiniki bilan bir xil
    assert title("Bojalar - ", "Bojalar") == "Bojalar -"                            # bo'sh nom chiqmasin
    assert title("Bojalarim - Qo'shiq", "Bojalar") == "Bojalarim - Qo'shiq"          # so'z o'rtasidan kesilmaydi
    assert title("Qo'shiq") == "Qo'shiq"
