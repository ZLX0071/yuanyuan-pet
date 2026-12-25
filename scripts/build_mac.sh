#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build
python scripts/mac_icon.py
iconutil -c icns build/yuanyuan.iconset -o build/yuanyuan.icns
python -m PyInstaller --noconfirm packaging/mac.spec
codesign --verify --deep --strict "dist/缘缘桌宠.app"
