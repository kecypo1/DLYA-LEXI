import cv2
import numpy as np
from typing import Dict, Any
from .base import Detector
from src.models.target_status import TargetStatus
from src.utils.image_utils import find_template, hex_to_bgr
import easyocr
import re

# ====== OCR настройки ======
EXT_THRESHOLD = 0.4
SCALE = 2
ADJUST_CONTRAST = 1.2
BRIGHTNESS = 0
SHARPEN = True
BLUR = False
INVERT = True  # улучшает распознавание текста


class PixelRatioDetector(Detector):
    name = "pixel_ratio"
    # Если OCR-имя содержит этот фрагмент — цель считается мёртвой

    def __init__(self, cfg: Dict[str, Any]):
        self.forced_dead_substring = cfg.get("forced_dead_substring", "")
        cfg = cfg or {}
        pix_cfg = cfg.get("pixel_ratio", cfg)

        tpl_path = pix_cfg.get("template_path")
        if not tpl_path:
            raise ValueError("PixelRatioDetector requires template_path")
        tpl = cv2.imread(tpl_path, cv2.IMREAD_UNCHANGED)
        if tpl is None:
            raise ValueError(f"Template not found: {tpl_path}")
        self.template = tpl
        self.threshold = float(pix_cfg.get("template_threshold", 0.85))

        self.hp_full = self._parse_color(pix_cfg.get("hp_full_hex", "#FF0000"))
        self.hp_bg = self._parse_color(pix_cfg.get("hp_bg_hex", "#330000"))
        self.tolerance = int(pix_cfg.get("color_tolerance", 15))
        self.scale = int(pix_cfg.get("hp_scale", 1))

        self.reader = easyocr.Reader(["en"], gpu=False)

    def _parse_color(self, val: str):
        if not val:
            return (0, 0, 255)
        val = val.strip()
        if "," in val:
            parts = val.split(",")
            if len(parts) != 3:
                return (0, 0, 255)
            return tuple(int(p.strip()) for p in parts)
        return hex_to_bgr(val)

    def _in_color(self, px, target):
        return all(abs(int(px[i]) - int(target[i])) <= self.tolerance for i in range(3))

    def _correct_ocr_text(self, txt: str) -> str:
        txt = txt.replace("]", "1")
        return txt

    def detect(self, img_region: np.ndarray = None) -> TargetStatus:
        if img_region is None:
            return TargetStatus(found=False, detector=self.name)

        match = find_template(img_region, self.template, self.threshold)
        if not match:
            return TargetStatus(found=False, detector=self.name)

        mx, my, mw, mh, mv = match
        bbox = (mx, my, mx + mw, my + mh)

        hp_area = img_region.copy()
        if self.scale != 1:
            hp_area = cv2.resize(
                hp_area,
                None,
                fx=self.scale,
                fy=self.scale,
                interpolation=cv2.INTER_NEAREST,
            )

        height, width, _ = hp_area.shape
        min_x = None
        max_x = None
        bg_count = 0

        for y in range(height):
            for x in range(width):
                px = hp_area[y, x]
                if self._in_color(px, self.hp_full):
                    if min_x is None:
                        min_x = x
                    max_x = x
                if self._in_color(px, self.hp_bg):
                    bg_count += 1

        if min_x is None or max_x is None:
            hp_percent = 0.0
            full_count = 0
            total_len = width
            has_bg = bg_count > 1
            is_player = not has_bg
            print(f"{bg_count}")

        else:
            full_count = max_x - min_x + 1
            total_len = width
            hp_percent = float(full_count) / float(total_len) * 100.0
            hp_percent = max(0.0, min(hp_percent, 100.0))
            is_player = False

        # ====== OCR по всему региону ======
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
            lines = [
                self._correct_ocr_text(text)
                for bbox_, text, conf in results
                if conf >= 0.3
            ]
            raw_text = " | ".join(lines)
            if lines:
                mob_name = lines[0].strip()
            # ====== ПРОВЕРКА НА ПРИНУДИТЕЛЬНУЮ СМЕРТЬ ======
            forced_dead = False
            if mob_name and self.forced_dead_substring:
                fragments = [
                    x.strip().lower()
                    for x in self.forced_dead_substring.split(";")
                    if x.strip()
                ]
                forced_dead = any(frag in mob_name.lower() for frag in fragments)

            # ====== ДЕБАГ ======
            print(f"[PixelRatioDetector OCR DEBUG] raw='{raw_text}' | mob='{mob_name}'")

        except Exception as e:
            print(f"[PixelRatioDetector OCR ERROR] {e}")

        hp_box = (
            (min_x, height // 2 - 3, max_x, height // 2 + 3)
            if min_x is not None and max_x is not None
            else None
        )
        if forced_dead:
            print(
                f"[PixelRatioDetector] Принудительная смерть (игнорируем цель): {mob_name}"
            )
            return TargetStatus(found=False, hp_percent=0.0, detector=self.name)

        return TargetStatus(
            found=True,
            hp_percent=hp_percent,
            is_player=is_player,
            name=mob_name,
            bbox=bbox,
            detector=self.name,
            raw={
                "hp_box": hp_box,
                "match_val": mv,
                "full_count": full_count,
                "total_len": total_len,
                "bg_count": bg_count,
                "ocr_text": raw_text,
            },
        )
