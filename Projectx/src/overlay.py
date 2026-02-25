import tkinter as tk
from PIL import Image, ImageTk
import ctypes
import cv2


class OverlayWindow(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)

        # Размеры и позиция
        self.geometry("500x200+1400+0")
        self.overrideredirect(True)
        self.attributes("-topmost", True)

        # Делаем прозрачным и кликабельным сквозь
        hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
        ex_style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, ex_style | 0x80000 | 0x20)
        self.config(bg="black")
        self.attributes("-alpha", 0.6)

        # Статусы
        self.status_hp = tk.Label(
            self, text="HP analyzer: OFF", fg="lime", bg="black", font=("Arial", 12)
        )
        self.status_hp.pack(anchor="w")

        self.status_target = tk.Label(
            self, text="Target: none", fg="white", bg="black", font=("Arial", 12)
        )
        self.status_target.pack(anchor="w")

        # Canvas для дебаг-кадра — фиксированного размера
        self.canvas_width = 300
        self.canvas_height = 150
        self.canvas = tk.Canvas(
            self,
            width=self.canvas_width,
            height=self.canvas_height,
            bg="black",
            highlightthickness=0,
        )
        self.canvas.pack()
        self.debug_image = None
        self.image_on_canvas = None

    def set_hp_status(self, enabled):
        if enabled:
            self.status_hp.config(text="HP analyzer: ON", fg="lime")  # зелёный
        else:
            self.status_hp.config(text="HP analyzer: OFF", fg="red")  # красный

    def set_target_status(self, text):
        self.status_target.config(text=f"Target: {text}")

    # overlay.py
    def update_debug_frame(self, cv_img):
        if cv_img is None:
            return

        # Конвертация в RGB
        cv_img_rgb = cv2.cvtColor(cv_img, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(cv_img_rgb)

        # НЕ масштабируем, оставляем оригинал
        self.debug_image = ImageTk.PhotoImage(pil_img)

        # Привязка к левому верхнему углу, объект создаётся только один раз
        if self.image_on_canvas is None:
            self.image_on_canvas = self.canvas.create_image(
                0, 0, anchor="nw", image=self.debug_image
            )
        else:
            self.canvas.itemconfig(self.image_on_canvas, image=self.debug_image)

        # Canvas фиксированного размера, предотвращает "прыгание"
        self.canvas.config(width=self.canvas_width, height=self.canvas_height)
        self.canvas.update_idletasks()
