#!/bin/sh
# One-command install for the current user (no sudo):  ./install.sh
# Options:  GLANCE_HOTKEY='<Super>space' ./install.sh   to use a different shortcut.
set -eu
SRC="$(cd "$(dirname "$0")" && pwd)"
PREFIX="${XDG_DATA_HOME:-$HOME/.local/share}/glance"
BIN="$HOME/.local/bin"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
DBUS="${XDG_DATA_HOME:-$HOME/.local/share}/dbus-1/services"
AUTOSTART="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
HOTKEY="${GLANCE_HOTKEY:-<Control>space}"

say() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$*" >&2; }

say "Checking dependencies"
missing=""
python3 -c 'import gi; gi.require_version("Gtk","4.0"); from gi.repository import Gtk' 2>/dev/null || missing="python3-gi gir1.2-gtk-4.0"
command -v gdbus >/dev/null || missing="$missing libglib2.0-bin"
if [ -n "$missing" ]; then
  say "Installing: $missing"
  sudo apt-get install -y $missing
fi

say "Installing files to $PREFIX"
rm -rf "$PREFIX"
mkdir -p "$PREFIX" "$BIN" "$APPS" "$DBUS" "$AUTOSTART"
cp -r "$SRC/glance" "$SRC/bin" "$PREFIX/"
rm -rf "$PREFIX/glance/__pycache__"
ln -sf "$PREFIX/bin/glance" "$BIN/glance"
ln -sf "$PREFIX/bin/glance-toggle" "$BIN/glance-toggle"
for f in io.github.glance.Glance.desktop:"$APPS" glance-autostart.desktop:"$AUTOSTART" io.github.glance.Glance.service:"$DBUS"; do
  name="${f%%:*}"; dest="${f#*:}"
  sed "s|@BIN@|$PREFIX/bin|g" "$SRC/data/$name" > "$dest/$name"
done
mv "$AUTOSTART/glance-autostart.desktop" "$AUTOSTART/io.github.glance.Glance.desktop"

# Global shortcut: Wayland apps can't grab keys themselves, so (like Ulauncher) register a
# GNOME custom keybinding that runs glance-toggle.
if gsettings list-schemas 2>/dev/null | grep -qx org.gnome.settings-daemon.plugins.media-keys; then
  say "Binding $HOTKEY to glance-toggle"
  KEYS=org.gnome.settings-daemon.plugins.media-keys
  PATH_=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/glance/
  current="$(gsettings get $KEYS custom-keybindings)"
  case "$current" in
    *"$PATH_"*) ;;
    "@as []"|"[]") gsettings set $KEYS custom-keybindings "['$PATH_']" ;;
    *) gsettings set $KEYS custom-keybindings "$(printf '%s' "$current" | sed "s|]$|, '$PATH_']|")" ;;
  esac
  gsettings set "$KEYS.custom-keybinding:$PATH_" name "Glance"
  gsettings set "$KEYS.custom-keybinding:$PATH_" command "$PREFIX/bin/glance-toggle"
  gsettings set "$KEYS.custom-keybinding:$PATH_" binding "$HOTKEY"
  # Warn about anything else already using the same accelerator
  for schema in org.gnome.desktop.wm.keybindings org.gnome.shell.keybindings org.gnome.mutter.keybindings $KEYS; do
    gsettings list-recursively "$schema" 2>/dev/null | grep -iF "'$HOTKEY'" | sed 's/^/   conflict: /' >&2 || true
  done
else
  warn "Not GNOME: bind $HOTKEY to '$PREFIX/bin/glance-toggle' in your desktop's keyboard settings."
fi

say "Starting Glance in the background"
gdbus call --session --dest io.github.glance.Glance --object-path /io/github/glance/Glance \
  --method org.gtk.Actions.Activate quit "[]" "{}" >/dev/null 2>&1 || true
sleep 0.3
nohup "$PREFIX/bin/glance" --hidden >/dev/null 2>&1 &

say "Done. Press $HOTKEY to open Glance."
