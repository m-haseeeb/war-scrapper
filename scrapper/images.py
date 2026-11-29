"""Photos: Google Images through Serper, last 10 years only (LOCKED: Google date filter), filtered and checked.

Filters: the surname must be in the title / link, no stock-watermark / social / meme / cartoon sites, no
'cartoon / young / wife ...' words, big enough, and the downloaded photo must show ONE clear main face.
Official and news sites come first.
"""
import hashlib
import json
import re
import time
from pathlib import Path

from . import vision
from .config import CACHE, MAX_AGE_YEARS, load_settings

SERPER_URL = "https://google.serper.dev/images"
BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/126.0 Safari/537.36")
DENY_DOMAINS = ("pinterest.", "pinimg.", "shutterstock.", "alamy.", "dreamstime.", "depositphotos.", "istockphoto.",
                "gettyimages.", "123rf.", "vectorstock.", "freepik.", "pngtree.", "pngwing.", "pngegg.", "cleanpng.",
                "kindpng.", "pngitem.", "tiktok.", "instagram.", "lookaside.", "x.com", "twitter.com", "redd.it",
                "reddit.", "quora.", "etsy.", "amazon.", "ebay.", "aliexpress.", "teepublic.", "redbubble.",
                "zazzle.", "imgflip.", "knowyourmeme.", "facebook.", "fbsbx.")
DENY_WORDS = ("cartoon", "caricature", "meme", "parody", "lookalike", "look-alike", "drawing", "illustration",
              "vector", "clipart", "clip art", "sketch", "painting", "mural", "statue", "wax", "ai generated",
              "ai-generated", "deepfake", "mask", "costume", "sticker", "funny", "young", "childhood", "as a child",
              "wife", "son ", "daughter", "brother", "father of", "mother of", "poster", "t-shirt", "1990s", "1980s")
PREFER = (".gov", "kremlin.ru", "khamenei.ir", "president.", "dvidshub.", "defense.gov", "war.gov", "whitehouse.gov",
          "gov.il", ".mil", "nato.int", "un.org", "flickr.com", "reuters.", "apnews.", "aljazeera.", "bbc.",
          "cnn.", "france24.", "dw.com", "tasnimnews.", "irna.", "tass.", "ria.ru", "kyivindependent.",
          "timesofisrael.", "dawn.com")


def _date_tbs():
    t = time.localtime()
    return (f"cdr:1,cd_min:{t.tm_mon}/{t.tm_mday}/{t.tm_year - MAX_AGE_YEARS},"
            f"cd_max:{t.tm_mon}/{t.tm_mday}/{t.tm_year}")


def serper(q, page=1):
    import httpx
    key = (load_settings().get("SERPER_API_KEY") or "").strip()
    if not key:
        raise RuntimeError("SERPER_API_KEY missing - add it in Settings")
    body = {"q": q, "num": 40, "page": page, "gl": "us", "hl": "en", "tbs": _date_tbs()}
    cp = CACHE / "serper" / (hashlib.md5(json.dumps(body, sort_keys=True).encode()).hexdigest() + ".json")
    if cp.exists() and time.time() - cp.stat().st_mtime < 14 * 86400:
        return json.loads(cp.read_text())
    r = httpx.post(SERPER_URL, headers={"X-API-KEY": key, "Content-Type": "application/json"}, json=body, timeout=30)
    if r.status_code in (401, 403):
        raise RuntimeError("Serper key rejected (check the key / credits)")
    r.raise_for_status()
    imgs = r.json().get("images") or []
    cp.parent.mkdir(parents=True, exist_ok=True)
    cp.write_text(json.dumps(imgs))
    return imgs


def _surname(name):
    parts = [w.lower() for w in re.split(r"[\s\-]+", name) if len(w) > 2 and w.lower() not in ("bin", "al", "el")]
    return parts[-1] if parts else name.lower()


def filter_rank(name, items):
    sur = _surname(name)
    out = []
    for it in items:
        url, page = it.get("imageUrl") or "", it.get("link") or ""
        dom = (it.get("domain") or it.get("source") or "").lower()
        title = it.get("title") or ""
        w, h = int(it.get("imageWidth") or 0), int(it.get("imageHeight") or 0)
        low = f"{title} {url}".lower()
        if not url or sur not in f"{title} {page} {url}".lower():
            continue
        if any(d in f"{dom} {url.lower()} {page.lower()}" for d in DENY_DOMAINS):
            continue
        if any(wd in low for wd in DENY_WORDS):
            continue
        if (w and w < 600) or (h and h < 450) or (w and h and (w / h > 2.6 or h / w > 2.2)):
            continue
        score = (2 if any(p in dom or p in page.lower() for p in PREFER) else 0) + min(w * h / 2_000_000, 1.5)
        out.append({"kind": "image", "id": hashlib.md5(url.encode()).hexdigest()[:16], "image_url": url,
                    "thumb_url": it.get("thumbnailUrl") or "", "page_url": page, "domain": dom, "title": title[:140],
                    "width": w, "height": h, "_score": score})
    out.sort(key=lambda c: -c["_score"])
    return out


def fetch(c, dest):
    """Download the full photo (thumbnail if the site blocks); verify it is a real, big-enough image."""
    import httpx
    from PIL import Image
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    for u in (c.get("image_url"), c.get("thumb_url")):
        if not u:
            continue
        try:
            r = httpx.get(u, headers={"User-Agent": BROWSER_UA, "Referer": c.get("page_url") or ""}, timeout=25,
                          follow_redirects=True)
            if r.status_code != 200 or len(r.content) < 8000:
                continue
            tmp = dest.with_suffix(".part")
            tmp.write_bytes(r.content)
            with Image.open(tmp) as im:
                im = im.convert("RGB")
                if im.width < 500 or im.height < 380:
                    tmp.unlink(missing_ok=True)
                    continue
                im.save(dest, "JPEG", quality=92)
            tmp.unlink(missing_ok=True)
            return dest
        except Exception:
            continue
    return None


def find_images(name, role="", exclude=(), want=5, log=print):
    """Up to `want` NEW checked photos (downloaded to the cache, ready to preview)."""
    q = f'"{name}" {role}'.strip()
    got, seen, tried = [], set(exclude), 0
    for page in (1, 2, 3):
        if len(got) >= want:
            break
        try:
            items = filter_rank(name, serper(q, page))
        except Exception as e:
            log(f"photo search failed: {str(e)[:150]}")
            break
        for c in items:
            if len(got) >= want or tried >= 30:
                break
            if c["id"] in seen:
                continue
            seen.add(c["id"])
            tried += 1
            f = fetch(c, CACHE / "images" / f"{c['id']}.jpg")
            if not f or not vision.one_clear_face(f):
                continue
            c.pop("_score", None)
            got.append(dict(c, preview=str(f), status="ready"))
    return got
