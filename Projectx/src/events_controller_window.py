import tkinter as tk
from tkinter import ttk, filedialog
import json
import os

SETTINGS_FILE = os.path.join(os.path.dirname(__file__), "events_settings.json")


class EventsControllerWindow(tk.Toplevel):
    def __init__(self, master, hp_action_controller, on_settings_saved=None):
        super().__init__(master)
        self.title("Контроллер событий HP")
        self.resizable(True, True)
        self.hp_action_controller = hp_action_controller
        self.on_settings_saved = on_settings_saved

        # ---------- Скроллируемая область ----------
        self.canvas = tk.Canvas(self)
        self.scrollbar = tk.Scrollbar(
            self, orient=tk.VERTICAL, command=self.canvas.yview
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.frame = tk.Frame(self.canvas)
        self.canvas.create_window((0, 0), window=self.frame, anchor="nw")
        self.frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

        self._create_widgets()
        self.load_settings()

        # подгонка окна
        self.update_idletasks()
        w = min(self.winfo_reqwidth(), self.winfo_screenwidth() - 100)
        h = min(self.winfo_reqheight(), self.winfo_screenheight() - 100)
        self.geometry(f"{w}x{h}")
        self.minsize(400, 400)

    def on_spoil_key_changed(self, *args):
        if hasattr(self.hp_action_controller, "set_spoil_key"):
            self.hp_action_controller.set_spoil_key(self.spoil_key_var.get())

    def on_sweep_key_changed(self, *args):
        if hasattr(self.hp_action_controller, "set_sweep_key"):
            self.hp_action_controller.set_sweep_key(self.sweep_key_var.get())

    def _on_mousewheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _create_widgets(self):
        # ---------------- Игнор игроков ----------------
        self.ignore_players_var = tk.BooleanVar()
        self.ignore_players_cb = tk.Checkbutton(
            self.frame,
            text="Игнорировать игроков",
            variable=self.ignore_players_var,
            command=self.on_ignore_players_changed,
        )
        self.ignore_players_cb.pack(anchor="w", padx=10, pady=(10, 0))

        self.ignore_players_command_var = tk.StringVar()
        self.ignore_players_command_entry = tk.Entry(
            self.frame, textvariable=self.ignore_players_command_var, state="disabled"
        )
        self.ignore_players_command_entry.pack(fill=tk.X, padx=20, pady=(0, 5))
        self.ignore_players_command_var.trace_add(
            "write", self.on_ignore_players_command_changed
        )

        # ---------------- Команды HP ----------------
        def create_labeled_entry(label_text, default=""):
            tk.Label(self.frame, text=label_text).pack(anchor="w", padx=10, pady=(6, 0))
            var = tk.StringVar(value=default)
            entry = tk.Entry(self.frame, textvariable=var)
            entry.pack(fill=tk.X, padx=10)
            return var, entry

        self.no_target_var, _ = create_labeled_entry(
            "Команда при отсутствии цели (разделитель ';')"
        )
        self.dead_target_var, _ = create_labeled_entry(
            "Команда при мёртвой цели (разделитель ';')"
        )
        self.alive_target_var, _ = create_labeled_entry(
            "Команда при живой цели (разделитель ';')"
        )

        self.cooldown_var = tk.DoubleVar()
        tk.Label(self.frame, text="Cooldown (сек)").pack(
            anchor="w", padx=10, pady=(6, 0)
        )
        tk.Entry(self.frame, textvariable=self.cooldown_var).pack(fill=tk.X, padx=10)

        # ---------------- Spoil ----------------
        self.frame_spoil = tk.Frame(self.frame)
        self.frame_spoil.pack(fill=tk.X, padx=10, pady=(6, 0))
        self.spoil_enabled_var = tk.BooleanVar()
        self.spoil_cb = tk.Checkbutton(
            self.frame_spoil,
            text="Включить спойл мобов",
            variable=self.spoil_enabled_var,
            command=self.on_spoil_enabled_changed,
        )
        self.spoil_cb.pack(anchor="w")

        self.spoil_key_var = tk.StringVar()
        self.spoil_key_entry = tk.Entry(
            self.frame_spoil, textvariable=self.spoil_key_var
        )
        self.sweep_key_var = tk.StringVar()
        self.sweep_key_entry = tk.Entry(
            self.frame_spoil, textvariable=self.sweep_key_var
        )
        self.spoil_key_var.trace_add("write", self.on_spoil_key_changed)
        self.sweep_key_var.trace_add("write", self.on_sweep_key_changed)

        # ---------------- Far target и HP thresholds ----------------
        self.far_target_var, _ = create_labeled_entry(
            "Команда при далёкой цели (far_target)"
        )
        self.hp_stable_var = tk.DoubleVar(value=2.0)
        tk.Label(self.frame, text="Время стабильности HP (сек)").pack(
            anchor="w", padx=10, pady=(6, 0)
        )
        tk.Entry(self.frame, textvariable=self.hp_stable_var).pack(fill=tk.X, padx=10)
        self.hp_epsilon_var = tk.DoubleVar(value=0.01)
        tk.Label(self.frame, text="Чувствительность изменения HP (epsilon)").pack(
            anchor="w", padx=10, pady=(6, 0)
        )
        tk.Entry(self.frame, textvariable=self.hp_epsilon_var).pack(fill=tk.X, padx=10)
        self.far_transient_var = tk.BooleanVar()
        tk.Checkbutton(
            self.frame,
            text="far — одноразовое действие (transient)",
            variable=self.far_transient_var,
        ).pack(anchor="w", padx=10, pady=(6, 0))

        # ---------------- Detector selection ----------------
        tk.Label(self.frame, text="Выбор метода определения цели:").pack(
            anchor="w", padx=10, pady=(6, 0)
        )
        self.detector_var = tk.StringVar()
        self.detector_combo = ttk.Combobox(
            self.frame,
            values=["yolo", "scryde_like", "pixel_ratio"],
            textvariable=self.detector_var,
            state="readonly",
        )
        self.detector_combo.pack(fill=tk.X, padx=10, pady=(0, 5))
        self.detector_var.trace_add("write", lambda *a: self.update_detector_frames())

        # ---------------- ScrydeLike ----------------
        self.frame_scry = tk.Frame(self.frame)
        self.frame_scry.pack(fill=tk.X, padx=10, pady=(6, 0))
        self.scry_template_var = tk.StringVar()
        tk.Label(
            self.frame_scry, text="ScrydeLike: шаблон (крестик) — путь к PNG"
        ).pack(anchor="w")
        frm = tk.Frame(self.frame_scry)
        frm.pack(fill=tk.X)
        tk.Entry(frm, textvariable=self.scry_template_var).pack(
            side=tk.LEFT, fill=tk.X, expand=True
        )
        tk.Button(frm, text="Обзор", command=self.browse_scry_template).pack(
            side=tk.LEFT, padx=5
        )
        self.scry_threshold_var = tk.DoubleVar(value=0.85)
        tk.Label(self.frame_scry, text="ScrydeLike: чувствительность к крестику").pack(
            anchor="w"
        )
        tk.Entry(self.frame_scry, textvariable=self.scry_threshold_var).pack(fill=tk.X)
        self.scry_cp_full_var = tk.StringVar(value="#FFD700")
        self.scry_cp_empty_var = tk.StringVar(value="#202020")
        tk.Label(self.frame_scry, text="ScrydeLike: CP full HEX").pack(anchor="w")
        tk.Entry(self.frame_scry, textvariable=self.scry_cp_full_var).pack(fill=tk.X)
        tk.Label(self.frame_scry, text="ScrydeLike: CP empty HEX").pack(anchor="w")
        tk.Entry(self.frame_scry, textvariable=self.scry_cp_empty_var).pack(fill=tk.X)
        self.scry_tolerance_var = tk.IntVar(value=18)
        tk.Label(self.frame_scry, text="ScrydeLike: color tolerance (int)").pack(
            anchor="w"
        )
        tk.Entry(self.frame_scry, textvariable=self.scry_tolerance_var).pack(fill=tk.X)

        # ---------------- PixelRatio ----------------
        self.frame_pr = tk.Frame(self.frame)
        self.frame_pr.pack(fill=tk.X, padx=10, pady=(6, 0))
        self.pr_template_var = tk.StringVar()
        tk.Label(self.frame_pr, text="PixelRatio: шаблон (крестик) — путь к PNG").pack(
            anchor="w"
        )
        frm = tk.Frame(self.frame_pr)
        frm.pack(fill=tk.X)
        tk.Entry(frm, textvariable=self.pr_template_var).pack(
            side=tk.LEFT, fill=tk.X, expand=True
        )
        tk.Button(frm, text="Обзор", command=self.browse_pr_template).pack(
            side=tk.LEFT, padx=5
        )
        self.pr_threshold_var = tk.DoubleVar(value=0.85)
        tk.Label(self.frame_pr, text="PixelRatio: точность крестика").pack(anchor="w")
        tk.Entry(self.frame_pr, textvariable=self.pr_threshold_var).pack(fill=tk.X)
        self.pr_hp_full_var = tk.StringVar(value="#FF0000")
        self.pr_hp_bg_var = tk.StringVar(value="#330000")
        tk.Label(self.frame_pr, text="PixelRatio: Полное HP").pack(anchor="w")
        tk.Entry(self.frame_pr, textvariable=self.pr_hp_full_var).pack(fill=tk.X)
        tk.Label(self.frame_pr, text="PixelRatio: HP bg HEX").pack(anchor="w")
        tk.Entry(self.frame_pr, textvariable=self.pr_hp_bg_var).pack(fill=tk.X)
        self.pr_tolerance_var = tk.IntVar(value=12)
        tk.Label(self.frame_pr, text="PixelRatio: color tolerance (int)").pack(
            anchor="w"
        )
        tk.Entry(self.frame_pr, textvariable=self.pr_tolerance_var).pack(fill=tk.X)
        tk.Label(self.frame_pr, text="Скипать цели с фрагментом имени").pack(anchor="w")
        self.pr_forced_dead_var = tk.StringVar()
        tk.Entry(self.frame_pr, textvariable=self.pr_forced_dead_var).pack(fill=tk.X)

        # ---------------- Buttons ----------------
        self.save_btn = tk.Button(
            self.frame, text="Сохранить настройки", command=self.save_settings
        )
        self.save_btn.pack(pady=10)
        self.toggle_btn = tk.Button(
            self.frame, text="Старт обработки", command=self.toggle_processing
        )
        self.toggle_btn.pack(pady=5)
        self.status_label = tk.Label(self.frame, text="Обработка событий: ВЫКЛ")
        self.status_label.pack(pady=10)

        self.update_toggle_button()
        self.update_detector_frames()
        self.update_spoil_frame()

    # ----------------- Event handlers -----------------
    def on_ignore_players_changed(self):
        state = "normal" if self.ignore_players_var.get() else "disabled"
        self.ignore_players_command_entry.config(state=state)
        if hasattr(self.hp_action_controller, "set_ignore_players"):
            self.hp_action_controller.set_ignore_players(self.ignore_players_var.get())
        if hasattr(self.hp_action_controller, "set_ignore_players_command"):
            self.hp_action_controller.set_ignore_players_command(
                self.ignore_players_command_var.get()
            )

    def on_ignore_players_command_changed(self, *args):
        if hasattr(self.hp_action_controller, "set_ignore_players_command"):
            self.hp_action_controller.set_ignore_players_command(
                self.ignore_players_command_var.get()
            )

    def on_spoil_enabled_changed(self):
        if hasattr(self.hp_action_controller, "set_spoil_enabled"):
            self.hp_action_controller.set_spoil_enabled(self.spoil_enabled_var.get())
        self.update_spoil_frame()

    # ----------------- Detector frames -----------------
    def update_detector_frames(self):
        val = self.detector_var.get()
        self.frame_scry.pack_forget()
        self.frame_pr.pack_forget()
        if val == "scryde_like":
            self.frame_scry.pack(fill=tk.X, padx=10, pady=(6, 0))
        elif val == "pixel_ratio":
            self.frame_pr.pack(fill=tk.X, padx=10, pady=(6, 0))

    def update_spoil_frame(self):
        if self.spoil_enabled_var.get():
            self.spoil_key_entry.pack(fill=tk.X, padx=10, pady=(2, 2))
            self.sweep_key_entry.pack(fill=tk.X, padx=10, pady=(2, 2))
        else:
            self.spoil_key_entry.pack_forget()
            self.sweep_key_entry.pack_forget()

    # ----------------- File browse -----------------
    def browse_scry_template(self):
        path = filedialog.askopenfilename(
            title="Выберите шаблон ScrydeLike (PNG/JPG)",
            filetypes=[("Images", "*.png;*.jpg;*.jpeg;*.bmp"), ("All files", "*.*")],
        )
        if path:
            self.scry_template_var.set(path)

    def browse_pr_template(self):
        path = filedialog.askopenfilename(
            title="Выберите шаблон PixelRatio (PNG/JPG)",
            filetypes=[("Images", "*.png;*.jpg;*.jpeg;*.bmp"), ("All files", "*.*")],
        )
        if path:
            self.pr_template_var.set(path)

    # ----------------- Load / Save -----------------
    def _to_list(self, s):
        return [x.strip() for x in s.split(";") if x.strip()] if s else []

    def load_settings(self):
        if os.path.exists(SETTINGS_FILE):
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.ignore_players_var.set(bool(data.get("ignore_players", False)))
            self.ignore_players_command_var.set(data.get("ignore_players_command", ""))
            self.no_target_var.set(";".join(data.get("no_target_command", [])))
            self.dead_target_var.set(";".join(data.get("dead_target_command", [])))
            self.alive_target_var.set(";".join(data.get("alive_target_command", [])))
            self.cooldown_var.set(data.get("cooldown_sec", 0.5))
            self.spoil_enabled_var.set(data.get("spoil_enabled", False))
            self.spoil_key_var.set(data.get("spoil_key", ""))
            self.sweep_key_var.set(data.get("sweep_key", ""))
            self.far_target_var.set(";".join(data.get("far_target_command", [])))
            self.hp_stable_var.set(data.get("hp_stable_threshold_sec", 2.0))
            self.hp_epsilon_var.set(data.get("hp_change_epsilon", 0.01))
            self.far_transient_var.set(data.get("far_transient", True))
            self.detector_var.set(data.get("active_detector", "yolo"))

            scry = data.get("scryde_like", {})
            self.scry_template_var.set(scry.get("template_path", ""))
            self.scry_threshold_var.set(float(scry.get("template_threshold", 0.85)))
            self.scry_cp_full_var.set(scry.get("cp_full_hex", "#FFD700"))
            self.scry_cp_empty_var.set(scry.get("cp_empty_hex", "#202020"))
            self.scry_tolerance_var.set(int(scry.get("color_tolerance", 18)))

            pr = data.get("pixel_ratio", {})
            self.pr_forced_dead_var.set(pr.get("forced_dead_substring", ""))
            self.pr_template_var.set(pr.get("template_path", ""))
            self.pr_threshold_var.set(float(pr.get("template_threshold", 0.85)))
            self.pr_hp_full_var.set(pr.get("hp_full_hex", "#FF0000"))
            self.pr_hp_bg_var.set(pr.get("hp_bg_hex", "#330000"))
            self.pr_tolerance_var.set(int(pr.get("color_tolerance", 12)))
        self.on_spoil_key_changed()
        self.on_sweep_key_changed()

        self.update_detector_frames()
        self.update_spoil_frame()

    def save_settings(self):
        data = {
            "no_target_command": self._to_list(self.no_target_var.get()),
            "ignore_players": self.ignore_players_var.get(),
            "ignore_players_command": self.ignore_players_command_var.get(),
            "dead_target_command": self._to_list(self.dead_target_var.get()),
            "alive_target_command": self._to_list(self.alive_target_var.get()),
            "cooldown_sec": self.cooldown_var.get(),
            "spoil_enabled": self.spoil_enabled_var.get(),
            "spoil_key": self.spoil_key_var.get(),
            "sweep_key": self.sweep_key_var.get(),
            "far_target_command": self._to_list(self.far_target_var.get()),
            "hp_stable_threshold_sec": self.hp_stable_var.get(),
            "hp_change_epsilon": self.hp_epsilon_var.get(),
            "far_transient": self.far_transient_var.get(),
            "active_detector": self.detector_var.get(),
            "scryde_like": {
                "template_path": self.scry_template_var.get(),
                "template_threshold": float(self.scry_threshold_var.get()),
                "cp_full_hex": self.scry_cp_full_var.get(),
                "cp_empty_hex": self.scry_cp_empty_var.get(),
                "color_tolerance": int(self.scry_tolerance_var.get()),
            },
            "pixel_ratio": {
                "forced_dead_substring": self.pr_forced_dead_var.get().strip(),
                "template_path": self.pr_template_var.get(),
                "template_threshold": float(self.pr_threshold_var.get()),
                "hp_full_hex": self.pr_hp_full_var.get(),
                "hp_bg_hex": self.pr_hp_bg_var.get(),
                "color_tolerance": int(self.pr_tolerance_var.get()),
            },
        }
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        self.status_label.config(text=f"Настройки сохранены ({SETTINGS_FILE})")
        if callable(self.on_settings_saved):
            self.on_settings_saved()

    # ----------------- HP Controller -----------------
    def toggle_processing(self):
        if getattr(self.hp_action_controller, "enabled", False):
            self.hp_action_controller.stop()
        else:
            self.hp_action_controller.start()
        self.update_toggle_button()

    def update_toggle_button(self):
        if getattr(self.hp_action_controller, "enabled", False):
            self.toggle_btn.config(text="Стоп обработки")
            self.status_label.config(text="Обработка событий: ВКЛ")
        else:
            self.toggle_btn.config(text="Старт обработки")
            self.status_label.config(text="Обработка событий: ВЫКЛ")
