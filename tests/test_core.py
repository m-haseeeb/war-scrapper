import time

import pytest

from scrapper import config, images, library, videos


@pytest.fixture(autouse=True)
def tmp_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(config, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(images, "CACHE", tmp_path / "cache")
    config.save_settings({"persona_dir": str(tmp_path / "Persona"), "SERPER_API_KEY": "k"})
    yield


def test_cutoff_is_ten_years():
    assert config.cutoff_date()[:4] == str(time.gmtime().tm_year - 10)


def test_official_channel_filter():
    assert videos.official("The White House")
    assert videos.official("Президент России")
    assert not videos.official("Random News 24")
    assert not videos.official("")


def test_find_videos_keeps_only_official_recent_named(monkeypatch):
    entries = [
        {"id": "a", "title": "President Putin meets ministers", "channel": "Kremlin", "duration": 600},
        {"id": "b", "title": "Putin speech", "channel": "Some Fan Channel", "duration": 600},       # not official
        {"id": "c", "title": "Old Putin address", "channel": "Kremlin", "duration": 600},          # too old
        {"id": "d", "title": "Lavrov briefing", "channel": "Kremlin", "duration": 600},            # wrong person
        {"id": "e", "title": "Putin no date", "channel": "Kremlin", "duration": 600},              # no date
    ]
    dates = {"a": time.strftime("%Y%m%d"), "c": "20090101", "e": ""}
    monkeypatch.setattr(videos, "search_entries", lambda q, n=40: entries)
    monkeypatch.setattr(videos, "video_info", lambda vid: {"upload_date": dates.get(vid, ""), "duration": 600,
                                                            "title": next(e["title"] for e in entries if e["id"] == vid),
                                                            "channel": "Kremlin"})
    got = videos.find_videos("Vladimir Putin", "President of Russia", log=lambda *a: None)
    assert [g["id"] for g in got] == ["a"]


def test_sample_times_inside_video():
    ts = videos.sample_times(120)
    assert ts[0] >= 6 and ts[-1] <= 120 - 5 - 3 + 0.01 and len(ts) == 10
    short = videos.sample_times(8)
    assert all(0 <= t <= 8 for t in short)


def test_image_filter_rank():
    items = [
        {"imageUrl": "https://i.pinimg.com/a.jpg", "title": "Putin", "link": "https://pinterest.com", "domain": "pinterest.com", "imageWidth": 1200, "imageHeight": 800},
        {"imageUrl": "https://x.com/b.jpg", "title": "Putin caricature", "link": "https://x.org", "domain": "x.org", "imageWidth": 1200, "imageHeight": 800},
        {"imageUrl": "https://news.com/c.jpg", "title": "Putin at summit", "link": "https://news.com/c", "domain": "news.com", "imageWidth": 1600, "imageHeight": 900},
        {"imageUrl": "https://kremlin.ru/d.jpg", "title": "Vladimir Putin", "link": "http://kremlin.ru/d", "domain": "kremlin.ru", "imageWidth": 1200, "imageHeight": 800},
        {"imageUrl": "https://n.com/e.jpg", "title": "Lavrov", "link": "https://n.com", "domain": "n.com", "imageWidth": 1200, "imageHeight": 800},
    ]
    got = [c["image_url"] for c in images.filter_rank("Vladimir Putin", items)]
    assert got == ["https://kremlin.ru/d.jpg", "https://news.com/c.jpg"]


def test_serper_request_has_ten_year_date_filter(monkeypatch):
    import httpx
    sent = {}

    class R:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"images": []}
    monkeypatch.setattr(httpx, "post", lambda url, headers, json, timeout: sent.update(json) or R())
    images.serper('"Putin"')
    assert sent["tbs"].startswith("cdr:1,cd_min:") and str(time.localtime().tm_year - 10) in sent["tbs"]


def test_library_save_image_and_aliases(tmp_path):
    from PIL import Image
    src = tmp_path / "p.jpg"
    Image.new("RGB", (800, 600), (120, 120, 120)).save(src)
    e = library.save("Vladimir Putin", "President of Russia",
                     {"kind": "image", "id": "x1", "preview": str(src), "image_url": "u", "page_url": "p",
                      "domain": "kremlin.ru", "title": "t"})
    d = library.person_dir("Vladimir Putin")
    assert (d / e["file"]).exists() and e["file"] == "images/Vladimir-Putin-001.jpg"
    pj = config.read_json(d / "person.json")
    assert "Putin" in pj["aliases"] and "Vladimir Putin" in pj["aliases"]
    again = library.save("Vladimir Putin", "", {"kind": "image", "id": "x1", "preview": str(src)})
    assert again["file"] == e["file"] and len(library.clips("Vladimir Putin")) == 1


def test_parse_names_bulk():
    from scrapper.server import parse_names
    got = parse_names("Vladimir Putin | President of Russia | Putin, Vova\n\nPete Hegseth\n")
    assert got == [{"name": "Vladimir Putin", "role": "President of Russia", "aliases": ["Putin", "Vova"]},
                   {"name": "Pete Hegseth", "role": "", "aliases": []}]


def test_server_flow(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from scrapper import server
    monkeypatch.setattr(server, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(server, "STATE", {"people": {}})
    monkeypatch.setattr(server.TASKS, "put", lambda t: None)          # no background work in the test
    c = TestClient(server.app)
    assert "WAR" in c.get("/").text
    r = c.post("/api/people", json={"text": "Vladimir Putin | President of Russia\nPete Hegseth"}).json()
    assert r["added"] == ["vladimir-putin", "pete-hegseth"]
    server.STATE["people"]["vladimir-putin"]["images"] = [{"id": "i1", "kind": "image", "title": "t"}]
    ppl = c.get("/api/people").json()["people"]
    assert {p["slug"] for p in ppl} == {"vladimir-putin", "pete-hegseth"}
    assert c.post("/api/download", json={"items": [{"slug": "vladimir-putin", "kind": "image", "id": "i1"}]}).json()["queued"] == 1
    s = c.get("/api/settings").json()
    assert s["rules"] == {"years": 10, "clip_seconds": 5.0, "page": 5}
    assert (tmp_path / "Persona" / "vladimir-putin" / "person.json").exists()


def test_file_names_start_with_the_typed_name(tmp_path):
    from PIL import Image
    src = tmp_path / "p.jpg"
    Image.new("RGB", (800, 600), (120, 120, 120)).save(src)
    a = library.save("Putin", "", {"kind": "image", "id": "a", "preview": str(src)})
    b = library.save("Putin", "", {"kind": "image", "id": "b", "preview": str(src)})
    assert a["file"] == "images/Putin-001.jpg" and b["file"] == "images/Putin-002.jpg"
    assert library.file_prefix("Mohammed bin Salman") == "Mohammed-bin-Salman"


def test_face_and_text_checks_work_without_apple_vision(tmp_path):
    import sys
    if sys.platform == "darwin":
        return
    import cv2
    import numpy as np
    from scrapper import vision
    assert vision.available() == "OpenCV"
    img = np.full((720, 1280, 3), 60, np.uint8)
    cv2.putText(img, "BREAKING NEWS: PUTIN SPEAKS IN MOSCOW", (40, 650), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (255, 255, 255), 4)
    cv2.imwrite(str(tmp_path / "t.jpg"), img)
    assert vision.text_area(tmp_path / "t.jpg") > 0.02          # a ticker is seen
    assert vision.faces(tmp_path / "t.jpg") == []               # no face
    assert vision.frame_score(tmp_path / "t.jpg") < 0           # -> unusable frame
