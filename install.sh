#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "[feDAX3] Checking dependencies..."
if [[ ! -f /usr/lib64/ladspa/fast_lookahead_limiter_1913.so ]]; then
    echo "Installing ladspa-swh-plugins..."
    sudo dnf install -y ladspa-swh-plugins
fi

mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications" \
    "$HOME/.config/pipewire/filter-chain/profiles" \
    "$HOME/.config/pipewire/filter-chain.conf.d"

install -m 755 "$SCRIPT_DIR/dolby-atmos-gui" "$HOME/.local/bin/dolby-atmos-gui"
install -m 755 "$SCRIPT_DIR/dolby-profile" "$HOME/.local/bin/dolby-profile"

cat > "$HOME/.local/share/applications/dolby-atmos-dax3.desktop" <<EOF
[Desktop Entry]
Name=Dolby Atmos DAX3
Comment=Dolby Atmos DAX3 Equalizer & Spatializer for PipeWire
Exec=$HOME/.local/bin/dolby-atmos-gui
Icon=audio-card
Terminal=false
Type=Application
Categories=AudioVideo;Audio;Mixer;Settings;
Keywords=Dolby;Atmos;DAX3;Equalizer;PipeWire;Audio;
EOF

update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo "[feDAX3] Initializing PipeWire filter-chain..."
python3 - <<'PY'
import importlib.machinery, importlib.util
loader = importlib.machinery.SourceFileLoader("gui", f"{__import__('os').path.expanduser('~')}/.local/bin/dolby-atmos-gui")
spec = importlib.util.spec_from_loader("gui", loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)
state = mod.load_state()
mod.save_state(state)
mod.apply_backend(state)
PY

echo "[feDAX3] Done! Launch 'Dolby Atmos DAX3' from your app menu or run 'dolby-atmos-gui'."
