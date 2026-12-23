# Практика 6 — наблюдаемость

Локальный стенд: приложение Go + PostgreSQL из практики 3; отдельный Mattermost 12.0.1 + PostgreSQL 15; независимый проект мониторинга.

## Открыть

- Grafana: http://localhost:3000 — три дашборда в папке «Практика 6».
- Prometheus: http://localhost:9090/targets — четыре источника UP.
- Mattermost: http://localhost:8065/monitoring/channels/ops-alerts — TestAlert, FIRING и RESOLVED.
- Приложение: http://localhost:8080.

Логины и пароли находятся в локальном файле `monitoring/local-access.txt`, который исключён из Git.

## Запуск из корня проекта

Сначала запустить Docker Desktop.

```bash
# Первый запуск: роль exporter, Mattermost, канал и webhook:
python3 monitoring/scripts/manage.py setup
# Валидация и запуск мониторинга:
python3 monitoring/scripts/manage.py deploy
# Состояние:
python3 monitoring/scripts/manage.py status
# Реальная проверка падения и восстановления БД:
python3 monitoring/scripts/alert_demo.py
# Остановить мониторинг и Mattermost без удаления данных:
python3 monitoring/scripts/manage.py stop
```

Исходное приложение использует контейнеры devops-practices-app-1 и devops-practices-db-1. Команда stop выше их не останавливает. Для полного повторного старта зависимостей выполнить setup, затем deploy.

## Что сделано

1. promtool check config, promtool check rules и docker compose config -q до развёртывания.
2. Четыре цели Prometheus: prometheus, node, cadvisor, postgres.
3. Живые показатели CPU/RAM, контейнеров приложения и Mattermost, статистика appdb.
4. Отдельная роль exporter: CONNECT и pg_read_all_stats, без INSERT/UPDATE/DELETE на items.
5. Datasource, дашборды, контакт Mattermost и правила Grafana задаются файлами. Повторный запуск не создаёт дубликаты.
6. Реальные уведомления Grafana TestAlert, FIRING и RESOLVED поступают в Mattermost. У Mattermost своя БД, которая при тесте остаётся доступной.
7. Файл `.github/workflows/monitoring.yml` подготовлен для self-hosted runner. В GitHub не опубликован и там не запускался: пока выполняется только локальная часть.

## Исправления методички

- ID 11003 в каталоге Grafana относится к Metasploit. Вместо него использован настоящий Docker Container — 11600. Остальные шаблоны: 1860 и 9628.
- Источники шаблонов: https://grafana.com/grafana/dashboards/1860/ ; https://grafana.com/grafana/dashboards/11600/ ; https://grafana.com/grafana/dashboards/9628/ . PostgreSQL-шаблон адаптирован с Kubernetes на standalone Docker.
- Настоящая метрика доступности PostgreSQL — pg_up. postgres_up является явно объявленным recording alias. Scrape может оставаться UP при недоступной БД, поэтому правила проверяют и pg_up, и up.
- Incoming webhook Mattermost использует /hooks/<token>. Grafana 11.1 отправляет совместимый Slack payload через контакт Mattermost типа Slack.
- Для Docker 29 / cgroup v2 используется cAdvisor 0.61.1 с адаптером путей Linux-хоста. Метрики настоящие.
- На Mac host означает Linux VM Docker Desktop, а не macOS. Диск VM находится на /var/lib; дисковое правило учитывает этот раздел. На другом компьютере нужно заново проверить ОС и архитектуру.
- promtool вызывается с --entrypoint /bin/promtool. Перезагрузка Prometheus выполняется POST, а не GET.

## Где хранятся данные

Пароли и URL webhook находятся в ~/.local/share/devops-practice6/state.json (права 600) и в игнорируемом monitoring/.env. В Git и отчёты значения не включаются.
История Prometheus, настройки Grafana и данные Mattermost сохраняются в именованных томах. Не выполняйте down -v, если хотите их сохранить.
Порты 3000, 9090 и 8065 доступны только через 127.0.0.1. Порты экспортеров наружу не опубликованы.

Для переноса позднее отдельно подготовим образы нужной архитектуры, данные и runner целевого компьютера.
