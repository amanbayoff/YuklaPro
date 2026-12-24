"""UI-2 vidjet testlari (tests/widgets_ui2.py) alohida jarayonda: boshqa test fayllari QCoreApplication yaratadi."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_widgets_ui2_in_subprocess(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QTWEBENGINE_DISABLE_SANDBOX="1", APPDATA=str(tmp_path),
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
