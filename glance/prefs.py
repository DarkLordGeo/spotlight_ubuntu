"""Settings window: sliders apply live; the shortcut is stored as a GNOME custom keybinding."""

from gi.repository import Gio, GLib, Gtk

from .settings import SPEC

KEYS_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
BINDING_PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/glance/"


def _keybinding_settings():
    source = Gio.SettingsSchemaSource.get_default()
    if not source or not source.lookup(KEYS_SCHEMA, True):
        return None
    if BINDING_PATH not in Gio.Settings.new(KEYS_SCHEMA).get_strv("custom-keybindings"):
        return None
    return Gio.Settings.new_with_path(f"{KEYS_SCHEMA}.custom-keybinding", BINDING_PATH)


class PrefsWindow(Gtk.Window):
    ROWS = [
        ("opacity", "Panel opacity", 100, "%", "Lower is more see-through"),
        ("dim", "Background dim", 100, "%", "Darken the desktop behind the panel"),
        ("x", "Horizontal position", 1, "%", "0 = left edge, 50 = center, 100 = right edge"),
        ("y", "Vertical position", 1, "%", "50 = middle of the screen, 25 = upper third (like Spotlight)"),
        ("width", "Width", 1, " px", ""),
    ]

    def __init__(self, app, settings, on_change, on_preview):
        super().__init__(application=app, title="Glance Settings", default_width=520, resizable=False)
        self.settings, self.on_change = settings, on_change
        self.add_css_class("glance-prefs")
        self._save_source = 0

        grid = Gtk.Grid(row_spacing=6, column_spacing=16, margin_top=20, margin_bottom=20,
                        margin_start=24, margin_end=24)
        self.scales = {}
        row = 0
        for key, label, factor, unit, help_text in self.ROWS:
            _, lo, hi = SPEC[key]
            title = Gtk.Label(label=label, xalign=0, valign=Gtk.Align.CENTER)
            title.add_css_class("heading")
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo * factor, hi * factor, 1)
            scale.set_hexpand(True)
            scale.set_digits(0)
            scale.set_draw_value(True)
            scale.set_value_pos(Gtk.PositionType.RIGHT)
            scale.set_format_value_func(lambda _s, v, u=unit: f"{v:.0f}{u}")
            if key in ("x", "y"):
                scale.add_mark(50, Gtk.PositionType.BOTTOM, None)
            scale.set_value(settings[key] * factor)
            scale.connect("value-changed", self._on_scale, key, factor)
            self.scales[key] = (scale, factor)
            grid.attach(title, 0, row, 1, 1)
            grid.attach(scale, 1, row, 1, 1)
            row += 1
            if help_text:
                hint = Gtk.Label(label=help_text, xalign=0)
                hint.add_css_class("dim-label")
                hint.add_css_class("caption")
                grid.attach(hint, 1, row, 1, 1)
                row += 1

        # Shortcut
        self.keybinding = _keybinding_settings()
        title = Gtk.Label(label="Shortcut", xalign=0)
        title.add_css_class("heading")
        self.shortcut = Gtk.Entry(hexpand=True, placeholder_text="<Control>space")
        self.shortcut_status = Gtk.Label(xalign=0)
        self.shortcut_status.add_css_class("dim-label")
        self.shortcut_status.add_css_class("caption")
        if self.keybinding:
            self.shortcut.set_text(self.keybinding.get_string("binding"))
            self.shortcut_status.set_label("e.g. <Control>space, <Super>space, <Alt>F1. Press Enter to apply.")
            self.shortcut.connect("activate", self._on_shortcut)
        else:
            self.shortcut.set_sensitive(False)
            self.shortcut_status.set_label("Run install.sh to set up the shortcut, or bind glance-toggle yourself.")
        grid.attach(title, 0, row, 1, 1)
        grid.attach(self.shortcut, 1, row, 1, 1)
        grid.attach(self.shortcut_status, 1, row + 1, 1, 1)
        row += 2

        buttons = Gtk.Box(spacing=8, halign=Gtk.Align.END, margin_top=14)
        reset = Gtk.Button(label="Reset to defaults")
        reset.connect("clicked", self._on_reset)
        preview = Gtk.Button(label="Preview")
        preview.add_css_class("suggested-action")
        preview.connect("clicked", lambda *_: on_preview())
        buttons.append(reset)
        buttons.append(preview)
        grid.attach(buttons, 0, row, 2, 1)

        path = Gtk.Label(label=f"Saved to {GLib.get_user_config_dir()}/glance/settings.json", xalign=0,
                         margin_top=6, selectable=True)
        path.add_css_class("dim-label")
        path.add_css_class("caption")
        grid.attach(path, 0, row + 1, 2, 1)
        self.set_child(grid)

    def _on_scale(self, scale, key, factor):
        self.settings.set(key, scale.get_value() / factor)
        self.on_change()
        if self._save_source:
            GLib.source_remove(self._save_source)
        self._save_source = GLib.timeout_add(300, self._save)

    def _save(self):
        self._save_source = 0
        self.settings.save()
        return False

    def _on_reset(self, *_):
        self.settings.reset()
        for key, (scale, factor) in self.scales.items():
            scale.set_value(self.settings[key] * factor)
        self.settings.save()
        self.on_change()

    def _on_shortcut(self, entry):
        accel = entry.get_text().strip()
        ok, key, mods = Gtk.accelerator_parse(accel)
        if not ok or not key:
            self.shortcut_status.set_label(f"“{accel}” isn't a valid shortcut. Try <Control>space.")
            return
        accel = Gtk.accelerator_name(key, mods)
        self.keybinding.set_string("binding", accel)
        entry.set_text(accel)
        self.shortcut_status.set_label(f"Shortcut set to {Gtk.accelerator_get_label(key, mods)}.")
