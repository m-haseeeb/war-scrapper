"""Paths, settings and the LOCKED rules."""
import json
import re
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = DATA / "cache"          # previews, candidate images, search answers
STATE_FILE = DATA / "state.json"
SETTINGS_FILE = DATA / "settings.json"

# ---- LOCKED rules -------------------------------------------------------------------------------------
MAX_AGE_YEARS = 10              # nothing older than 10 years (videos: upload date; photos: Google date filter)
CLIP_SECONDS = 5.0              # every video clip is exactly 5 s
PAGE = 5                        # 5 videos + 5 photos per person at a time ("More" loads 5 more)
OUT_W, OUT_H = 1920, 1080

# Official / government YouTube channels only. Matched against the channel name (case-insensitive, contains).
# Editable in Settings.
DEFAULT_CHANNELS = [
    "The White House", "White House", "Department of War", "U.S. Department of Defense", "Department of Defense",
    "Pentagon", "DVIDS", "U.S. Department of State", "State Department", "U.S. Army", "U.S. Navy",
    "U.S. Air Force", "U.S. Marine Corps", "U.S. Central Command", "CENTCOM", "INDOPACOM", "NATO",
    "Kremlin", "Президент России", "President of Russia",
    "KHAMENEI.IR", "Khamenei.ir", "khamenei",
    "Volodymyr Zelenskyy", "Офіс Президента України", "Президент України", "President of Ukraine",
    "Prime Minister of Israel", "IsraeliPM", "Israel Defense Forces", "Government Press Office",
    "Prime Minister's Office", "10 Downing Street", "UK Prime Minister", "Élysée", "Elysee",
    "Narendra Modi", "PMO India", "Government of Pakistan", "ISPR", "PTV News",
    "United Nations", "UN Web TV", "European Commission", "European Parliament",
]

DEFAULT_SETTINGS = {
    "SERPER_API_KEY": "",
    "persona_dir": str(ROOT / "Persona"),
    "channels": DEFAULT_CHANNELS,
    "parallel": 2,
}

_lock = threading.RLock()


def load_settings():
    s = dict(DEFAULT_SETTINGS)
    try:
        s.update(json.loads(SETTINGS_FILE.read_text()))
    except Exception:
        pass
    return s


def save_settings(new):
    with _lock:
        s = load_settings()
        s.update({k: v for k, v in new.items() if k in DEFAULT_SETTINGS})
        DATA.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(json.dumps(s, indent=1))
        return s


def persona_dir():
    p = Path(load_settings()["persona_dir"]).expanduser()
    p.mkdir(parents=True, exist_ok=True)
    return p


def slugify(name):
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return s[:60] or "person"


def cutoff_date():
    """YYYYMMDD of 10 years ago (LOCKED)."""
    t = time.gmtime()
    return f"{t.tm_year - MAX_AGE_YEARS:04d}{t.tm_mon:02d}{t.tm_mday:02d}"


def read_json(p, default=None):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return default


def write_json(p, d):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False))
    tmp.replace(p)
