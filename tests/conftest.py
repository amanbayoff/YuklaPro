"""Testlar ffmpeg/ffprobe ni PATH dan chaqiradi: build.bat yuklagan bin\\ papkasi ham PATH ga qo'shiladi."""
import os

_BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
if os.path.isdir(_BIN) and _BIN not in os.environ.get("PATH", "").split(os.pathsep):
    os.environ["PATH"] = _BIN + os.pathsep + os.environ.get("PATH", "")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
