# src/detectors/scryde_like.py
import cv2
import numpy as np
from typing import Dict, Any
from .base import Detector
from src.models.target_status import TargetStatus
from src.utils.image_utils import find_template, hex_to_bgr

import easyocr
import re

# Настройки OCR
EXT_THRESHOLD = 0.4
SCALE = 6
ADJUST_CONTRAST = 1.2
SHARPEN = True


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
        txt = txt.replace("T", "1").replace("I", "1").replace("l", "1")
        txt = txt.replace("O", "0").replace("o", "0")
        txt = txt.replace(",", ".")
        # оставляем только цифры и точку
        txt = re.sub(r"[^0-9\.]", "", txt)
        return txt

    def _parse_hp(self, lines):
        """
        lines[0] - имя
        lines[1] - HP целое или объединённое с дробной частью
        lines[2] - дробная часть (если есть)
        """

        if len(lines) < 2:
            return None

        hp_int = "0"
        hp_frac = "00"

        # --- Случай, когда HP в одной строке ---
        if len(lines) == 2:
            # lines[1] содержит что-то вроде "23,939" или "23.94"
            hp_line = self._correct_ocr_text(lines[1])
            hp_line = hp_line.replace(",", ".")
            parts = hp_line.split(".")
            hp_int = re.sub(r"[^0-9]", "", parts[0]) if parts else "0"
            if len(parts) > 1:
                # Берем только первые 2 цифры дробной части
                hp_frac = re.sub(r"[^0-9]", "", parts[1])[:2].ljust(2, "0")
            else:
                hp_frac = "00"

        # --- Случай стандартного формата: 3 строки ---
        else:
            line_int = self._correct_ocr_text(lines[1])
            line_frac = self._correct_ocr_text(lines[2]) if len(lines) >= 3 else "00"
            hp_int = re.sub(r"[^0-9]", "", line_int)

            digits = re.sub(r"[^0-9]", "", line_frac)
            if len(digits) >= 2:
                hp_frac = digits[:2]
            elif len(digits) == 1:
                hp_frac = "0" + digits
            else:
                hp_frac = "00"

        # --- Конвертируем в float и ограничиваем диапазон 0-100 ---
        try:
            hp_val = float(f"{int(hp_int)}.{hp_frac}")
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
            # обработка изображения
            proc = img_region.copy()
            proc = cv2.resize(
                proc, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_CUBIC
            )
            proc = cv2.convertScaleAbs(proc, alpha=ADJUST_CONTRAST)
            if SHARPEN:
                kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]])
                proc = cv2.filter2D(proc, -1, kernel)

            # OCR
            results = self.reader.readtext(proc, detail=1, text_threshold=EXT_THRESHOLD)
            # берем только текст с уверенностью >= 0.3
            lines = [text for bbox_, text, conf in results if conf >= 0.4]
            raw_text = " | ".join(lines)

            if lines:
                mob_name = lines[0].strip()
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
