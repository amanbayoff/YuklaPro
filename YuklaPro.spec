# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: bitta YuklaPro.exe (ichida ffmpeg.exe, ffprobe.exe va deno.exe ham bor).
# Yig'ish: build.bat  (yoki: pyinstaller --noconfirm --clean YuklaPro.spec)
import os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

import glob

# Tashqi vositalar (alohida jarayon sifatida ishga tushadi) "datas" sifatida, aynan bin\ ga ko'chiriladi.
# "binaries" bo'lsa PyInstaller ularning bog'liqliklarini (shared ffmpeg'ning avcodec-63.dll va h.k.)
# _internal\ ildiziga ikkinchi marta qo'yadi: hajm +160 MB va ilova jarayonining DLL qidiruv yo'lida
# Qt'ning o'z avcodec-63.dll (PySide6\) bilan bir xil nomli boshqa DLL paydo bo'ladi.
# "shared" ffmpeg: ffmpeg.exe va ffprobe.exe bitta DLL to'plamini ishlatadi, DLL'lar exe bilan bir papkada.
binaries = []
tool_datas = []
for tool in ("ffmpeg.exe", "ffprobe.exe", "deno.exe"):
    path = os.path.join("bin", tool)
    if os.path.isfile(path):
        tool_datas.append((path, "bin"))
for dll in sorted(glob.glob(os.path.join("bin", "*.dll"))):
    tool_datas.append((dll, "bin"))

datas = []
datas += collect_data_files("ytmusicapi")      # tarjima (locales) fayllari
datas += collect_data_files("yt_dlp_ejs")      # YouTube JS yechuvchi skriptlar
datas += collect_data_files("certifi")
datas += [("assets/icon.png", "assets"), ("assets/icon_small.png", "assets")]
datas += [("CHANGELOG.md", "."), ("CHANGELOG.ru.md", ".")]   # "Nima yangi" oynasi (app/changelog.py)
datas += tool_datas

hiddenimports = []
hiddenimports += collect_submodules("yt_dlp")
hiddenimports += collect_submodules("yt_dlp_ejs")
hiddenimports += collect_submodules("ytmusicapi")
hiddenimports += collect_submodules("mutagen")
# yangilangan yt-dlp (zipapp) ishlatishi mumkin bo'lgan standart modullar
# "Muammo haqida xabar" tokeni (relizda GitHub Actions yozadi, tools/make_report_token.py; gitignore'da)
if os.path.isfile(os.path.join("app", "_report_token.py")):
    hiddenimports += ["app._report_token"]
hiddenimports += ["websockets.sync.client", "configparser"]  # "YouTube'ga kirish" (app/browser_login.py)
hiddenimports += ["xml.etree.ElementTree", "http.cookiejar", "sqlite3", "ctypes.wintypes",
                  "hmac", "secrets", "uuid", "zlib", "lzma", "bz2", "getpass", "netrc", "shlex",
                  "unicodedata", "fileinput", "optparse", "email.utils", "html.parser"]

# Qt'dan faqat QtCore, QtGui, QtWidgets, QtNetwork va QtMultimedia (pleer ovozi: QAudioSink) kerak.
excludes = [
    "tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel", "PySide6.QtPositioning", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtOpenGL",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtQuick3D", "PySide6.Qt3DCore",
    "PySide6.Qt3DRender", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtGraphs",
    "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtDesigner", "PySide6.QtBluetooth",
    "PySide6.QtLocation", "PySide6.QtSql", "PySide6.QtTest",
    "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtRemoteObjects", "PySide6.QtScxml",
    "PySide6.QtHelp", "PySide6.QtSpatialAudio", "PySide6.QtTextToSpeech",
    "matplotlib", "numpy", "pytest",
]

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)
# Quyidagilar DLL/plagin bog'liqligi orqali kirib qoladi, lekin ishlatilmaydi: virtual klaviatura, qpdf rasm plagini,
# Qt tarjimalari (QTranslator yo'q), Qt multimedia plagini va uning FFmpeg DLL'lari (~100 MB): dekodni o'z
# ffmpeg.exe'miz qiladi, QAudioSink ularsiz ishlaydi.
import re
_DROP = re.compile(
    r"^PySide6[\\/]("
    r"translations[\\/].*"
    r"|opengl32sw\.dll"
    r"|Qt6(Pdf|VirtualKeyboard|VirtualKeyboardQml|Quick|Qml\w*|OpenGL|MultimediaWidgets|MultimediaQuick)\.dll"
    r"|plugins[\\/]multimedia[\\/].*"
    r"|(av|sw)[a-z]+-\d+\.dll"
    r"|plugins[\\/]platforminputcontexts[\\/].*"
    r"|plugins[\\/]generic[\\/].*"
    r"|plugins[\\/]imageformats[\\/]q(pdf|tiff|tga|wbmp|icns)\.dll"
    r"|plugins[\\/]platforms[\\/]q(direct2d|minimal|offscreen)\.dll"
    r")$", re.I)
_BIN = os.path.abspath("bin").lower()


def _keep(entry):
    dest, src, _ = entry
    if _DROP.match(dest):
        return False
    # bin\ dagi vositalarning bog'liqliklari faqat bin\ da tursin (ildizda nusxasi bo'lmasin)
    if src and os.path.abspath(src).lower().startswith(_BIN + os.sep) and not dest.lower().startswith("bin"):
        return False
    return True


_dropped = [e[0] for e in a.binaries + a.datas if not _keep(e)]
a.binaries = [x for x in a.binaries if _keep(x)]
a.datas = [x for x in a.datas if _keep(x)]
print(f"YuklaPro.spec: {len(_dropped)} ta keraksiz Qt fayli chiqarildi")

pyz = PYZ(a.pure)

common = dict(icon="assets/icon.ico", console=False, upx=False, debug=False, strip=False)

# 1) Installer uchun: bitta papka (dist\YuklaPro\). Har ochilishda hech narsa ochilmaydi -> tez.
exe_dir = EXE(pyz, a.scripts, [], exclude_binaries=True, name="YuklaPro", **common)
coll = COLLECT(exe_dir, a.binaries, a.datas, upx=False, name="YuklaPro")

# 2) Ko'chma (portable): bitta fayl dist\YuklaPro-Portable.exe (har ochilishda %TEMP% ga ochiladi).
exe_one = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="YuklaPro-Portable",
              runtime_tmpdir=None, **common)
