# Internal Policy Assistant

A workshop-grade multi-turn chatbot that answers HR policy questions and handles structured action flows (e.g. leave ticket creation) using LangGraph, ChromaDB, and OpenAI.

## Quick start (5 commands)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env          # then fill in OPENAI_API_KEY
docker compose up -d          # starts ChromaDB on :8000
python -m internal_policy_assistant.interfaces.cli.ingest
python -m internal_policy_assistant.interfaces.cli.chat_langgraph #Langgraph mode workshop3
python -m internal_policy_assistant.interfaces.cli.chat_agent --verbose #Agent mode workshop4
```

---

## Requirements

| Requirement | Version |
|-------------|---------|
| Python | 3.11+ |
| Docker + Compose | any recent |
| OpenAI-compatible API key | required |

---

## Setup

### 1. Virtual environment

```bash
python -m venv .venv
source .venv/bin/activate          # macOS / Linux
# .venv\Scripts\Activate.ps1       # Windows PowerShell
```

### 2. Install package

```bash
pip install -e ".[dev]"
```

This installs the project in editable mode plus all dev tools (pytest, ruff, mypy).

### 3. Environment variables

```bash
cp .env.example .env
```

Open `.env` and set at minimum:

```env
OPENAI_API_KEY=<your key>
```

Everything else has sensible defaults. The full variable reference is in `.env.example`.

### 4. Start ChromaDB

```bash
docker compose up -d
```

Verify it is running:

```bash
curl http://localhost:8000/api/v1/heartbeat
```

Expected: `{"nanosecond heartbeat": <number>}`

### 5. Ingest policy documents

```bash
python -m internal_policy_assistant.interfaces.cli.ingest
```

Expected output:

```
Loaded 3 documents
Created N chunks
Upserted N chunks into collection 'internal_policy_chunks'
```

Source documents live in `data/` (`.md` and `.txt` files).  Add your own files there and re-run ingest to update the knowledge base.

---

## Running the chatbot

### LangGraph multi-turn chatbot (recommended)

```bash
python -m internal_policy_assistant.interfaces.cli.chat_langgraph
```

Supports:
- Knowledge Q&A via ChromaDB retrieval
- Multi-turn leave ticket creation
- Conversation logging to `./logs/conversations.jsonl`
- TTS audio output to `./outputs/audio/` (if model available)

### Legacy single-turn chatbot

```bash
python -m internal_policy_assistant.interfaces.cli.chat
```

No intent routing, no ticket workflow. Useful for testing RAG in isolation.

---

## Sample interactions

### Knowledge question

```
You: How many annual leave days do full-time employees get?
Assistant: Full-time employees receive 18 days of annual leave per calendar year.
Sources:
  - leave_policy.md#chunk-0
```

### Leave ticket creation (multi-turn)

```
You: I want to take sick leave
Assistant: Could you provide your start date and end date?

You: Tomorrow, just one day, fever
Assistant: Here is a summary of your leave request:
  Leave type : Sick
  Start date : 2026-04-12
  End date   : 2026-04-12
  Reason     : fever
Shall I submit this? Reply yes to confirm or no to cancel.

You: yes
Assistant: Your leave request has been submitted!
Ticket ID : LV-20260412-0001
Status    : created
```

---

## Tests

```bash
# All unit tests (no API / Docker required)
pytest tests/unit/ -q

# All tests including integration (requires Docker for Chroma)
pytest -q

# With coverage
pytest --cov=src/internal_policy_assistant tests/unit/ -q
```

Expected: 53 unit tests pass, 5/6 integration tests pass (one test is sensitive to `.env` override).

---

## Code quality

```bash
ruff format .          # auto-format
ruff check .           # lint
mypy src               # type check
```

---

## Architecture overview

```
src/internal_policy_assistant/
├── config.py                  # Settings from .env
├── domain/                    # Pure data models (LoadedDocument, Chunk, RetrievedChunk)
├── infrastructure/            # External adapters (OpenAI, ChromaDB, TTS)
├── services/                  # Domain orchestration (ingestion, Q&A, intent, slots)
├── schemas/                   # Pydantic models (leave ticket request/response)
├── prompts/                   # LLM prompt strings and confirmation utilities
├── tools/                     # Graph-callable tools (search, ticketing, speech, logging)
├── workflow/                  # LangGraph state + graph builder
├── observability/             # JSONL conversation logger
└── interfaces/cli/            # CLI entrypoints (ingest, chat, chat_langgraph)
```

LangGraph flow per turn:

```
classify_intent → [router]
  ├─ knowledge_question  → retrieve → generate_answer → generate_speech
  ├─ leave_ticket_request→ extract_ticket_fields → generate_leave_response
  ├─ confirm             → handle_confirmation (submit or cancel)
  └─ smalltalk_or_other  → respond_other
                    all  → update_history → log_turn → END
```

---

## Configuration reference

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENAI_API_KEY` | — | Required. API key for chat + embeddings. |
| `OPENAI_BASE_URL` | `https://aiportalapi.stu-platform.live/jpe` | Custom gateway URL. |
| `OPENAI_CHAT_MODEL` | `GPT-5-mini` | Chat completion model name. |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-large` | Embedding model name. |
| `VECTORSTORE_MODE` | `http` | `http` (Docker) or `persistent` (local file). |
| `CHROMA_HOST` | `localhost` | ChromaDB host. |
| `CHROMA_PORT` | `8000` | ChromaDB port. |
| `TOP_K` | `3` | Number of chunks retrieved per query. |
| `TTS_MODEL` | `facebook/mms-tts-eng` | HuggingFace TTS model (~400 MB, CPU-safe). |
| `TTS_OUTPUT_DIR` | `./outputs/audio` | Where `.wav` files are saved. |
| `CONVERSATION_LOG_PATH` | `./logs/conversations.jsonl` | JSONL conversation log path. |
| `DEFAULT_EMPLOYEE_ID` | `EMP-UNKNOWN` | Used when user does not provide their ID. |

---

## Troubleshooting

**`chromadb.errors.InvalidCollectionException` on ingest**
ChromaDB is not running. Run `docker compose up -d` first.

**`ValueError: OPENAI_API_KEY is required`**
`OPENAI_API_KEY` is empty in `.env`. Set it and restart.

**TTS writes `.txt` instead of `.wav`**
The HuggingFace model failed to load (missing GPU, network, or model download issue). This is non-blocking — the chatbot continues and logs the error in the `.txt` fallback file. Set `TTS_MODEL=facebook/mms-tts-eng` and ensure internet access on first run.

**`ModuleNotFoundError: No module named 'internal_policy_assistant'`**
Run `pip install -e ".[dev]"` from the repo root.

**ChromaDB `connection refused` on port 8000**
Run `docker compose up -d` and confirm with `docker ps`.

**Intent always classified as `knowledge_question`**
This is the safe fallback when the OpenAI call fails. Check that `OPENAI_API_KEY` and `OPENAI_BASE_URL` are correct.

---

## Project docs

- [`docs/demo_run_guide.md`](docs/demo_run_guide.md) — step-by-step demo run instructions
- [`docs/demo_sharing_notes.md`](docs/demo_sharing_notes.md) — workshop sharing notes and design rationale
