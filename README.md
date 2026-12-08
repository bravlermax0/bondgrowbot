# BondGlow — Telegram-бот знакомств

Бот на **Python 3.11+ / aiogram 3**: регистрация анкеты, просмотр анкет, лайки и матчи, чаты после матча, жалобы и админ-уведомления. Работает через **long polling** — домен и SSL не нужны.

## Возможности

- `/start` — регистрация (язык RU/UK/EN, имя, возраст, страна, город, кого ищешь, описание, фото)
- Просмотр анкет (случайный порядок, без повторов), лайк/дизлайк
- Взаимные лайки → матч → уведомление обоим
- Чаты после матча (текст, фото, видео, голос, локация), выход командой `/exit`
- Жалобы: админ получает уведомление в ЛС, может запросить материалы и забанить нарушителя
- Мультиязычность (ru/uk/en), бан-фильтр на все хендлеры

## Структура проекта

```
bondglow-bot/
├── bot/
│   ├── main.py        # точка входа: логи, long polling, обработка ошибок
│   ├── config.py      # настройки из переменных окружения (pydantic-settings)
│   ├── db.py          # модели SQLAlchemy (SQLite / PostgreSQL)
│   ├── handlers.py    # вся логика бота (FSM, лайки, чаты, жалобы, админка)
│   ├── keyboards.py   # inline-клавиатуры
│   └── texts.py       # тексты на 3 языках
├── requirements.txt   # зависимости
├── .env.example       # пример переменных окружения
├── .gitignore         # .env, кэш, временные файлы не попадут в git
├── Dockerfile         # для Railway / Docker на VPS
└── README.md
```

## Переменные окружения

| Переменная | Обязательна | Описание |
|---|---|---|
| `BOT_TOKEN` | да | Токен от [@BotFather](https://t.me/BotFather) |
| `ADMIN_ID` | да | Твой Telegram ID (узнать у [@userinfobot](https://t.me/userinfobot)) |
| `DATABASE_URL` | нет | По умолчанию `sqlite+aiosqlite:///bondglow.db`. Для PostgreSQL — см. ниже |
| `LOG_LEVEL` | нет | `INFO` по умолчанию; `DEBUG` для отладки |

Секреты читаются **только** из переменных окружения — в коде ничего не захардкожено.

## Локальный запуск

```bash
git clone <твой-репозиторий>
cd bondglow-bot
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # впиши BOT_TOKEN и ADMIN_ID
python -m bot.main
```

В консоли появится `Бот запущен (long polling)` — можно писать боту в Telegram.

## 1. Залить на GitHub

**Через сайт:** создай пустой репозиторий на github.com (без README), затем:

```bash
git init
git add .
git commit -m "BondGlow bot"
git branch -M main
git remote add origin https://github.com/<username>/bondglow-bot.git
git push -u origin main
```

Или через GitHub Desktop / веб-интерфейс (Upload files). Файл `.env` в git не попадёт — он в `.gitignore`.

## 2. Запуск на Railway

1. [railway.app](https://railway.app) → **New Project** → **Deploy from GitHub repo** → выбери репозиторий.
2. Сервис → **Variables** → добавь `BOT_TOKEN` и `ADMIN_ID` (и `DATABASE_URL`, если используешь PostgreSQL).
3. Railway сам соберёт Dockerfile и запустит бота. Проверить работу: вкладка **Deployments → Logs** — должна быть строка `Бот запущен (long polling)`.

Railway умеет давать бесплатную PostgreSQL-переменную `DATABASE_URL`. Она вида `postgresql://...` — бот сам приведёт её к драйверу `asyncpg` (добавь строку `asyncpg` в `requirements.txt` при переходе на PostgreSQL).

> На бесплатном плане Railway сервис может засыпать; для работы бота 24/7 нужен Hobby-план или VPS.

## 3. Запуск на VPS (Ubuntu)

```bash
sudo apt update && sudo apt install -y python3-venv git
git clone https://github.com/<username>/bondglow-bot.git
cd bondglow-bot
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env && nano .env   # впиши BOT_TOKEN и ADMIN_ID
```

Автозапуск через systemd — создай `/etc/systemd/system/bondglow.service`:

```ini
[Unit]
Description=BondGlow Telegram Bot
After=network.target

[Service]
User=<твой-юзер>
WorkingDirectory=/home/<твой-юзер>/bondglow-bot
ExecStart=/home/<твой-юзер>/bondglow-bot/.venv/bin/python -m bot.main
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now bondglow
journalctl -u bondglow -f        # смотреть логи в реальном времени
```

## Логи и отладка

- Запуск, новые регистрации, матчи, жалобы, баны — всё пишется в консоль с таймстампами.
- Любая ошибка в хендлере не роняет бота: она логируется с traceback (`Необработанная ошибка...`), а бот продолжает работать.
- Если бот «молчит»: проверь токен в `BOT_TOKEN`, наличие строки `Бот запущен` в логах хостинга и то, что `.env`/переменные реально заданы.

## Дальнейшие улучшения

- Рейтинг: оценить анкеты после чата (поля `rating`/`rating_count` уже в БД)
- Верификация анкет (`is_verified`)
- PostgreSQL + Alembic-миграции при росте нагрузки
