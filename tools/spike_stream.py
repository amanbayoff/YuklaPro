"""Vaqtinchalik tajriba 5 (relizdan oldin o'chiriladi): UZ/KZ/RU trendi haqiqiy tarmoqda."""
import os, sys, time
sys.path.insert(0, os.getcwd())
from app import ytm
for c in ("UZ", "KZ", "RU"):
    t = time.time(); r = ytm.YTM().trending(c); print(c, r["method"], r["source"], len(r["tracks"]), f"{time.time()-t:.1f}s")
    for x in r["tracks"]: print("   ", x.artist_text, "-", x.title)
ch = ytm._apple_chart("uz"); print("APPLE birinchi 26:"); [print("   ", x) for x in list(ch)[:26]]
