# Glance

A lightweight, Spotlight-style launcher for Ubuntu / GNOME, modelled on
[Ulauncher](https://github.com/Ulauncher/Ulauncher). Python + GTK4, no extra dependencies, no network.

- **Ctrl+Space** opens and closes it, from anywhere
- Fuzzy app search and launch (word starts, initials like `vsc` → Visual Studio Code, accent-insensitive); apps you use often rank higher
- File and folder search across your home folder (in-memory name index, built in <1 s, refreshed every 10 min)
- Path browsing: type `~/` or `/`, press **Tab** to complete into a folder
- Calculator: `sqrt(144)*2^3`, `2(3+4)`, `pi*2`, `factorial(10)`, and so on. **Enter** copies the result.
- Translucent dark glass panel, floating in the middle of the screen over your desktop

## Install

```bash
./install.sh
```

This installs to `~/.local/share/glance` (no sudo, unless GTK4 Python bindings are missing). It binds Ctrl+Space
as a GNOME custom shortcut, adds a login autostart entry and a D-Bus service file, and starts Glance in the background.
Use a different shortcut with `GLANCE_HOTKEY='<Super>space' ./install.sh`. Remove everything with `./uninstall.sh`.

## Settings

Open **Glance Settings** from the app grid or from Glance itself, or run `glance --settings`. Sliders apply live:

| Setting | Default | Range |
|---|---|---|
| Panel opacity | 80% | 30–100% |
| Background dim (darkens the desktop behind the panel) | 0% | 0–60% |
| Horizontal position (panel center, % of screen width) | 50% | 0–100% |
| Vertical position (search bar center, % of screen height; 25% ≈ Spotlight) | 50% | 0–100% |
| Width | 720 px | 480–1200 px |
| Shortcut | `<Control>space` | any GNOME accelerator, e.g. `<Super>space` |

Settings are stored in `~/.config/glance/settings.json`. You can also edit that file by hand; changes are picked up the
next time Glance opens.

## Keys

| Key | Action |
|---|---|
| ↑ / ↓, Ctrl+P / Ctrl+N | Move selection |
| Page Up / Page Down | Jump 8 results |
| Enter | Open app or file, or copy calculator result |
| Ctrl+Enter | Open the file's containing folder |
| Alt+1…9 | Open the Nth result |
| Tab | Complete the selected path |
| Esc | Clear the query, then close |

Clicking outside the panel or switching windows also closes it.

## How it works (and Wayland notes)

- **Resident process.** Glance stays running (~110 MB) so it opens instantly. `glance-toggle` (what the shortcut runs)
  is a `gdbus` call to the running instance (`org.gtk.Actions.Activate toggle`), which takes about 5 ms. If Glance isn't running,
  D-Bus activation starts it.
- **Global shortcut.** Wayland doesn't let apps grab keys, so, like Ulauncher, the installer registers a GNOME
  custom keybinding. On other desktops, bind your shortcut to `~/.local/share/glance/bin/glance-toggle`.
- **Focus.** The toggle forwards the shortcut's `XDG_ACTIVATION_TOKEN` so Mutter lets the window take focus. When you launch
  an app, the panel vanishes at once, but the window stays focused for up to 0.7 s so the new app's activation token is accepted
  and it opens focused (same approach as Ulauncher).
- **Centering and overlay.** GNOME on Wayland doesn't let windows position themselves. So Glance opens a fully
  transparent, borderless *maximized* window and places the panel inside it, with the search bar at the exact center
  of the monitor and results growing downward. Maximized rather than fullscreen (Ulauncher uses fullscreen) keeps your
  top bar, dock and windows visible, so the panel floats over the existing screen. A fixed Ubuntu Dock is corrected for,
  so the panel stays centered on the monitor rather than on the leftover space.
- **Blur.** GNOME doesn't blur behind client windows, so the frosted look is approximated with layered translucent
  gradients, a hairline border and a deep shadow. Don't add Glance to *Blur my Shell*'s application list: its window
  covers the screen, so the whole desktop would blur.
- **X11.** The same approach works on composited X11. Without a compositor, the panel switches to an opaque background.

## Layout

```
glance/app.py      single-instance Gtk.Application, D-Bus actions
glance/window.py   UI, keyboard handling, launching
glance/apps.py     desktop-entry index + usage ranking (~/.local/state/glance/usage.json)
glance/files.py    home-folder name index + path browser
glance/settings.py settings file
glance/prefs.py    settings window
glance/calc.py     safe AST calculator
glance/fuzzy.py    scoring
bin/               glance, glance-toggle
data/              .desktop, autostart, D-Bus service templates
```

Tests: `python3 -m unittest discover -s tests`. For debug logging, run `GLANCE_DEBUG=1 bin/glance`.
