"""Single-instance GTK application. Toggled over D-Bus (org.gtk.Actions) by `glance-toggle`."""

import os
import sys
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from .apps import AppIndex  # noqa: E402
from .files import FileIndex  # noqa: E402
from .settings import Settings  # noqa: E402

APP_ID = "io.github.glance.Glance"
CSS_PATH = os.path.join(os.path.dirname(__file__), "style.css")


class GlanceApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None
        self.add_main_option("hidden", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             "Start in the background without showing the window", None)
        self.add_main_option("toggle", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE, "Toggle the window", None)
        self.add_main_option("settings", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE, "Open the settings window", None)
        self.add_main_option("quit", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE, "Quit the running instance", None)
        for name, cb, ptype in (
            ("toggle", lambda *_: self.window.toggle(), None),
            ("show", lambda *_: self.window.show_launcher(), None),
            ("hide", lambda *_: self.window.dismiss(), None),
            ("set-query", self._on_set_query, GLib.VariantType.new("s")),
            ("snapshot", self._on_snapshot, GLib.VariantType.new("s")),
            ("quit", lambda *_: self.quit(), None),
            ("preferences", lambda *_: self.show_prefs(), None),
            ("debug-state", self._on_debug_state, None),
            ("debug-keys", self._on_debug_keys, GLib.VariantType.new("s")),
        ):
            action = Gio.SimpleAction.new(name, ptype)
            action.connect("activate", cb)
            self.add_action(action)

    def do_startup(self):
        t0 = time.monotonic()
        Gtk.Application.do_startup(self)
        self.hold()  # stay resident so the hotkey response is instant
        settings = Gtk.Settings.get_default()
        settings.set_property("gtk-application-prefer-dark-theme", True)
        provider = Gtk.CssProvider()
        provider.load_from_path(CSS_PATH)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.settings = Settings()
        self.settings_css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self.settings_css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.prefs = None
        from .window import GlanceWindow
        self.file_index = FileIndex()
        self.file_index.refresh_async(force=True)
        self.window = GlanceWindow(self, AppIndex(), self.file_index, self.settings)
        self.apply_settings()
        self.window.realize()
        if os.environ.get("GLANCE_DEBUG"):
            print(f"glance: startup {1000 * (time.monotonic() - t0):.0f} ms", flush=True)

    def do_command_line(self, cmdline):
        opts = cmdline.get_options_dict()
        if opts.contains("quit"):
            self.quit()
        elif opts.contains("settings"):
            self.show_prefs()
        elif opts.contains("toggle"):
            self.window.toggle()
        elif not opts.contains("hidden"):
            self.window.show_launcher()
        return 0

    def apply_settings(self):
        self.settings_css.load_from_string(self.settings.css())
        if self.window.get_visible():
            self.window._position_panel()

    def show_prefs(self):
        if self.prefs is None:
            from .prefs import PrefsWindow
            self.prefs = PrefsWindow(self, self.settings, self.apply_settings, self.window.show_launcher)
            self.prefs.connect("close-request", lambda *_: setattr(self, "prefs", None) or False)
        self.window.dismiss()
        self.prefs.present()

    def _on_set_query(self, _action, param):
        if not self.window.get_visible():
            self.window.show_launcher()
        self.window.entry.set_text(param.get_string())
        self.window.entry.set_position(-1)

    def _on_debug_keys(self, _action, param):
        """Debug helper: run space-separated key names (e.g. 'Down ctrl+Return') through the key handler."""
        for name in param.get_string().split():
            state = Gdk.ModifierType(0)
            if name.startswith("ctrl+"):
                state, name = Gdk.ModifierType.CONTROL_MASK, name[5:]
            elif name.startswith("alt+"):
                state, name = Gdk.ModifierType.ALT_MASK, name[4:]
            handled = self.window.on_key(None, Gdk.keyval_from_name(name), 0, state)
            print(f"glance: key {name} handled={handled} selected={self.window.selected_index()}", flush=True)

    def _on_debug_state(self, *_):
        w = self.window
        surface = w.get_surface()
        mon = surface and Gdk.Display.get_default().get_monitor_at_surface(surface)
        geo = mon.get_geometry() if mon else None
        print(f"glance: state visible={w.get_visible()} fullscreen={w.is_fullscreen()} maximized={w.is_maximized()} "
              f"size={w.get_width()}x{w.get_height()} monitor={geo and (geo.width, geo.height)} "
              f"panel_margin_top={w.panel.get_margin_top()} composited={Gdk.Display.get_default().is_composited()}",
              flush=True)

    def _on_snapshot(self, _action, param):
        """Debug helper: render the panel to a PNG (used by the test suite)."""
        path = param.get_string()
        widget = self.window if path.endswith("-window.png") else self.window.panel
        if path.endswith("-prefs.png") and self.prefs:
            widget = self.prefs
        paintable = Gtk.WidgetPaintable.new(widget)
        w, h = widget.get_width(), widget.get_height()
        snap = Gtk.Snapshot()
        paintable.snapshot(snap, w, h)
        node = snap.to_node()
        if node:
            self.window.get_renderer().render_texture(node, None).save_to_png(path)


def main():
    sys.exit(GlanceApp().run(sys.argv))
