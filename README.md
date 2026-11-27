# Практика 3 GitHub Actions

Приложение Go + PostgreSQL с автоматическим запуском и тестированием на self-hosted runner.

## Настройка

1. Запустить Docker Desktop. Установить на runner Git, Python 3, curl, Docker Compose.
2. В Settings → Actions → Runners зарегистрировать runner macOS ARM64 и запустить его.
3. В Settings → Secrets and variables → Actions добавить secret DB_PASSWORD (латинские буквы, цифры, _ и -).
4. В Actions запустить Deploy and test practices вручную. Workflow также запускается при push в main.

Workflow создаёт .env из secret, запускает Compose, проверяет готовность БД и сравнивает все записи DB = API = HTML. Проверяет размер образа <30 МБ и non-root пользователя. Сохраняет логи, состояние Docker, отчёты и .env с масками; настоящий пароль не загружается.

## Локальный запуск

```bash
cp .env.example .env
# Указать свой пароль в .env
docker compose up -d --build
python3 scripts/test_stack.py
```

Сайт: http://localhost:8080. API: /api/items. Проверка БД: /health.

## Демонстрация

Показать runner Online, успешный workflow, сайт и скачанные артефакты.
Self-hosted выполняет код на вашей машине: workflow не запускается для pull requests.
