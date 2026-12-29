# Руководство 3. Claude Code: Dahua Camera Emulator

**Проект:** Miveralta CCTV  
**Назначение:** спецификация реализации четырёх эмулируемых Dahua IPC-HFW2441S-S для интеграционного тестирования Frigate.

## 1. Цель

Создать простой Docker-based emulator, который предоставляет четыре независимые камеры с RTSP Main/Substream, минимальным ONVIF Device/Media API и минимальным Dahua CGI API. Один универсальный образ используется всеми экземплярами.

Эмулятор — тестовая утилита, а не NVR и не самостоятельная платформа управления камерами. Не добавлять UI, БД, Telegram, MQTT, Kubernetes или собственную систему хранения видео.

## 2. Архитектура

- Python 3.12+ и FastAPI: ONVIF SOAP endpoints, Dahua CGI, snapshot, camera identity/configuration, health endpoint.
- MediaMTX: RTSP server и публикация потоков.
- FFmpeg: непрерывная генерация H.264/H.265 из статичного JPEG.
- Docker Compose: запуск независимых экземпляров.
- Один контейнер на камеру, если supervisor/entrypoint надёжно управляет FFmpeg, MediaMTX и API; иначе объяснить и обосновать разбиение на контейнеры.

## 3. Фиксированный scope MVP

- Четыре камеры `camera-01` … `camera-04`.
- Main Stream и Substream.
- RTSP authentication.
- HTTP Digest; Basic допустим только как явно включаемый тестовый режим.
- ONVIF Device/Media minimum subset.
- Dahua CGI minimum subset.
- Snapshot JPEG.
- Static JPEG only.
- Local и VPN deployment modes.
- Health checks, unit/integration tests и документация.

**Видеоисточник строго статичный в MVP:**

```dotenv
IMAGE_PATH=/images/camera-01.jpg
IMAGE_MODE=static
```

Не реализовывать в MVP движение, последовательности кадров или анимацию. Для возможного будущего расширения см. `05-motion-testing-extension.md`.

## 4. Пример индивидуального `.env`

```dotenv
CAMERA_NAME=Camera-01
CAMERA_MODEL=IPC-HFW2441S-S
CAMERA_SERIAL=EMU000000000001
CAMERA_FIRMWARE=2.800.0000000.1

CAMERA_IP_LOCAL=10.20.0.101
CAMERA_IP_VPN=192.168.60.101
CAMERA_NETMASK=255.255.255.0
CAMERA_GATEWAY=192.168.60.1
CAMERA_MAC=02:DA:00:00:00:01

RTSP_PORT=554
HTTP_PORT=80
CAMERA_USERNAME=admin
CAMERA_PASSWORD=change-me
RTSP_AUTH=true
HTTP_AUTH=digest

MAIN_WIDTH=1920
MAIN_HEIGHT=1080
MAIN_FPS=15
MAIN_BITRATE=2048
MAIN_CODEC=h264

SUB_WIDTH=640
SUB_HEIGHT=360
SUB_FPS=5
SUB_BITRATE=512
SUB_CODEC=h264

IMAGE_PATH=/images/camera-01.jpg
IMAGE_MODE=static

RTSP_ENABLED=true
ONVIF_ENABLED=true
CGI_ENABLED=true
CAMERA_ONLINE=true
RTSP_DISCONNECT_INTERVAL=0
RTSP_DISCONNECT_DURATION=0
CAMERA_TIMEZONE=Europe/Moscow
```

Валидация должна отклонять некорректные значения. Приложение не должно притворяться, что значения `CAMERA_MAC`, gateway или netmask в `.env` меняют фактическую сетевую конфигурацию Docker. Разделить фактическую network configuration и идентификационные значения, возвращаемые ONVIF/CGI.

## 5. RTSP

Предоставить Dahua-like paths:

```text
/cam/realmonitor?channel=1&subtype=0
/cam/realmonitor?channel=1&subtype=1
```

Первый — Main Stream, второй — Substream. Настроить auth, timestamps, параметры FPS/разрешения/битрейта и корректное восстановление после перезапуска FFmpeg/MediaMTX. Проверять потоки через `ffprobe` или эквивалентный RTSP client.

## 6. ONVIF

Реализовать минимально полезные Device и Media operations:

- GetDeviceInformation
- GetCapabilities
- GetServices
- GetSystemDateAndTime
- GetHostname
- GetNetworkInterfaces
- GetProfiles
- GetStreamUri
- GetSnapshotUri
- GetVideoSources
- GetVideoEncoderConfigurations

Использовать валидный SOAP/XML, корректные namespaces и подходящую аутентификацию. Возвращать URL, доступные из активного network mode, а не внутренние/неправильные адреса. WS-Discovery — optional, отдельно документировать ограничения Docker multicast.

Не заявлять ONVIF certification.

## 7. Dahua CGI

Реализовать минимум:

```text
/cgi-bin/magicBox.cgi?action=getSystemInfo
/cgi-bin/configManager.cgi?action=getConfig&name=Network
/cgi-bin/configManager.cgi?action=getConfig&name=Encode
/cgi-bin/snapshot.cgi?channel=1
/cgi-bin/global.cgi?action=getCurrentTime
```

Ответы должны быть реалистичными, отражать `.env`, иметь корректные HTTP status codes и требовать настроенную аутентификацию. Snapshot возвращает настроенный JPEG. Документировать неподдерживаемые команды.

## 8. Сетевые режимы

### Local mode

Docker network `10.20.0.0/24`:

- Frigate `10.20.0.10`
- Cameras `10.20.0.101` – `10.20.0.104`

Frigate подключается напрямую. IPsec не используется.

### VPN mode

Камеры находятся за виртуальным Linux gateway в отдельной сети `192.168.60.0/24`:

- Gateway `192.168.60.1`
- Cameras `192.168.60.101` – `192.168.60.104`

Frigate получает доступ через routed IPsec IKEv2. Предпочтителен изолированный lab на отдельной VM или network namespace. Не размещать bridge `192.168.60.0/24` в том же namespace, где эта же сеть объявлена remote IPsec selector. Не подключать камеры напрямую к Frigate network в VPN mode.

Не менять production strongSwan, UFW, Docker networks, Nginx или другие приложения VPS без явного согласования. Если VPN lab нельзя безопасно запустить на имеющемся хосте, подготовить воспроизводимую конфигурацию и честно указать внешние шаги.

## 9. Network impairment

Поддержать latency, jitter, packet loss и gateway disconnect/recovery через `tc netem` на виртуальном gateway/подходящем network namespace. По умолчанию отключено. Не выдавать NET_ADMIN всем camera containers. Документировать область воздействия.

## 10. Реализация и тестирование

Использовать Superpowers для архитектурного плана и декомпозиции. Затем продолжить реализацию, не останавливаясь на плане. После каждого этапа запускать тесты.

Обязательные тесты:

- config validation, identity, URL generation, SOAP/CGI responses, auth;
- HTTP health, CGI, snapshot, ONVIF device info/profiles/stream URI;
- RTSP Main/Substream и auth success/failure;
- четыре независимых экземпляра и уникальные адреса/serial/MAC;
- Local mode connectivity;
- VPN gateway, tunnel, routing и recovery — когда lab доступен.

Не помечать тесты как passed, если они не запускались.

## 11. Frigate integration

Подготовить пример конфигурации для четырёх камер, Main Stream для записи и Substream для detect/motion, с проверкой против schema целевой версии Frigate. Не предполагать, что ONVIF необходим Frigate для RTSP ingestion.

## 12. Документация и Definition of Done

Создать README и docs для архитектуры, конфигурации, Local mode, VPN mode, Frigate integration, troubleshooting и testing.

Готовность MVP означает:

1. Четыре независимые камеры стартуют.
2. Каждая предоставляет authenticated RTSP Main/Substream.
3. ONVIF Device/Media minimum subset и CGI отвечают ожидаемо.
4. Snapshot возвращает правильный JPEG.
5. Local mode работает с Frigate.
6. VPN mode имеет воспроизводимую изолированную топологию либо явно описанные внешние шаги.
7. Есть тесты и документация.
8. Нет несанкционированных изменений production infrastructure.

Финальный отчёт должен перечислить реализованное, пропущенное, реальные результаты тестов, команды запуска и остановки, пример Frigate config, ограничения и ручные шаги.
