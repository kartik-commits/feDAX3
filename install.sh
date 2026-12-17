#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "[feDAX3] Checking dependencies..."
PKGS=()
[[ -f /usr/lib64/ladspa/fast_lookahead_limiter_1913.so ]] || PKGS+=(ladspa-swh-plugins)
python3 - <<'PY' >/dev/null 2>&1 || PKGS+=(python3-gobject gtk4 libadwaita)
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw
PY

if [[ ${#PKGS[@]} -gt 0 ]]; then
    echo "Installing missing packages: ${PKGS[*]}"
    sudo dnf install -y "${PKGS[@]}"
fi

mkdir -p "$HOME/.local/bin" \
         "$HOME/.local/share/fedax3" \
         "$HOME/.local/share/applications" \
         "$HOME/.local/share/icons/hicolor/scalable/apps" \
         "$HOME/.config/systemd/user" \
         "$HOME/.config/pipewire/filter-chain/profiles" \
         "$HOME/.config/pipewire/filter-chain.conf.d"

rm -rf "$HOME/.local/share/fedax3/fedax3"
cp -r "$SCRIPT_DIR/fedax3" "$HOME/.local/share/fedax3/fedax3"
install -m 755 "$SCRIPT_DIR/dolby-atmos-gui" "$HOME/.local/bin/dolby-atmos-gui"
install -m 755 "$SCRIPT_DIR/dolby-profile" "$HOME/.local/bin/dolby-profile"
install -m 755 "$SCRIPT_DIR/dolby-router" "$HOME/.local/bin/dolby-router"
install -m 644 "$SCRIPT_DIR/assets/fedax3.svg" "$HOME/.local/share/icons/hicolor/scalable/apps/fedax3.svg"

cat > "$HOME/.config/systemd/user/fedax3-router.service" <<EOF
[Unit]
Description=feDAX3 PipeWire USB DAC Hotplug & Reboot Router
After=pipewire.service wireplumber.service filter-chain.service
Wants=filter-chain.service

[Service]
ExecStart=$HOME/.local/bin/dolby-router
Restart=on-failure
RestartSec=2

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable fedax3-router.service
systemctl --user restart fedax3-router.service

cat > "$HOME/.local/share/applications/dolby-atmos-dax3.desktop" <<EOF
[Desktop Entry]
Name=Dolby Atmos DAX3
Comment=Dolby Atmos DAX3 Equalizer & Spatializer for PipeWire
Exec=$HOME/.local/bin/dolby-atmos-gui
Icon=fedax3
StartupWMClass=com.dolby.dax3.fedora
Terminal=false
Type=Application
Categories=AudioVideo;Audio;Mixer;Settings;
Keywords=Dolby;Atmos;DAX3;Equalizer;PipeWire;Audio;
EOF

update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true

echo "[feDAX3] Initializing PipeWire filter-chain..."
"$HOME/.local/bin/dolby-atmos-gui" --apply dynamic

echo "[feDAX3] Done! Launch 'Dolby Atmos DAX3' from your app menu or run 'dolby-atmos-gui'."
