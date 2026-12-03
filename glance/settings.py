"""User settings in ~/.config/glance/settings.json (editable by hand or from the Settings window)."""

import json
import os
from pathlib import Path

from gi.repository import GLib

PATH = Path(GLib.get_user_config_dir()) / "glance" / "settings.json"

# key: (default, min, max)
SPEC = {
    "opacity": (0.80, 0.30, 1.00),  # panel background opacity
    "dim": (0.00, 0.00, 0.60),  # darken the desktop behind the panel
    "x": (50.0, 0.0, 100.0),  # horizontal position of the panel center, % of screen width
    "y": (50.0, 0.0, 100.0),  # vertical position of the search bar center, % of screen height
    "width": (720, 480, 1200),  # panel width in px
}


class Settings:
    def __init__(self):
        self.values = {k: v[0] for k, v in SPEC.items()}
        self._mtime = None
        self.reload_if_changed()

    def __getitem__(self, key):
        return self.values[key]

    def set(self, key, value):
        default, lo, hi = SPEC[key]
        value = min(hi, max(lo, type(default)(value)))
        self.values[key] = value

    def reset(self):
        self.values = {k: v[0] for k, v in SPEC.items()}

    def reload_if_changed(self):
        """Pick up hand edits. Returns True if anything was reloaded."""
        try:
            mtime = PATH.stat().st_mtime
        except OSError:
            return False
        if mtime == self._mtime:
            return False
        self._mtime = mtime
        try:
            data = json.loads(PATH.read_text())
        except (OSError, ValueError):
            return False
        for key, value in data.items():
            if key in SPEC:
                try:
                    self.set(key, value)
                except (TypeError, ValueError):
                    pass
        return True

    def save(self):
        try:
            PATH.parent.mkdir(parents=True, exist_ok=True)
            tmp = PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.values, indent=2) + "\n")
            os.replace(tmp, PATH)
            self._mtime = PATH.stat().st_mtime
        except OSError as err:
            print(f"glance: could not save settings: {err}", flush=True)

    def css(self):
        a = self["opacity"]
        return (
            f".panel {{ background-color: rgba(30, 30, 36, {a:.2f});"
            f" border-color: rgba(255, 255, 255, {min(0.22, 0.06 + a * 0.10):.2f}); }}\n"
            f"window.glance {{ background-color: rgba(0, 0, 0, {self['dim']:.2f}); }}\n"
        )
