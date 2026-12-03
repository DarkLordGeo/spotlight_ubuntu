"""The floating search window."""

import os
import time

from gi.repository import Gdk, Gio, GLib, Graphene, Gtk, Pango

from . import calc, files
from .fuzzy import highlight_span

MAX_VISIBLE_ROWS = 8
HOME = os.path.expanduser("~")
DEBUG = bool(os.environ.get("GLANCE_DEBUG"))


def log(*args):
    if DEBUG:
        print("glance:", *args, flush=True)


def tilde(path):
    return "~" + path[len(HOME):] if path == HOME or path.startswith(HOME + "/") else path


class Result:
    __slots__ = ("title", "subtitle", "icon", "hint", "activate", "alt_activate", "complete", "section", "big")

    def __init__(self, title, subtitle="", icon=None, hint="", activate=None, alt_activate=None,
                 complete=None, section=None, big=False):
        self.title, self.subtitle, self.icon, self.hint = title, subtitle, icon, hint
        self.activate, self.alt_activate, self.complete = activate, alt_activate, complete
        self.section, self.big = section, big


def file_icon(path, is_dir):
    if is_dir:
        special = {HOME: "user-home", GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DESKTOP): "user-desktop"}
        return Gio.ThemedIcon.new(special.get(path, "folder"))
    ctype, _ = Gio.content_type_guess(path, None)
    return Gio.content_type_get_icon(ctype)


class GlanceWindow(Gtk.ApplicationWindow):
    def __init__(self, app, apps, file_index, settings):
        super().__init__(application=app, title="Glance")
        self.apps, self.file_index, self.settings = apps, file_index, settings
        self.results = []
        self._was_active = False
        self._hide_pending = False
        self.set_decorated(False)
        self.set_resizable(True)
        self.add_css_class("glance")

        # Transparent backdrop filling the window; its "resize" signal tells us the real window size.
        root = Gtk.Overlay()
        backdrop = Gtk.DrawingArea(hexpand=True, vexpand=True)
        backdrop.connect("resize", lambda _a, w, h: GLib.idle_add(self._position_panel, w, h))
        root.set_child(backdrop)
        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, halign=Gtk.Align.START,
                             valign=Gtk.Align.START)
        self.panel.add_css_class("panel")
        if not Gdk.Display.get_default().is_composited():
            self.panel.add_css_class("opaque")
        root.add_overlay(self.panel)
        self.set_child(root)

        search_row = Gtk.Box(spacing=0)
        search_row.add_css_class("search-row")
        icon = Gtk.Image.new_from_icon_name("system-search-symbolic")
        icon.add_css_class("search-icon")
        self.entry = Gtk.Entry(hexpand=True, placeholder_text="Spotlight Search")
        self.entry.add_css_class("query")
        self.entry.connect("changed", lambda *_: self.refresh())
        search_row.append(icon)
        search_row.append(self.entry)
        self.panel.append(search_row)

        self.divider = Gtk.Box()
        self.divider.add_css_class("divider")
        self.panel.append(self.divider)

        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, activate_on_single_click=True)
        self.listbox.add_css_class("results")
        self.listbox.set_header_func(self._row_header)
        self.listbox.connect("row-activated", lambda _lb, row: self.activate_index(row.get_index()))
        self.scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True)
        self.scroller.set_child(self.listbox)
        self.panel.append(self.scroller)
        self.empty = Gtk.Label(label="No results")
        self.empty.add_css_class("empty")
        self.panel.append(self.empty)
        self._set_results_visible(False)

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)

        click = Gtk.GestureClick()
        click.connect("pressed", self.on_click)
        self.add_controller(click)

        self.connect("notify::is-active", self.on_active_changed)
        self.connect("close-request", lambda *_: (self.dismiss(), True)[1])

    # ---------- visibility ----------
    def show_launcher(self):
        self._hide_pending = False
        self.panel.remove_css_class("leaving")
        if self.entry.get_text():
            self.entry.set_text("")  # triggers refresh()
        else:
            self.refresh()
        self.file_index.refresh_async()
        if self.settings.reload_if_changed():
            self.get_application().apply_settings()
        # GNOME/Wayland doesn't let clients position windows, so we cover the screen with an invisible
        # maximized window and place the panel inside it. Maximized (not fullscreen, as Ulauncher does)
        # keeps the top bar and dock visible, so the panel floats over the desktop.
        self.maximize()
        self._position_panel()
        self.present()
        self.entry.grab_focus()
        log("shown")

    def _position_panel(self, win_w=0, win_h=0):
        """Place the panel at the configured x/y (% of the monitor; 50/50 puts the search bar at the exact
        center). Results grow downward."""
        surface = self.get_surface()
        monitor = surface and Gdk.Display.get_default().get_monitor_at_surface(surface)
        geo = monitor.get_geometry() if monitor else None
        mon_w, mon_h = (geo.width, geo.height) if geo else (1920, 1080)
        if win_w and win_h:
            self._win_size = (win_w, win_h)
        elif getattr(self, "_win_size", None):
            win_w, win_h = self._win_size
        else:  # before the first configure: guess the work area (top bar only)
            win_w, win_h = mon_w, mon_h - 32
        # The maximized window covers the work area: everything except the top bar and a fixed dock.
        dx, dy = max(0, mon_w - win_w), max(0, mon_h - win_h)
        dock_side, dock_fixed = _dock_layout()
        top_offset = min(dy, 40) if dock_fixed and dock_side == "BOTTOM" else dy
        if dock_fixed and dock_side == "TOP":
            top_offset = dy
        left_offset = dx if dock_fixed and dock_side == "LEFT" else 0
        css_margin, search_h = 40, 68
        outer_w = self.settings["width"] + 2 * css_margin
        self.panel.set_size_request(outer_w, -1)
        center_x = mon_w * self.settings["x"] / 100
        margin_start = int(center_x - outer_w / 2 - left_offset)
        self.panel.set_margin_start(max(0, min(margin_start, win_w - outer_w)))
        center_y = mon_h * self.settings["y"] / 100
        margin_top = int(center_y - search_h / 2 - css_margin - top_offset)
        margin_top = max(0, min(margin_top, win_h - search_h - 2 * css_margin))
        self.panel.set_margin_top(margin_top)
        self.scroller.set_max_content_height(max(120, win_h - margin_top - css_margin - search_h - 60))
        return False

    def dismiss(self):
        self._hide_pending = False
        self._was_active = False
        self.set_visible(False)
        log("hidden")

    def toggle(self):
        if self.get_visible() and not self._hide_pending:
            self.dismiss()
        else:
            self.show_launcher()

    def on_active_changed(self, *_):
        log("active", self.is_active())
        if self.is_active():
            self._was_active = True
        elif self._was_active and self.get_visible():
            self.dismiss()  # focus went elsewhere (Alt+Tab, click on another window, launched app)

    def on_click(self, gesture, _n, x, y):
        ok, bounds = self.panel.compute_bounds(self)
        if ok and not bounds.contains_point(Graphene.Point().init(x, y)):
            self.dismiss()

    def _leave_after_launch(self):
        """Hide the panel instantly but keep the surface focused briefly: Mutter only honours the
        launched app's xdg-activation token while the requesting surface still has focus."""
        self.panel.add_css_class("leaving")
        self._hide_pending = True
        stamp = time.monotonic()
        self._leave_stamp = stamp
        GLib.timeout_add(700, lambda: (self._hide_pending and self._leave_stamp == stamp and self.dismiss(), False)[1])

    # ---------- search ----------
    def refresh(self):
        query = self.entry.get_text()
        self.results = self.build_results(query)
        self.listbox.remove_all()
        for res in self.results:
            self.listbox.append(self._make_row(res, query))
        self._set_results_visible(bool(query.strip()))
        if self.results:
            self.select(0)
        log("results", repr(query), [r.title for r in self.results[:5]])

    def build_results(self, query):
        q = query.strip()
        if not q:
            return []
        out = []
        if files.is_path_query(q):
            folder = os.path.dirname(os.path.expanduser(query)) or "/"
            for path, is_dir in files.browse(query):
                out.append(self._file_result(path, is_dir, tilde(folder)))
            return out

        value = calc.evaluate(q)
        if value is not None:
            out.append(Result(value, f"{q.rstrip('= ')} =", Gio.ThemedIcon.new("accessories-calculator"),
                              hint="Copy", activate=lambda v=value: self.copy(v), section="Calculator", big=True))

        for _score, info, name in self.apps.search(q):
            desc = info.get_description() or ""
            out.append(Result(name, desc, info.get_icon() or Gio.ThemedIcon.new("application-x-executable"),
                              hint="Open", activate=lambda i=info: self.launch_app(i), section="Applications"))

        if len(q) >= 2:
            for path, is_dir in self.file_index.search(q, limit=8 - min(len(out), 4)):
                out.append(self._file_result(path, is_dir, "Folders & Files"))
        return out

    def _file_result(self, path, is_dir, section):
        parent = tilde(os.path.dirname(path)) or "/"
        return Result(os.path.basename(path) or path, parent, file_icon(path, is_dir), hint="Open",
                      activate=lambda: self.open_path(path),
                      alt_activate=lambda: self.open_path(os.path.dirname(path) or "/"),
                      complete=tilde(path) + ("/" if is_dir else ""), section=section)

    # ---------- rows ----------
    def _make_row(self, res, query):
        box = Gtk.Box(spacing=12)
        size = 40 if res.big else 32
        img = Gtk.Image.new_from_gicon(res.icon) if res.icon else Gtk.Image()
        img.set_pixel_size(size)
        box.append(img)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        title = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        title.add_css_class("calc-result" if res.big else "res-title")
        span = None if res.big else highlight_span(query.strip(), res.title)
        if span:
            a, b = span
            esc = GLib.markup_escape_text
            title.set_markup(f"{esc(res.title[:a])}<b>{esc(res.title[a:b])}</b>{esc(res.title[b:])}")
        else:
            title.set_text(res.title)
        texts.append(title)
        if res.subtitle:
            sub = Gtk.Label(label=res.subtitle, xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE)
            sub.add_css_class("subtitle")
            texts.append(sub)
        box.append(texts)
        hint = Gtk.Label(label=f"{res.hint}  ↵" if res.hint else "")
        hint.add_css_class("hint")
        box.append(hint)
        row = Gtk.ListBoxRow(child=box)
        row.hint = hint
        return row

    def _row_header(self, row, before):
        idx = row.get_index()
        section = self.results[idx].section if idx < len(self.results) else None
        prev = self.results[before.get_index()].section if before else None
        if section and section != prev:
            label = Gtk.Label(label=section if section.startswith(("~", "/")) else section.upper(), xalign=0)
            label.add_css_class("section")
            row.set_header(label)
        else:
            row.set_header(None)

    def _set_results_visible(self, visible):
        self.divider.set_visible(visible)
        self.scroller.set_visible(visible and bool(self.results))
        self.empty.set_visible(visible and not self.results)

    # ---------- selection & keyboard ----------
    def selected_index(self):
        row = self.listbox.get_selected_row()
        return row.get_index() if row else -1

    def select(self, idx):
        if not self.results:
            return
        idx = max(0, min(idx, len(self.results) - 1))
        row = self.listbox.get_row_at_index(idx)
        self.listbox.select_row(row)
        GLib.idle_add(self._scroll_to, row)

    def _scroll_to(self, row):
        ok, bounds = row.compute_bounds(self.listbox)
        if ok:
            adj = self.scroller.get_vadjustment()
            top, bottom = bounds.origin.y, bounds.origin.y + bounds.size.height
            if top - 30 < adj.get_value():
                adj.set_value(max(0, top - 30))
            elif bottom + 8 > adj.get_value() + adj.get_page_size():
                adj.set_value(bottom + 8 - adj.get_page_size())
        return False

    def on_key(self, _ctrl, keyval, _code, state):
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        alt = state & Gdk.ModifierType.ALT_MASK
        name = Gdk.keyval_name(keyval) or ""
        if name == "Escape":
            if self.entry.get_text():
                self.entry.set_text("")
            else:
                self.dismiss()
            return True
        if name in ("Down", "KP_Down") or (ctrl and name in ("n", "j")):
            self.select(self.selected_index() + 1)
            log("selected", self.selected_index())
            return True
        if name in ("Up", "KP_Up") or (ctrl and name in ("p", "k")):
            self.select(self.selected_index() - 1)
            log("selected", self.selected_index())
            return True
        if name in ("Page_Down", "KP_Page_Down"):
            self.select(self.selected_index() + MAX_VISIBLE_ROWS)
            return True
        if name in ("Page_Up", "KP_Page_Up"):
            self.select(self.selected_index() - MAX_VISIBLE_ROWS)
            return True
        if name in ("Return", "KP_Enter", "ISO_Enter"):
            self.activate_index(self.selected_index(), alternate=bool(ctrl))
            return True
        if name in ("Tab", "ISO_Left_Tab"):
            idx = self.selected_index()
            if 0 <= idx < len(self.results) and self.results[idx].complete:
                self.entry.set_text(self.results[idx].complete)
                self.entry.set_position(-1)
            return True
        if alt and name.isdigit() and name != "0":
            self.activate_index(int(name) - 1)
            return True
        return False

    def activate_index(self, idx, alternate=False):
        if not 0 <= idx < len(self.results):
            return
        res = self.results[idx]
        action = res.alt_activate if alternate and res.alt_activate else res.activate
        if action:
            action()

    # ---------- actions ----------
    def _launch_context(self):
        return Gdk.Display.get_default().get_app_launch_context()

    def launch_app(self, info):
        try:
            info.launch([], self._launch_context())
            log("launched", info.get_id())
            self.apps.record_launch(info)
        except GLib.Error as err:
            print(f"glance: failed to launch {info.get_id()}: {err.message}", flush=True)
        self._leave_after_launch()

    def open_path(self, path):
        try:
            Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(path).get_uri(), self._launch_context())
            log("opened", path)
        except GLib.Error as err:
            print(f"glance: failed to open {path}: {err.message}", flush=True)
        self._leave_after_launch()

    def copy(self, text):
        self.get_clipboard().set(text)
        log("copied", text)
        # We stay alive in the background, so clipboard ownership persists after hiding.
        # Hide a moment later so the compositor processes the selection while we're focused.
        self.panel.add_css_class("leaving")
        GLib.timeout_add(150, lambda: (self.dismiss(), False)[1])


_dock_cache = None


def _dock_layout():
    """(position, fixed) of Ubuntu Dock / Dash to Dock, used to keep the panel centered on the monitor."""
    global _dock_cache
    if _dock_cache is None:
        _dock_cache = ("", False)
        source = Gio.SettingsSchemaSource.get_default()
        schema = "org.gnome.shell.extensions.dash-to-dock"
        if source and source.lookup(schema, True):
            settings = Gio.Settings.new(schema)
            fixed = settings.get_boolean("dock-fixed")
            _dock_cache = (settings.get_string("dock-position"), fixed)
    return _dock_cache
