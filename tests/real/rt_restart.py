import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rt_common import Env, kill_tree, wait, make_song, local_job, app_pids, kill_pid
from range_server import RangeServer
import subprocess

e = Env("restart")
www = os.path.join(e.root, "www"); os.makedirs(www)
for n in ("a", "b"):
    make_song(os.path.join(www, f"{n}.m4a"), seconds=60)
size = os.path.getsize(os.path.join(www, "a.m4a"))
srv = RangeServer(www, rate=100_000).start()
e.settings(parallel=2, auto_resume=False)
e.write_queue([local_job(srv.url("a.m4a"), "Restart A"), local_job(srv.url("b.m4a"), "Restart B")], parallel=2)
log = os.path.join(e.appdata, "driver_log.jsonl")
before = set(app_pids())
try:
    p = e.launch("--resume", driver=["restart_at:0.3"])  # 1-seans: elementlar shu seansda ishlayotgandek
    try:
        rc = p.wait(60)
    except subprocess.TimeoutExpired:
        print("XATO: eski jarayon 120 s da chiqmadi"); print("jurnal:", open(log, encoding="utf-8").read() if os.path.exists(log) else "yo'q"); print("queue:", [(x["status"], x.get("live"), x.get("progress")) for x in e.items()], "parts:", e.parts()); print("error.log:", open(os.path.join(e.appdata, "YuklaPro", "error.log"), encoding="utf-8").read()[-2500:] if os.path.exists(os.path.join(e.appdata, "YuklaPro", "error.log")) else "yo'q"); time.sleep(12); st=os.path.join(e.appdata, "exit_stacks.txt"); print("JURNAL2:", open(log, encoding="utf-8").read()); print("STACKS:", open(st, encoding="utf-8").read()[:6000] if os.path.exists(st) else "yo'q"); print("files:", e.files()); kill_tree(p); raise
    print("eski jarayon chiqdi, kod", rc, "| jurnal:", [json.loads(l) for l in open(log, encoding="utf-8")])
    q = e.items()
    print("restartdan keyin queue.json:", [(x["status"], x.get("live")) for x in q], "| .part:", sorted(e.parts().values()))
    parts = dict(e.parts())
    n = len(srv.log)
    new = wait(lambda: [x for x in app_pids() if x not in before], 20)
    print("yangi jarayon(lar):", new)
    ok = wait(lambda: len(e.files()) == 2 and e.files(), 120)
    after = [(s, c) for _, s, c in srv.log[n:] if c > 8192]
    print("yangi jarayon so'rovlari (boshi, yuborilgan):", after)
    print("ISBOT:", "OK" if ok and len(after) == 2 and all(s > 0 for s, _ in after) else "XATO",
          "| fayllar:", sorted(os.path.basename(f) for f in ok or []), "| navbat yo'qolmadi, ikkalasi .part dan davom etdi")
finally:
    for pid in [x for x in app_pids() if x not in before]:
        kill_pid(pid)
    srv.stop()
    time.sleep(1)
    e.cleanup()
