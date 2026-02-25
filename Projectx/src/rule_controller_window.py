import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import json
import os

RULES_FILE = "rules_presets.json"  # файл для хранения пресетов правил


class RuleFrame(tk.Frame):
    def __init__(self, master, rule_data, remove_callback):
        super().__init__(master, relief=tk.RIDGE, bd=2, padx=5, pady=5)
        self.remove_callback = remove_callback

        # Защита от старого формата: если пришла строка, преобразуем в dict
        if isinstance(rule_data, str):
            rule_data = {"state": rule_data}
        elif not isinstance(rule_data, dict):
            rule_data = {}

        # Состояние цели
        self.state_var = tk.StringVar(value=rule_data.get("state", "alive_target"))
        tk.Label(self, text="Состояние:").grid(row=0, column=0, sticky="w")
        self.state_cb = ttk.Combobox(
            self,
            textvariable=self.state_var,
            values=["alive_target", "dead_target", "no_target", "far_target"],
            state="readonly",
        )
        self.state_cb.grid(row=0, column=1, sticky="ew")

        # Обработка HP
        self.hp_enabled_var = tk.BooleanVar(value=rule_data.get("hp_enabled", False))
        tk.Checkbutton(
            self,
            text="Обрабатывать HP",
            variable=self.hp_enabled_var,
            command=self.toggle_hp_fields,
        ).grid(row=1, column=0, sticky="w")

        self.hp_min_var = tk.DoubleVar(value=rule_data.get("hp_min", 0))
        self.hp_max_var = tk.DoubleVar(value=rule_data.get("hp_max", 100))
        self.hp_min_entry = tk.Entry(self, textvariable=self.hp_min_var, width=5)
        self.hp_max_entry = tk.Entry(self, textvariable=self.hp_max_var, width=5)
        tk.Label(self, text="HP мин:").grid(row=1, column=1, sticky="w")
        self.hp_min_entry.grid(row=1, column=2)
        tk.Label(self, text="HP макс:").grid(row=1, column=3, sticky="w")
        self.hp_max_entry.grid(row=1, column=4)

        # Обработка имени цели
        self.name_enabled_var = tk.BooleanVar(
            value=rule_data.get("name_enabled", False)
        )
        tk.Checkbutton(
            self,
            text="Фильтр по имени",
            variable=self.name_enabled_var,
            command=self.toggle_name_field,
        ).grid(row=2, column=0, sticky="w")

        self.name_var = tk.StringVar(value=rule_data.get("target_name", ""))
        self.name_entry = tk.Entry(self, textvariable=self.name_var)
        self.name_entry.grid(row=2, column=1, columnspan=2, sticky="ew")

        # Кнопка удаления
        self.remove_btn = tk.Button(self, text="Удалить", command=self.remove_rule)
        self.remove_btn.grid(row=0, column=5, rowspan=3, padx=5)

        # Скрываем поля если чекбоксы выключены
        self.toggle_hp_fields()
        self.toggle_name_field()

        self.columnconfigure(1, weight=1)
        self.columnconfigure(2, weight=1)

    def toggle_hp_fields(self):
        if self.hp_enabled_var.get():
            self.hp_min_entry.grid()
            self.hp_max_entry.grid()
        else:
            self.hp_min_entry.grid_remove()
            self.hp_max_entry.grid_remove()

    def toggle_name_field(self):
        if self.name_enabled_var.get():
            self.name_entry.grid()
        else:
            self.name_entry.grid_remove()

    def remove_rule(self):
        if self.remove_callback:
            self.remove_callback(self)

    def get_rule_data(self):
        return {
            "state": self.state_var.get(),
            "hp_enabled": self.hp_enabled_var.get(),
            "hp_min": self.hp_min_var.get(),
            "hp_max": self.hp_max_var.get(),
            "name_enabled": self.name_enabled_var.get(),
            "target_name": self.name_var.get(),
        }


class RuleControllerWindow(tk.Toplevel):
    def __init__(self, master, send_command_callback):
        super().__init__(master)
        self.title("Rule-Based Controller")
        self.send_command_callback = send_command_callback

        # Скроллable frame
        self.canvas = tk.Canvas(self, borderwidth=0)
        self.frame = tk.Frame(self.canvas)
        self.vsb = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vsb.set)

        self.vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.create_window((0, 0), window=self.frame, anchor="nw")
        self.frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )

        # Кнопки управления
        btn_frame = tk.Frame(self)
        btn_frame.pack(fill="x", pady=5)
        tk.Button(btn_frame, text="Добавить правило", command=self.add_rule).pack(
            side="left", padx=5
        )
        tk.Button(btn_frame, text="Сохранить пресет", command=self.save_rules).pack(
            side="left", padx=5
        )
        tk.Button(btn_frame, text="Загрузить пресет", command=self.load_rules).pack(
            side="left", padx=5
        )

        self.rules = []

        # Автозагрузка из файла при старте
        self.load_rules()

    def add_rule(self, rule_data=None):
        rule_data = rule_data or {}
        rf = RuleFrame(self.frame, rule_data, remove_callback=self.remove_rule)
        rf.pack(fill="x", pady=2, padx=2)
        self.rules.append(rf)
        self.update_idletasks()

    def remove_rule(self, rule_frame):
        if rule_frame in self.rules:
            rule_frame.destroy()
            self.rules.remove(rule_frame)

    def save_rules(self):
        rules_data = [r.get_rule_data() for r in self.rules]
        file_path = filedialog.asksaveasfilename(
            defaultextension=".json", filetypes=[("JSON files", "*.json")]
        )
        if file_path:
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(rules_data, f, indent=4)
            messagebox.showinfo("Сохранено", f"Пресет сохранён: {file_path}")

    def load_rules(self):
        if os.path.exists(RULES_FILE):
            try:
                with open(RULES_FILE, "r", encoding="utf-8") as f:
                    rules_data = json.load(f)
                for r in rules_data:
                    self.add_rule(r)
            except Exception as e:
                messagebox.showerror("Ошибка", f"Не удалось загрузить пресеты: {e}")
