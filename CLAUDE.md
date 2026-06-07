# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

AI-powered Telegram bot (aiogram 3.x) that connects users to OpenAI-compatible APIs. Features: multi-provider chat, vibe-coding (AI writes files into isolated workspaces with PTY terminal), multimodal input (photos/voice/video/documents), group chat with mention detection, Telegram Mini App via webapp integration, and a FastAPI REST API with JWT auth for external integrations. SQLite via SQLAlchemy async.

## Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Run full stack (API + localtunnel + bot) — local dev
python _launch.py

# Run bot (standalone)
python bot.py

# Run bot from fixed path (production helper)
python _run_bot.py

# Test bot connectivity
python _test_bot.py

# Run tests
pytest tests/ -v

# Run tests with coverage
pytest tests/ --cov=utils --cov=services --cov-report=html

# Run API standalone
uvicorn miniapp_api.main:app --host 0.0.0.0 --port 8000

# Pre-commit checks
pre-commit run --all-files
```

## Architecture

### Entry points

- **`bot.py`** — Main entry point. Initializes crypto, workspaces dir, DB, and PTY orphan cleanup explicitly (no side effects on import). Sets up `bot_username` in `dp.workflow_data`, registers all routers, attaches `setup_webapp()`. Starts bot polling via `dp.start_polling()`.
- **`_launch.py`** — Local dev orchestrator. Starts API server (uvicorn on port 8000), then localtunnel for public URL, updates `.env` with tunnel URL, then starts `bot.py`. All as subprocesses. Captures API stderr for auth debug.
- **`_run_bot.py`** — Production runner. Changes to `C:\z-isxod`, adds to sys.path, calls `bot.main()`. Used as target for always-on process managers.
- **`_test_bot.py`** — Connectivity test: verifies BOT_TOKEN works, calls `get_me()`, starts a basic echo bot for manual testing.

Router ordering controls which handler captures a message first: `common` → `providers` → `vibe` → `multimodal` → `chat` (last, catch-all text) → `group_chat`.

### Bot ↔ Mini App synchronization

Бот и Mini App (сайт) используют **одну базу данных SQLite** (`bot.db`) и полностью синхронизированы:

```
┌─────────────────────────────────────────────────────┐
│                    bot.db (SQLite)                    │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐           │
│  │   User   │  │ Provider │  │ Message  │  ...       │
│  └──────────┘  └──────────┘  └──────────┘           │
│       ↑              ↑              ↑                │
│       │              │              │                │
│  ┌────┴──────────────┴──────────────┴────┐           │
│  │        Единая БД — полная синхронизация│          │
│  └────────────────────────────────────────┘          │
└─────────────────────────────────────────────────────┘
       ↕                                    ↕
┌─────────────┐                  ┌──────────────────────┐
│  Telegram   │                  │  FastAPI (uvicorn)    │
│  Bot        │                  │  порт 8000            │
│  (aiogram)  │                  │                       │
│             │                  │  ┌─────────────────┐  │
│  Хендлеры   │                  │  │ /auth/telegram   │  │
│  создают    │                  │  │ → HMAC + JWT    │  │
│  User через │                  │  │ → ищет User по  │  │
│  get_or_    │                  │  │   telegram_id   │  │
│  create_    │                  │  ├─────────────────┤  │
│  user()     │                  │  │ /api/providers  │  │
│             │                  │  │ → CRUD для      │  │
│  Провайдеры │                  │  │   User.id       │  │
│  через FSM  │                  │  ├─────────────────┤  │
│             │                  │  │ /api/chat       │  │
│  История    │                  │  │ → AI-запросы    │  │
│  чата в     │                  │  │   + история     │  │
│  Message    │                  │  └─────────────────┘  │
└─────────────┘                  └──────────────────────┘
                                       ↕
                               ┌──────────────────────┐
                               │  Mini App (фронтенд)  │
                               │  mini-app/index.html  │
                               │  mini-app/js/app.js   │
                               │                       │
                               │  API_BASE_URL =       │
                               │  window.location.origin│
                               │                       │
                               │  Через Telegram:      │
                               │  initDataUnsafe.user.id│
                               │  → authenticate()     │
                               │                       │
                               │  Через браузер:       │
                               │  devAuth()            │
                               │  ?tg_id= или 999999   │
                               └──────────────────────┘
```

**Ключевые моменты синхронизации:**

1. **User создаётся один раз** — бот через `get_or_create_user()` по `telegram_id`, API через `/auth/telegram` по тому же `telegram_id`. Если пользователь уже есть в БД — находится существующий.

2. **Провайдеры общие** — созданные в боте (через FSM) видны в Mini App, и наоборот. Запрос `GET /api/providers` возвращает `Provider` по `user_id` (внутренний PK, связанный с `telegram_id`).

3. **История чата общая** — `Message` с `chat_type="dm"` привязаны к `user_id`. И бот, и API пишут/читают одни и те же записи.

4. **Авторизация в Mini App**:
   - В Telegram WebView: `this.tg?.initData` → HMAC-SHA256 с `BOT_TOKEN` → JWT (30 days)
   - В браузере: `devAuth()` с `?tg_id=` URL-параметр → привязка к существующему пользователю
   - Без `?tg_id`: создаётся dev-пользователь `telegram_id=999999`

5. **Фронтенд** отдаётся FastAPI как статика (папка `mini-app/` монтируется в `main.py`). API и фронтенд на одном домене — нет CORS-проблем.

### Database layer

- **`database/engine.py`** — `create_async_engine` with `pool_pre_ping=True`, `pool_size=5`, `max_overflow=10`. `_LazySessionFactory` defers engine creation until first use. `init_db()` calls `Base.metadata.create_all`.
- **`database/models.py`** — All ORM models: `User` (has `show_reasoning` bool field), `Provider` (encrypted API keys via `set_api_key`/`get_api_key`), `Message` (with `chat_type`/`chat_id` for dm/group), `GroupSetting`, `BotResponse`, `Project`, `VibeSession`.
- **`database/session.py`** — Re-exports `AsyncSessionFactory` as `async_session`.

### Middleware

- **`middlewares/db.py`** — `DbSessionMiddleware` creates an async session per update, injects it as `data["session"]`. Registered on both `message` and `callback_query` updates.

### Handlers

- **`handlers/common.py`** — `/start`, `/help`, `/reasoning` (toggles `User.show_reasoning` in DB), back/cancel buttons. Provides `get_or_create_user()` used everywhere and `is_reasoning_enabled()` helper.
- **`handlers/providers.py`** — Full CRUD for AI providers via FSM wizards (7-step add, 7-field edit). Inline keyboards for list/switch/delete/clear-history. First provider auto-activated; deleting active auto-switches to next. Validates URLs, API key length, temperature, context length.
- **`handlers/chat.py`** — Main chat and catch-all text handler. Streams AI responses with live updates via `stream_and_display()` (edits status msg in-place). Key helpers: `stream_and_send()` (stream → edit status → send remaining chunks), `send_non_streaming_reply()` (for non-streaming responses — edits status msg instead of delete+resend), `async_send_chunks()` (sends long text as multiple messages with delays), `markdown_to_html()` (Markdown→HTML with LaTeX→Unicode math rendering, placeholder-based code block protection). Handles `/cancel` command (sets flag checked during streaming). Group logic: `should_respond_in_group()` checks reply-to-bot (BotResponse lookup → public mode → sender's API → any public user) then mention detection.
- **`handlers/group_chat.py`** — `/public` (toggle per-user public mode), `/public_status` (list who shares API in group). Uses `Command()` filter, not `F.text`.
- **`handlers/multimodal.py`** — Photos/voice/GIFs/videos/video-notes/documents. Non-streaming handlers use `send_non_streaming_reply()` from chat.py (edits status message). Voice/text-document handlers use `stream_and_send()` for streaming. Has vibe-mode variants that feed vision/voice into coding context.
- **`handlers/vibe.py`** — Vibe-coding: create/manage projects, AI writes files, PTY terminal, zip download/upload. When opening project with existing history, shows "Continue / Start Fresh" dialog. After AI creates files, shows inline download buttons for quick access. Supports file upload into active project (text files saved directly, images stored). Zip import creates new project from archive.

### Services

- **`services/ai_client.py`** — `AIProvider` dataclass with `generate_response()` and `generate_response_stream()` (SSE). Retry with exponential backoff (3 attempts, 1s/2s/4s) on 5xx, 429, timeouts. Convenience functions: `send_message()`, `send_message_stream()`. Both handle encrypted keys via `provider.get_api_key()`.
- **`services/circuit_breaker.py`** — `CircuitBreaker` class: 3 failures in 60s → 30s cooldown. Keyed by provider ID, in-memory. Singleton via `get_circuit_breaker()`.
- **`services/crypto.py`** — `CryptoService` with dual backend: tries `cryptography.fernet` (PBKDF2), falls back to `_MinimalFernet` (stdlib only: PBKDF2 + HMAC-SHA256 + XOR stream cipher). Singleton via `init_crypto()` / `crypto_service()`. Logs when initialized without key (API keys lost on restart).
- **`services/multimodal.py`** — Vision request builders (`build_vision_payload`, `send_vision_request`, `send_vision_request_stream`), Whisper transcription (`transcribe_voice`), document reader (`read_document_content`: classifies text/image/video/zip/audio by extension and MIME).
- **`services/vibe.py`** — Workspace management (file tree, create/delete, zip/unzip with path traversal protection). `FILE_BLOCK_PATTERN` regex parses AI responses: paths → files, language names → code blocks, `DELETE path` → file removal. PTY subsystem: `start_pty`/`kill_pty`/`write_pty`/`read_pty`/`stream_pty` with heartbeat (120s "still running", 300s timeout warning), retry on `TelegramRetryAfter`, orphan cleanup via `.pty_pids.json`. **PTY is Unix-only** — imports guarded by `PTY_AVAILABLE` flag; functions raise `RuntimeError` or return early on Windows.

### Mini App API (`miniapp_api/`)

FastAPI application providing REST API for Telegram Mini App and external integrations.

- **`miniapp_api/main.py`** — FastAPI app with CORS (all origins), mounts `mini-app/` static files at `/`. `/health` endpoint. Routers: `auth` (`/auth`), `providers` (`/api/providers`), `chat` (`/api/chat`), `compare` (`/api/chat`), `multimodal` (`/api/multimodal`), `groups` (`/api/groups`), `vibe` (`/api/vibe`).
- **`miniapp_api/deps.py`** — `get_current_user()` dependency: extracts Bearer JWT from `Authorization` header, decodes with `python-jose`, returns `User` ORM object. Uses `API_SECRET_KEY` env var (default `"change-me-in-production"`).
- **`miniapp_api/routers/auth.py`** — `POST /auth/telegram` — validates Telegram WebApp `init_data` via HMAC-SHA256 (key=`b"WebAppData"`, msg=`bot_token`), creates user if new, returns JWT (30-day expiry). Uses `urllib.parse.parse_qs` for URL-decoding values before HMAC.
- **`miniapp_api/routers/chat.py`** — `POST /api/chat` (send message, rate-limited), `GET /api/chat/history` (last 50 messages), `POST /api/chat/clear` (clear DM history).
- **`miniapp_api/routers/compare.py`** — `POST /api/chat/compare` — sends one message to multiple providers in parallel, returns all responses.
- **`miniapp_api/routers/providers.py`** — Full CRUD: `GET` list, `POST` create (first auto-active), `PUT` update, `DELETE` (auto-activates next). API keys masked in responses.
- **`miniapp_api/routers/multimodal.py`** — `POST /api/multimodal` — accepts file upload + mode (`vision`/`voice`/`document`). Processes: vision (base64 encode → OpenAI vision API), voice (Whisper transcription), document (text read up to 12K chars → AI analysis).
- **`miniapp_api/routers/groups.py`** — `GET /api/groups/list` (user's group chat IDs), `GET /api/groups/messages` (group message history), `POST /api/groups/messages` (send to group).
- **`miniapp_api/routers/vibe.py`** — `GET /api/vibe/projects` (list), `POST /api/vibe/projects` (create), `GET /api/vibe/projects/{id}` (open), `DELETE /api/vibe/projects/{id}` (delete), `POST /api/vibe/execute` (run shell commands in user workspace with 30s timeout).

### WebApp Integration

- **`webapp_integration.py`** — Registers `/app` command that sends an inline button opening the Telegram Mini App at `WEBAPP_URL`. `setup_webapp(dp)` is called from `bot.py:main()`.

### Mini App Frontend (`mini-app/`)

Фронтенд на Vanilla JS, отдаётся FastAPI как статика:

- **`mini-app/index.html`** — Single-page app. Экраны: loading, home, chat, compare, providers, multimodal, group, vibe. Telegram WebApp SDK загружается асинхронно с fallback через 2с.
- **`mini-app/css/style.css`** — Тёмная тема, CSS-переменные `--tg-theme-*`. `.screen` управляют видимостью через `display: none` / `display: block`.
- **`mini-app/js/app.js`** — Класс `ZIsxodApp`. Критические особенности:
  - `API_BASE_URL = window.location.origin` — авто-адаптация под любой URL
  - `constructor()` — `localStorage` в try/catch (безопасность для приватного режима)
  - `init()` — ждёт `window.__tg_ready` до 3с, потом `navigate('home')` в `finally`
  - `devAuth()` — `?tg_id=` URL-параметр для привязки к реальному пользователю
  - `authenticate()` — проверяет `resp.ok`, сбрасывает токен при 401

### Keyboards (`keyboards/menus.py`)

All Reply/Inline keyboard builders. Reply keyboards: `main_menu`, `providers_menu`, `back_menu`, `cancel_menu`, `vibe_menu`, `vibe_coding_menu`, `terminal_menu`, `interactive_menu`. Inline keyboards: `providers_list_inline`, `provider_actions_inline`, `edit_provider_menu`, `confirm_delete_inline`, `edit_back_menu`, `projects_list_inline`, `project_actions_inline`, `confirm_delete_project_inline`, `vibe_files_inline`, `file_actions_inline`, `confirm_delete_file_inline`, `vibe_run_inline`, `vibe_stop_run_inline`. File listing uses ID-based callback data dedup (`_file_id_map` + `resolve_file_id()`), not raw filenames. File icons by extension. Auto-cleanup at 500 entries.

### States

- **`states/provider.py`** — `AddProviderFSM` (7 states), `EditProviderFSM` (7 per-field states).
- **`states/vibe.py`** — `CreateProjectFSM`, `VibeMode`, `RunProject`, `TerminalMode`, `InteractiveSession`.

### Utilities

- **`utils/rate_limiter.py`** — Async sliding-window rate limiter (default 30 req/60s). Singleton via `get_rate_limiter()`. Methods: `check(key)`, `remaining(key)`, `retry_after(key)`, `info(key)` (returns rate-limit headers).
- **`utils/name_detector.py`** — `GroupMentionDetector` matches Russian name variations with word-boundary regex. Built-in names: jack (джек, жека, etc.) and ken (кен, кенчик, кенни). Methods: `has_mention()`, `get_mentioned_names()`, `is_direct_mention()`, `should_respond()`.
- **`utils/validators.py`** — `InputValidator` (API key format, URL, model name, temperature 0-2, context 1-200, provider URL reachability check, Telegram user ID) and `MessageValidator` (mention detection in text). Uses `ValidationError` exception.

### Scripts

- **`scripts/migrate_db.py`** — Database migration script (manual execution).

### Tests

- **`tests/test_utils.py`** — Tests for `InputValidator` (API keys, URLs, temperature, context), `MessageValidator` (mention detection), `GroupMentionDetector` (Russian name variations, direct mentions, group/dm response logic).
- **`tests/test_vibe.py`** — Tests for `looks_like_path()` (file paths vs language names), `parse_ai_response()` (creates files, multiple files, mixed code blocks, text preservation, DELETE blocks, nested dirs, file overwrite, path traversal prevention), `delete_file()` (normal delete, subdirectory delete, missing file, path traversal protection).

## Configuration

### `config.py`

Loads `.env` via python-dotenv at import time (only side effect). Other initialization is deferred:
- `get_encryption_key()` — lazy: reads `ENCRYPTION_SECRET_KEY` env → `.crypto_key` file → generates+persists. Called explicitly in `bot.py:main()`, not at import.
- `ensure_workspaces_dir()` — creates `workspaces/`. Called explicitly in `bot.py:main()`.
- Key variables: `BOT_TOKEN` (required), `DATABASE_URL` (sqlite+aiosqlite), `WORKSPACES_DIR`, `GROUP_TARGET_NAMES` (comma-separated, default `jack,ken`).

### `.env` / Environment variables

| Variable | Description | Default |
|---|---|---|
| `BOT_TOKEN` | Telegram bot token | **Required** |
| `OWNER_ID` | Owner Telegram ID | `0` |
| `ENCRYPTION_SECRET_KEY` | Key for API key encryption | Auto-generated (ephemeral) |
| `GROUP_TARGET_NAMES` | Comma-separated names for group mention | `jack,ken` |
| `WEBAPP_URL` | Mini App URL (set automatically by `_launch.py`) | `https://your-mini-app.vercel.app` |
| `API_SECRET_KEY` | JWT signing secret for miniapp API | `change-me-in-production` |

### pyproject.toml

- **black**: line-length 88, target py311
- **isort**: black profile, known first-party: bot, database, handlers, keyboards, middlewares, services, states, utils
- **mypy**: strict mode — `disallow_untyped_defs`, `disallow_incomplete_defs`, `strict_equality`, `warn_unreachable`. Ignores missing imports for aiogram, sqlalchemy, aiosqlite, httpx, dotenv, cryptography, pytest, prometheus_client.

### Pre-commit (`.pre-commit-config.yaml`)

Hooks: trailing-whitespace, end-of-file-fixer, check-yaml, check-added-large-files, check-case-conflict, check-merge-conflict, debug-statements, mixed-line-ending, black, isort, mypy.

## Docker

- **`Dockerfile`** — Python 3.11-slim, installs gcc, copies project, runs `bot.py`.
- **`docker-compose.yml`** — Dev: single service, mounts `./data` and `./logs` volumes, passes env vars.
- **`docker-compose.prod.yml`** — Production: adds resource limits (512M memory, 0.5 CPU), uses same volumes.

## Key patterns

- **FSM states block text catch-all**: Handlers for free-form text check `await state.get_state()` and skip if FSM active, so multi-step forms aren't intercepted.
- **Router registration order**: `common` → `providers` → `vibe` → `multimodal` → `chat` → `group_chat`. `chat` is last as text catch-all. `multimodal` uses `~StateFilter(VibeMode.coding)` so vibe mode gets its own photo/voice handlers.
- **API key encryption**: Provider keys stored encrypted (Fernet or minimal fallback) in `api_key_encrypted` column. `api_key` column is legacy unencrypted storage. `set_api_key()` encrypts and nulls `api_key`; `get_api_key()` decrypts or falls back to legacy.
- **Group chat API routing**: Reply to bot message → `BotResponse` table maps `(chat_id, message_id)` → `user_id` for API ownership. Falls back: sender's API → any public-mode user.
- **Database sessions**: Never stored on handler instances. Each update gets fresh session from `DbSessionMiddleware` injected as `data["session"]`. API routes use `async_session()` context manager.
- **Status message pattern**: For non-streaming replies, edit the status message in-place rather than delete+resend (avoids flicker). `send_non_streaming_reply()` in `chat.py` encapsulates this.
- **Callback data safety**: File names in callbacks use ID-based registry (`vfb:{id}`, `vdl:{id}`) to avoid `:` collisions and 64-byte limit.
- **`bot_username` injection**: aiogram injects `bot_username` via `dp.workflow_data["bot_username"]`. Handler signature: `bot_username: str | None = None`. Falls back to `None` if not configured (mention detection disabled).
- **Streaming cancellation**: Module-level `_cancel_flags: dict[int, bool]` in `handlers/chat.py`. `/cancel` sets the flag; streaming loop checks and breaks.
- **Multimodal error convention**: All error returns from `services/multimodal.py` start with `⚠️`. Callers check `reply.startswith("⚠️")` before saving to history.
- **Vibe session history**: Stored as single JSON string in `VibeSession.history_json`. Every append/truncation rewrites the full string — avoid adding history entries in tight loops. Large sessions will degrade; consider a child `VibeMessage` table if scaling.
- **PTY session key**: All PTY functions key sessions by **Telegram user ID** (`message.from_user.id`), NOT database PK (`user.id`). Using the wrong ID makes processes unstoppable through the UI.
- **`_get_api_key(provider)`**: Extracts decrypted API key from a Provider ORM object. Defined locally in both `handlers/multimodal.py` and `handlers/vibe.py` (not centralized).
- **API JWT auth**: `miniapp_api/deps.py:get_current_user()` — Bearer token → decode JWT → look up User. Used as FastAPI dependency on protected routes.
- **Telegram WebApp auth**: `miniapp_api/routers/auth.py:validate_telegram_data()` — HMAC-SHA256 with `key=b"WebAppData"`, `msg=bot_token`. Uses `urllib.parse.parse_qs` for URL-decoding values. First arg to `hmac.new` is key, second is message.
- **Lazy initialization**: Crypto service, DB engine, and rate limiter use module-level singletons initialized on first access, not at import time.

## Project tree

```
z-isxod/
├── bot.py                    # Main entry point
├── _launch.py                # Dev orchestrator (API + tunnel + bot)
├── _run_bot.py               # Production runner
├── _test_bot.py              # Bot connectivity test
├── webapp_integration.py     # Telegram Mini App /app command
├── config.py                 # Configuration (.env loading)
├── .env.example              # Environment template
├── pyproject.toml            # Black, isort, mypy config
├── .pre-commit-config.yaml   # Pre-commit hooks
├── Dockerfile                # Docker image
├── docker-compose.yml        # Dev compose
├── docker-compose.prod.yml   # Production compose
├── README.md                 # General README
├── database/
│   ├── engine.py             # Async engine + lazy session factory
│   ├── models.py             # ORM: User, Provider, Message, etc.
│   └── session.py            # Re-exports async_session
├── handlers/
│   ├── common.py             # /start, /help, /reasoning, menu nav
│   ├── providers.py          # Provider CRUD (FSM wizards)
│   ├── chat.py               # Main chat, streaming, group logic
│   ├── group_chat.py         # /public, /public_status commands
│   ├── multimodal.py         # Photo/voice/video/document handlers
│   └── vibe.py               # Vibe-coding: projects, PTY, terminal
├── keyboards/
│   └── menus.py              # All Reply + Inline keyboard builders
├── middlewares/
│   └── db.py                 # DB session injection middleware
├── services/
│   ├── ai_client.py          # OpenAI-compatible HTTP client + streaming
│   ├── circuit_breaker.py    # Provider circuit breaker
│   ├── crypto.py             # Encryption (Fernet + stdlib fallback)
│   ├── multimodal.py         # Vision/Whisper/document processing
│   └── vibe.py               # Workspace, file parsing, PTY, zip
├── states/
│   ├── provider.py           # AddProviderFSM, EditProviderFSM
│   └── vibe.py               # CreateProjectFSM, VibeMode, TerminalMode
├── utils/
│   ├── validators.py         # InputValidator, MessageValidator
│   ├── name_detector.py      # GroupMentionDetector (Russian names)
│   └── rate_limiter.py       # Sliding-window rate limiter
├── miniapp_api/
│   ├── main.py               # FastAPI app, CORS, static mount
│   ├── deps.py               # JWT auth dependency
│   └── routers/
│       ├── auth.py           # Telegram WebApp auth → JWT
│       ├── chat.py           # Chat API (send, history, clear)
│       ├── compare.py        # Multi-provider comparison
│       ├── providers.py      # Provider CRUD API
│       ├── multimodal.py     # File upload + vision/voice/document
│       ├── groups.py         # Group messages API
│       └── vibe.py           # Workspace + command execution API
├── mini-app/                 # Frontend static files (served by FastAPI)
│   ├── index.html            # Single-page app
│   ├── js/app.js             # ZIsxodApp class (vanilla JS)
│   ├── css/style.css         # Dark theme
│   └── vercel.json           # Vercel deployment config
├── scripts/
│   └── migrate_db.py         # DB migration script
└── tests/
    ├── test_utils.py         # Validator + mention detector tests
    └── test_vibe.py          # File parsing + workspace tests
```
