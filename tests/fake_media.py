"""app.media tarmoq funksiyalarining soxtasi (smoke test uchun)."""
import time

import conftest  # noqa: F401  (bin\ ni PATH ga qo'shadi)
from app import media
from app.media import media_from_info

NOW = int(time.time())


def analyze(url):
    time.sleep(0.05)
    if "bad.example" in url:
        raise RuntimeError("ERROR: Unsupported URL: " + url)
    if "pinterest" in url:
        m = media_from_info({"id": "123", "title": "Chiroyli rasm", "ext": "jpg", "url": "https://i.pinimg.com/x.jpg",
                             "extractor_key": "Pinterest", "webpage_url": url})
        m.kind = "image"
        return {"title": m.title, "items": [m], "playlist": False}
    if "watch?v=" in url and "list=" not in url:     # bitta video
        vid = url.split("v=")[1].split("&")[0]
        m = media_from_info({"id": vid, "title": f"Video {vid}", "channel": "Kanal", "duration": 120,
                             "ie_key": "Youtube", "url": url})
        return {"title": m.title, "items": [m], "playlist": False}
    items = [media_from_info({"id": f"pl{i}", "title": f"Qo'shiq {i}", "channel": "Kanal", "duration": 200 + i,
                              "ie_key": "Youtube", "url": f"https://www.youtube.com/watch?v=pl{i}"},
                             playlist="Test playlist") for i in range(5)]
    return {"title": "Test playlist", "items": items, "playlist": True}


media.analyze = analyze
