# dahua-camera-emulator

Four emulated Dahua IPC-HFW2441S-S cameras for integration tests of Frigate. Each camera offers an RTSP main stream and substream, a small ONVIF subset, a small Dahua CGI subset and a JPEG snapshot. The video is one static JPEG per camera.

It is a test utility, not an NVR, and it is not ONVIF certified. Specification: [docs/03-dahua-camera-emulator-claude-code-prompt.md](docs/03-dahua-camera-emulator-claude-code-prompt.md).

## Quick start (Local mode)

```bash
scripts/init-env.sh                                    # per-camera env files, one random password
docker compose -f compose/local.yaml up -d --build     # cameras at 10.20.0.101-104
docker compose -f compose/local.yaml ps                # wait for "healthy"
docker compose -f compose/local.yaml down              # stop
```

Streams: `rtsp://admin:PASSWORD@10.20.0.101:554/cam/realmonitor?channel=1&subtype=0` (main) and `subtype=1` (sub). Use TCP.

## Where to read

| Topic | Document |
|---|---|
| Use the streams, ONVIF, CGI, Frigate | [User guide](docs/user-guide.md) |
| Architecture, settings, Local mode, VPN mode, impairment, troubleshooting | [Deployment and administration guide](docs/deployment-administration-guide.md) |
| Code structure and tests | [Contribution guide](docs/contribution-guide.md) |
| Decisions | [Decision log](docs/decision-log.md) |
| Design and plan | [docs/superpowers/](docs/superpowers/) |

## Tests

```bash
./scripts/check.sh                                     # lint, types, unit and integration tests
uv run pytest -m stack                                 # needs the Local mode stack
lab/vpn/up.sh up && VPN_LAB=1 uv run pytest -m vpn     # needs the VPN lab
```

## Safety

The project changes no production system and has no deploy job. Run it on a test host. Never write real passwords into Git: `compose/env/*.env` and `lab/vpn/.env` are ignored.
