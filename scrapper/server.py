"""War Scrapper web app: http://127.0.0.1:8770"""
import queue
import threading
import time
import traceback
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from . import images, library, videos, vision
from .config import (CACHE, CLIP_SECONDS, MAX_AGE_YEARS, PAGE, STATE_FILE, load_settings, persona_dir, read_json,
                     save_settings, slugify, write_json)

app = FastAPI(title="War Scrapper")
WEB = Path(__file__).parent / "web"
_lock = threading.RLock()
TASKS = queue.Queue()
STATE = read_json(STATE_FILE, {"people": {}}) or {"people": {}}
for _p in STATE["people"].values():          # work that was running when the app closed: back to idle
    if _p.get("status") in ("searching", "queued"):
        _p["status"] = "idle"
    for _c in _p.get("videos", []) + _p.get("images", []):
        if _c.get("dl") in ("queued", "downloading"):
            _c["dl"] = None


def _save():
    with _lock:
        write_json(STATE_FILE, STATE)


def _person(slug):
    p = STATE["people"].get(slug)
    if not p:
        raise HTTPException(404, "unknown person")
    return p


def _log(p, msg):
    with _lock:
        p.setdefault("log", []).append(f"{time.strftime('%H:%M:%S')}  {msg}")
        p["log"] = p["log"][-60:]


# ------------------------------------------------------------------ background work

def _find(slug, kind):
    p = STATE["people"][slug]
    lg = lambda m: _log(p, m)
    with _lock:
        p["status"] = "searching"
        p["busy"] = kind
    _save()
    try:
        if kind == "video":
            new, rounds = [], 0
            while len(new) < PAGE and rounds < 3:
                rounds += 1
                seen = [c["id"] for c in p.get("videos", [])] + p.get("seen_v", [])
                found = videos.find_videos(p["name"], p.get("role", ""), exclude=seen, want=PAGE - len(new), log=lg)
                if not found:
                    break
                with _lock:
                    p.setdefault("seen_v", []).extend(c["id"] for c in found)
                for c in found:
                    try:
                        videos.make_preview(c, lg)
                    except Exception as e:
                        c.update(status="rejected", reason=str(e)[:120])
                    if c.get("status") == "ready":
                        new.append(c)
                        with _lock:
                            p.setdefault("videos", []).append(c)
                        _save()
                    else:
                        lg(f"skipped '{c['title'][:50]}': {c.get('reason', '')[:80]}")
            lg(f"videos: {len(new)} new" + ("" if new else " - no more official videos from the last "
                                                            f"{MAX_AGE_YEARS} years found"))
        else:
            seen = [c["id"] for c in p.get("images", [])] + p.get("seen_i", [])
            found = images.find_images(p["name"], p.get("role", ""), exclude=seen, want=PAGE, log=lg)
            with _lock:
                p.setdefault("images", []).extend(found)
                p.setdefault("seen_i", []).extend(c["id"] for c in found)
            lg(f"photos: {len(found)} new")
    except Exception as e:
        lg(f"ERROR ({kind}): {str(e)[:200]}")
        traceback.print_exc()
    finally:
        with _lock:
            p["busy"] = None
            if not any(t for t in list(TASKS.queue) if t[1] == slug):
                p["status"] = "ready"
        _save()


def _download(slug, kind, cid):
    p = STATE["people"][slug]
    lst = p.get("videos" if kind == "video" else "images", [])
    c = next((x for x in lst if x["id"] == cid), None)
    if not c:
        return
    with _lock:
        c["dl"] = "downloading"
    _save()
    try:
        e = library.save(p["name"], p.get("role", ""), c)
        with _lock:
            c["dl"] = "done"
            c["file"] = e["file"]
        _log(p, f"saved {e['file']}")
    except Exception as ex:
        with _lock:
            c["dl"] = "error"
            c["dl_error"] = str(ex)[:200]
        _log(p, f"download failed: {str(ex)[:200]}")
    _save()


def _worker():
    while True:
        t = TASKS.get()
        try:
            if t[0] == "find":
                _find(t[1], t[2])
            elif t[0] == "download":
                _download(t[1], t[2], t[3])
        except Exception:
            traceback.print_exc()
        finally:
            TASKS.task_done()


for _ in range(max(1, int(load_settings().get("parallel", 2)))):
    threading.Thread(target=_worker, daemon=True).start()


# ------------------------------------------------------------------ API

class NamesIn(BaseModel):
    text: str


def parse_names(text):
    """One person per line:  Name  |  role (optional)  |  alias, alias (optional)"""
    out = []
    for line in (text or "").splitlines():
        parts = [x.strip() for x in line.split("|")]
        if not parts[0]:
            continue
        out.append({"name": parts[0], "role": parts[1] if len(parts) > 1 else "",
                    "aliases": [a.strip() for a in parts[2].split(",")] if len(parts) > 2 else []})
    return out


@app.post("/api/people")
def add_people(r: NamesIn):
    added = []
    for it in parse_names(r.text):
        slug = slugify(it["name"])
        with _lock:
            p = STATE["people"].setdefault(slug, {"name": it["name"], "role": it["role"], "aliases": it["aliases"],
                                                   "videos": [], "images": [], "log": [], "added": time.time()})
            p["role"] = it["role"] or p.get("role", "")
            p["aliases"] = list(dict.fromkeys(p.get("aliases", []) + it["aliases"]))
            p["status"] = "queued"
        library.ensure_person(it["name"], p["role"], p["aliases"])
        TASKS.put(("find", slug, "video"))
        TASKS.put(("find", slug, "image"))
        added.append(slug)
    _save()
    return {"added": added}


@app.get("/api/people")
def people():
    with _lock:
        out = []
        for slug, p in sorted(STATE["people"].items(), key=lambda kv: -kv[1].get("added", 0)):
            out.append({"slug": slug, "name": p["name"], "role": p.get("role", ""), "status": p.get("status"),
                        "busy": p.get("busy"), "log": p.get("log", [])[-6:],
                        "videos": [{k: c.get(k) for k in ("id", "title", "channel", "upload_date", "start", "dl",
                                                            "dl_error", "url")} for c in p.get("videos", [])],
                        "images": [{k: c.get(k) for k in ("id", "title", "domain", "page_url", "dl", "dl_error",
                                                            "width", "height")} for c in p.get("images", [])],
                        "saved": len(library.clips(p["name"]))})
        return {"people": out, "queue": TASKS.qsize()}


@app.post("/api/people/{slug}/more/{kind}")
def more(slug: str, kind: str):
    p = _person(slug)
    if kind not in ("video", "image"):
        raise HTTPException(400, "kind")
    p["status"] = "queued"
    TASKS.put(("find", slug, kind))
    return {"ok": True}


@app.delete("/api/people/{slug}")
def forget(slug: str):
    with _lock:
        STATE["people"].pop(slug, None)
    _save()
    return {"ok": True}


class DownloadIn(BaseModel):
    items: list[dict]


@app.post("/api/download")
def download(r: DownloadIn):
    n = 0
    for it in r.items:
        p = STATE["people"].get(it.get("slug"))
        if not p:
            continue
        lst = p.get("videos" if it.get("kind") == "video" else "images", [])
        c = next((x for x in lst if x["id"] == it.get("id")), None)
        if c and c.get("dl") not in ("queued", "downloading", "done"):
            c["dl"] = "queued"
            TASKS.put(("download", it["slug"], it["kind"], it["id"]))
            n += 1
    _save()
    return {"queued": n}


@app.get("/media/preview/{slug}/{kind}/{cid}")
def media_preview(slug: str, kind: str, cid: str):
    p = _person(slug)
    c = next((x for x in p.get("videos" if kind == "video" else "images", []) if x["id"] == cid), None)
    if not c or not c.get("preview") or not Path(c["preview"]).exists():
        raise HTTPException(404)
    return FileResponse(c["preview"])


@app.get("/api/library")
def lib():
    return {"dir": str(persona_dir()), "people": library.all_people()}


@app.get("/media/library/{slug}/{sub}/{name}")
def media_lib(slug: str, sub: str, name: str):
    f = persona_dir() / Path(slug).name / Path(sub).name / Path(name).name
    if not f.exists():
        raise HTTPException(404)
    return FileResponse(f)


class RemoveIn(BaseModel):
    slug: str
    file: str


@app.post("/api/library/remove")
def lib_remove(r: RemoveIn):
    pj = read_json(persona_dir() / Path(r.slug).name / "person.json")
    if not pj:
        raise HTTPException(404)
    library.remove(pj["name"], r.file)
    return {"ok": True}


@app.get("/api/settings")
def get_settings():
    s = load_settings()
    k = s.get("SERPER_API_KEY") or ""
    return {**s, "SERPER_API_KEY": (k[:4] + "…" + k[-4:]) if len(k) > 10 else ("set" if k else ""),
            "rules": {"years": MAX_AGE_YEARS, "clip_seconds": CLIP_SECONDS, "page": PAGE},
            "vision": vision.available()}


class SettingsIn(BaseModel):
    SERPER_API_KEY: str | None = None
    persona_dir: str | None = None
    channels: list[str] | None = None


@app.post("/api/settings")
def set_settings(r: SettingsIn):
    new = {k: v for k, v in r.model_dump().items() if v not in (None, "")}
    if "persona_dir" in new:
        Path(new["persona_dir"]).expanduser().mkdir(parents=True, exist_ok=True)
    save_settings(new)
    return get_settings()


@app.get("/", response_class=HTMLResponse)
def index():
    return (WEB / "index.html").read_text()
