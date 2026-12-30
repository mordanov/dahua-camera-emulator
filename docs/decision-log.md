# Decision log

Record each decision that changes a rule, a tool or the architecture. Do not reverse a recorded decision without asking the owner. A recorded exception to a mandatory platform rule also goes here with its rule ID, scope and review date.

| Date | Decision | Reason |
|---|---|---|
| 2026 | Project dahua-camera-emulator is created from the platform template with Python 3.12. | Start from the platform defaults: uv, ruff, mypy strict, pytest, Docker, GitHub Actions. |
| 2026-12-29 | D-E1: No deploy job in CI. The scaffolded SSH deploy to the shared VPS and the `deploy/` snippets were removed. The image build does not push. | The application is a test utility. The spec forbids changes to production infrastructure. |
| 2026-12-29 | D-E2: One container per camera with a Python supervisor (MediaMTX, two FFmpeg, RTSP proxy, API). | One image and four Compose services stay simple. The supervisor restarts parts with backoff and exits when the API stops. |
| 2026-12-29 | D-E3: An RTSP front proxy maps `subtype=N` to `cam/main` and `cam/sub`. | Spike on MediaMTX 1.23.0: `?subtype=0` and `?subtype=1` both returned the same 640x360 stream, because MediaMTX ignores the query string. |
| 2026-12-29 | D-E4: The proxy checks RTSP passwords with the HTTP Digest code. MediaMTX has no auth and listens on loopback. Once a request authenticates, the TCP connection stays authenticated. | One password rule for HTTP and RTSP. A nonce older than 5 minutes cannot break a long session. |
| 2026-12-29 | D-E5: RTSP supports TCP only. UDP SETUP gets 461 and clients fall back to TCP (checked with ffprobe). | Behind the proxy, MediaMTX would send UDP to the proxy's loopback address. |
| 2026-12-29 | D-E6: Ports 80 and 554 bind as uid 10001 through the sysctl `net.ipv4.ip_unprivileged_port_start=0` in each container. | The cameras keep `cap_drop: ALL` and run as non-root. |
| 2026-12-29 | D-E7: The VPN lab uses two strongSwan containers (gateway and peer) with routed IKEv2 and a PSK. A one-shot `route-0N` container with `NET_ADMIN` adds the return route in each camera namespace. | Cameras must not hold `NET_ADMIN`. Docker gives no other way to set a route in a container without capabilities. Limit: a restarted camera needs `lab/vpn/up.sh routes`. |
| 2026-12-29 | D-E8: Local mode and the VPN lab cannot run together. | Both use `10.20.0.0/24` for the Frigate network, as in the production plan. |
| 2026-12-29 | D-E9: The seven topics of the spec map to the three platform guides. User guide: usage, Frigate, errors. Deployment guide: architecture, settings, Local mode, VPN mode, impairment, troubleshooting. Contribution guide: structure and tests. | The platform standard requires exactly three guides. |
| 2026-12-29 | D-E10: The Frigate example passes `FrigateConfig.parse_yaml` of the 0.18.3 image (schema only). Frigate has not run against the cameras. | The first attempt waited for disk space. After the owner cleared Colima, the image was pulled, the check ran, and the image was removed. |
| 2026-12-29 | D-E11: ONVIF accepts HTTP Digest/Basic and WS-Security UsernameToken. GetSystemDateAndTime needs no login. | Many ONVIF libraries use WS-Security. The open clock call is an ONVIF convention. |
| 2026-12-29 | D-E12: All four cameras share one random password, created by `scripts/init-env.sh`. | This matches a real site where Frigate uses one RTSP user. |
| 2026-12-30 | D-E13: CI runs the stack tests and the VPN tests as jobs. CI still deploys nothing. The application runs on a local host only. | The owner wants no VPS deployment. Tests catch regressions in the Docker setup. |
