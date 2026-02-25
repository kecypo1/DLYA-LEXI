# src/character_status/character_analyzer.py
import threading
import time
import mss
import numpy as np
import cv2

from .character_state import update_state


class CharacterAnalyzerThread(threading.Thread):
    def __init__(
        self, region, hp_color, mana_color, tolerance, debug_cb=None, interval=0.2
    ):
        super().__init__(daemon=True)
        self.region = region
        self.hp_color = hp_color
        self.mana_color = mana_color
        self.tolerance = tolerance
        self.interval = interval
        self.debug_cb = debug_cb
        self.running = True

    def stop(self):
        self.running = False

    def _in_color(self, px, target):
        """Проверка, совпадает ли цвет пикселя с целевым, с учётом tolerance"""
        return all(abs(int(px[i]) - int(target[i])) <= self.tolerance for i in range(3))

    def _calc_bar_percent(self, img, color):
        """
        Анализ HP/Mana полосы по всей области:
        - Сканируем всю высоту и ширину
        - Находим минимальный и максимальный x с пикселями target color
        - Учитываем разрывы до max_gap пикселей
        """
        height, width, _ = img.shape
        min_x = None
        max_x = None

        for y in range(height):
            for x in range(width):
                px = img[y, x]
                if self._in_color(px, color):
                    if min_x is None:
                        min_x = x
                    max_x = x

        if min_x is None or max_x is None:
            return 0.0

        # соединяем разрывы
        max_gap = 10
        hits = np.zeros(width, dtype=np.uint8)
        hits[min_x : max_x + 1] = 1
        last = -1
        for i in range(width):
            if hits[i]:
                if last != -1 and i - last <= max_gap:
                    hits[last:i] = 1
                last = i

        filled = hits.sum()
        percent = float(filled) / float(width) * 100.0
        return max(0.0, min(percent, 100.0))

    def run(self):
        with mss.mss() as sct:
            while self.running:
                x, y, w, h = self.region
                img = np.array(sct.grab({"top": y, "left": x, "width": w, "height": h}))
                img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)

                # считаем HP и Mana по всему региону
                hp = self._calc_bar_percent(img, self.hp_color)
                mana = self._calc_bar_percent(img, self.mana_color)

                # обновляем глобальное состояние
                update_state(hp, mana)

                # если есть callback для дебага — вызываем
                if self.debug_cb:
                    self.debug_cb(img, hp, mana)

                time.sleep(self.interval)
