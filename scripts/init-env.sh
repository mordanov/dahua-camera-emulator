#!/usr/bin/env bash
# Create compose/env/camera-0N.env from the examples. All cameras share one random password,
# like real cameras that share one RTSP user for Frigate. Never overwrites an existing file.
# The files are git-ignored. Print the password with: grep CAMERA_PASSWORD compose/env/camera-01.env
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../compose/env"
password=""
for example in camera-0*.env.example; do
  target="${example%.example}"
  if [ -e "$target" ]; then echo "keep   $target"; continue; fi
  [ -n "$password" ] || password="$(python3 -c 'import secrets; print(secrets.token_urlsafe(18))')"
  sed "s|^CAMERA_PASSWORD=.*|CAMERA_PASSWORD=${password}|" "$example" > "$target"
  chmod 600 "$target"
  echo "create $target"
done
