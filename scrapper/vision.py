"""Face and text checks (Apple Vision on a Mac; elsewhere the checks pass so the tool still works)."""
from pathlib import Path


def _handler(path):
    import Vision
    from Foundation import NSURL
    return Vision.VNImageRequestHandler.alloc().initWithURL_options_(NSURL.fileURLWithPath_(str(path)), None)


def available():
    try:
        import Vision  # noqa: F401
        return True
    except Exception:
        return False


def faces(path):
    """[area fraction of each face], biggest first. None when Vision is not available."""
    try:
        import Vision
        req = Vision.VNDetectFaceRectanglesRequest.alloc().init()
        _handler(path).performRequests_error_([req], None)
        return sorted((float(r.boundingBox().size.width * r.boundingBox().size.height)
                       for r in (req.results() or [])), reverse=True)
    except Exception:
        return None


def text_area(path):
    """Total area fraction covered by text (tickers, subtitles, banners). 0.0 when Vision is not available."""
    try:
        import Vision
        req = Vision.VNRecognizeTextRequest.alloc().init()
        req.setRecognitionLevel_(1)
        req.setUsesLanguageCorrection_(False)
        _handler(path).performRequests_error_([req], None)
        area = 0.0
        for r in req.results() or []:
            c = r.topCandidates_(1)
            if c and float(c[0].confidence()) >= 0.5 and len(str(c[0].string()).strip()) >= 2:
                bb = r.boundingBox()
                area += float(bb.size.width * bb.size.height)
        return area
    except Exception:
        return 0.0


def frame_score(path):
    """How good a frame is as a 'this person' shot. <0 = unusable.
    One clear main face (not tiny, not a crowd), little on-screen text."""
    f = faces(path)
    if f is None:                      # no Vision (not a Mac): neutral
        return 0.5
    if not f or f[0] < 0.008:
        return -1.0
    if len(f) > 1 and f[1] > 0.5 * f[0]:
        return -1.0                    # two people the same size: not a shot of ONE person
    t = text_area(path)
    if t > 0.03:
        return -1.0                    # ticker / subtitles / title card
    size = min(f[0], 0.12) / 0.12      # bigger face = better, up to a close-up
    return round(0.4 + 0.6 * size - 4 * t, 3)


def one_clear_face(path):
    f = faces(path)
    if f is None:
        return True
    return bool(f) and f[0] >= 0.01 and not (len(f) > 1 and f[1] > 0.5 * f[0])


def exists(p):
    return Path(p).exists()
