import cv2

MAX_SIDE = 1600   # enough for printed reports; bigger = slower, not more accurate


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
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR), [w, h], [img.shape[1], img.shape[0]]


def preprocess(path):
    """Read an image file from disk and prepare it."""
    img = cv2.imread(path)
    if img is None:
        raise ValueError(f"Could not read image: {path}")
    out, original, processed = prepare(img)
    return out, {"original_size": original, "processed_size": processed}
