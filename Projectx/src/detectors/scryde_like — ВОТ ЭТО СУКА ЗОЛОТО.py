# src/detectors/scryde_like.py
import cv2
import numpy as np
from typing import Dict, Any
from .base import Detector
from src.models.target_status import TargetStatus
from src.utils.image_utils import find_template, hex_to_bgr

import easyocr
import re

# --- Лучшие параметры OCR ---
EXT_THRESHOLD = 0.4
SCALE = 5
ADJUST_CONTRAST = 1.2
BRIGHTNESS = 0
SHARPEN = True
BLUR = False
INVERT = True  # пробуем инверсию, может улучшить распознавание


class ScrydeLikeDetector(Detector):
    name = "scryde_like"

    def __init__(self, cfg: Dict[str, Any]):
        cfg = cfg or {}
        tpl_path = cfg.get("template_path")
        if not tpl_path:
            raise ValueError("ScrydeLikeDetector requires template_path in config")
        tpl = cv2.imread(tpl_path, cv2.IMREAD_UNCHANGED)
        if tpl is None:
            raise ValueError(f"Template not found: {tpl_path}")

        self.template = tpl
        self.threshold = float(cfg.get("template_threshold", 0.85))
        self.cp_full = hex_to_bgr(cfg.get("cp_full_hex", "#FFD700"))
        self.cp_empty = hex_to_bgr(cfg.get("cp_empty_hex", "#202020"))
        self.tolerance = int(cfg.get("color_tolerance", 18))

        # EasyOCR reader
        self.reader = easyocr.Reader(["en"], gpu=False)
        print("[ScrydeLikeDetector] EasyOCR initialized")

    def _color_close(self, px_bgr, target_bgr):
        return all(
            abs(int(px_bgr[i]) - int(target_bgr[i])) <= self.tolerance for i in range(3)
        )

    def _correct_ocr_text(self, txt: str) -> str:
        """Исправление типичных OCR ошибок для HP"""
        txt = (
            txt.replace("T", "1").replace("I", "1").replace("l", "1").replace("]", "1")
        )
        txt = txt.replace("O", "0").replace("o", "0")
        txt = txt.replace(",", ".")
        return txt

    # ----------------------------
    # НОВЫЕ ПРАВИЛА HP INT
    # ----------------------------
    def _extract_hp_int(self, text: str) -> str:
        digits = re.sub(r"[^0-9]", "", text)

        if len(digits) == 0:
            return "0"

        if len(digits) == 3:
            if digits == "100":
                hp_int = "100"
            else:
                hp_int = digits[:2]  # 811 → 81, 199 → 19, 154 → 15
        elif len(digits) == 2:
            hp_int = digits
        else:
            hp_int = digits

        try:
            val = int(hp_int)
            val = max(0, min(val, 100))
            return str(val)
        except:
            return "0"

    # ----------------------------
    # НОВЫЕ ПРАВИЛА HP FRAC
    # ----------------------------
    def _extract_hp_frac(self, text: str) -> str:
        digits = re.sub(r"[^0-9]", "", text)

        if len(digits) >= 2:
            return digits[:2]
        elif len(digits) == 1:
            return digits + "0"
        else:
            return "00"

    # ----------------------------
    # ОСНОВНОЙ ПАРСИНГ HP
    # ----------------------------
    def _parse_hp(self, lines):
        if len(lines) < 2:
            return None

        # ВАРИАНТ 1 — 2 строки (имя + "81.21")
        if len(lines) == 2:
            hp_line = self._correct_ocr_text(lines[1])
            parts = hp_line.split(".")

            hp_int = self._extract_hp_int(parts[0] if parts else "")
            hp_frac = self._extract_hp_frac(parts[1] if len(parts) > 1 else "")

        # ВАРИАНТ 2 — 3+ строки (имя + целая + дробная)
        else:
            hp_int = self._extract_hp_int(self._correct_ocr_text(lines[1]))
            hp_frac = self._extract_hp_frac(
                self._correct_ocr_text(lines[2]) if len(lines) >= 3 else ""
            )

        try:
            val = float(f"{int(hp_int)}.{hp_frac}")
            return max(0.0, min(100.0, val))
        except:
            return None

    # ----------------------------
    # ОСНОВНОЙ ДЕТЕКТ
    # ----------------------------
    def detect(self, img_region: np.ndarray) -> TargetStatus:
        match = find_template(img_region, self.template, self.threshold)
        if not match:
            return TargetStatus(found=False, detector=self.name)

        mx, my, mw, mh, mv = match
        bbox = (mx, my, mx + mw, my + mh)

        hp_val = None
        mob_name = None
        raw_text = ""

        try:
            proc = img_region.copy()
            proc = cv2.resize(
                proc, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_CUBIC
            )
            proc = cv2.convertScaleAbs(proc, alpha=ADJUST_CONTRAST, beta=BRIGHTNESS)

            if SHARPEN:
                kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]])
                proc = cv2.filter2D(proc, -1, kernel)

            if BLUR:
                proc = cv2.GaussianBlur(proc, (3, 3), 0)

            if INVERT:
                proc = cv2.bitwise_not(proc)

            results = self.reader.readtext(proc, detail=1, text_threshold=EXT_THRESHOLD)
            lines = [text for bbox_, text, conf in results if conf >= 0.3]

            raw_text = " | ".join(lines)

            if lines:
                mob_name = lines[0].strip()
                hp_val = self._parse_hp(lines)

        except Exception as e:
            print(f"[ScrydeLikeDetector OCR ERROR] {e}")
            hp_val = None

        # CP / цветовой анализ
        target_win = img_region[my : my + mh, mx : mx + mw].copy()
        pixels = target_win.reshape(-1, 3) if target_win.size > 0 else np.array([])

        cp_full = cp_empty = 0
        if pixels.size > 0:
            for px in pixels:
                if self._color_close(px, self.cp_full):
                    cp_full += 1
                elif self._color_close(px, self.cp_empty):
                    cp_empty += 1

        total = max(1, pixels.shape[0])
        is_player = (cp_full / total > 0.02) or (cp_empty / total > 0.02)

        print(
            f"[ScrydeLikeDetector OCR DEBUG] raw='{raw_text}' | mob='{mob_name}' | hp={hp_val}"
        )

        return TargetStatus(
            found=True,
            hp_percent=hp_val,
            name=mob_name,
            is_player=is_player,
            bbox=bbox,
            detector=self.name,
            raw={
                "template_match": mv,
                "ocr_text": raw_text,
                "cp_full": cp_full,
                "cp_empty": cp_empty,
            },
        )
