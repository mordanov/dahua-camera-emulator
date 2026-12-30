# dahua-camera-emulator

Four emulated Dahua IPC-HFW2441S-S cameras (RTSP, ONVIF subset, Dahua CGI subset) for Frigate integration tests. Runs locally only. There is no deployment and no VPS target. Spec: `docs/03-dahua-camera-emulator-claude-code-prompt.md`.

## Stack

Python 3.12, FastAPI, pydantic-settings, uv (`uv.lock` is committed), ruff, mypy strict, pytest. MediaMTX, FFmpeg, Docker Compose. VPN lab: strongSwan and `tc netem`.

## Commands

| Task | Command |
|---|---|
| Install | `uv sync` |
| All checks (same as CI, without Docker) | `./scripts/check.sh` |
| Local mode up / down | `scripts/init-env.sh` then `docker compose -f compose/local.yaml up -d --build` / `... down` |
| Stack tests (need Local mode up) | `uv run pytest -m stack` |
| VPN lab up / down | `lab/vpn/up.sh up` / `lab/vpn/up.sh down` |
| VPN tests (need the lab up) | `VPN_LAB=1 uv run pytest -m vpn` |

Local mode and the VPN lab share `10.20.0.0/24`. Run one at a time.

## Structure

- `app/config.py` - the only module that reads environment variables
- `app/api/` - routers (`health`, `dahua`, `onvif`), no business logic
- `app/services/` - logic, never imports FastAPI
- `app/rtsp/` - MediaMTX config, FFmpeg command, RTSP proxy; `app/supervisor.py` is the container entrypoint
- `compose/`, `lab/vpn/`, `frigate/`, `images/` - Local mode, VPN lab, Frigate example, test JPEGs
- `docs/` - the three guides, glossary, decision log; `docs/superpowers/` design and plan

## Hard rules

1. Never commit a secret. `compose/env/*.env` and `lab/vpn/.env` are ignored. Passwords are `SecretStr`.
2. Read settings only through `app.config.get_settings()`. Identity values (MAC, netmask, gateway) never change the real network.
3. APIs return error codes, never exception text. No blocking I/O in async handlers.
4. Camera containers keep `cap_drop: ALL`. Only the VPN lab gateway, peer, Frigate stand-in and route containers get `NET_ADMIN`.
5. No deploy step, no registry push, no change to any server. CI only tests and builds (decision D-E1).
6. Never run `docker compose down -v`, `docker volume prune` or `docker system prune --volumes` without the owner's say-so.
7. Do not reverse a decision in `docs/decision-log.md` without asking the owner.
8. Documentation has one owner per topic. Run the platform `validate-docs.sh` after doc changes.
9. Never report a test as passed if it did not run. Stack and VPN tests skip without their environment.

## Behaviour rules

Think before coding. Keep it simple. Make surgical changes. Turn the task into a check that can pass or fail, and report real results.
