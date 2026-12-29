#!/usr/bin/env bash
# Create compose/env/camera-0N.env from the examples with a random password per camera.
# Never overwrites an existing file. The files are git-ignored.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../compose/env"
for example in camera-0*.env.example; do
  target="${example%.example}"
  if [ -e "$target" ]; then echo "keep   $target"; continue; fi
  password="$(python3 -c 'import secrets; print(secrets.token_urlsafe(18))')"
  sed "s|^CAMERA_PASSWORD=.*|CAMERA_PASSWORD=${password}|" "$example" > "$target"
  chmod 600 "$target"
  echo "create $target"
done
