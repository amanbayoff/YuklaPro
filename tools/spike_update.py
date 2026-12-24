"""Vaqtinchalik: o'rnatilgan haqiqiy 1.8.0 dagi ESKI yangilagich kodi yangi versiya patch'ini haqiqiy Windows'da qo'llaydi."""
import importlib.util, json, os, shutil, subprocess, sys, time
sys.path.insert(0, os.path.abspath("v180")); from app import selfupdate as su          # v1.8.0 kodi
root, dist, ver = os.path.abspath(sys.argv[1]), os.path.abspath("dist"), sys.argv[2]
info = json.load(open(f"{dist}/update.json", encoding="utf-8")); plan = su.make_plan(info, root)
print("reja", plan.mode, round(plan.size / 1048576, 1), "MB; almashadi", len(plan.need), "o'chadi", len(plan.remove)); assert plan.mode == "delta"
class Resp:
    def __init__(s, p): s.f = open(p, "rb"); s.headers = {"content-length": os.path.getsize(p)}
    def __enter__(s): return s
    def __exit__(s, *a): s.f.close()
    def raise_for_status(s): pass
    def iter_content(s, n):
        while b := s.f.read(n): yield b
sdir = su.stage(plan, root, get=lambda url, **k: Resp(os.path.join(dist, url.rsplit("/", 1)[1])))
exe = os.path.join(root, "YuklaPro.exe"); p = subprocess.Popen([exe]); time.sleep(8); print("1.8.0 ishlayapti:", p.poll() is None)      # band fayllar bilan
su.spawn_helper(sdir, exe, ["--selftest"], pid=p.pid); time.sleep(1); p.kill()
st = os.path.join(root, "selftest.txt"); os.path.exists(st) and os.remove(st)
for _ in range(120):
    time.sleep(1)
    if os.path.exists(st) and "NATIJA" in open(st, encoding="utf-8").read(): break
print(open(st, encoding="utf-8").read() if os.path.exists(st) else "selftest YO'Q")
