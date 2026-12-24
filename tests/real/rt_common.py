"""Haqiqiy sinovlar uchun umumiy yordamchilar: alohida APPDATA, navbat fayli, ilova jarayoni, lokal server."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(HERE))
PY = sys.executable
sys.path.insert(0, PROJ)
sys.path.insert(0, os.path.join(PROJ, "tests"))


class Env:
    def __init__(self, name):
        self.root = tempfile.mkdtemp(prefix=f"myrt_{name}_")
        self.appdata = os.path.join(self.root, "appdata")
        self.local = os.path.join(self.root, "local")
        self.music = os.path.join(self.root, "Music")
        for d in (self.appdata, self.local, self.music):
            os.makedirs(d, exist_ok=True)
        os.makedirs(os.path.join(self.appdata, "YuklaPro"), exist_ok=True)
        self.qpath = os.path.join(self.appdata, "YuklaPro", "queue.json")
        self.partial = os.path.join(self.local, "YuklaPro", "partial")

    def env(self):
        e = dict(os.environ, APPDATA=self.appdata, LOCALAPPDATA=self.local, MUSICYUKLA_NO_FIRSTRUN="1",
                 NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost",
                 MUSICYUKLA_RUN_KEY=r"Software\YuklaProRT\Run")
        if os.name == "nt":
            e.pop("QT_QPA_PLATFORM", None)       # haqiqiy oyna; bulutda (Linux) ekran yo'q
        return e

    def settings(self, **kw):
        s = {"first_run_done": True, "download_dir": self.music, "settings_version": 2, "check_ytdlp_on_start": False,
             "ytdlp_last_check": time.time()}
        s.update(kw)
        json.dump(s, open(os.path.join(self.appdata, "YuklaPro", "settings.json"), "w", encoding="utf-8"))

    def write_queue(self, tracks, name="Sinov", parallel=2, normalize=False):
        from app.queue_store import track_to_dict
        import uuid
        items = [{"uid": uuid.uuid4().hex[:12], "status": "wait", "number": None, "path": "", "message": "",
                  "track": track_to_dict(t)} for t in tracks]
        b = {"id": uuid.uuid4().hex[:10], "name": name, "zip": False, "numbering": False, "force": True,
             "out_dir": self.music, "kbps": 320, "translit": False, "max_len": 100, "parallel": parallel,
             "created": time.time(), "zip_path": "", "target_dir": "", "staging": "", "normalize": normalize,
             "items": items}
        json.dump({"version": 1, "batches": [b]}, open(self.qpath, "w", encoding="utf-8"), ensure_ascii=False)
        return b

    def queue(self):
        try:
            return json.load(open(self.qpath, encoding="utf-8"))["batches"]
        except (OSError, ValueError, KeyError):
            return None

    def items(self):
        q = self.queue() or []
        return [it for b in q for it in b["items"]]

    def parts(self):
        out = {}
        if os.path.isdir(self.partial):
            for dp, _, fs in os.walk(self.partial):
                for f in fs:
                    if f.endswith(".part"):
                        out[os.path.join(dp, f)] = os.path.getsize(os.path.join(dp, f))
        return out

    def files(self):
        out = []
        for dp, _, fs in os.walk(self.music):
            out += [os.path.join(dp, f) for f in fs if not f.endswith(".part")]
        return out

    def launch(self, *args, driver=None):
        cmd = [PY, os.path.join(HERE, "app_driver.py"), *driver] if driver else [PY, os.path.join(PROJ, "main.py")]
        return subprocess.Popen(cmd + list(args), env=self.env(), cwd=PROJ)

    def cleanup(self):
        shutil.rmtree(self.root, ignore_errors=True)


def kill_pid(pid):
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
    else:
        os.kill(pid, 9)


def kill_tree(p):
    kill_pid(p.pid)
    try:
        p.wait(10)
    except subprocess.TimeoutExpired:
        pass


def app_pids():
    """main.py --resume bilan qayta ochilgan (yangi) jarayonlar."""
    if os.name != "nt":
        r = subprocess.run(["pgrep", "-f", os.path.join(PROJ, "main.py") + " --resume"], capture_output=True, text=True)
        return [int(x) for x in r.stdout.split()]
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
                        "? { $_.CommandLine -match 'YuklaPro\\\\main.py' } | % { $_.ProcessId }"],
                       capture_output=True, text=True)
    return [int(x) for x in r.stdout.split() if x.strip().isdigit()]


def wait(cond, timeout, step=0.25):
    end = time.time() + timeout
    while time.time() < end:
        v = cond()
        if v:
            return v
        time.sleep(step)
    return None


def make_song(path, seconds=60, kbps=192):
    from app.paths import find_tool
    subprocess.run([find_tool("ffmpeg"), "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    f"anoisesrc=color=pink:duration={seconds}:amplitude=0.3", "-c:a", "aac", "-b:a", f"{kbps}k",
                    path], check=True)
    return path


def local_job(url, title):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from app import media
    m = media.Media(video_id="generic:" + title, base="generic:" + title, title=title, url=url, kind="audio",
                    extractor="generic", uploader="Sinov")
    return media.with_opts(m, {"mode": "audio", "afmt": "mp3", "kbps": 192})
