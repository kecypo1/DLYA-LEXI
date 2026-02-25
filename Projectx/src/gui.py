import threading
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk
import cv2
import numpy as np
import pyautogui
import os
import time

# central config for controller settings
import config
from overlay import OverlayWindow
from arduino_controller import ArduinoController
from arduino_auto import auto_detect_all_ports
from hp_analyzer import HpAnalyzerThread
from area_selector import AreaSelector
from events import HpActionController
from events_controller_window import EventsControllerWindow, SETTINGS_FILE
from chat_handler import ChatHandlerWindow
from mob_searcher import MobSearcher
from character_status.character_gui import CharacterStatusWindow


class HpDebugWindow(tk.Toplevel):
    """
    Окно для отладки HP анализа — отображает текущий кадр с выделением области.
    """

    def __init__(self, master):
        super().__init__(master)
        self.title("Отладка HP Анализатора")
        self.canvas = tk.Canvas(self, width=640, height=480, bg="black")
        self.canvas.pack(padx=10, pady=10)
        self.photo_image = None
        self.img_on_canvas = None

        # ... внутри __init__ после других self.*_btn.pack()

    def update_image(self, cv_img):
        # Конвертируем BGR OpenCV изображение в RGB и отображаем в Tkinter Canvas
        cv_img_rgb = cv2.cvtColor(cv_img, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(cv_img_rgb)
        self.photo_image = ImageTk.PhotoImage(image=pil_img)
        if self.img_on_canvas is None:
            self.img_on_canvas = self.canvas.create_image(
                0, 0, anchor=tk.NW, image=self.photo_image
            )
        else:
            self.canvas.itemconfig(self.img_on_canvas, image=self.photo_image)
        self.update_idletasks()


class Interface(tk.Tk):
    """
    Основной класс GUI приложения.
    """

    def __init__(self, arduino_ports, key_names, on_select_area, on_arduino_found):
        super().__init__()
        self.title("projectx")
        self.overlay = OverlayWindow(self)

        self.minsize(400, 400)
        self.resizable(True, True)
        self.chat_handler_window = None  # ссылка на окно, чтобы не открывать повторно
        self.open_chat_handler_btn = tk.Button(
            self, text="Открыть обработчик чата", command=self.open_chat_handler_window
        )
        self.open_chat_handler_btn.pack(pady=10)

        # Кнопка открытия окна статуса персонажа
        self.character_status_btn = tk.Button(
            self, text="Статус персонажа", command=self.open_character_status
        )
        self.character_status_btn.pack(pady=10)

        # Колбэки
        self.on_select_area = on_select_area
        self.on_arduino_found = on_arduino_found

        # Списки и переменные
        self.arduino_ports = arduino_ports.copy()
        self.key_names = key_names
        self.selected_area = None
        self.hp_analyzer_thread = None
        self.hp_debug_window = None
        self.arduino = None  # Экземпляр ArduinoController

        # Метка статуса
        self.status_label = tk.Label(self, text="Статус: Инициализация...")
        self.status_label.pack(pady=5)

        # Кнопка открытия окна контроллера событий
        self.events_window = None
        self.open_events_btn = tk.Button(
            self,
            text="Открыть окно контроллера событий",
            command=self.open_events_controller_window,
        )
        self.open_events_btn.pack(pady=10)

        # Выбор порта Arduino
        tk.Label(self, text="Выберите порт Arduino:").pack()
        self.port_var = tk.StringVar()
        self.port_combo = ttk.Combobox(
            self,
            values=self.arduino_ports,
            textvariable=self.port_var,
            state="readonly",
        )
        if self.arduino_ports:
            self.port_combo.current(0)
        self.port_combo.pack(pady=5)
        self.port_combo.bind("<<ComboboxSelected>>", self.on_port_selected)

        # Выбор клавиши для отправки
        tk.Label(self, text="Выберите клавишу:").pack()
        self.key_var = tk.StringVar()
        self.key_combo = ttk.Combobox(
            self, values=self.key_names, textvariable=self.key_var, state="readonly"
        )
        if self.key_names:
            self.key_combo.current(0)
        self.key_combo.pack(pady=5)

        # Кнопка отправки команды вручную
        self.send_btn = tk.Button(
            self, text="Отправить команду", command=self.send_command
        )
        self.send_btn.pack(pady=10)

        # Кнопка выбора области экрана
        self.area_btn = tk.Button(
            self, text="Выбрать область экрана", command=self.start_select_area
        )
        self.area_btn.pack(pady=10)

        # Кнопки запуска и остановки HP анализа
        self.hp_start_btn = tk.Button(
            self, text="Запустить анализ HP", command=self.start_hp_analysis
        )
        self.hp_start_btn.pack(pady=10)

        self.hp_stop_btn = tk.Button(
            self,
            text="Остановить анализ HP",
            command=self.stop_hp_analysis,
            state=tk.DISABLED,
        )
        self.hp_stop_btn.pack(pady=5)

        # Инициализация контроллера событий HpActionController с настройками из config
        try:
            cfg = config.load_config()
        except Exception as e:
            print(f"[GUI] Error loading config: {e}")
            cfg = {}

        self.hp_action_controller = HpActionController(
            send_command_callback=self.send_key_to_arduino,
            spoil_key=cfg.get("spoil_key", "F2"),
            no_target_command=cfg.get("no_target_command", []),
            dead_target_command=cfg.get("dead_target_command", []),
            alive_target_command=cfg.get("alive_target_command", []),
            far_target_command=cfg.get("far_target_command", []),
            spoil_enabled=cfg.get("spoil_enabled", True),
            cooldown_sec=cfg.get("cooldown_sec", 0.5),
            hp_stable_threshold_sec=cfg.get("hp_stable_threshold_sec", 2.0),
            hp_change_epsilon=cfg.get("hp_change_epsilon", 0.01),
            far_transient=cfg.get("far_transient", True),
        )

        # Запуск автоопределения Arduino портов
        self.start_auto_detect()

        # Обработка закрытия окна
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

    def start_mob_search(self):
        if self.selected_area is None:
            messagebox.showwarning("Ошибка", "Сначала выберите область экрана")
            return

        # Определяем области для исключения (пример, подкорректируй под свою разметку)
        x, y, w, h = self.selected_area
        exclude_rects = [
            (w // 2 - 100, h // 2 - 50, 200, 100),  # центр - ник персонажа
            (0, h // 2, w // 4, h // 2),  # левый нижний - чат
        ]

        # Запуск поиска в отдельном потоке, чтобы не блокировать GUI
        threading.Thread(
            target=self.mob_search_thread, args=(x, y, w, h, exclude_rects), daemon=True
        ).start()

    def open_character_status(self):
        CharacterStatusWindow(self, AreaSelector)

    def mob_search_thread(self, x, y, w, h, exclude_rects):
        if not self.mob_searcher:
            self.after(
                0,
                lambda: messagebox.showinfo(
                    "Результат", "MobSearcher не инициализирован"
                ),
            )
            return

        monitor_region = {"top": y, "left": x, "width": w, "height": h}
        targets = self.mob_searcher.search(
            monitor_region, exclude_rects, arduino_controller=self.arduino
        )

        if targets:
            self.after(
                0,
                lambda: messagebox.showinfo(
                    "Результат", f"Найдено целей: {len(targets)}"
                ),
            )
        else:
            self.after(0, lambda: messagebox.showinfo("Результат", "Целей не найдено"))

    def open_events_controller_window(self):
        if self.events_window is None or not self.events_window.winfo_exists():
            # Передаём callback, чтобы при сохранении настроек событий детектор мог быть обновлён
            self.events_window = EventsControllerWindow(
                self,
                self.hp_action_controller,
                on_settings_saved=self.apply_detector_settings,
            )
        else:
            self.events_window.lift()
            self.events_window.focus_set()

    def apply_detector_settings(self):
        """
        Callback — вызывается, когда EventsControllerWindow сохранил настройки.
        Если анализ HP запущен, просим hp_analyzer пересоздать детектор по новым настройкам.
        """
        print("[GUI] apply_detector_settings called")
        if (
            self.hp_analyzer_thread
            and getattr(self.hp_analyzer_thread, "is_alive", lambda: False)()
        ):
            try:
                reloaded = False
                # hp_analyzer имеет метод update_detector_settings
                if hasattr(self.hp_analyzer_thread, "update_detector_settings"):
                    reloaded = self.hp_analyzer_thread.update_detector_settings()
                if reloaded:
                    print("[GUI] Detector settings applied to running analyzer")
                else:
                    print(
                        "[GUI] Detector settings saved but analyzer reported no change or failed to reload"
                    )
            except Exception as e:
                print(f"[GUI] Error applying detector settings: {e}")
        else:
            print(
                "[GUI] Analyzer not running — settings saved and will be used on next start"
            )

    def open_chat_handler_window(self):
        self.chat_handler_window = ChatHandlerWindow(
            self, hp_action_controller=self.hp_action_controller
        )

        if (
            self.chat_handler_window is None
            or not self.chat_handler_window.winfo_exists()
        ):
            self.chat_handler_window = ChatHandlerWindow(self)
        else:
            self.chat_handler_window.lift()
            self.chat_handler_window.focus_set()

    def start_auto_detect(self):
        """
        Запуск автоопределения Arduino портов в отдельном потоке.
        """

        def detect():
            self.after(
                0, lambda: self.status_label.config(text="Статус: Поиск Arduino...")
            )

            def on_port_found(port):
                self.after(0, lambda: self.handle_arduino_found(port))

            auto_detect_all_ports(on_port_found)
            self.after(
                0, lambda: self.status_label.config(text="Статус: Поиск завершён")
            )

        threading.Thread(target=detect, daemon=True).start()

    def handle_arduino_found(self, port):
        """
        Обработка найденного Arduino порта:
        добавление в список, установка выбранного порта и создание ArduinoController.
        """
        if port not in self.arduino_ports:
            self.arduino_ports.append(port)
            self.port_combo["values"] = self.arduino_ports
        self.port_var.set(port)
        if self.arduino:
            self.arduino.close()
        self.arduino = ArduinoController(port)
        self.status_label.config(text=f"Arduino найден на порту: {port}")
        if self.on_arduino_found:
            self.on_arduino_found(port)

    def on_port_selected(self, event=None):
        """
        Обработка выбора порта вручную пользователем.
        """
        port = self.port_var.get()
        if self.arduino:
            self.arduino.close()
        if port:
            self.arduino = ArduinoController(port)
            print(f"[GUI] ArduinoController создан для порта {port}")

    def send_key_to_arduino(self, key_name):
        """
        Отправка команды на Arduino через ArduinoController.
        """
        if self.arduino:
            self.arduino.send_key_by_name(key_name)
        else:
            print("Arduino не подключен!")

    def send_command(self):
        """
        Отправка выбранной вручную команды на Arduino.
        """
        key = self.key_var.get()
        if self.arduino and key:
            self.arduino.send_key_by_name(key)
        else:
            messagebox.showwarning("Ошибка", "Выберите порт и клавишу")

    def start_select_area(self):
        """
        Запуск выбора области экрана.
        """
        AreaSelector(self, self.handle_area_selected)

    def handle_area_selected(self, selected_area):
        """
        Обработка выбранной области экрана.
        """
        self.selected_area = selected_area
        self.status_label.config(text=f"Выбрана область: {self.selected_area}")
        if self.hp_analyzer_thread and self.hp_analyzer_thread.is_alive():
            self.stop_hp_analysis()
        if self.on_select_area:
            self.on_select_area(selected_area)

    def start_hp_analysis(self):
        """
        Запуск анализа HP.
        """
        self.overlay.set_hp_status(True)
        if self.selected_area is None:
            messagebox.showwarning("Ошибка", "Сначала выберите область экрана")
            return
        if self.hp_analyzer_thread and self.hp_analyzer_thread.is_alive():
            messagebox.showinfo("Информация", "Анализ уже запущен")
            return
        if self.hp_debug_window is None or not self.hp_debug_window.winfo_exists():
            self.hp_debug_window = HpDebugWindow(self)
        self.hp_analyzer_thread = HpAnalyzerThread(
            self.selected_area,
            self.hp_analysis_callback,
            debug_window=self.hp_debug_window,
            interval=0.2,
            overlay=self.overlay,
        )

        self.hp_analyzer_thread.start()
        self.status_label.config(text="Анализ HP запущен")
        self.hp_start_btn.config(state=tk.DISABLED)
        self.hp_stop_btn.config(state=tk.NORMAL)

    def stop_hp_analysis(self):
        """
        Остановка анализа HP.
        """
        self.overlay.set_hp_status(False)
        if self.hp_analyzer_thread:
            self.hp_analyzer_thread.stop()
            self.hp_analyzer_thread.join()
            self.hp_analyzer_thread = None
            self.status_label.config(text="Анализ HP остановлен")
            self.hp_start_btn.config(state=tk.NORMAL)
            self.hp_stop_btn.config(state=tk.DISABLED)

    def hp_analysis_callback(self, status, hp_percent, is_player, cv_frame=None):
        def update():
            # Обновляем overlay только если есть кадр

            # Обновляем статус цели
            self.overlay.set_target_status(status)

            # Лог в overlay

            # Обновляем статус в главном окне
            self.status_label.config(text=f"{status} | HP: {hp_percent:.2f}%")

            # Слежение за новой целью
            previous_status = getattr(self, "_previous_status", None)
            new_target = False
            if previous_status == "Цели нет" and status == "Цель жива":
                new_target = True
            if previous_status == "Цель мертва" and status == "Цель жива":
                new_target = True
            self._previous_status = status

            # Обновляем HpActionController
            state_map = {
                "Цели нет": "no_target",
                "Цель мертва": "dead_target",
                "Цель жива": "alive_target",
            }
            state = state_map.get(status, "no_target")
            self.hp_action_controller.update(state, hp_percent)

            if new_target and getattr(self, "spoil_manager", None):
                self.spoil_manager.on_new_target()
                self.spoil_manager.try_spoil()

        self.after(0, update)

        self.after(0, update)

    def on_closing(self):
        """
        Обработка закрытия окна — корректное завершение потоков и закрытие порта.
        """
        self.stop_hp_analysis()
        if self.arduino:
            self.arduino.close()
        self.hp_action_controller.stop()
        self.destroy()


if __name__ == "__main__":
    arduino_ports = []
    key_names = [
        "1",
        "PP",
        "2",
        "3",
        "F1",
        "F2",
        "F3",
        "F4",
        "F5",
        "F6",
        "F7",
        "F8",
        "F9",
        "F10",
        "F11",
        "F12",
    ]

    app = Interface(
        arduino_ports=arduino_ports,
        key_names=key_names,
        on_select_area=lambda sel: print("Selected area:", sel),
        on_arduino_found=lambda port: print(f"Arduino on {port}"),
    )
    app.mainloop()
