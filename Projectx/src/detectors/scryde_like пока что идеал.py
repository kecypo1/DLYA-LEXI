# src/detectors/scryde_like.py
import cv2
import numpy as np
from typing import Dict, Any
from .base import Detector
from src.models.target_status import TargetStatus
from src.utils.image_utils import find_template, hex_to_bgr

import easyocr
import re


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
        """Коррекция типичных ошибок OCR для HP"""
        txt = txt.replace("T", "1").replace("I", "1").replace("l", "1")
        txt = txt.replace("O", "0").replace("o", "0")
        txt = txt.replace(",", ".")
        # оставляем только цифры и точку
        txt = re.sub(r"[^0-9\.]", "", txt)
        return txt

    def _parse_hp(self, lines):
        """Объединяем вторую и третью строки, корректируем и ставим точку для 2 цифр после нее"""
        if not lines or len(lines) < 2:
            return None
        # берем все строки кроме первой (имя)
        hp_text = "".join(lines[1:]).replace(" ", "").replace("|", "")
        hp_text = self._correct_ocr_text(hp_text)

        # ставим точку так, чтобы последние 2 цифры — после точки
        digits = re.sub(r"[^0-9]", "", hp_text)
        if not digits:
            return None
        if len(digits) == 1 or len(digits) == 2:
            hp_str = "0." + digits.zfill(2)
        else:
            hp_str = digits[:-2] + "." + digits[-2:]
        try:
            hp_val = float(hp_str)
            hp_val = max(0.0, min(100.0, hp_val))
            return hp_val
        except:
            return None

    def detect(self, img_region: np.ndarray) -> TargetStatus:
        # ---------- Шаблон — найден ли крестик ----------
        match = find_template(img_region, self.template, self.threshold)
        if not match:
            return TargetStatus(found=False, detector=self.name)

        mx, my, mw, mh, mv = match
        bbox = (mx, my, mx + mw, my + mh)

        # ---------- OCR по всей области ----------
        hp_val = None
        mob_name = None
        raw_text = ""
        try:
            result = self.reader.readtext(img_region, detail=0)
            raw_text = " | ".join(result)
            lines = result if isinstance(result, list) else []

            if lines:
                # Верхняя строка — имя моба
                mob_name = lines[0].strip()

                # Парсим HP из оставшихся строк
                hp_val = self._parse_hp(lines)

        except Exception as e:
            print(f"[ScrydeLikeDetector OCR ERROR] {e}")
            hp_val = None

        # ---------- CP color detection ----------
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

        # ---------- DEBUG ----------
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
