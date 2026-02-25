import threading
import time
import mss
import numpy as np
import cv2
import os
import json

# Используем фабрику детекторов (пакетный импорт через src)
from src.detectors import get_detector
from src.models.target_status import TargetStatus

# settings file — тот же, что использует EventsControllerWindow
SETTINGS_FILE = os.path.join(os.path.dirname(__file__), "events_settings.json")


class HpAnalyzerThread(threading.Thread):
    def __init__(
        self, region, update_callback, debug_window=None, interval=0.2, overlay=None
    ):
        """
        region: (x, y, width, height) — координаты области экрана (монитор) для анализа
        update_callback: функция callback(status: str, hp_percent: float, is_player: bool)
        """

        super().__init__()

        self.region = region
        self.update_callback = update_callback
        self.debug_window = debug_window
        self.interval = interval
        self.running = True
        self.overlay = overlay

        # detector instance
        self.detector = None
        # load detector from settings (if exists) or fallback to yolo
        self.load_detector_from_settings()

    def load_detector_from_settings(self) -> bool:
        """
        Попытаться загрузить settings из SETTINGS_FILE и создать детектор.
        Возвращает True, если детектор успешно создан или реконструирован.
        """
        cfg = {}
        if os.path.exists(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
            except Exception as e:
                print(f"[HpAnalyzer] Error reading settings file {SETTINGS_FILE}: {e}")
                cfg = {}

        # determine active detector
        active = cfg.get("active_detector", "yolo")

        # --- Вариант 1: вытащить cfg конкретного детектора ---
        detector_cfg = {}
        if active in cfg:
            detector_cfg = cfg[active]  # dict с template_path, threshold и т.д.
        # ====== ПРИНУДИТЕЛЬНАЯ СМЕРТЬ ======
        if active == "pixel_ratio":
            # считываем из настроек, если есть
            forced_substr = cfg.get("pixel_ratio", {}).get("forced_dead_substring", "")
            if forced_substr:
                detector_cfg["forced_dead_substring"] = forced_substr

        try:
            self.detector = get_detector(active, detector_cfg)
            print(f"[HpAnalyzer] Detector initialized: {active}")
            return True
        except Exception as e:
            print(f"[HpAnalyzer] Failed to initialize detector '{active}': {e}")
            # try fallback to yolo
            try:
                self.detector = get_detector("yolo", cfg.get("yolo", {}))
                print("[HpAnalyzer] Fallback detector 'yolo' initialized")
                return True
            except Exception as e2:
                print(f"[HpAnalyzer] Fallback failed: {e2}")
                self.detector = None
                return False

    def update_detector_settings(self) -> bool:
        """
        Перезагрузить настройки из SETTINGS_FILE и пересоздать детектор.
        Возвращает True, если удалось пересоздать детектор.
        """
        return self.load_detector_from_settings()

    def run(self):
        with mss.mss() as sct:
            while self.running:
                x, y, w, h = self.region
                monitor = sct.monitors[0]
                x = max(monitor["left"], x)
                y = max(monitor["top"], y)
                w = min(w, monitor["width"] - (x - monitor["left"]))
                h = min(h, monitor["height"] - (y - monitor["top"]))

                monitor_region = {"top": y, "left": x, "width": w, "height": h}
                try:
                    img_raw = sct.grab(monitor_region)
                except Exception as e:
                    if not self.running:  # если нажали стоп — сразу выйти
                        break
                    print(f"[HpAnalyzer] grab error: {e}")
                    time.sleep(0.01)
                    continue

                img = np.array(img_raw)
                if self.overlay:
                    self.overlay.update_debug_frame(img)

                if not self.running:
                    break
                img_bgr = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
                if not self.running:
                    break

                status_str = "Цели нет"
                hp_percent = 0.0
                window_box = None
                hp_box = None
                is_player = False  # default

                # run detector
                ts = None
                if self.detector:
                    if not self.running:
                        break

                    try:
                        ts = self.detector.detect(img_bgr)
                    except Exception as e:
                        if not self.running:
                            break
                        print(f"[HpAnalyzer] detector error: {e}")
                        ts = None

                if not self.running:
                    break

                # Safe extraction of is_player from ts.raw (only if ts is not None)
                if ts is None:
                    status_str = "Цели нет"
                    hp_percent = 0.0
                    is_player = False
                else:
                    # ts is TargetStatus
                    # If detector explicitly marks is_player in ts (preferred), use it.
                    # Also support detectors that put it into raw dict.
                    if ts.is_player is not None:
                        is_player = bool(ts.is_player)
                    elif ts.raw and isinstance(ts.raw, dict):
                        is_player = bool(ts.raw.get("is_player", False))
                    else:
                        is_player = False

                    if not ts.found:
                        status_str = "Цели нет"
                        hp_percent = 0.0
                        is_player = False
                    else:
                        # hp percent if available
                        hp_percent = (
                            float(ts.hp_percent) if ts.hp_percent is not None else 0.0
                        )
                        window_box = ts.bbox
                        # try to get hp_box from raw (detectors can provide hp_box)
                        hp_box = None
                        if ts.raw and isinstance(ts.raw, dict):
                            hp_box = (
                                ts.raw.get("hp_box")
                                or ts.raw.get("hp_area")
                                or ts.raw.get("hp_box_coords")
                            )
                        # status string depends on is_player
                        if is_player:
                            status_str = "Игрок в таргете"
                        else:
                            status_str = (
                                "Цель мертва" if hp_percent < 0.5 else "Цель жива"
                            )

                # call callback (GUI expects status string, hp_percent, is_player)
                try:
                    # your GUI already updated callback to accept third arg is_player
                    self.update_callback(status_str, hp_percent, is_player)
                except Exception as e:
                    print(f"[HpAnalyzer] update_callback error: {e}")

                # debug drawing if needed
                if self.debug_window and self.debug_window.winfo_exists():
                    debug_img = img_bgr.copy()
                    if window_box is not None:
                        try:
                            x1, y1, x2, y2 = map(int, window_box)
                            cv2.rectangle(debug_img, (x1, y1), (x2, y2), (0, 255, 0), 2)
                        except Exception:
                            pass
                    if hp_box is not None:
                        try:
                            x1, y1, x2, y2 = map(int, hp_box)
                            cv2.rectangle(debug_img, (x1, y1), (x2, y2), (0, 0, 255), 2)
                        except Exception:
                            pass
                    try:
                        # отправка в debug_window
                        if self.debug_window and self.debug_window.winfo_exists():
                            self.debug_window.after(
                                0, lambda m=debug_img: self.debug_window.update_image(m)
                            )

                        # 🔥 отправка в overlay (ТОЖЕ С КВАДРАТАМИ)
                        if self.overlay and self.overlay.winfo_exists():
                            self.overlay.after(
                                0,
                                lambda m=debug_img: self.overlay.update_debug_frame(m),
                            )

                    except Exception as e:
                        print(f"[HpAnalyzer] debug_window update error: {e}")

                time.sleep(self.interval)

    def stop(self):
        self.running = False
