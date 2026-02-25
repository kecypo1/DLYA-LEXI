# -*- coding: utf-8 -*-
"""
Detector factory and package initializer.

Usage:
    from src.detectors import get_detector
    det = get_detector("yolo", cfg)
"""

from typing import Callable, Dict, Optional

_registry: Dict[str, Callable] = {}


def register_detector(name: str, constructor: Callable):
    """Register a detector constructor under a short name."""
    _registry[name.lower()] = constructor


# --- Импорт всех детекторов ---
from .base import Detector
from .pixel_ratio import PixelRatioDetector
from .scryde_like import ScrydeLikeDetector
from .yolo_detector import YoloDetector

# --- Регистрируем их под именами, совпадающими с GUI ---
register_detector("yolo", YoloDetector)
register_detector("scryde_like", ScrydeLikeDetector)  # совпадает с combo
register_detector("pixel_ratio", PixelRatioDetector)  # совпадает с combo


# --- Фабрика ---
def get_detector(name: str, cfg: Optional[dict] = None):
    lname = name.lower()
    if lname not in _registry:
        raise ImportError(
            f"No detector found for name '{name}'. Available: {list(_registry.keys())}"
        )
    constructor = _registry[lname]
    instance = constructor(cfg) if cfg else constructor()
    if not hasattr(instance, "detect") or not callable(getattr(instance, "detect")):
        raise TypeError(
            f"Detector '{name}' instance has no callable .detect(image) method"
        )
    return instance


def available_detectors():
    return sorted(_registry.keys())
