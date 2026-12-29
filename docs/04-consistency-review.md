# Проверка согласованности документов Miveralta CCTV

**Дата проверки:** 29 декабря 2026 г.  
**Документы:** Keenetic/IPsec, Frigate deployment, Dahua Camera Emulator и motion-testing extension.

## Общий вывод

Основная архитектура согласована: реальная площадка в Истобенске подключается к Hetzner VPS через site-to-site IPsec IKEv2; strongSwan работает как системный сервис Debian, Frigate — в Docker. Эмулятор является отдельной тестовой системой и не должен менять production infrastructure.

## Зафиксированные параметры

| Параметр | Production | Emulator lab |
|---|---|---|
| Камерная сеть | `192.168.50.0/24` | `192.168.60.0/24` в VPN mode |
| VPS/Frigate Docker network | `10.20.0.0/24` | `10.20.0.0/24` для Local mode; проверять конфликты |
| Frigate | `10.20.0.10` | `10.20.0.10` при совместном локальном тесте |
| Camera IP | `192.168.50.101–104` | Local `10.20.0.101–104`; VPN `192.168.60.101–104` |
| VPN endpoint | Keenetic ↔ strongSwan host | Изолированный virtual gateway ↔ test endpoint |
| Video source MVP | Реальные камеры | Статичный JPEG |

## Важные архитектурные границы

1. **strongSwan:** production strongSwan работает на Debian host, не в Docker. VPN forwarding между XFRM/IPsec и Frigate Docker bridge требует отдельной проверки firewall/routing.
2. **Local vs VPN emulator:** Local mode — прямая Docker-связность. VPN mode должен использовать отдельный виртуальный шлюз и routed IPsec. Другая Docker bridge-сеть сама по себе не является VPN-тестом.
3. **Motion:** первоначальный эмулятор использует только статичный JPEG. Frigate motion detection на таком источнике не является достоверным тестом обнаружения движения. Отдельное руководство 05 описывает opt-in расширение, не входящее в MVP.
4. **Frigate:** в production motion detection выполняет Frigate; object detection/AI не является обязательной частью текущей цели. Конкретную схему записи и detect settings нужно проверять против фактической версии Frigate.
5. **Storage:** отдельный 100 GB volume должен быть фактически обнаружен и смонтирован до записи видео. Нельзя использовать root disk с ограниченным свободным местом.
6. **Secrets:** PSK и пароли не должны попадать в Git, документы с реальными секретами, команды или логи.
7. **Production safety:** не менять действующие Docker networks, firewall, UFW, Nginx, strongSwan или другие сервисы без read-only аудита и согласования потенциально рискованных изменений.

## Проверки перед развёртыванием

- Повторно проверить CLI синтаксис Keenetic на фактической NDMS 2.06.1; не считать все команды автоматически подтверждёнными прошивкой.
- Сверить traffic selectors и ACL на обоих концах IPsec.
- Убедиться, что Frigate Docker IP и Docker subnet согласованы с selectors и маршрутизацией.
- Проверить Frigate configuration schema для выбранного image tag.
- Проверить RTSP URLs и ONVIF поведение на фактической прошивке Dahua.
- Подтвердить mount отдельного storage volume.
- Не запускать emulator VPN lab на production network namespace, если это создаёт пересечение подсетей или меняет активные маршруты.

## Новое руководство 05

`05-motion-testing-extension.md` — необязательное расширение эмулятора. Оно не меняет первоначальный MVP: `IMAGE_MODE=static` остаётся default и единственным режимом первой реализации. `motion_demo` и `sequence` могут быть добавлены позже для тестирования Frigate motion detection.
