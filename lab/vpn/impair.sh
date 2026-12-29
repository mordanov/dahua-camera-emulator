#!/usr/bin/env bash
# Network impairment for the VPN lab. Disabled by default. Scope: the WAN link between the gateway
# and the peer (tunnel traffic only, both directions). Camera LAN and Frigate LAN are not touched.
#   impair.sh delay <ms> [jitter_ms]   add latency (each direction) and optional jitter
#   impair.sh loss <percent>           random packet loss (each direction)
#   impair.sh down                     gateway disconnect: WAN link down on the gateway
#   impair.sh up                       gateway recovery
#   impair.sh clear                    remove netem rules and bring the link up
#   impair.sh status
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
C=(docker compose -f compose.yaml --env-file .env)
wan_if() { "${C[@]}" exec -T "$1" sh -c "ip -o -4 addr show | awk '/172\.31\.60\./ {print \$2}'"; }
each() { for n in gw peer; do "$@" "$n"; done; }
netem() { local n=$1 i; i=$(wan_if "$n" | tr -d '\r'); shift; "${C[@]}" exec -T "$n" tc qdisc replace dev "$i" root netem "$@"; }
case "${1:-}" in
  delay) each_args=(delay "${2:?ms}ms"); [ -n "${3:-}" ] && each_args+=("${3}ms"); for n in gw peer; do netem "$n" "${each_args[@]}"; done ;;
  loss) for n in gw peer; do netem "$n" loss "${2:?percent}%"; done ;;
  down) "${C[@]}" exec -T gw ip link set "$(wan_if gw | tr -d '\r')" down ;;
  up) "${C[@]}" exec -T gw ip link set "$(wan_if gw | tr -d '\r')" up ;;
  clear)
    for n in gw peer; do "${C[@]}" exec -T "$n" tc qdisc del dev "$(wan_if "$n" | tr -d '\r')" root 2>/dev/null || true; done
    "${C[@]}" exec -T gw ip link set "$(wan_if gw | tr -d '\r')" up ;;
  status) for n in gw peer; do echo "== $n"; "${C[@]}" exec -T "$n" tc qdisc show dev "$(wan_if "$n" | tr -d '\r')"; done ;;
  *) sed -n 2,12p "$0"; exit 2 ;;
esac
