# Dahua camera emulator: design

Source of truth for scope: `docs/03-dahua-camera-emulator-claude-code-prompt.md` (the spec). This file records only the build decisions. Scaffold: `miveralta-skills` `python-service` template (no DB, not public).

## Intent
Four emulated Dahua IPC-HFW2441S-S cameras so Frigate can be integration-tested without hardware. A test utility, not an NVR. Static JPEG only.

## Non-goals
UI, DB, MQTT, Telegram, motion/animation (guide 05), ONVIF certification, WS-Discovery (optional, documented only), changes to production VPS infrastructure.

## Approaches considered
1. **One container per camera, small Python supervisor** (chosen). The entrypoint starts MediaMTX, two FFmpeg encoders and uvicorn, restarts any that die with backoff, and exits if uvicorn dies. One image, four compose services, unique IPs.
2. Three containers per camera (api / mediamtx / ffmpeg). Cleaner isolation, 12 containers, more compose noise. Rejected: the supervisor is about 80 lines.
3. s6-overlay / supervisord. Extra dependency for the same job. Rejected.

## Key decisions (my calls)
- **Dahua RTSP path.** The spec requires `/cam/realmonitor?channel=1&subtype=N`. MediaMTX routes by path and ignores the query, so both subtypes would collide. Plan: a spike first. Preferred fallback is a small asyncio RTSP front proxy on the public RTSP port that rewrites `subtype=N` to an internal path (`cam/main`, `cam/sub`) toward MediaMTX on a loopback port, and passes bytes through after PLAY. Auth stays in MediaMTX. If the spike shows a simpler way, use it. Record the result in `docs/decision-log.md`.
- **Ports 80/554 as uid 10001.** Compose sets `sysctls: net.ipv4.ip_unprivileged_port_start=0` per container. No NET_BIND_SERVICE, no root.
- **Identity vs network.** `CAMERA_MAC`, `CAMERA_NETMASK`, `CAMERA_GATEWAY` are identity values returned by ONVIF/CGI only. Real addresses come from compose networks. Documented.
- **Network mode** `NETWORK_MODE=local|vpn` picks `CAMERA_IP_LOCAL` or `CAMERA_IP_VPN` for URLs returned by ONVIF/CGI.
- **HTTP auth.** Digest by default (nonce validated, implemented in `app/services/auth.py`). Basic only if `HTTP_AUTH=basic`. `HTTP_AUTH=none` is rejected.
- **Four cameras** = one compose file, four services from one image, `env/camera-0N.env` files (example files committed, real `.env` ignored). Local mode: Docker bridge `10.20.0.0/24`.
- **VPN mode** = separate lab: `lab/vpn/` with a gateway container (strongSwan + `tc netem`, `NET_ADMIN` only there) in its own netns and camera network `192.168.60.0/24`. Reproducible config and manual steps are documented. It is run only on the local Colima VM, never on the production VPS. If the tunnel cannot be brought up locally, the report says so.
- **Frigate config** example for `0.18.3`, validated against that image's config schema if the image can be pulled; else marked unvalidated.
- **Tests** marked honestly: unit (config, auth, SOAP, CGI, URL building), integration (FastAPI TestClient), stack (compose + ffprobe, needs Docker, marker `stack`), vpn (marker `vpn`, skipped when no lab).

## Left to the builder
SOAP template details, MediaMTX version pin, FFmpeg flags (`-re -loop 1`, `-g` = 2x fps, `-bf 0`, wallclock timestamps), file layout below `app/`.
