"""Testlar ffmpeg/ffprobe ni PATH dan chaqiradi: build.bat yuklagan bin\\ papkasi ham PATH ga qo'shiladi."""
import atexit
import os
import shutil
import sys
import tempfile

_BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
if os.path.isdir(_BIN) and _BIN not in os.environ.get("PATH", "").split(os.pathsep):
    os.environ["PATH"] = _BIN + os.pathsep + os.environ.get("PATH", "")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# o'zi almashtirmagan testlar ham haqiqiy %APPDATA% ga (error.log, chala fayllar) yozmasin
if "pytest" in sys.modules:       # smoke_ui.py (fake_media orqali) o'z papkasini qo'ygan
    _DATA = tempfile.mkdtemp(prefix="yuklapro_test_")
    atexit.register(shutil.rmtree, _DATA, ignore_errors=True)
    os.environ["APPDATA"] = os.path.join(_DATA, "roaming")
    os.environ["LOCALAPPDATA"] = os.path.join(_DATA, "local")
