"""
Gestor de configuración del launcher.
"""
import os
import json
import logging
from typing import Any

from core.config import LAUNCHER_DATA

log = logging.getLogger("tinker.settings")

SETTINGS_FILE = os.path.join(LAUNCHER_DATA, "settings.json")

DEFAULTS = {
    "ram_mb":               4096,
    "close_on_launch":      True,
    "auto_update":          True,
    "discord_rpc":          True,
    "show_snapshots":       False,
    "show_betas":           False,
    "show_alphas":          False,
    "last_version":         "",
    "last_profile":         "Default",
    "fullscreen":           False,
    "width":                854,
    "height":               480,
    "custom_jvm_args":      "",
    "theme":                "dark",
    "language":             "es",
    "server_address":       "",
    "server_port":          25565,
}


class Settings:
    def __init__(self):
        self._data: dict = dict(DEFAULTS)
        self.load()

    def load(self):
        try:
            if os.path.exists(SETTINGS_FILE):
                with open(SETTINGS_FILE) as f:
                    saved = json.load(f)
                self._data.update(saved)
        except Exception as e:
            log.warning(f"No se pudo cargar configuración: {e}")

    def save(self):
        try:
            with open(SETTINGS_FILE, "w") as f:
                json.dump(self._data, f, indent=2)
        except Exception as e:
            log.error(f"Error guardando configuración: {e}")

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, DEFAULTS.get(key, default))

    def set(self, key: str, value: Any):
        self._data[key] = value
        self.save()

    def __getitem__(self, key):
        return self.get(key)

    def __setitem__(self, key, value):
        self.set(key, value)


# Instancia global
settings = Settings()
