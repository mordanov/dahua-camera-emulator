# dahua-camera-emulator deployment and administration guide

Purpose: This guide explains how an administrator installs, runs, configures and troubleshoots the application in Local mode and in VPN mode.

Prerequisites:

- You have Docker with the Compose plugin on a host that you control.
- You know that the application changes no production system. Run it on a test host only.

## Architecture overview

Each camera is one container from one image. A small supervisor process inside the container starts five parts and restarts any part that stops.

| Part | Job |
|---|---|
| MediaMTX | RTSP server on `127.0.0.1:8554`. It holds the streams `cam/main` and `cam/sub`. |
| FFmpeg, two processes | Each process loops the JPEG image into an H.264 or H.265 stream and publishes it to MediaMTX. |
| RTSP proxy | Listens on the public RTSP port. It checks the password and maps Dahua paths to MediaMTX paths. |
| API | FastAPI on the HTTP port. It serves ONVIF, Dahua CGI, the snapshot and the health checks. |
| Supervisor | Starts and restarts the other parts. It exits when the API stops, so Docker restarts the container. |

The proxy exists because MediaMTX ignores the query string. The URLs `subtype=0` and `subtype=1` would reach the same stream. The proxy rewrites them to two separate paths. The decision log records the test result.

The proxy also checks the RTSP password with the same Digest code as the HTTP API. MediaMTX listens on the loopback address only and accepts TCP only. For this reason the cameras do not support UDP transport.

Identity values and real network are separate. The values `CAMERA_MAC`, `CAMERA_NETMASK` and `CAMERA_GATEWAY` only appear in ONVIF and CGI answers. They do not change the Docker network. Docker assigns the real addresses in the Compose file.

## System requirements

- A Linux host with Docker Engine 24 or newer, or Docker on a Linux virtual machine.
- About 2 CPU cores for four cameras at the default sizes. FFmpeg encodes eight streams.
- About 3 GB of memory for four containers. Each container has a limit of 768 MB.
- About 1 GB of free disk space for the image and the base images.
- VPN mode needs a kernel with IPsec support (XFRM) and permission to add `NET_ADMIN` to two containers.

## Dependencies

- Image `python:3.12-slim` with FFmpeg from the Debian package.
- MediaMTX 1.23.0, copied from the image `bluenviron/mediamtx:1.23.0`.
- Image `bluenviron/mediamtx:1.23.0-ffmpeg` as probe image for the stack tests and the VPN lab.
- Image `alpine:3.20` with strongSwan for the VPN lab only.

## Installation

Prerequisites:

- Docker works on the host and you can pull public images.
- You have the repository on the host.

1. Open a terminal in the repository.
2. Run `scripts/init-env.sh`. It creates `compose/env/camera-01.env` to `camera-04.env` with one random password.
3. Check which Docker host you use with `docker context show`.
4. Run `docker compose -f compose/local.yaml up -d --build`.
5. Wait about 30 seconds. Run `docker compose -f compose/local.yaml ps`.
6. Check that all four services show `healthy`.

WARNING: Check the Docker host before you start. Never run the application on the production server. The application belongs on a test host.

To stop the cameras, run `docker compose -f compose/local.yaml down`. The application has no volumes. Never add the option `-v` to a command on a shared host.

## Environment configuration

Each camera reads its own file `compose/env/camera-0N.env`. The file `.env.example` lists every name. The application rejects wrong values at start and names the field.

| Variable | Default | Meaning |
|---|---|---|
| `CAMERA_NAME`, `CAMERA_MODEL`, `CAMERA_SERIAL`, `CAMERA_FIRMWARE` | none, `IPC-HFW2441S-S`, none, `2.800.0000000.1` | Identity values in ONVIF and CGI. |
| `CAMERA_IP_LOCAL`, `CAMERA_IP_VPN` | none | The address that ONVIF and CGI report in each mode. |
| `CAMERA_NETMASK`, `CAMERA_GATEWAY`, `CAMERA_MAC` | `255.255.255.0`, none, none | Identity values only. They change no network. |
| `NETWORK_MODE` | `local` | `local` or `vpn`. It selects the reported address. Compose sets it. |
| `RTSP_PORT`, `HTTP_PORT` | 554, 80 | Ports inside the container. |
| `CAMERA_USERNAME`, `CAMERA_PASSWORD` | none | The login. The password is required. |
| `RTSP_AUTH` | `true` | Set `false` to switch RTSP passwords off. |
| `HTTP_AUTH` | `digest` | `digest`, or `basic` as an explicit test mode. |
| `MAIN_WIDTH`, `MAIN_HEIGHT`, `MAIN_FPS`, `MAIN_BITRATE`, `MAIN_CODEC` | 1920, 1080, 15, 2048, `h264` | Main stream. Size must be even. Bit rate in kbit/s. |
| `SUB_WIDTH`, `SUB_HEIGHT`, `SUB_FPS`, `SUB_BITRATE`, `SUB_CODEC` | 640, 360, 5, 512, `h264` | Substream. |
| `IMAGE_PATH`, `IMAGE_MODE` | none, `static` | The JPEG file. `static` shows it unchanged. `motion_demo` adds a red rectangle that crosses the frame for 8 s of every 30 s, to test Frigate motion detection. |
| `RTSP_ENABLED`, `ONVIF_ENABLED`, `CGI_ENABLED` | `true` | Switch one interface off. A disabled ONVIF or CGI returns 404. |
| `CAMERA_ONLINE` | `true` | With `false`, ONVIF and CGI return 503 and the health check fails. |
| `RTSP_DISCONNECT_INTERVAL`, `RTSP_DISCONNECT_DURATION` | 0, 0 | Every interval seconds, RTSP drops all sessions for the duration seconds. 0 switches it off. |
| `CAMERA_TIMEZONE` | `Europe/Moscow` | Time zone of the CGI time. |
| `LOG_LEVEL` | `INFO` | Log level. |

After you change a file, run `docker compose -f compose/local.yaml up -d`. Compose recreates the changed camera.

## Secrets management

- The file `scripts/init-env.sh` creates one random password. The files `compose/env/*.env` are not in Git.
- Find the password with `grep CAMERA_PASSWORD compose/env/camera-01.env`.
- Give the password to Frigate as the environment variable `FRIGATE_RTSP_PASSWORD`. Never write it in `config.yml`.
- The password is a `SecretStr` in the code. Logs replace it with `***`.
- To change the password, delete the four files, run the script again and recreate the cameras.

## Database setup

Not applicable. The application has no database.

## Docker deployment

### Local mode

Local mode puts the cameras on one Docker network, `cctv-emulator`, with the range `10.20.0.0/24`.

| Name | Address |
|---|---|
| Frigate | `10.20.0.10` |
| `camera-01` to `camera-04` | `10.20.0.101` to `10.20.0.104` |

The compose file publishes no host ports. On a Linux host, the host reaches `10.20.0.101` directly. On macOS with Colima or Docker Desktop, the host cannot reach container addresses. Run a probe container on the network instead:

```bash
docker run --rm --network cctv-emulator --entrypoint ffprobe bluenviron/mediamtx:1.23.0-ffmpeg \
  -v error -rtsp_transport tcp "rtsp://admin:PASSWORD@10.20.0.101:554/cam/realmonitor?channel=1&subtype=0"
```

To connect an existing Frigate container, set `EMULATOR_NETWORK` to the name of its network, or attach Frigate to `cctv-emulator`. Check the network ranges first. A second network cannot use `10.20.0.0/24`.

### VPN mode

VPN mode is a separate lab in `lab/vpn/`. The cameras sit behind a gateway in `192.168.60.0/24`. Frigate sits in `10.20.0.0/24`. Only an IKEv2 IPsec tunnel with a pre-shared key connects the two networks.

| Name | Address | Network |
|---|---|---|
| `gw` (gateway) | `192.168.60.1` and `172.31.60.2` | camera network and transit network |
| `peer` (the VPS side) | `172.31.60.3` and `10.20.0.2` | transit network and Frigate network |
| `frigate-sim` | `10.20.0.10` | Frigate network |
| `camera-01` to `camera-04` | `192.168.60.101` to `192.168.60.104` | camera network |

The cameras have no connection to the Frigate network. Docker isolates the bridge networks. For this reason traffic reaches the cameras only through the tunnel.

Each camera needs a route back to `10.20.0.0/24` through the gateway. The cameras drop all capabilities. A one-shot container `route-0N` with `NET_ADMIN` joins the camera network namespace and adds the route. Only `gw`, `peer`, `frigate-sim` and the route containers hold `NET_ADMIN`.

1. Stop the Local mode stack. Both modes use `10.20.0.0/24`.
2. Run `lab/vpn/up.sh up`. The script creates `lab/vpn/.env` with a random pre-shared key.
3. Wait 30 seconds. Run `docker compose -f lab/vpn/compose.yaml --env-file lab/vpn/.env ps`.
4. Run `docker compose -f lab/vpn/compose.yaml --env-file lab/vpn/.env exec gw swanctl --list-sas`.
5. Check for `ESTABLISHED` and `INSTALLED, TUNNEL`.

To stop the lab, run `lab/vpn/up.sh down`.

WARNING: If a camera container restarts, it loses its route. Run `lab/vpn/up.sh routes` to add the routes again.

The lab does not touch the production strongSwan, UFW, Nginx or Docker networks of any server. Do not run it on a host that already uses `192.168.60.0/24`, `172.31.60.0/24` or `10.20.0.0/24`. To test against a real strongSwan host, copy the traffic selectors and proposals from `lab/vpn/swanctl.conf.tpl`. Those steps are manual and outside this repository.

### Network impairment

The script `lab/vpn/impair.sh` changes the WAN link between `gw` and `peer`. It is off by default.

| Command | Effect |
|---|---|
| `impair.sh delay 100 10` | Adds 100 ms delay and 10 ms jitter in each direction. |
| `impair.sh loss 5` | Drops 5 percent of the packets in each direction. |
| `impair.sh down` | Brings the WAN link of the gateway down. |
| `impair.sh up` | Brings the link up. The tunnel recovers by itself. |
| `impair.sh clear` | Removes all rules and brings the link up. |
| `impair.sh status` | Shows the active rules. |

The rules use `tc netem` on the WAN interface of `gw` and `peer`. They affect the tunnel traffic only. They do not affect the camera network, the Frigate network, or Local mode. The camera containers have no `NET_ADMIN`.

## Nginx integration

Not applicable. The application is not public. It publishes no host port.

## SSL configuration

Not applicable. RTSP and HTTP use no TLS. The application is a test utility for a closed network.

## CI/CD

The workflow `.github/workflows/ci-cd.yml` only tests. It has five jobs. They run the quality checks, the unit and integration tests, an image build, the stack tests and the VPN tests. It pushes no image and deploys nothing. The application runs on a local host only. The decision log records this decision.

The stack job and the VPN job run on GitHub runners with Docker. Both passed on a local Colima host. They have not run on a GitHub runner yet.

## Updates

WARNING: Pull and build only on a test host. Do not use the option `-v` with `down`.

1. Pull the new code in the repository.
2. Run `docker compose -f compose/local.yaml up -d --build`.
3. Check the health with `docker compose -f compose/local.yaml ps`.

The Dockerfile pins the base images. Change the MediaMTX version only in the `Dockerfile` and in the probe image name. Run all tests after a change.

## Health checks

| Check | Meaning |
|---|---|
| `/health/live` | The API process runs. |
| `/health/ready` | The camera is online, and MediaMTX, both FFmpeg processes and the RTSP proxy run. |

Docker runs the ready check every 10 seconds. Run `docker compose -f compose/local.yaml ps` to see the state. The ready check returns 503 during a simulated RTSP disconnect.

## Logs

Run `docker compose -f compose/local.yaml logs camera-01`. The application writes JSON lines to the standard output. Docker rotates the logs at 10 MB with three files. The supervisor logs each child exit with the child name and the exit code.

## Monitoring

The application has no metrics. Use the health state of the containers. Use the stack tests as an active check.

## Backup and restore

Not applicable. The application keeps no state. The JPEG images and the example env files are in Git.

## Recovery procedures

WARNING: Recreating a container drops its open streams.

| Failure | Action |
|---|---|
| FFmpeg or MediaMTX stops | The supervisor restarts it with a delay of 1 to 10 seconds. The stream returns by itself. |
| The API stops | The container exits and Docker restarts it. |
| A container stays unhealthy | Run `docker compose -f compose/local.yaml restart camera-01`. |
| The VPN tunnel is down | Wait for recovery or restart the container `gw`. |
| A VPN camera has no route | Run `lab/vpn/up.sh routes`. |

## Rollback

WARNING: Use rollback on the test host only.

1. Check out the previous version in the repository.
2. Run `docker compose -f compose/local.yaml up -d --build`.
3. Check that all services are healthy.

## Troubleshooting

| Symptom | Cause | What to do |
|---|---|---|
| A container fails at start and the log names a field | The env file has a wrong value. | Correct the value and recreate the camera. |
| Pull from `ghcr.io` fails with 403 | An old registry login is in the Docker configuration. | Log out with `docker logout ghcr.io`, or use a clean Docker configuration. |
| Build fails because the disk is full | The Docker host has no free space. | Remove unused images that you own, or enlarge the disk. |
| `bind: address already in use` for the network | Another network uses `10.20.0.0/24`. | Stop the other stack, or change the range in both files. |
| The host cannot reach `10.20.0.101` | The host is macOS and runs Docker in a virtual machine. | Use a probe container on the network. |
| RTSP shows 401 with the right password | The URL has special characters in the password. | Percent-encode the password in the URL. |
| RTSP shows 461 | The video system uses UDP. | Set the transport to TCP. |
| The stream stops every few minutes | `RTSP_DISCONNECT_INTERVAL` is set. | Set it to 0. |
| VPN mode: ping fails | The tunnel is down or a camera has no route. | Check `swanctl --list-sas` and run `lab/vpn/up.sh routes`. |
| VPN mode: no IPsec in the kernel | The kernel has no XFRM support. | Use a Linux host or virtual machine with IPsec support. |
| ONVIF reports the wrong address | `NETWORK_MODE` does not match the mode. | Set `NETWORK_MODE` and recreate the camera. |

## Frigate integration

The file `frigate/config.example.yaml` has four cameras for Frigate 0.18.3. The main stream has the role `record`. The substream has the role `detect`.

1. Attach Frigate to the camera network at `10.20.0.10`.
2. Set `FRIGATE_RTSP_USER=admin` and `FRIGATE_RTSP_PASSWORD` for Frigate.
3. Copy the cameras section into the Frigate configuration.

The configuration parser of Frigate 0.18.3 accepts the file. It parses four cameras with the roles `record` and `detect`. To repeat the check, pull `ghcr.io/blakeblackshear/frigate:0.18.3`. Then run `FrigateConfig.parse_yaml` from `/opt/frigate` inside the image on the file, with the variables `FRIGATE_RTSP_USER` and `FRIGATE_RTSP_PASSWORD` set. The image needs about 5 GB of disk space.

This check proves the schema only. No test has run Frigate against the cameras yet.

The video is static. Motion events do not occur. See the extension plan in `05-motion-testing-extension.md` for later work.

## Topics owned by other documents

- How to use the streams, ONVIF and CGI: see the [user guide](user-guide.md).
- Code structure, tests and changes: see the [contribution guide](contribution-guide.md).
- Terms: see the [glossary](glossary.md).
