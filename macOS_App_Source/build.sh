#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
app="../build/AutoEnterApp.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
MACOSX_DEPLOYMENT_TARGET=11.0 swiftc AutoEnterApp.swift -parse-as-library -o "$app/Contents/MacOS/AutoEnterApp"
cp wechat-rtt.sh "$app/Contents/Resources/"
cp Info.plist "$app/Contents/Info.plist"
codesign --force --sign - "$app"
echo "Built build/AutoEnterApp.app"
