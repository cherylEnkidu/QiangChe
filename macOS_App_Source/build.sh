#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
name="抢车助手"
app="../build/$name.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
swiftc -target "$(uname -m)-apple-macosx11.0" AutoEnterApp.swift Schedule.swift -module-name QiangChe -parse-as-library -o "$app/Contents/MacOS/$name"
cp wechat-rtt.sh "$app/Contents/Resources/"
cp Info.plist "$app/Contents/Info.plist"
codesign --force --sign - "$app"
echo "Built build/$name.app"
