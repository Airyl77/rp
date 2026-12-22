# AGENTS.md

Python 3.15 / `uv` project (`src/` layout, package `rp`) for a Postgres-backed roleplay chat engine with branching messages, summaries, and token-budgeted prompts. See `README.md` for setup/usage; code is the source of truth for behavior.

## Commands

- Install/sync: `uv sync` (Python is pinned to 3.15 via `.python-version`).
- Interactive chat: `uv run python -m rp.main [session_id]` from repo root. Without an ID it creates a session for the hardcoded character UUID in `src/rp/main.py` (must already exist in DB) and prints the new session ID for `uv run python -m rp.main <session_id>`. Type `/quit` or empty line to exit.
- `src/main.py` is a separate branching demo script, not the app entrypoint.
- The `[project.scripts]` entry `rp` points at `rp:main` in `src/rp/__init__.py`, which only prints a greeting; the real CLI is `rp/main.py`.
- Tests (stdlib `unittest`, no pytest): `uv run python -m unittest discover -s tests -v`. Single test: `uv run python -m unittest tests.test_context.BuildContextCapWarningTests.test_warns_only_for_unsummarized_boundary`. Tests mock async DB calls and need no running Postgres, but importing `rp.config` instantiates `Settings` and requires `DATABASE_URL`.
- Lint: `uv run ruff check .` (ruff is a dependency; no ruff config in `pyproject.toml`, so defaults apply).
- Migrations (Postgres must be reachable): `uv run alembic upgrade head`; create with `uv run alembic revision --autogenerate -m "..."` and review the result.

## Config and database

- Settings load from `src/rp/.env` relative to `src/rp/config.py` (not cwd). The file is gitignored and holds real API keys; never print or commit its contents. `DATABASE_URL` is required; other settings (`context_limit`, `reply_reserve`, `safety_margin`, `window_max`, `chunk_size`, `llm_*`, `debug`) have defaults in `config.py`. `settings` is a module-level singleton read at import time.
- `alembic/env.py` uses `sqlalchemy.url` hardcoded in `alembic.ini`, not `settings.database_url`; changing `.env` does not redirect migrations.
- Schema is Postgres-specific: `uuidv7()` server defaults, `pgvector` (`embedding VECTOR(1536)` + HNSW index), `JSONB`, and a hand-written `set_updated_at()` trigger in the initial migration. Autogenerate will not preserve these; edit migrations manually where needed. Models and migrations must stay in sync (`alembic/versions/`).

## Architecture

- `src/rp/models.py`: `Character`, `Session`, `Message`, `Summary`. Messages form a per-session edit tree via `parent_id` + `depth`; the visible branch is the path from `Session.active_leaf_id` to the root. A circular FK links `sessions.active_leaf_id` to `messages` (created with `use_alter`). `Message` fields map `metadata` column as `meta`. `Summary` rows link to message ranges by depth and support parent/child chains (`level`).
- `src/rp/tree.py`: all tree mutations/queries. `append_message` updates `active_leaf_id`; `add_sibling` creates an alternative with same parent; `switch_branch` jumps to the newest UUID in that message's subtree (relies on uuidv7 time ordering); `get_siblings` must always filter by `session_id` as well as parent (roots have `parent_id IS NULL`). `get_active_path` walks upward and stops at a message that has a `done` summary ending on it (`end_message_id`) or at `max_messages`.
- `src/rp/context.py`: `build_context` assembles `[system]` (character fields, `Session.user_persona`, example dialogue) + `## Story so far` summary chain + raw active path. It uses stored `Message.token_count` rather than recounting, drops oldest path messages to fit `(context_limit - reply_reserve) * (1 - safety_margin)`, sets `needs_summary` when `len(path) >= window_max` or trimming occurs, and raises `ValueError` if system prompt + newest message alone exceed budget. It warns if the path was cut by `max_messages` without a summary.
- `src/rp/summaries.py`: recursive SQL returning the `level = 1`, `status = 'done'` summary chain ending at a boundary message ID, oldest first.
- `src/rp/chat.py`: `handle_user_turn` appends the user message, builds context, calls the LLM, appends the assistant reply, and counts/stores tokens. Queueing a summary when `needs_summary` is still an unimplemented stub (`...`); the summarization pipeline is not built yet.
- `src/rp/tokens.py`: `TokenCounter` protocol (`name`, `prompt_overhead`, async `count`). `EstimateCounter` is offline/no-network for tests; `XaiCounter` calls xAI `/tokenize-text`; `HFCounter` loads `tokenizer.json` from cwd (the file lives at `src/rp/tokenizer.json`).
- `src/rp/llm.py`: `LLMClient` uses the OpenAI SDK **Responses API** (`client.responses.create`), not chat completions; messages are `{"role", "content"}` dicts. `Reply` carries content plus usage/reasoning/cache token counts and `finish_reason`.
- `src/rp/render.py`: replaces `{{char}}` and `{{user}}` templates with character and session user names; applied in `context.py` and when seeding `first_message`.
- `src/rp/db.py`: global async engine/`SessionLocal` (`expire_on_commit=False`); `main.py` wraps each turn in `async with SessionLocal() as db, db.begin():` and calls `engine.dispose()` at shutdown. Helper functions flush so IDs are available immediately; callers own the transaction.
