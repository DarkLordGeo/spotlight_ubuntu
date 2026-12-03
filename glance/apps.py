"""Installed application index (desktop entries via Gio), ranked with usage history."""

import json
import math
import os
from pathlib import Path

from gi.repository import Gio, GLib

from .fuzzy import score

STATE_FILE = Path(GLib.get_user_state_dir()) / "glance" / "usage.json"


class AppIndex:
    def __init__(self):
        self.apps = []
        self.usage = self._load_usage()
        self._monitor = Gio.AppInfoMonitor.get()
        self._monitor.connect("changed", lambda *_: self.reload())
        self.reload()

    def reload(self):
        apps = []
        for info in Gio.AppInfo.get_all():
            if not info.should_show():
                continue
            name = info.get_display_name() or info.get_name()
            extra = []
            for getter in ("get_generic_name", "get_keywords"):
                try:
                    val = getattr(info, getter)()
                except (AttributeError, TypeError):
                    val = None
                if isinstance(val, str):
                    extra.append(val)
                elif val:
                    extra.extend(val)
            exe = os.path.basename(info.get_executable() or "")
            apps.append((info, name, extra, exe))
        self.apps = apps

    def search(self, query, limit=6):
        results = []
        for info, name, extra, exe in self.apps:
            s = score(query, name)
            for kw in extra:
                s = max(s, score(query, kw) * 0.8)
            if exe:
                s = max(s, score(query, exe) * 0.75)
            if s < 40:
                continue
            uses = self.usage.get(info.get_id() or "", 0)
            s += min(12.0, 4 * math.log1p(uses))
            results.append((s, info, name))
        results.sort(key=lambda r: (-r[0], r[2].lower()))
        return results[:limit]

    def record_launch(self, info):
        app_id = info.get_id()
        if not app_id:
            return
        self.usage[app_id] = self.usage.get(app_id, 0) + 1
        try:
            STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp = STATE_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.usage))
            tmp.replace(STATE_FILE)
        except OSError:
            pass

    @staticmethod
    def _load_usage():
        try:
            return json.loads(STATE_FILE.read_text())
        except (OSError, ValueError):
            return {}
