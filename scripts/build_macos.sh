#!/bin/bash
# Run from the repository root in the build environment.
set -euo pipefail

# Stage a real file with the exact name that python-mpv looks up, not a symlink.
inputs=build/macos-inputs
mkdir -p "$inputs"
cp -L "$(brew --prefix mpv)/lib/libmpv.dylib" "$inputs/libmpv.dylib"
for tool in ffmpeg ffprobe; do
    cp -L "$(command -v "$tool")" "$inputs/$tool"
done

# PyInstaller rewrites load commands and runpaths when collecting these binaries.
# Never replace the processed copy in Contents/Frameworks with the Homebrew input.
python -m PyInstaller --noconfirm --onedir --windowed --name 'Sub Editor' \
    --osx-bundle-id com.shfire616.sub-editor --icon assets/icon_v1_blue.png \
    --hidden-import PyQt6 --hidden-import mpv --hidden-import ffmpeg \
    --add-binary "$inputs/libmpv.dylib:." \
    --add-binary "$inputs/ffmpeg:bin" --add-binary "$inputs/ffprobe:bin" \
    --runtime-hook src/utils/runtime_hook.py src/main.py

app='dist/Sub Editor.app'
# Set Finder's version before signing the outer bundle, leaving nested binaries intact.
version=$(python -c 'from src.utils.version import VERSION; print(VERSION)')
plist="$app/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string "$version" "$plist"
if plutil -extract CFBundleVersion raw -o - "$plist" >/dev/null 2>&1; then
    plutil -replace CFBundleVersion -string "$version" "$plist"
else
    plutil -insert CFBundleVersion -string "$version" "$plist"
fi
codesign --force --sign - "$app"
codesign --verify --deep --strict --verbose=2 "$app"
python scripts/verify_macos.py "$app"
