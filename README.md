# rp

A small roleplay chat engine built on PostgreSQL, SQLAlchemy (async), and an OpenAI-compatible LLM API.

It stores conversations as a branching message tree (like character-card chat frontends), keeps track of the active branch per session, summarizes older parts of the story, and assembles token-budgeted prompts for the model.

## Requirements

- Python 3.15 (pinned in `.python-version`) and [uv](https://docs.astral.sh/uv/)
- PostgreSQL with the `vector` extension (`pgvector`) and `uuidv7()` support
- An OpenAI-compatible API that implements the Responses API (defaults to the xAI endpoint)

## Setup

```bash
uv sync
```

Configuration is read from `src/rp/.env` (resolved relative to `src/rp/config.py`, not the current directory). Example:

```dotenv
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/DB
DB_ECHO=false
LLM_BASE_URL=https://api.x.ai/v1
LLM_API_KEY=your-api-key
LLM_MODEL=your-model-id
```

Optional tuning settings (see `src/rp/config.py` for defaults): `CONTEXT_LIMIT`, `REPLY_RESERVE`, `SAFETY_MARGIN`, `WINDOW_MAX`, `CHUNK_SIZE`, `PROMPT_OVERHEAD`, `DEBUG`.

## Database

Run Alembic migrations before starting the app:

```bash
uv run alembic upgrade head
```

`alembic.ini` contains its own `sqlalchemy.url` setting and `alembic/env.py` does not read `DATABASE_URL` from `.env`, so keep both in sync if you point them at a different database.

The schema relies on Postgres-specific features: `uuidv7()` defaults, `JSONB`, `pgvector` columns and HNSW indexes, and a `set_updated_at()` trigger. When creating migrations with `uv run alembic revision --autogenerate -m "..."`, review the generated file and preserve hand-written SQL where needed.

## Running

Start an interactive chat from the repository root:

```bash
uv run python -m rp.main
```

Without arguments it creates a new session for the character ID hard-coded in `src/rp/main.py` (that character must already exist in the database) and prints the session ID. Resume an existing session with:

```bash
uv run python -m rp.main <session_id>
```

Send messages at the `>` prompt; type `/quit` or an empty line to exit.

Note: the `rp` console script declared in `pyproject.toml` currently only prints a greeting from `src/rp/__init__.py`; `src/rp/main.py` is the real CLI. `src/main.py` is a separate demo script that exercises branching.

## Tests and linting

Tests use the standard library `unittest` (no database required; database calls are mocked):

```bash
uv run python -m unittest discover -s tests -v
```

Run a single test:

```bash
uv run python -m unittest tests.test_context.BuildContextCapWarningTests.test_warns_only_for_unsummarized_boundary
```

Lint:

```bash
uv run ruff check .
```

Tests still require `DATABASE_URL` to be available because importing `rp.config` instantiates the settings object.

## Project layout

- `src/rp/models.py` — SQLAlchemy models: `Character`, `Session`, `Message`, `Summary`.
- `src/rp/tree.py` — message tree operations: append, branch siblings, switch branch, active path, siblings.
- `src/rp/context.py` — builds the prompt for the active branch within a token budget and decides when a summary is needed.
- `src/rp/summaries.py` — queries the chain of completed summaries covering the older part of the active path.
- `src/rp/chat.py` — handles a user turn: store message, build context, call the LLM, store reply.
- `src/rp/llm.py` — async wrapper around the OpenAI Responses API.
- `src/rp/tokens.py` — token counters (`EstimateCounter` offline, `XaiCounter` via xAI's tokenize endpoint, `HFCounter` via a local tokenizer file).
- `src/rp/render.py` — `{{char}}` and `{{user}}` placeholder substitution.
- `src/rp/db.py` — async engine and session factory.
- `src/rp/config.py` — pydantic settings loaded from `src/rp/.env`.
- `alembic/` — database migrations.

## How context works

For each session the visible conversation is the path from `Session.active_leaf_id` back to the root. `build_context` combines:

1. A system prompt from the character profile and session persona (`system_prompt`, `description`, `scenario`, `user_persona`, `example_dialogue`).
2. Previously generated summaries under `## Story so far`, if the path stops at a completed summary boundary.
3. Recent raw messages on the active path.

Messages are trimmed oldest-first using their stored token counts until the prompt fits the configured context budget; the newest message is always kept. If the conversation grows past `WINDOW_MAX` or trimming occurs, `needs_summary` is set.

## Current status

The summarization pipeline is scaffolded but not finished: summary storage and chain lookup exist, while queueing a summary when `needs_summary` is set is still a stub in `src/rp/chat.py`. Streaming replies and summary embedding generation are not implemented yet.
