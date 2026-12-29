# dahua-camera-emulator user guide

Purpose: This guide explains what the application does and how a user connects Frigate or another video system to the emulated cameras.

Prerequisites:

- The administrator started the application and gave you the camera addresses and the password.
- You have a video system that reads RTSP, such as Frigate, or the `ffprobe` program.

## Overview

The application provides four emulated Dahua IPC-HFW2441S-S cameras. Each camera has a main stream and a substream. Each camera also answers a small subset of ONVIF and Dahua CGI requests.

The video is one static JPEG image per camera. The image never moves, so motion detection does not trigger. The application is a test utility. It is not an NVR and it is not certified by ONVIF.

## Main features

- Four independent cameras: `camera-01` to `camera-04`, each with its own address, serial number and MAC address.
- RTSP main stream and substream with password protection.
- ONVIF information and media operations that return the stream addresses.
- Dahua CGI commands for system information, network and encoder settings, time and snapshot.
- Snapshot of the configured JPEG image.

## Getting started

Prerequisites:

- You know the address of one camera and the shared password.

1. Ask the administrator for the camera addresses and the password.
2. Open the main stream address in your video system.
3. Open the substream address in the same way.
4. Read the video information with `ffprobe` to confirm the size and frame rate.

## Installation or account setup

Prerequisites:

- The administrator started the cameras.

The application needs no installation on your side. Use the user name `admin`. The administrator gives you the password. All four cameras share one password.

## User workflows

### Read a stream

Prerequisites:

- You have the password.

Use these addresses. Replace `ADDRESS` with the camera address and `PASSWORD` with the password.

| Stream | Address |
|---|---|
| Main stream | `rtsp://admin:PASSWORD@ADDRESS:554/cam/realmonitor?channel=1&subtype=0` |
| Substream | `rtsp://admin:PASSWORD@ADDRESS:554/cam/realmonitor?channel=1&subtype=1` |

1. Use TCP as the RTSP transport.
2. Open the address in your video system.
3. Check that the picture is the test image of that camera.

WARNING: The cameras do not support UDP transport. A video system that tries UDP first receives the error 461 and then switches to TCP. Set TCP at the start to avoid the delay.

### Configure Frigate

Prerequisites:

- You use Frigate 0.18.3.

1. Copy `frigate/config.example.yaml` to the Frigate configuration.
2. Set the environment variables `FRIGATE_RTSP_USER` and `FRIGATE_RTSP_PASSWORD` for Frigate.
3. Start Frigate and open the camera views.

The example uses the main stream for recording and the substream for detect and motion. Frigate does not need ONVIF to read RTSP. The example does not configure ONVIF.

NOTE: The configuration parser of Frigate 0.18.3 accepts the example. No test has run Frigate against the cameras yet. The deployment guide has the validation command.

### Call ONVIF and CGI

Prerequisites:

- You have the password and the camera address.

1. Send an HTTP request to port 80 of the camera.
2. Use HTTP Digest authentication with the user `admin`.
3. Read the answer.

| Request | Result |
|---|---|
| `GET /cgi-bin/magicBox.cgi?action=getSystemInfo` | Serial number, model and firmware. |
| `GET /cgi-bin/configManager.cgi?action=getConfig&name=Network` | Address, MAC address, gateway and host name. |
| `GET /cgi-bin/configManager.cgi?action=getConfig&name=Encode` | Size, frame rate, bit rate and codec of both streams. |
| `GET /cgi-bin/snapshot.cgi?channel=1` | The JPEG image. |
| `GET /cgi-bin/global.cgi?action=getCurrentTime` | The camera time. |
| `POST /onvif/device_service` | GetDeviceInformation, GetCapabilities, GetServices, GetSystemDateAndTime, GetHostname, GetNetworkInterfaces. |
| `POST /onvif/media_service` | GetProfiles, GetStreamUri, GetSnapshotUri, GetVideoSources, GetVideoEncoderConfigurations. |

ONVIF requests accept HTTP Digest or a WS-Security UsernameToken. GetSystemDateAndTime needs no password.

Every other CGI command returns HTTP 400. Every other ONVIF operation returns a SOAP fault with HTTP 400. The application has no PTZ, audio, events, WS-Discovery or recording.

## Commands and interface elements

| Element | What it does |
|---|---|
| `/health/live` | Shows that the process runs. No password. |
| `/health/ready` | Shows that the streams run and the camera is online. No password. |
| Profile token `Profile_Main` | ONVIF profile of the main stream. |
| Profile token `Profile_Sub` | ONVIF profile of the substream. |

## Settings

The administrator sets the camera values. The user can ask for a change. The deployment guide lists all settings. These values matter to a user:

| Setting | Values | Effect |
|---|---|---|
| Main stream size and frame rate | 1920x1080 at 15 frames per second | What Frigate records. |
| Substream size and frame rate | 640x360 at 5 frames per second | What Frigate analyzes. |
| Codec | `h264` or `h265` | Video format of each stream. |
| Network mode | `local` or `vpn` | Which address ONVIF and CGI report. |

## Common errors

| Message or symptom | Cause | What to do |
|---|---|---|
| RTSP error 401 | The password is wrong or missing. | Ask the administrator for the password. |
| RTSP error 404 | The path is wrong. | Use the exact path with `channel=1` and `subtype=0` or `subtype=1`. |
| RTSP error 461 | The video system tried UDP. | Set the RTSP transport to TCP. |
| HTTP 401 | The password is wrong. | Check the user name and the password. |
| HTTP 400 on a CGI command | The application does not support the command. | Use a command from the table. |
| HTTP 503 | The camera is set offline. | Ask the administrator to set the camera online. |
| No connection | The camera is stopped or unreachable. | Tell the administrator. |

## FAQ

**Why does Frigate show no motion?**
The video is a static image. Nothing moves, so motion detection never triggers.

**Does the application pass ONVIF certification?**
No. It implements a small subset for tests only.

**Can I use the camera address from my own computer?**
That depends on the host system. The deployment guide explains the options.

**Who do I contact for help?**
Contact the administrator.

## Topics owned by other documents

- Start, stop, networks, settings and troubleshooting of the host: see the [deployment and administration guide](deployment-administration-guide.md).
- Changing the code and running the tests: see the [contribution guide](contribution-guide.md).
- Terms: see the [glossary](glossary.md).
