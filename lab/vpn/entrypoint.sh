#!/bin/sh
# Render swanctl.conf from env, start charon, load the config. Needs NET_ADMIN.
set -eu
: "${LOCAL_ADDR:?}" "${REMOTE_ADDR:?}" "${LOCAL_ID:?}" "${REMOTE_ID:?}"
: "${LOCAL_TS:?}" "${REMOTE_TS:?}" "${PSK:?set VPN_LAB_PSK}" "${START_ACTION:=none}" "${DPD_ACTION:=restart}"
mkdir -p /etc/swanctl
sed -e "s|@LOCAL_ADDR@|$LOCAL_ADDR|" -e "s|@REMOTE_ADDR@|$REMOTE_ADDR|" \
    -e "s|@LOCAL_ID@|$LOCAL_ID|g" -e "s|@REMOTE_ID@|$REMOTE_ID|g" \
    -e "s|@LOCAL_TS@|$LOCAL_TS|" -e "s|@REMOTE_TS@|$REMOTE_TS|" \
    -e "s|@START_ACTION@|$START_ACTION|" -e "s|@DPD_ACTION@|$DPD_ACTION|g" \
    -e "s|@PSK@|$PSK|" /etc/swanctl/swanctl.conf.tpl > /etc/swanctl/swanctl.conf
chmod 600 /etc/swanctl/swanctl.conf
CHARON="$(ls /usr/lib/ipsec/charon /usr/libexec/ipsec/charon /usr/lib/strongswan/charon 2>/dev/null | head -1)"
"$CHARON" &
for _ in $(seq 1 50); do [ -S /var/run/charon.vici ] && break; sleep 0.2; done
swanctl --load-all
echo "charon up: $LOCAL_ID -> $REMOTE_ID"
wait
