# dahua-camera-emulator contribution guide

Purpose: This guide explains how a developer sets up the project, changes the code and runs the tests.

Prerequisites:

- You have Python 3.12, `uv` and Git.
- You have Docker if you run the stack tests or the VPN tests.

## Development environment setup

1. Clone the repository.
2. Run `uv sync`.
3. Run `./scripts/check.sh`. It runs the lint check, the format check, the type check and the default tests.
4. Run `scripts/init-env.sh` if you need the stack tests.

The tests need no `.env` file. The test fixtures set every required environment variable and create a small JPEG file.

Run one API process without Docker with a camera env file:

```bash
set -a; . compose/env/camera-01.env; IMAGE_PATH=images/camera-01.jpg; set +a
uv run uvicorn app.main:create_app --factory --port 8000
```

This starts the API only. MediaMTX, FFmpeg and the RTSP proxy need the supervisor and the image.

## Repository structure

| Path | Content |
|---|---|
| `app/config.py` | The only module that reads environment variables. Validates one camera. |
| `app/main.py` | The `create_app()` factory. It wires routers and reads the JPEG once. |
| `app/api/` | Routers: `health`, `dahua`, `onvif`, and the auth dependencies in `deps.py`. |
| `app/services/` | Business logic without FastAPI: `identity`, `auth`, `dahua`, `onvif`, `status`. |
| `app/rtsp/` | `mediamtx.py` renders the MediaMTX config, `ffmpeg.py` builds commands, `proxy.py` is the RTSP proxy. |
| `app/supervisor.py` | The container entrypoint that runs and restarts all parts. |
| `compose/` | `local.yaml` for Local mode and the camera env examples. |
| `lab/vpn/` | The VPN lab: gateway, peer, `impair.sh`, `up.sh`. |
| `frigate/` | The example Frigate configuration. |
| `images/` | The test JPEG images. |
| `tests/unit`, `tests/integration`, `tests/stack`, `tests/vpn` | The four test levels. |
| `docs/` | The three guides, the glossary and the decision log. Files `01` to `05` are the source guides. |

## Architecture and module boundaries

- Routers in `app/api/` contain no logic. They call functions in `app/services/` and return the result.
- Modules in `app/services/` never import FastAPI. They take a `Settings` object and return strings or booleans.
- Only `app/config.py` reads the environment. Every other module receives `Settings`.
- `app/rtsp/` has no HTTP code. The proxy uses `app/services/auth.py` for passwords.
- Handlers never do blocking input or output. The JPEG is read once at start. The health check reads a small status file in a thread.
- The supervisor writes `STATUS_FILE`. The health check reads it. The two share no other state.
- Error bodies use stable codes such as `{"error": "UNAUTHORIZED"}`. CGI errors use the Dahua text `Error`. ONVIF errors use SOAP faults.

The reason for the RTSP proxy is in the decision log. If a future MediaMTX version reads the query string, remove the proxy and keep the tests.

## Coding conventions

- Python 3.12 with type hints. `mypy` runs in strict mode.
- Names of settings are lower case in code and upper case in the environment.
- Validate every new setting in `app/config.py`. A wrong value must stop the start and name the field.
- Never log a password. Use `SecretStr` and read the value only where you need it.
- Keep the application small. Do not add a user interface, a database, MQTT or recording. See the scope in `docs/03-dahua-camera-emulator-claude-code-prompt.md`.

## Dependency management

- Add runtime packages with `uv add NAME`. Add test packages with `uv add --dev NAME`.
- Commit `uv.lock`. The image builds with `uv sync --frozen`.
- Run `uv run pip-audit --strict` before you merge. The workflow runs it too.
- Parse XML only with `defusedxml`. Never use the standard parser on request data.

## Git workflow

1. Create a branch from `main`.
2. Make small commits. Run `./scripts/check.sh` before each commit.
3. Push the branch and open a pull request.
4. Merge after the checks pass and a reviewer approves.

## Branch conventions

Use `feat/NAME`, `fix/NAME`, `docs/NAME` or `chore/NAME`. Use lower case and hyphens.

## Commit conventions

Use the form `type: short summary`. Allowed types are `feat`, `fix`, `docs`, `test`, `refactor` and `chore`. Write the summary in the imperative mood. Do not commit `compose/env/*.env` or `lab/vpn/.env`.

## Pull request requirements

- The description says what changed and why.
- `./scripts/check.sh` passes.
- The change has tests, or the description explains why not.
- The stack tests pass if the change touches `app/rtsp/`, the `Dockerfile` or `compose/`.
- The VPN tests pass if the change touches `lab/vpn/`.
- The documentation changes with the behavior.

## Testing requirements

The tests have four levels. Each level has a marker.

| Level | Marker | Needs | What it proves |
|---|---|---|---|
| Unit | `unit` | Nothing | Settings validation, identity, auth, SOAP and CGI builders, MediaMTX and FFmpeg commands, proxy path mapping, proxy auth against a fake upstream. |
| Integration | `integration` | Nothing | The API through the ASGI transport: Digest login, CGI, snapshot bytes, ONVIF operations, WS-Security, XML attacks. |
| Stack | `stack` | Docker and the Local mode stack | Real RTSP main and substream through `ffprobe`, wrong password, four independent cameras, recovery after FFmpeg or MediaMTX is killed. |
| VPN | `vpn` | Docker and the VPN lab, and `VPN_LAB=1` | IKE and child SA, traffic through ESP, isolation, delay, loss, gateway down and recovery. |

Commands:

| Task | Command |
|---|---|
| Default tests and all checks | `./scripts/check.sh` |
| Stack tests | `docker compose -f compose/local.yaml up -d --build` then `uv run pytest -m stack` |
| VPN tests | `lab/vpn/up.sh up` then `VPN_LAB=1 uv run pytest -m vpn` |

Rules:

- The default run excludes `stack` and `vpn`. Their tests skip when the stack or the lab is missing. A skipped test is not a passed test.
- Never report a test as passed if it did not run. State the real counts.
- Run the stack tests with a Docker configuration that can pull public images. See the deployment guide for the `ghcr.io` login problem.
- Stack and VPN tests change container state. The VPN tests restore the lab after each test.
- Mock only external systems. The fake RTSP upstream in the unit tests replaces MediaMTX and nothing else.

## Ruff and linting

Run `uv run ruff check .` and `uv run ruff format .`. Run `uv run mypy app tests`. The line length is 100. The rule set is in `pyproject.toml`. Tests may use asserts and fixed test passwords. The stack tests and VPN tests may call `docker` with `subprocess`.

## Database migration development

Not applicable. The application has no database.

## Adding features

1. Check that the feature is in scope. Motion and animation belong to `docs/05-motion-testing-extension.md` and are not in the first version.
2. Write the failing test first.
3. Add the code in the right layer, as in the module boundaries above.
4. Add new settings to `app/config.py`, `.env.example` and the env examples under `compose/env/`.
5. Update the guides that own the topic.

To add an ONVIF operation, add a function in `app/services/onvif.py` and register it in `DEVICE_OPS` or `MEDIA_OPS`. To add a CGI command, add a branch in `app/api/dahua.py` and a builder in `app/services/dahua.py`.

## Adding integrations

Add an integration only if a test needs it. Keep it out of the camera image if possible. Give extra capabilities, such as `NET_ADMIN`, only to a separate container and never to a camera container. Record the decision in `docs/decision-log.md`.

## Updating documentation

- Each topic has one owner document. Link to it. Do not copy it.
- Update the document in the same change as the code.
- Run `../miveralta-skills/scripts/validate-docs.sh .` if the platform scripts are present. Adjust the path to your checkout.
- Use the terms from the glossary.

## Code review requirements

- The reviewer checks the layer boundaries, the tests and the security rules.
- The reviewer checks that no secret is in the diff.
- The reviewer checks that the change adds no deploy step and no change to a production system.
- The reviewer asks for the real test output when the change affects the streams or the lab.

## Topics owned by other documents

- Run, configure and troubleshoot the cameras: see the [deployment and administration guide](deployment-administration-guide.md).
- Use the streams, ONVIF and CGI: see the [user guide](user-guide.md).
- Terms: see the [glossary](glossary.md).
