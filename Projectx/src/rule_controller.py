import threading
import time
import json
import os

RULES_FILE = os.path.join(os.path.dirname(__file__), "rule_presets.json")


class RuleBasedController(threading.Thread):
    def __init__(self, send_command_callback):
        super().__init__()
        self.send_command = send_command_callback
        self.running = False
        self.rules = []  # список правил, загружается из окна
        self.current_target = None
        self.lock = threading.Lock()
        self.state_data = {}

    def load_rules(self, rules_list):
        with self.lock:
            self.rules = rules_list

    def save_preset(self, name):
        data = {}
        if os.path.exists(RULES_FILE):
            try:
                with open(RULES_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except:
                data = {}
        data[name] = self.rules
        with open(RULES_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def load_preset(self, name):
        if os.path.exists(RULES_FILE):
            with open(RULES_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.rules = data.get(name, [])

    def start_controller(self):
        self.running = True
        if not self.is_alive():
            self.start()

    def stop_controller(self):
        self.running = False

    def update_target(
        self, target_state, hp_percent, mana_percent=100, is_player=False, nickname=""
    ):
        with self.lock:
            self.state_data = {
                "target_state": target_state,
                "hp_percent": hp_percent,
                "mana_percent": mana_percent,
                "is_player": is_player,
                "nickname": nickname,
            }

    def run(self):
        while True:
            if self.running:
                with self.lock:
                    data = self.state_data.copy()
                    for rule in self.rules:
                        if self._match_rule(rule, data):
                            self._execute_rule(rule)
            time.sleep(0.1)

    def _match_rule(self, rule, data):
        # rule: dict с условиями
        # пример: {"target_state":"alive","hp_gt":50,"mana_gt":30,"is_player":False}
        try:
            if "target_state" in rule and rule["target_state"] != data.get(
                "target_state"
            ):
                return False
            if "is_player" in rule and rule["is_player"] != data.get("is_player"):
                return False
            if "hp_gt" in rule and data.get("hp_percent", 0) <= rule["hp_gt"]:
                return False
            if "hp_lt" in rule and data.get("hp_percent", 0) >= rule["hp_lt"]:
                return False
            if "mana_gt" in rule and data.get("mana_percent", 0) <= rule["mana_gt"]:
                return False
            if "mana_lt" in rule and data.get("mana_percent", 0) >= rule["mana_lt"]:
                return False
            if "nickname" in rule and rule["nickname"] != data.get("nickname", ""):
                return False
            return True
        except:
            return False

    def _execute_rule(self, rule):
        # rule должен содержать "action": имя клавиши или команда
        action = rule.get("action")
        if action:
            self.send_command(action)
