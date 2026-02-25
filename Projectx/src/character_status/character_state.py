# src/character_status/character_state.py
import json
import os
from threading import Lock

STATE_FILE = os.path.join(os.path.dirname(__file__), "character_settings.json")
_lock = Lock()

DEFAULT_STATE = {"alive": True, "hp_percent": 100.0, "mana_percent": 100.0}


def load_state():
    with _lock:
        if not os.path.exists(STATE_FILE):
            return DEFAULT_STATE.copy()
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)


def save_state(state: dict):
    with _lock:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)


def update_state(hp: float, mana: float):
    state = load_state()
    state["hp_percent"] = hp
    state["mana_percent"] = mana
    state["alive"] = hp > 1.0
    save_state(state)
