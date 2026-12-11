#!/usr/bin/env bash
set -euo pipefail

rm -f "$HOME/.config/pipewire/filter-chain.conf.d/10-dolby-atmos-dax3.conf"
systemctl --user disable --now fedax3-router.service >/dev/null 2>&1 || true
systemctl --user stop filter-chain.service >/dev/null 2>&1 || true

rm -rf "$HOME/.local/share/fedax3"
rm -f "$HOME/.local/bin/dolby-atmos-gui" \
      "$HOME/.local/bin/dolby-profile" \
      "$HOME/.local/bin/dolby-router" \
      "$HOME/.config/systemd/user/fedax3-router.service" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/fedax3.svg" \
      "$HOME/.local/share/applications/dolby-atmos-dax3.desktop"
systemctl --user daemon-reload >/dev/null 2>&1 || true

update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
echo "[feDAX3] Uninstalled. (User state in ~/.config/dolby-atmos-dax3 was kept.)"
