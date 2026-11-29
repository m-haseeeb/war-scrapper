"""Video clips: official YouTube channels only, last 10 years only (LOCKED), the best 5 s of each video.

1. search  - yt-dlp YouTube search for the name (a few phrasings), keep videos from the official-channel list
             whose title mentions the person, then read each one's upload date: older than 10 years -> dropped;
             no date -> dropped.
2. moment  - frames of the video (360p stream) are checked: one clear main face, no ticker/subtitles. The best
             frame is where the 5 s clip starts.
3. preview - a small 5 s mp4 of that moment for the web page.
4. download- the same 5 s at up to 1080p, scaled to 1920x1080, no sound, into Persona/<person>/videos/.
"""
import json
import re
import subprocess
import tempfile
from pathlib import Path

from . import vision
from .config import CACHE, CLIP_SECONDS, OUT_H, OUT_W, cutoff_date, load_settings

QUERIES = ['"{name}"', "{name} {role}", "{name} speech", "{name} meeting", "{name} press conference"]


def _ydl(opts=None):
    import yt_dlp
    base = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True, "socket_timeout": 20}
    base.update(opts or {})
    return yt_dlp.YoutubeDL(base)


def official(channel, channels=None):
    c = (channel or "").lower()
    lst = channels if channels is not None else load_settings()["channels"]
    return bool(c) and any(x.lower() in c for x in lst if x.strip())


def surname_in(name, *texts):
    parts = [w.lower() for w in re.split(r"[\s\-]+", name) if len(w) > 2 and w.lower() not in ("bin", "al", "el")]
    blob = " ".join(t or "" for t in texts).lower()
    return bool(parts) and parts[-1] in blob


def search_entries(query, n=40):
    """Flat YouTube search: [{id, title, channel, duration}]."""
    with _ydl({"extract_flat": "in_playlist"}) as y:
        d = y.extract_info(f"ytsearch{n}:{query}", download=False) or {}
    out = []
    for e in d.get("entries") or []:
        if e and e.get("id"):
            out.append({"id": e["id"], "title": e.get("title") or "", "duration": e.get("duration") or 0,
                        "channel": e.get("channel") or e.get("uploader") or ""})
    return out


def video_info(vid):
    with _ydl() as y:
        return y.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False) or {}


def find_videos(name, role="", exclude=(), want=5, log=print, channels=None):
    """Up to `want` NEW candidate videos: official channel, mentions the person, uploaded in the last 10 years."""
    cut = cutoff_date()
    seen, out = set(exclude), []
    for q in QUERIES:
        if len(out) >= want:
            break
        query = q.format(name=name, role=role).strip()
        try:
            entries = search_entries(query)
        except Exception as e:
            log(f"search '{query}' failed: {str(e)[:120]}")
            continue
        for e in entries:
            if len(out) >= want:
                break
            if e["id"] in seen:
                continue
            seen.add(e["id"])
            if not official(e["channel"], channels) or not surname_in(name, e["title"]):
                continue
            if e["duration"] and (e["duration"] < 8 or e["duration"] > 4 * 3600):
                continue
            try:
                info = video_info(e["id"])
            except Exception as ex:
                log(f"video {e['id']}: {str(ex)[:100]}")
                continue
            up = str(info.get("upload_date") or "")
            if not re.fullmatch(r"\d{8}", up) or up < cut:      # LOCKED: last 10 years, date must be known
                continue
            out.append({"kind": "video", "id": e["id"], "url": f"https://www.youtube.com/watch?v={e['id']}",
                        "title": info.get("title") or e["title"], "channel": info.get("channel") or e["channel"],
                        "upload_date": up, "duration": float(info.get("duration") or e["duration"] or 0),
                        "query": query})
    return out


def stream_url(vid, max_h):
    """Direct video-only (or muxed) stream URL + headers for ffmpeg."""
    fmt = f"bv*[height<={max_h}][ext=mp4]/bv*[height<={max_h}]/b[height<={max_h}]/b"
    with _ydl({"format": fmt}) as y:
        info = y.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False) or {}
    if info.get("requested_formats"):
        f = info["requested_formats"][0]
    else:
        f = info
    return f.get("url"), f.get("http_headers") or info.get("http_headers") or {}


def _ff(args, timeout=300):
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error"] + args, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-400:])


def _hdr(headers):
    if not headers:
        return []
    return ["-headers", "".join(f"{k}: {v}\r\n" for k, v in headers.items())]


def sample_times(duration, n=10):
    """Moments to look at: spread over the video, not the first/last seconds (intros, end cards)."""
    d = max(float(duration or 0), CLIP_SECONDS + 1)
    lo, hi = min(6.0, d * 0.1), max(d - CLIP_SECONDS - 3, min(6.0, d * 0.1) + 0.1)
    hi = min(hi, 30 * 60)                      # very long streams: first 30 minutes are enough
    if n <= 1 or hi <= lo:
        return [round(lo, 2)]
    return [round(lo + (hi - lo) * i / (n - 1), 2) for i in range(n)]


def best_moment(cand, log=print):
    """Second where the 5 s clip should start (one clear face, no text)."""
    url, hdr = stream_url(cand["id"], 360)
    best_t, best_s = None, -9.0
    with tempfile.TemporaryDirectory() as td:
        for i, t in enumerate(sample_times(cand["duration"])):
            f = Path(td) / f"f{i}.jpg"
            try:
                _ff(_hdr(hdr) + ["-ss", str(t), "-i", url, "-frames:v", "1", "-q:v", "3", str(f)], timeout=60)
            except Exception:
                continue
            # the clip must be good at its start AND end: check the frame 4 s later too
            s = vision.frame_score(f)
            if s > best_s:
                f2 = Path(td) / f"g{i}.jpg"
                try:
                    _ff(_hdr(hdr) + ["-ss", str(t + CLIP_SECONDS - 1), "-i", url, "-frames:v", "1", "-q:v", "3",
                                     str(f2)], timeout=60)
                    s = min(s, vision.frame_score(f2))
                except Exception:
                    pass
            if s > best_s:
                best_t, best_s = t, s
    return best_t, best_s, url, hdr


def make_preview(cand, log=print):
    """Finds the moment and writes a 640x360 5 s preview. Updates cand with start / score / preview path."""
    t, score, url, hdr = best_moment(cand, log)
    if t is None or score < 0:
        cand.update(status="rejected", reason="no moment with one clear face and no on-screen text")
        return cand
    out = CACHE / "previews" / f"{cand['id']}_{int(t * 10)}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists():
        _ff(_hdr(hdr) + ["-ss", str(t), "-i", url, "-t", str(CLIP_SECONDS), "-an", "-vf",
                         "scale=640:360:force_original_aspect_ratio=decrease,pad=640:360:(ow-iw)/2:(oh-ih)/2",
                         "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-movflags", "+faststart",
                         str(out)], timeout=180)
    cand.update(start=t, score=score, preview=str(out), status="ready")
    return cand


def download_clip(cand, dest):
    """The chosen 5 s at up to 1080p -> 1920x1080 H.264, no sound."""
    url, hdr = stream_url(cand["id"], 1080)
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    _ff(_hdr(hdr) + ["-ss", str(cand["start"]), "-i", url, "-t", str(CLIP_SECONDS), "-an", "-vf",
                     f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase,crop={OUT_W}:{OUT_H},fps=30,"
                     "format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                     "-movflags", "+faststart", str(dest)], timeout=600)
    return dest


def probe_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                       capture_output=True, text=True)
    try:
        return float(json.loads(r.stdout)["format"]["duration"])
    except Exception:
        return 0.0
