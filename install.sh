#!/bin/bash
# Install the single-button GUI launcher for the current user.
set -e
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
BIN="$HOME/.local/bin"
APPS="$HOME/.local/share/applications"
mkdir -p "$BIN" "$APPS"
install -m 755 "$DIR/charge-limit-toggle.py" "$BIN/charge-limit-toggle.py"
install -m 755 "$DIR/charge-limit-gui" "$BIN/charge-limit-gui"
cat > "$APPS/charge-limit-toggle.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=电池充电上限 (WUJIE15XA)
Name[en]=Battery Charge Limit (WUJIE15XA)
Comment=一键锁定 80% 或解除限充（Uniwill EC via acpi_call）
Exec=$BIN/charge-limit-gui
Icon=battery-good-symbolic
Terminal=false
Categories=System;Utility;
StartupNotify=true
DESKTOP
update-desktop-database "$APPS" 2>/dev/null || true
echo "Installed to $BIN/charge-limit-toggle.py"
echo "Launcher: $APPS/charge-limit-toggle.desktop (应用列表搜 电池充电上限 / WUJIE15XA)"
