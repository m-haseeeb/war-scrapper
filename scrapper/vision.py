"""Face and text checks.
Mac: Apple Vision.  Windows / Linux: OpenCV YuNet face detector (model in scrapper/models, MIT licence) and
RapidOCR text detection (ONNX, Apache 2.0). If neither is available the checks pass, so the tool still runs."""
import os
import sys
import threading

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
from pathlib import Path

MODEL = Path(__file__).parent / "models" / "face_detection_yunet_2023mar.onnx"
_cv_lock = threading.Lock()
_ocr = [None]


def _is_mac():
    return sys.platform == "darwin"


def _cv_faces(path):
    import cv2
    img = cv2.imread(str(path))
    if img is None:
        return []
    h, w = img.shape[:2]
    scale = 640 / max(h, w) if max(h, w) > 640 else 1.0
    if scale != 1.0:
        img = cv2.resize(img, (int(w * scale), int(h * scale)))
        h, w = img.shape[:2]
    with _cv_lock:
        det = cv2.FaceDetectorYN.create(str(MODEL), "", (w, h), 0.7, 0.3, 50)
        _, found = det.detect(img)
    if found is None:
        return []
    return sorted((float(f[2] * f[3]) / (w * h) for f in found), reverse=True)


def _cv_text_area(path):
    import cv2
    if _ocr[0] is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr[0] = RapidOCR()
    img = cv2.imread(str(path))
    if img is None:
        return 0.0
    h, w = img.shape[:2]
    with _cv_lock:
        res, _ = _ocr[0](img, use_det=True, use_cls=False, use_rec=False)
    area = 0.0
    for box in res or []:
        pts = box[0] if isinstance(box, (list, tuple)) and len(box) and isinstance(box[0], (list, tuple)) \
            and len(box[0]) == 4 and isinstance(box[0][0], (list, tuple)) else box
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        area += (max(xs) - min(xs)) * (max(ys) - min(ys)) / (w * h)
    return area


def _handler(path):
    import Vision
    from Foundation import NSURL
    return Vision.VNImageRequestHandler.alloc().initWithURL_options_(NSURL.fileURLWithPath_(str(path)), None)


def available():
    """'Apple Vision', 'OpenCV' or '' (no checks)."""
    if _is_mac():
        try:
            import Vision  # noqa: F401
            return "Apple Vision"
        except Exception:
            return ""
    try:
        import cv2  # noqa: F401
        return "OpenCV" if MODEL.exists() else ""
    except Exception:
        return ""


def faces(path):
    """[area fraction of each face], biggest first. None when no detector is available."""
    if not _is_mac():
        try:
            return _cv_faces(path) if MODEL.exists() else None
        except Exception:
            return None
    try:
        import Vision
        req = Vision.VNDetectFaceRectanglesRequest.alloc().init()
        _handler(path).performRequests_error_([req], None)
        return sorted((float(r.boundingBox().size.width * r.boundingBox().size.height)
                       for r in (req.results() or [])), reverse=True)
    except Exception:
        return None


def text_area(path):
    """Total area fraction covered by text (tickers, subtitles, banners). 0.0 when no detector is available."""
    if not _is_mac():
        try:
            return _cv_text_area(path)
        except Exception:
            return 0.0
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
