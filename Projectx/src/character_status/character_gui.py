# src/character_status/character_gui.py
import tkinter as tk
from tkinter import messagebox
import json
import os
from src.area_selector import AreaSelector
from .character_analyzer import CharacterAnalyzerThread

SETTINGS_FILE = os.path.join(os.path.dirname(__file__), "character_settings.json")


class CharacterStatusWindow(tk.Toplevel):
    def __init__(self, master, area_selector_cb):
        super().__init__(master)
        self.title("Character Status Analyzer")

        self.region = None
        self.thread = None
        self.area_selector_cb = area_selector_cb

        self.hp_color = (0, 0, 255)
        self.mana_color = (255, 0, 0)
        self.tolerance = 15

        self._load_settings()

        # Настройка интерфейса
        tk.Label(self, text="HP color BGR").pack()
        self.hp_entry = tk.Entry(self)
        self.hp_entry.pack()
        self.hp_entry.insert(0, ",".join(map(str, self.hp_color)))

        tk.Label(self, text="Mana color BGR").pack()
        self.mana_entry = tk.Entry(self)
        self.mana_entry.pack()
        self.mana_entry.insert(0, ",".join(map(str, self.mana_color)))

        tk.Label(self, text="Tolerance").pack()
        self.tol_entry = tk.Entry(self)
        self.tol_entry.pack()
        self.tol_entry.insert(0, str(self.tolerance))

        tk.Button(self, text="Выбрать область", command=self.select_area).pack(pady=5)
        tk.Button(self, text="Запустить анализ", command=self.start).pack()
        tk.Button(self, text="Остановить", command=self.stop).pack()

        self.status = tk.Label(self, text="Ожидание")
        self.status.pack(pady=5)

        self.canvas = tk.Canvas(self, width=400, height=60, bg="black")
        self.canvas.pack()

        # Обработчик закрытия окна
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

    # Загрузка/сохранение настроек
    def _load_settings(self):
        if os.path.exists(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.hp_color = tuple(data.get("hp_color", self.hp_color))
                    self.mana_color = tuple(data.get("mana_color", self.mana_color))
                    self.tolerance = data.get("tolerance", self.tolerance)
            except (json.JSONDecodeError, UnicodeDecodeError):
                print(
                    "[CharacterStatusWindow] Warning: cannot load settings, using defaults"
                )

    def _save_settings(self):
        data = {
            "hp_color": self.hp_color,
            "mana_color": self.mana_color,
            "tolerance": self.tolerance,
        }
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    # Выбор области
    def select_area(self):
        AreaSelector(master=self, on_area_selected=self._on_area)

    def _on_area(self, region):
        self.region = region
        self.status.config(text=f"Область: {region}")

    # Запуск анализа
    def start(self):
        if not self.region:
            messagebox.showwarning("Ошибка", "Не выбрана область")
            return

        try:
            self.hp_color = tuple(map(int, self.hp_entry.get().split(",")))
            self.mana_color = tuple(map(int, self.mana_entry.get().split(",")))
            self.tolerance = int(self.tol_entry.get())
        except ValueError:
            messagebox.showerror(
                "Ошибка", "Неправильный формат цветов или толерантности"
            )
            return

        self._save_settings()
        self.stop()  # остановим предыдущий поток, если был

        self.thread = CharacterAnalyzerThread(
            self.region,
            self.hp_color,
            self.mana_color,
            self.tolerance,
            debug_cb=self.debug_update,
        )
        self.thread.start()
        self.status.config(text="Анализ запущен")

    # Остановка анализа
    def stop(self):
        if self.thread:
            self.thread.stop()
            self.thread = None
            self.status.config(text="Остановлено")

    # -------------------
    # Визуальный дебаг
    # -------------------
    @staticmethod
    def draw_bar(canvas, x, y, width, height, percent, color):
        canvas.create_rectangle(x, y, x + width, y + height, fill="gray")  # фон
        fill_width = int(width * (percent / 100.0))
        canvas.create_rectangle(x, y, x + fill_width, y + height, fill=color)
        canvas.create_text(
            x + width // 2, y + height // 2, text=f"{percent:.1f}%", fill="white"
        )

    def debug_update(self, img, hp_percent, mana_percent):
        # Вызывается из потока анализа
        if not self.winfo_exists():
            return
        self.after(0, lambda: self._draw_bars(hp_percent, mana_percent))

    def _draw_bars(self, hp_percent, mana_percent):
        self.canvas.delete("all")
        # Размеры полосок
        bar_width = 380
        bar_height = 15
        padding = 5
        self.draw_bar(
            self.canvas, 10, padding, bar_width, bar_height, hp_percent, "red"
        )
        self.draw_bar(
            self.canvas, 10, padding + 20, bar_width, bar_height, mana_percent, "blue"
        )
        self.status.config(text=f"HP: {hp_percent:.1f}% | MP: {mana_percent:.1f}%")

    # Закрытие окна
    def on_closing(self):
        self.stop()
        self.destroy()
