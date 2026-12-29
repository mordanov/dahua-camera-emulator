# Dahua Camera Emulator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans. Steps use checkbox syntax.

**Goal:** Four independent emulated Dahua IPC-HFW2441S-S cameras (RTSP main/sub, ONVIF subset, Dahua CGI subset, snapshot) for Frigate integration tests.

**Architecture:** One image, one container per camera. `app/supervisor.py` starts MediaMTX, two FFmpeg encoders (static JPEG, main and sub) and uvicorn, and restarts crashed children. FastAPI serves health, ONVIF SOAP, Dahua CGI and snapshot. An RTSP front proxy maps `?subtype=N` to MediaMTX paths (see Task 4).

**Tech Stack:** Python 3.12, FastAPI, pydantic-settings, uv, ruff, mypy strict, pytest; MediaMTX, FFmpeg, Docker Compose, strongSwan + tc netem (VPN lab only).

**Spec:** `docs/03-dahua-camera-emulator-claude-code-prompt.md`, `docs/superpowers/specs/2026-12-29-dahua-camera-emulator-design.md`

## Global Constraints

- Python 3.12; mypy strict; `./scripts/check.sh` must pass (scaffold rule 4).
- `IMAGE_MODE=static` only; any other value is a validation error.
- RTSP paths exactly `/cam/realmonitor?channel=1&subtype=0` (main) and `...subtype=1` (sub).
- Cameras `camera-01..04`; Local IPs `10.20.0.101-104`, VPN IPs `192.168.60.101-104`, gateway `192.168.60.1`, Frigate `10.20.0.10`.
- HTTP Digest default; Basic only when `HTTP_AUTH=basic`.
- No NET_ADMIN on camera containers. No changes to production VPS, strongSwan, UFW, Nginx. Docker context must be `colima` (local).
- Secrets: `CAMERA_PASSWORD` is `SecretStr`, never logged, never committed.
- Never mark a test passed unless it ran.

## Review Focus

- Wrong password / no credentials on RTSP and HTTP → 401, never 200 (tests in Tasks 3, 4).
- `.env` with bad MAC / IP / even-odd resolution / fps 0 → startup fails with a clear field name (Task 1).
- FFmpeg or MediaMTX killed → stream returns within 15 s (Task 4 stack test).
- Snapshot of a missing/corrupt JPEG → startup fails, not a 500 at request time (Task 1).
- Two cameras must never share serial/MAC/IP (Task 6 test).

## File Structure

- `app/config.py` camera settings + validation
- `app/services/identity.py` URLs, serial/MAC, network-mode address choice
- `app/services/auth.py` Digest/Basic verify
- `app/services/onvif.py` SOAP builders; `app/api/onvif.py` routes
- `app/services/dahua.py` CGI text builders; `app/api/dahua.py` routes
- `app/api/snapshot` is inside `dahua.py` (+ ONVIF snapshot URI)
- `app/rtsp/` `mediamtx.py` (config render), `ffmpeg.py` (cmd builder), `proxy.py` (front proxy)
- `app/supervisor.py` process supervisor / container entrypoint
- `compose/` `local.yaml`, `env/camera-0N.env.example`; `lab/vpn/` gateway lab; `frigate/config.example.yaml`; `images/` sample JPEGs

---

### Task 1: Camera settings and identity

**Files:** Modify `app/config.py`, `.env.example`; Create `app/services/identity.py`, `tests/unit/test_config.py` (extend), `tests/unit/test_identity.py`

**Interfaces:**
- Produces: `CameraSettings` (all variables from spec section 4 + `NETWORK_MODE: Literal["local","vpn"]`, `HTTP_AUTH: Literal["digest","basic"]`, `CAMERA_PASSWORD: SecretStr`); `get_settings()`.
- Produces: `identity.advertised_ip(s) -> str`, `identity.rtsp_url(s, subtype: int, *, with_auth: bool=False) -> str`, `identity.http_base(s) -> str`, `identity.snapshot_url(s) -> str`.

- [ ] Failing tests: valid env loads; bad `CAMERA_MAC`, bad IP, `MAIN_FPS=0`, odd width/height, `IMAGE_MODE=motion`, `HTTP_AUTH=none`, missing image file each raise `ValidationError` naming the field; `advertised_ip` returns local/vpn IP by `NETWORK_MODE`; `rtsp_url(s,1)` == `rtsp://10.20.0.101:554/cam/realmonitor?channel=1&subtype=1`.
- [ ] Run `uv run pytest tests/unit -q` → FAIL.
- [ ] Implement with pydantic validators (ipaddress, regex MAC, file exists/JPEG magic bytes).
- [ ] Run tests → PASS. Commit `feat: camera settings and identity`.

### Task 2: Digest/Basic auth

**Files:** Create `app/services/auth.py`, `app/api/deps.py`, `tests/unit/test_auth.py`

**Interfaces:**
- Produces: `check_authorization(header: str|None, method: str, uri: str, s: CameraSettings) -> bool`; `challenge(s) -> str` (WWW-Authenticate value); FastAPI dependency `require_auth` raising 401 with challenge and `{"error":"UNAUTHORIZED"}`.

- [ ] Tests: no header → False; correct Digest (RFC 2617 qop=auth, computed in test) → True; wrong password → False; replayed/unknown nonce → False; Basic accepted only if `HTTP_AUTH=basic`, rejected under digest.
- [ ] Implement HMAC-signed nonce with timestamp (no server state).
- [ ] Run tests → PASS. Commit.

### Task 3: Dahua CGI + snapshot

**Files:** Create `app/services/dahua.py`, `app/api/dahua.py`, `tests/unit/test_dahua.py`, `tests/integration/test_dahua_api.py`; Modify `app/main.py`

**Interfaces:**
- Produces routes: `GET /cgi-bin/magicBox.cgi?action=getSystemInfo`, `configManager.cgi?action=getConfig&name=Network|Encode`, `snapshot.cgi?channel=1`, `global.cgi?action=getCurrentTime`. Bodies are Dahua `key=value` lines (`serialNumber=...`, `deviceType=IPC-HFW2441S-S`, `table.Network.eth0.IPAddress=...`, `table.Encode[0].MainFormat[0].Video.FPS=15`). Unknown action/name → 400 `Error` text; `CGI_ENABLED=false` → 404.

- [ ] Tests (TestClient + Digest helper): 401 without auth; getSystemInfo contains configured serial; Network shows `.env` IP/MAC/gateway; Encode shows main/sub width/height/fps/bitrate/codec; snapshot returns `image/jpeg` bytes equal to the file; getCurrentTime formatted `result=YYYY-MM-DD HH:MM:SS` in `CAMERA_TIMEZONE`; unsupported action → 400.
- [ ] Implement; read JPEG once at startup (blocking I/O out of handlers).
- [ ] Run → PASS. Commit.

### Task 4: RTSP pipeline (spike first)

**Files:** Create `app/rtsp/mediamtx.py`, `ffmpeg.py`, `proxy.py`, `app/supervisor.py`, `tests/unit/test_rtsp_config.py`, `tests/stack/test_rtsp.py`; Modify `Dockerfile` (add ffmpeg, pinned MediaMTX binary), `docs/decision-log.md`

**Interfaces:**
- Produces: `render_mediamtx_config(s) -> str` (internal listener `127.0.0.1:8554`, paths `cam/main`, `cam/sub`, publisher user internal, reader user `CAMERA_USERNAME`); `ffmpeg_cmd(s, stream: Literal["main","sub"]) -> list[str]` (`-re -loop 1 -i IMAGE_PATH`, scale, fps, bitrate, `-g 2*fps -bf 0`, `-use_wallclock_as_timestamps`-equivalent, rtsp publish to internal path); `proxy.rewrite_request_line(line: bytes) -> bytes` mapping `/cam/realmonitor?channel=1&subtype=N` (and trackID suffixes) to `/cam/main|sub`.

- [ ] **Spike:** run MediaMTX + two ffmpeg locally in Docker (colima) and check with `ffprobe` whether a query-selected path can work without a proxy. Record result in `docs/decision-log.md`. If the proxy is needed, continue below.
- [ ] Tests: ffmpeg_cmd contains configured resolution/fps/bitrate/codec (h264→libx264, h265→libx265); mediamtx config requires auth when `RTSP_AUTH=true`; `rewrite_request_line` unit cases (DESCRIBE, SETUP with trackID, unknown path → unchanged → 404 upstream).
- [ ] Implement; proxy forwards bytes both ways after rewriting request lines only (RTSP interleaved TCP supported); UDP RTP is handled by MediaMTX directly is NOT possible behind proxy, so document: proxy advertises TCP-only transport for the Dahua path (Frigate uses TCP).
- [ ] Supervisor: start order mediamtx → ffmpeg×2 → proxy → uvicorn; restart child with exponential backoff (1,2,4,max 10 s); `RTSP_DISCONNECT_INTERVAL/DURATION` periodically stops RTSP listener for the duration (0 = off); exit non-zero if uvicorn exits.
- [ ] Stack test (`@pytest.mark.stack`, needs Docker): `ffprobe` main → 1920x1080 h264 15 fps; sub → 640x360 5 fps; wrong password fails; after `docker kill`-ing ffmpeg child (pkill in container) ffprobe succeeds again within 15 s.
- [ ] Run unit tests → PASS; stack test → record real result. Commit.

### Task 5: ONVIF Device/Media

**Files:** Create `app/services/onvif.py`, `app/api/onvif.py`, `tests/unit/test_onvif.py`, `tests/integration/test_onvif_api.py`

**Interfaces:**
- Produces `POST /onvif/device_service`, `POST /onvif/media_service`; handler dispatch on the SOAP body's first element local name; operations: GetDeviceInformation, GetCapabilities, GetServices, GetSystemDateAndTime, GetHostname, GetNetworkInterfaces (device); GetProfiles, GetStreamUri, GetSnapshotUri, GetVideoSources, GetVideoEncoderConfigurations (media). SOAP 1.2, namespaces `tds`, `trt`, `tt`. Unknown op → SOAP Fault `ter:ActionNotSupported`, HTTP 400. GetSystemDateAndTime allowed without auth (ONVIF convention); others require HTTP auth. Parse request with `defusedxml`.

- [ ] Tests: each op returns well-formed XML (parsed with `xml.etree`), correct namespaces; GetDeviceInformation has model/serial/firmware; GetProfiles returns `Profile_Main`/`Profile_Sub` with configured resolution; GetStreamUri returns `identity.rtsp_url` for the advertised IP; GetSnapshotUri returns `http://<ip>:80/cgi-bin/snapshot.cgi?channel=1`; unknown op → Fault; no auth → 401; XXE payload rejected.
- [ ] Implement; `ONVIF_ENABLED=false` → 404. Run → PASS. Commit.

### Task 6: Health, four instances, Docker image and Compose (Local mode)

**Files:** Modify `app/api/health.py`, `Dockerfile`, `docker-compose.yml` → replaced by `compose/local.yaml`; Create `compose/env/camera-0{1..4}.env.example`, `images/camera-0{1..4}.jpg` (generated labelled test cards), `tests/unit/test_instances.py`, `tests/stack/test_local_mode.py`

**Interfaces:** `/health/live` (process up), `/health/ready` (503 if mediamtx or an ffmpeg is down, or `CAMERA_ONLINE=false`). Compose: network `cctv-emulator` `10.20.0.0/24`, services `camera-01..04` at `.101-.104`, `sysctls: net.ipv4.ip_unprivileged_port_start=0`, `cap_drop: ALL`, read-only root, tmpfs `/tmp`, healthcheck on `/health/ready`, no host ports published by default, secrets via `env_file`.

- [ ] Test: load the four example env files → all serials/MACs/IPs unique, names `Camera-01..04`.
- [ ] Build image; `docker compose -f compose/local.yaml up -d`; stack test: all four healthy; from a sidecar container on the same network, `ffprobe` each camera main+sub, `curl --digest` each CGI/ONVIF endpoint, wrong password → 401.
- [ ] Commit.

### Task 7: Frigate example and validation

**Files:** Create `frigate/config.example.yaml`, `docs/frigate-integration.md`

- [ ] Config for 4 cameras: main `record` role, sub `detect` role, `-rtsp_transport tcp`, credentials via `{FRIGATE_RTSP_PASSWORD}` env substitution, no ONVIF required.
- [ ] Validate against image `ghcr.io/blakeblackshear/frigate:0.18.3` schema (pull on colima; run its config validation). If pull or validation fails, mark "unvalidated" in the doc and report.
- [ ] Optional: run Frigate against the Local stack and confirm 4 cameras ingest. Commit.

### Task 8: Network impairment and VPN lab

**Files:** Create `lab/vpn/` (`compose.yaml`, gateway Dockerfile, `swanctl.conf.example`, `impair.sh`, `README.md`), `tests/vpn/test_vpn.py`

- [ ] Gateway container (only one with `NET_ADMIN`): own network `192.168.60.0/24` with cameras `.101-.104`, gateway `.1`; peer container ("vps-side") with strongSwan and Frigate-side network `10.20.0.0/24`. Cameras re-IP via `CAMERA_IP_VPN` and `NETWORK_MODE=vpn`; no camera attached to the Frigate network.
- [ ] `impair.sh` supports `delay|loss|down|up|clear` using `tc netem` on the gateway's camera-side interface; default off.
- [ ] Try to bring up the tunnel on colima. Test (`@pytest.mark.vpn`, skipped unless `VPN_LAB=1`): tunnel established, ping/ffprobe camera through tunnel, netem loss visible, recovery after `down`/`up`. Report honestly what ran.
- [ ] Commit.

### Task 9: Documentation and final verification

**Files:** `README.md`, `docs/architecture.md`, `docs/configuration.md`, `docs/local-mode.md`, `docs/vpn-mode.md`, `docs/frigate-integration.md`, `docs/troubleshooting.md`, `docs/testing.md`; update the three platform guides and `scripts/validate-docs.sh` run.

- [ ] Write docs (one owner per topic, link rather than copy); document unsupported CGI/ONVIF commands, WS-Discovery/multicast limits, "no ONVIF certification", identity vs network config.
- [ ] Run `./scripts/check.sh`, `docker compose` stack tests, `validate-docs.sh`; paste real results into `docs/testing.md`. Final report lists implemented, skipped, real results, start/stop commands, Frigate config, limits, manual steps.
