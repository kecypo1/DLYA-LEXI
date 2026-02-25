import cv2
import numpy as np
from typing import Tuple, Optional

def hex_to_bgr(hex_color: str) -> Tuple[int, int, int]:
    s = hex_color.lstrip('#')
    r = int(s[0:2], 16)
    g = int(s[2:4], 16)
    b = int(s[4:6], 16)
    return (b, g, r)

def find_template(img: np.ndarray, template: np.ndarray, threshold: float = 0.8) -> Optional[tuple]:
    """
    Ищет template в img с порогом threshold (0..1).
    Возвращает (x, y, w, h, match_val) координаты в системе img или None.
    """
    if img is None or template is None:
        return None
    # переводим в серое для matchTemplate
    try:
        img_gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    except Exception:
        img_gray = img
    tpl = template
    try:
        tpl_gray = cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY) if tpl.ndim == 3 else tpl
    except Exception:
        tpl_gray = tpl
    res = cv2.matchTemplate(img_gray, tpl_gray, cv2.TM_CCOEFF_NORMED)
    min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(res)
    if max_val >= threshold:
        x, y = max_loc
        h, w = tpl_gray.shape[:2]
        return (x, y, w, h, float(max_val))
    return None

def crop_rect(img: np.ndarray, bbox: tuple) -> np.ndarray:
    x1, y1, x2, y2 = bbox
    x1, y1, x2, y2 = map(int, (x1, y1, x2, y2))
    return img[y1:y2, x1:x2].copy()