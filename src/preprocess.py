import os

import cv2
import numpy as np

MAX_SIDE = 1600   # enough for printed reports; bigger = slower, not more accurate
DESKEW = os.getenv("OCR_DESKEW", "1") == "1"   # straighten sideways / tilted pages
MAX_SKEW = 15     # degrees searched either way


def remove_background(gray):
    """Flatten the paper background: removes watermarks/stamps drawn with wide
    strokes, shadows and uneven phone lighting, while keeping thin printed text.

    How: a morphological 'close' erases thin dark strokes (text) but keeps wide
    ones (watermark, shadows) -> that's the background. Dividing the image by it
    turns the background white and leaves the text dark.
    """
    k = max(9, int(max(gray.shape) / 80) | 1)       # ~15 px for a 1200 px photo; always odd
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    background = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, kernel)
    return cv2.divide(gray, background, scale=255)


# ---------- Page straightening (sideways pages + small skew) ----------
def _line_score(binary):
    """High when text lines are horizontal: row totals jump sharply between
    'text line' and 'gap between lines'."""
    rows = binary.sum(axis=1, dtype=np.float64)
    return float(np.sum(np.diff(rows) ** 2))


def rotate(img, angle, border=255):
    """Rotate by 'angle' degrees (counter-clockwise), growing the canvas so no
    corner of the page is cut off. New area is filled with white paper."""
    if not angle:
        return img
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    cos, sin = abs(m[0, 0]), abs(m[0, 1])
    nw, nh = int(h * sin + w * cos), int(h * cos + w * sin)
    m[0, 2] += nw / 2 - w / 2
    m[1, 2] += nh / 2 - h / 2
    return cv2.warpAffine(img, m, (nw, nh), flags=cv2.INTER_LINEAR, borderValue=border)


def find_rotation(gray):
    """Return (quarter, angle): quarter=1 if the page lies sideways (needs a
    90-degree turn), angle = remaining skew in degrees. Works on a small copy,
    trying every angle and keeping the one where text lines are most horizontal.
    (Upside-down pages look the same to this test - the OCR step handles those.)"""
    s = 1000 / max(gray.shape)
    small = cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else gray
    binary = cv2.threshold(small, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1].astype(np.uint8)
    turned = cv2.rotate(binary, cv2.ROTATE_90_COUNTERCLOCKWISE)

    best = (-1.0, 0, 0.0)
    for quarter, b in ((0, binary), (1, turned)):            # coarse: 1-degree steps
        for a in np.arange(-MAX_SKEW, MAX_SKEW + 0.1, 1.0):
            score = _line_score(rotate(b, a, 0))
            if score > best[0]:
                best = (score, quarter, float(a))
    _, quarter, a0 = best
    b = turned if quarter else binary
    for a in np.arange(a0 - 1, a0 + 1.01, 0.1):              # fine: 0.1-degree steps
        score = _line_score(rotate(b, a, 0))
        if score > best[0]:
            best = (score, quarter, float(a))
    return best[1], round(best[2], 1)


def straighten(gray):
    """Turn a sideways page upright and remove skew. Returns (image, info)."""
    quarter, angle = find_rotation(gray)
    if quarter:
        gray = cv2.rotate(gray, cv2.ROTATE_90_COUNTERCLOCKWISE)
    if abs(angle) >= 0.3:                                    # ignore tiny noise
        gray = rotate(gray, angle)
    else:
        angle = 0.0
    return gray, {"turned_90": bool(quarter), "deskew_degrees": angle}


def prepare(img):
    """Resize + grayscale + background removal on an image array (BGR).

    (The old CLAHE contrast boost is no longer needed: dividing by the background
    already gives white paper and dark text, and CLAHE would re-amplify the
    faint edges of a removed watermark.)"""
    h, w = img.shape[:2]
    scale = MAX_SIDE / max(h, w)
    if scale < 1:
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = remove_background(gray)
    if DESKEW:
        gray, info = straighten(gray)
        if info["turned_90"] or info["deskew_degrees"]:
            print(f"   straightened: turned 90 = {info['turned_90']}, skew {info['deskew_degrees']:+.1f} deg")
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR), [w, h], [gray.shape[1], gray.shape[0]]


def preprocess(path):
    """Read an image file from disk and prepare it."""
    img = cv2.imread(path)
    if img is None:
        raise ValueError(f"Could not read image: {path}")
    out, original, processed = prepare(img)
    return out, {"original_size": original, "processed_size": processed}
