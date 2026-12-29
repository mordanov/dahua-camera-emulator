# Руководство 1. Настройка Keenetic Giga II и IPsec VPN для Miveralta CCTV

**Назначение:** подключить сеть камер в Истобенске к Frigate на Hetzner VPS через site-to-site IPsec IKEv2. Руководство предназначено для ручной настройки человеком.

**Целевая схема:** камеры не имеют публичного доступа. Keenetic инициирует VPN к VPS; Frigate обращается к камерам через туннель.

---

## 1. Согласованные параметры

| Параметр | Значение |
|---|---|
| Роутер на участке | Keenetic Giga II |
| Прошивка | NDMS 2.06.1 |
| Камерная LAN | `192.168.50.0/24` |
| Адрес Keenetic в камерной LAN | `192.168.50.1` |
| Hetzner VPS IPv4 | `204.168.164.33` |
| IKE identity Keenetic | `istobensk-gateway` |
| IKE identity VPS | `nvr.miveralta.ru` |
| Docker-сеть Frigate на VPS | `10.20.0.0/24` |
| Frigate в Docker-сети | `10.20.0.10` |
| VPN | IPsec, IKEv2, policy-based |
| IKE proposal | AES-CBC-256, SHA-256, DH group 14 |
| ESP transform | AES-256, SHA-256, PFS/DH group 14 |
| NAT-T keepalive | 20 секунд |
| VPN peer | `204.168.164.33` |

**Важно:** `10.20.0.0/24` зарезервирована для CCTV Docker-сети на VPS. Не использовать её для LAN на участке. Подсеть камер `192.168.50.0/24` должна быть уникальной и не пересекаться с другими сетями, через которые проходит VPN.

### План адресов камер

Ниже — предлагаемые адреса. Перед назначением проверьте, что они свободны, и закрепите их DHCP reservation по MAC-адресу либо назначьте статически в камерах.

| Устройство | IP |
|---|---|
| Keenetic LAN | `192.168.50.1` |
| Dahua camera 1 | `192.168.50.101` |
| Dahua camera 2 | `192.168.50.102` |
| Dahua camera 3 | `192.168.50.103` |
| Dahua camera 4 | `192.168.50.104` |

Если в вашей фактической схеме уже используются другие адреса, сохраните фактические адреса и синхронно измените ACL/VPN selectors/Frigate config. Не меняйте адреса вслепую.

---

## 2. Физическое подключение

1. Подключите WAN Keenetic к интернет-роутеру/ONT провайдера.
2. Подключите PoE-коммутатор к LAN-порту Keenetic.
3. Подключите четыре Dahua к PoE-портам коммутатора.
4. Подключите ноутбук к LAN Keenetic для первоначальной настройки.
5. Если используется UPS, подключите к нему Keenetic и PoE-коммутатор. Камеры получают питание по PoE от коммутатора.

Схема:

```text
Internet
   |
ISP router / ONT (если есть)
   |
Keenetic Giga II
   |
PoE switch
   +-- Dahua camera 1
   +-- Dahua camera 2
   +-- Dahua camera 3
   +-- Dahua camera 4
```

### Если Keenetic находится за роутером провайдера

- Keenetic должен сам инициировать VPN к `204.168.164.33`.
- Для обычного исходящего IKEv2 с NAT-T обычно не требуется проброс портов на upstream router.
- Не включайте DMZ для Keenetic и не публикуйте веб-интерфейсы камер.
- Убедитесь, что исходящие UDP `500` и `4500` не блокируются.
- В конфигурации Keenetic оставляем NAT-T keepalive `20` секунд.
- Если провайдер использует CGNAT, исходящее соединение всё ещё может работать, но это нужно проверить фактическим тестом.

---

## 3. Настройка LAN Keenetic

Откройте веб-интерфейс Keenetic и войдите под администратором.

1. Создайте/выберите отдельный сегмент LAN для камер, если устройство позволяет разделять сегменты.
2. Назначьте адресу Keenetic в этой сети `192.168.50.1/24`.
3. Включите DHCP для сегмента, например диапазон `192.168.50.100–192.168.50.199`.
4. Создайте DHCP reservations для четырёх камер:
   - `.101`
   - `.102`
   - `.103`
   - `.104`
5. Проверьте, что у камер:
   - шлюз по умолчанию — `192.168.50.1`;
   - DNS — Keenetic или выбранный DNS;
   - маска — `255.255.255.0`.
6. Отключите UPnP для сегмента камер, если он включён.
7. Не настраивайте port forwarding для камер.

Если в этой установке используется только одна LAN, не меняйте другие сегменты и адреса домашних/служебных устройств без необходимости. Важно, чтобы четыре камеры были доступны в `192.168.50.0/24`.

---

## 4. Подготовка камер перед VPN

Для каждой Dahua IPC-HFW2441S-S:

1. Обновите прошивку только после проверки совместимости и наличия стабильного питания.
2. Назначьте закреплённый адрес из таблицы.
3. Создайте отдельную учётную запись `frigate` с минимально необходимыми правами просмотра видео/RTSP. Не используйте администратора камеры в Frigate.
4. Задайте одинаковые или индивидуальные надёжные пароли. Пароли не записывать в GitHub.
5. Включите RTSP и ONVIF, если они отключены.
6. Отключите P2P/cloud remote access, если он не нужен.
7. Включите NTP и установите часовой пояс `Europe/Moscow`.
8. Установите циклическую запись на microSD (`overwrite oldest`) штатными средствами Dahua.
9. Не открывайте RTSP/HTTP/HTTPS камеры на WAN.

Для RTSP Frigate будет использовать стандартный Dahua URL:

```text
rtsp://USER:PASSWORD@CAMERA_IP:554/cam/realmonitor?channel=1&subtype=0
```

`subtype=0` — основной поток, `subtype=1` — дополнительный поток. Проверить на конкретной прошивке камеры до внесения в конфигурацию Frigate.

---

## 5. Настройка IPsec на Keenetic через CLI

### 5.1. Перед изменениями

1. Сохраните резервную копию текущей конфигурации Keenetic через его веб-интерфейс.
2. Откройте CLI Keenetic с правами администратора.
3. Не удаляйте существующие crypto maps, ACL, политики и интерфейсы.
4. Если объект `TEST` или `CAMERAS_VPN` уже существует, сначала просмотрите его параметры. Не создавайте дубликаты.
5. Никогда не отправляйте PSK в чат, GitHub или логи.

Команды ниже соответствуют синтаксису Keenetic Giga II / NDMS 2.06.1. Вводите команды по группам и проверяйте ответ устройства.

### 5.2. IKE NAT keepalive и proposal

В CLI Keenetic команды вводятся из режима конфигурации с приглашением `(config)>`. В справочнике NDMS 2.06 для этой модели не используется Cisco-команда `configure terminal`.

```text
crypto ike nat-keepalive 20

crypto ike proposal TEST
 encryption aes-cbc-256
 dh-group 14
 integrity sha256
exit

crypto ike policy TEST
 proposal TEST
 mode ikev2
exit
```

### 5.3. IPsec ESP transform

```text
crypto ipsec transform-set TEST
 cypher esp-aes-256
 hmac esp-sha256-hmac
 dh-group 14
exit
```

### 5.4. IPsec profile и identities

```text
crypto ipsec profile TEST
 authentication-local pre-share
 authentication-remote pre-share
 identity-local fqdn istobensk-gateway
 match-identity-remote fqdn nvr.miveralta.ru
 mode tunnel
 policy TEST
 preshared-key <ВСТАВИТЬ_СИЛЬНЫЙ_PSK_ЛОКАЛЬНО>
exit
```

PSK должен быть случайным длинным секретом. Один и тот же секрет задаётся на Keenetic и на strongSwan VPS. Не используйте приведённый placeholder как пароль.

### 5.5. ACL для трафика камер через VPN

```text
access-list CAMERAS_VPN
 permit ip 192.168.50.0 255.255.255.0 10.20.0.0 255.255.255.0
exit
```

Это ACL для выбора IPsec-трафика. **Не привязывайте её через `interface ip access-group` к LAN/WAN интерфейсу**: она должна быть указана в `crypto map match-address`.

### 5.6. Crypto map

```text
crypto map TEST
 set-peer 204.168.164.33
 set-profile TEST
 set-transform TEST
 match-address CAMERAS_VPN
 connect
 nail-up
 enable
exit
```

`connect` включён, чтобы Keenetic сам инициировал VPN к VPS, в том числе если роутер находится за NAT. `nail-up` поддерживает автоматическое пересогласование ESP SA. Это отличается от временного состояния настройки, когда `connect` оставляли выключенным до подготовки VPS.

Если CLI сообщает, что команда или параметр не поддерживается, не заменяйте её похожей командой наугад. Проверьте `?` в CLI и версию прошивки.

---

## 6. Что должно быть настроено на VPS

Это выполняет Claude Code по отдельному руководству, не пользователь вручную.

| Параметр | Значение |
|---|---|
| strongSwan local ID | `nvr.miveralta.ru` |
| strongSwan local address | `204.168.164.33` |
| Remote ID | `istobensk-gateway` |
| Remote address | динамический (`%any`) |
| Local traffic selector | `10.20.0.0/24` |
| Remote traffic selector | `192.168.50.0/24` |
| IKE | `aes256-sha256-modp2048` |
| ESP | `aes256-sha256-modp2048` |

На VPS уже установлен strongSwan 6.0.1 (`charon-systemd`, `swanctl`). Файл `/etc/swanctl/swanctl.conf` ранее был настроен на подключение файлов `conf.d/*.conf`; Claude Code должен проверить это до внесения изменений.

На VPS уже разрешены входящие UDP `500` и `4500` в UFW. IPv4 forwarding включён. Но правила маршрутизации IPsec ↔ Docker ещё должны быть проверены и настроены отдельно. Не следует открывать всю Docker-сеть или менять общую политику firewall.

---

## 7. Проверка VPN

Проверку выполнять после того, как Claude Code настроит strongSwan на VPS.

### На Keenetic

В CLI выполните:

```text
show crypto map TEST
show running-config
```

В `show running-config` проверьте наличие параметров IKE proposal/policy, IPsec profile, ACL и crypto map. Для подробной справки по отдельным командам используйте `?` и Tab в CLI.

Проверьте, что:
- crypto map `TEST` включена;
- peer — `204.168.164.33`;
- profile и transform связаны с `TEST`;
- ACL содержит только сеть камер → CCTV Docker network;
- IKE identity совпадают с настройкой VPS.

### На VPS

Claude Code должен выполнить:

```bash
sudo swanctl --list-conns
sudo swanctl --list-sas
```

Ожидается установленная IKEv2 SA и CHILD SA с selectors:

```text
10.20.0.0/24 === 192.168.50.0/24
```

Затем проверить доступность каждой камеры из Frigate network. Не считать VPN исправным только потому, что IKE SA установлена: должен проходить двусторонний IP-трафик.

### Функциональный тест

1. С VPS/Frigate проверить RTSP main stream камеры 1.
2. Проверить RTSP substream камеры 1.
3. Проверить доступность трёх остальных камер.
4. Отключить и снова включить WAN на участке.
5. Убедиться, что Keenetic автоматически поднимает туннель.
6. Убедиться, что после восстановления VPN Frigate снова получает потоки.

---

## 8. Диагностика

| Симптом | Что проверить |
|---|---|
| Нет IKE SA | UDP 500/4500, peer IP, PSK, IKE ID, IKE proposal |
| IKE SA есть, CHILD SA нет | ACL, traffic selectors, ESP proposal/PFS |
| CHILD SA есть, камера недоступна | forwarding на VPS, DOCKER-USER/UFW, маршруты, IP камеры |
| Камеры доступны только в одну сторону | обратный маршрут, selectors, firewall |
| VPN поднимается только после исходящего трафика | `connect`, `nail-up`, состояние upstream NAT |
| VPN периодически падает | NAT-T, keepalive, DPD, стабильность интернета |
| RTSP не работает, ping работает | RTSP включён ли, порт 554, учётная запись, URL и права пользователя |

Не включайте широкие правила `ACCEPT ALL`, не отключайте UFW и не очищайте iptables/nftables для «быстрого теста».

---

## 9. Правила безопасности

- Не публиковать камеры в интернет.
- Не пробрасывать наружу RTSP `554`, HTTP/HTTPS камер, ONVIF и веб-интерфейсы камер.
- Не публиковать Frigate API `5000`, go2rtc RTSP `8554` или go2rtc Web UI `1984`.
- Доступ к Frigate — через HTTPS reverse proxy и встроенную авторизацию Frigate.
- Не открывать WebRTC `8555` в интернет для этой конфигурации; использовать MSE через HTTPS/WebSocket reverse proxy.
- Не хранить PSK и пароли камер в GitHub.
- Не менять существующие правила firewall и маршруты других приложений без проверки влияния.

---

## 10. Критерии готовности

- [ ] Четыре камеры имеют постоянные адреса в `192.168.50.0/24`.
- [ ] Камеры доступны только из LAN участка и через VPN.
- [ ] Keenetic использует IKEv2 и правильные identities.
- [ ] CHILD SA имеет selectors `192.168.50.0/24` ↔ `10.20.0.0/24`.
- [ ] Keenetic автоматически устанавливает VPN после перезагрузки/обрыва.
- [ ] Frigate VPS может получить RTSP main и substream каждой камеры.
- [ ] После потери и восстановления интернета потоки автоматически возвращаются.
- [ ] Видеопорты камер не опубликованы в публичный интернет.

## 11. Ссылки

- Keenetic Giga II CLI Reference, NDMS 2.06: https://archive.keenetic.ru/files/cli_manual_keenetic_giga_ii.pdf
- strongSwan `swanctl.conf`: https://docs.strongswan.org/docs/latest/swanctl/swanctlConf.html
- Frigate network requirements: https://docs.frigate.video/frigate/network_requirements/
