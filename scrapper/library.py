"""The Persona folder (shared with WarStudio). Layout - this is the contract between the two tools:

Persona/
  vladimir-putin/
    person.json   {"name", "role", "aliases": [...], "updated"}
    clips.json    [{"file": "videos/vladimir-putin_v001.mp4", "type": "video"|"image", "source_url", "page_url",
                    "channel"/"domain", "title", "upload_date", "start", "credit", "added"}]
    videos/  Vladimir-Putin-001.mp4 ...   (5 s, 1920x1080, no sound) - file names start with the name AS TYPED
    images/  Vladimir-Putin-002.jpg ...   (one running number for videos and photos)
"""
import re
import shutil
import time
from pathlib import Path

from . import videos
from .config import persona_dir, read_json, slugify, write_json


def person_dir(name):
    return persona_dir() / slugify(name)


def ensure_person(name, role="", aliases=()):
    d = person_dir(name)
    (d / "videos").mkdir(parents=True, exist_ok=True)
    (d / "images").mkdir(parents=True, exist_ok=True)
    pj = read_json(d / "person.json", {}) or {}
    al = list(dict.fromkeys([*(pj.get("aliases") or []), *[a.strip() for a in aliases if a.strip()], name]))
    surname = name.split()[-1] if len(name.split()) > 1 else ""
    if surname and len(surname) > 3 and surname not in al:
        al.append(surname)                      # "Putin" alone also finds the folder
    pj.update(name=name, role=role or pj.get("role", ""), aliases=al, updated=time.strftime("%Y-%m-%d %H:%M"))
    write_json(d / "person.json", pj)
    return d


def clips(name):
    return read_json(person_dir(name) / "clips.json", []) or []


def file_prefix(name):
    """The name exactly as you typed it, safe for a file name: 'Putin' -> 'Putin', 'Vladimir Putin' ->
    'Vladimir-Putin'. Every file of that person starts with it (LOCKED)."""
    p = re.sub(r"[^\w\-]+", "-", (name or "").strip(), flags=re.UNICODE).strip("-")
    return p or "person"


def _next(d, kind, name):
    """<Name>-<number>.<ext>, e.g. Putin-001.mp4, Putin-002.jpg - one running number for videos and photos."""
    sub, ext = ("videos", "mp4") if kind == "video" else ("images", "jpg")
    pre = file_prefix(name)
    used = set()
    for f in list((d / "videos").glob(f"{pre}-*")) + list((d / "images").glob(f"{pre}-*")):
        m = re.fullmatch(re.escape(pre) + r"-(\d+)", f.stem)
        if m:
            used.add(int(m.group(1)))
    n = max(used, default=0) + 1
    return d / sub / f"{pre}-{n:03d}.{ext}"


def already(name, cand):
    key = (cand.get("id"), round(float(cand.get("start") or 0), 1)) if cand["kind"] == "video" else cand.get("id")
    for c in clips(name):
        k = (c.get("cand_id"), round(float(c.get("start") or 0), 1)) if c["type"] == "video" else c.get("cand_id")
        if k == key:
            return c
    return None


def save(name, role, cand):
    """Downloads / copies the chosen candidate into the person's folder. Returns the clips.json entry."""
    d = ensure_person(name, role)
    old = already(name, cand)
    if old:
        return old
    dest = _next(d, cand["kind"], name)
    if cand["kind"] == "video":
        videos.download_clip(cand, dest)
        entry = {"type": "video", "source_url": cand["url"], "page_url": cand["url"], "channel": cand.get("channel"),
                 "title": cand.get("title"), "upload_date": cand.get("upload_date"), "start": cand.get("start"),
                 "credit": f"Video: {cand.get('channel')} (YouTube)"}
    else:
        shutil.copyfile(cand["preview"], dest)
        entry = {"type": "image", "source_url": cand.get("image_url"), "page_url": cand.get("page_url"),
                 "domain": cand.get("domain"), "title": cand.get("title"),
                 "credit": f"Photo: {cand.get('domain') or cand.get('page_url', '')[:60]}"}
    entry.update(file=str(dest.relative_to(d)), cand_id=cand.get("id"), added=time.strftime("%Y-%m-%d %H:%M"))
    lst = clips(name)
    lst.append(entry)
    write_json(d / "clips.json", lst)
    return entry


def remove(name, file):
    d = person_dir(name)
    lst = [c for c in clips(name) if c["file"] != file]
    (d / file).unlink(missing_ok=True)
    write_json(d / "clips.json", lst)


def all_people():
    out = []
    for d in sorted(Path(persona_dir()).iterdir() if persona_dir().exists() else []):
        pj = read_json(d / "person.json")
        if not pj:
            continue
        cl = read_json(d / "clips.json", []) or []
        out.append({"slug": d.name, "name": pj.get("name"), "role": pj.get("role"), "aliases": pj.get("aliases"),
                    "videos": sum(1 for c in cl if c["type"] == "video"),
                    "images": sum(1 for c in cl if c["type"] == "image"), "clips": cl})
    return out
