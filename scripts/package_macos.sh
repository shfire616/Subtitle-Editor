#!/bin/bash
# Package the verified .app without requiring Finder automation or a separate volume icon.
set -euo pipefail

image=${1:?Pass the output DMG path}
folder=$(mktemp -d "build/dmg.XXXXXXXX")
ditto 'dist/Sub Editor.app' "$folder/Sub Editor.app"
ln -s /Applications "$folder/Applications"
codesign --verify --deep --strict "$folder/Sub Editor.app"
hdiutil create -volname 'Sub Editor' -srcfolder "$folder" -format UDZO -ov "$image"
hdiutil verify "$image"
