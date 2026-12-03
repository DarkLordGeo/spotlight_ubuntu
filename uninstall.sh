#!/bin/sh
# Removes Glance and its shortcut.
set -u
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
gdbus call --session --dest io.github.glance.Glance --object-path /io/github/glance/Glance \
  --method org.gtk.Actions.Activate quit "[]" "{}" >/dev/null 2>&1
rm -rf "$DATA/glance" "$HOME/.local/bin/glance" "$HOME/.local/bin/glance-toggle" \
  "$DATA/applications/io.github.glance.Glance.desktop" "$DATA/dbus-1/services/io.github.glance.Glance.service" \
  "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/io.github.glance.Glance.desktop"
KEYS=org.gnome.settings-daemon.plugins.media-keys
PATH_=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/glance/
if gsettings get $KEYS custom-keybindings >/dev/null 2>&1; then
  new="$(gsettings get $KEYS custom-keybindings | sed -e "s|, '$PATH_'||" -e "s|'$PATH_', ||" -e "s|'$PATH_'||")"
  gsettings set $KEYS custom-keybindings "$new"
  gsettings reset-recursively "$KEYS.custom-keybinding:$PATH_" 2>/dev/null
fi
echo "Glance removed."
