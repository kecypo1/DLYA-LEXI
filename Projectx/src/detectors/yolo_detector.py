# src/detectors/yolo_detector.py
import numpy as np
import cv2
from typing import Dict, Any
from .base import Detector
from ..models.target_status import TargetStatus
from ultralytics import YOLO


class YoloDetector(Detector):
    name = "yolo"

    def __init__(self, cfg: Dict[str, Any] = None):
        """
        cfg может содержать:
          - model_path: путь к .pt
        """
        self.cfg = cfg or {}
        model_path = self.cfg.get(
            "model_path", r"E:\Projectx\src\FinalDodep\weights\best.pt"
        )
        self.model = YOLO(model_path)

    def detect(self, img_region: np.ndarray) -> TargetStatus:
        try:
            results = self.model(img_region, conf=0.25)
        except Exception as e:
            return TargetStatus(found=False, detector=self.name, raw={"error": str(e)})

        boxes = []
        try:
            boxes = results[0].boxes.data.cpu().numpy()
        except Exception:
            return TargetStatus(
                found=False,
                detector=self.name,
                raw={"note": "no boxes or unexpected format"},
            )

        window_box = None
        hp_box = None
        for box in boxes:
            if len(box) >= 6:
                x1, y1, x2, y2, score, cls = box[:6]
                cls = int(cls)
                if cls == 0 and score > 0.25:
                    window_box = (x1, y1, x2, y2)
                elif cls == 1 and score > 0.25:
                    hp_box = (x1, y1, x2, y2)

        if window_box is None:
            return TargetStatus(
                found=False, detector=self.name, raw={"note": "no window_box"}
            )

        hp_percent = 0.0
        if hp_box is not None:
            x1, y1, x2, y2 = map(int, hp_box)
            hp_roi = img_region[y1:y2, x1:x2]
            if hp_roi.size > 0:
                hsv = cv2.cvtColor(hp_roi, cv2.COLOR_BGR2HSV)
                mask_red1 = cv2.inRange(hsv, (0, 120, 120), (10, 255, 255))
                mask_red2 = cv2.inRange(hsv, (160, 120, 120), (179, 255, 255))
                mask_yellow = cv2.inRange(hsv, (15, 120, 120), (35, 255, 255))
                mask_green = cv2.inRange(hsv, (36, 80, 80), (85, 255, 255))
                mask = cv2.bitwise_or(mask_red1, mask_red2)
                mask = cv2.bitwise_or(mask, mask_yellow)
                mask = cv2.bitwise_or(mask, mask_green)

                hp_line = np.max(mask, axis=0)
                filled_cols = np.sum(hp_line > 100)
                hp_percent = float(filled_cols) / max(1, mask.shape[1]) * 100.0
                hp_percent = min(max(hp_percent, 0.0), 100.0)

        return TargetStatus(
            found=True,
            hp_percent=hp_percent,
            name=None,
            is_player=None,
            bbox=window_box,
            detector=self.name,
            raw={"hp_box": hp_box},
        )
