#!/usr/bin/env bash
# Start or stop the VPN lab on the CURRENT Docker host (check `docker context show`: it must be local).
#   up.sh up | down | routes
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
root=../..
[ -f "$root/compose/env/camera-01.env" ] || "$root/scripts/init-env.sh"
[ -f .env ] || { printf 'VPN_LAB_PSK=%s\n' "$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" > .env; chmod 600 .env; }
C=(docker compose -f compose.yaml --env-file .env)
case "${1:-up}" in
  up)
    if docker network inspect cctv-emulator >/dev/null 2>&1; then
      echo "Local mode stack is up and owns 10.20.0.0/24. Stop it first: docker compose -f compose/local.yaml down" >&2; exit 1
    fi
    docker image inspect dahua-camera-emulator:local >/dev/null 2>&1 || docker build -t dahua-camera-emulator:local "$root"
    "${C[@]}" up -d --build ;;
  routes) "${C[@]}" up -d --force-recreate route-01 route-02 route-03 route-04 ;;
  down) "${C[@]}" down ;;
  *) sed -n 2,3p "$0"; exit 2 ;;
esac
