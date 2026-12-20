# Orbit

A personal chat workspace for local Ollama models. React, TypeScript and Vite handle the interface. FastAPI owns the HTTP API, request validation, model adapter and streaming protocol. No API key or database is needed.

## Start

On this machine, open PowerShell in the project folder and run the following command.

```powershell
python dev.py
```

Open [Orbit](http://127.0.0.1:5173/). [FastAPI docs](http://127.0.0.1:8000/docs) describe the API. The launcher reuses running services. If needed it starts Ollama on the loopback interface, then FastAPI and Vite. Vite reloads frontend edits automatically. Restart the launcher after Python changes.

To stop or restart Orbit from another PowerShell window in the project folder:

```powershell
python dev.py status
python dev.py stop
python dev.py restart
```

Ctrl+C stops Orbit in the terminal that started it. Both Ctrl+C and `python dev.py stop` only stop services launched by `dev.py`; any externally started service (such as a separate Ollama process) is left running and reported by `status` and `stop`. `python dev.py restart` stops the running launcher and starts a new one in the current terminal.

### First setup on another Windows machine

Install Python 3.11 or newer, Node.js 22.12 or newer, and Ollama. This project was tested with Python 3.12 and Node.js 22.19.

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
Set-Location frontend
npm.cmd ci
Set-Location ..
python dev.py
```

If no models are installed, run `ollama pull qwen2.5:3b` in another terminal and refresh the model picker. This downloads the model. Orbit prefers that model when available and otherwise chooses the smallest local chat model. The model picker uses Ollama capabilities to exclude embedding-only models.

## Use the workspace

- **New chat** starts a fresh conversation. Use Ctrl+Shift+O or search existing chats with Ctrl+K. Shift+Enter inserts a line break. Attach one UTF-8 text or code file up to 80,000 bytes with the paperclip.
- **Configure** applies changes to the next request across chats. Adjust system instructions, temperature, top P, output limit, previous turns, context window, repetition penalty and seed. Set previous turns to zero for independent requests. A model may truncate prompts beyond its context window.
- **Settings** controls the local Ollama HTTP address, appearance, send shortcut, animation and automatic trace display. Use **Test connection** to check the model list.
- **Trace** follows each request from message submission to model output. First-token time includes model loading. Generation speed uses the evaluation duration reported by Ollama. The timing excludes transit between the browser and FastAPI. Token counts include the supplied context. Some Ollama versions omit some measurements.
- **Run history** reopens past turns with their model and settings. **Stop** cancels a stream. Regenerate retries the last prompt with the current configuration. Older versions stay in the trace panel under **Prompt and response**. Only the current completed answers enter future model context.

## Files

Open **Files** in the sidebar or the folder icon beside the paperclip. Drop one or more files, or click **browse**. Each upload is limited to 100 MiB. Orbit keeps the original filename and rejects duplicates. The project’s `data/` folder is a flat local bucket, with no cloud service or credentials. You can also copy regular files directly into it and press **Refresh files**. Subfolders, hidden dotfiles and links are excluded.

| Chat request | Result |
| --- | --- |
| `/files` | The newest 12 files with download buttons |
| `/files invoice` | Filenames matching invoice |
| `Give me March invoice.pdf` | The requested file |
| `/files .csv` | Search by file extension |

The read-only `find_files` tool returns filenames, sizes and versioned download cards. Open **Trace** to see the query and result count. **Settings → Let the agent find files** controls lookup. Ollama models with tool support can request a search in natural language after model discovery. Direct commands also work with models that lack tool calling. File contents are only included as model input when you explicitly attach text. Click the paperclip beside a UTF-8 text file up to 80,000 bytes in the library to use it as chat context.

The file library survives clearing browser data. Uploads are excluded from Git. Move a file out of `data/` to remove it. If you replace a file on disk, request it again to get its new download link.

## Gmail (search, summarize, draft & confirmed send)

Orbit supports Gmail access via a Google Cloud OAuth 2.0 client JSON placed in `.local/` (for example `.local/client_secret_*.json` or `.local/gmail_credentials.json`). Both credentials and the saved token (`.local/gmail_token.json`) stay in `.local/` and are ignored by Git.

1. Start Orbit (`python dev.py`), open **Settings**, and click **Connect Gmail** to complete the browser consent screen (or run `backend/.venv/Scripts/python.exe -m app.gmail` from `backend/`).
2. Scopes are least-privilege `gmail.readonly` + `gmail.compose` — Orbit can search, read, summarize, save drafts, and send **only after you click Confirm & Send in the UI**. It cannot delete emails. Existing read-only tokens keep working; click **Settings → Grant send access** to approve drafting/sending.
3. Click any email card in chat to read the full message and click **Summarize** for a local AI summary.

| Chat request | Result |
| --- | --- |
| `/email` | Latest 8 emails |
| `/email unread 5` | Latest 5 unread emails (`is:unread`) |
| `give latest 5 emails` | Latest 5 emails |
| `/email summarize unread` | Clickable email cards + streamed AI digest |
| `summarize my latest 5 emails` | Clickable email cards + streamed AI digest |
| `/draft to:a@b.com subject:Hi body:Hello` | Editable draft card (Save Draft / Send with confirmation / Discard) |
| `Draft an email to alice@example.com about ...` | Editable draft card generated by the model |

**Settings → Let the agent access Gmail** toggles Gmail tools. Sending (`POST /api/email/send`) is never exposed directly as an autonomous agent tool. Click **Disconnect** in Settings to remove `.local/gmail_token.json`.

## Data and network

This version is for one user on one computer. Keep the development servers on loopback. There is no account system. The browser calls same-origin `/api` routes and Vite proxies them to FastAPI. FastAPI accepts Ollama HTTP addresses on localhost or 127.0.0.1, with a configurable port. No model downloads happen automatically.

Chats, text attachments, run metadata and preferences use this browser's local storage. They are not encrypted, backed up or synchronized. Clearing site data removes them. Use the same browser profile and URL to see the same history. Browser storage has a size limit. The server keeps model capabilities in memory and does not save conversations. The current implementation runs one generation at a time per tab.

## Development and tests

```powershell
Set-Location frontend
npm.cmd test
npm.cmd run build
Set-Location ../backend
.venv/Scripts/python.exe -m unittest discover -s tests -v
Set-Location ..
```

The automated tests use a mock Ollama server. For backend hot reload, start Ollama and run the next two commands in separate terminals from the project root instead of the launcher.

```powershell
backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --reload --reload-dir backend/app
```

```powershell
Set-Location frontend
npm.cmd run dev
```

For a single web server, run the frontend build, then start FastAPI with Ollama running. On startup FastAPI detects `frontend/dist` and serves the built UI at [port 8000](http://127.0.0.1:8000/). This origin has separate browser storage from port 5173.

### Project structure

```text
orbit/
├── dev.py                       # Start, stop, restart, and status launcher
├── data/                        # Flat local object bucket (ignored by Git except .gitkeep)
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app wiring, lifespan, middleware, static mount
│   │   ├── schemas.py           # Shared Pydantic request/response models
│   │   ├── storage.py           # LocalBucket flat file storage
│   │   ├── gmail.py             # Read-only Gmail OAuth 2.0 API adapter
│   │   ├── api/                 # HTTP routers (one module per domain)
│   │   │   ├── chat.py          # /api/health, /api/models, /api/chat
│   │   │   ├── email.py         # /api/email/* status, connect, search, read
│   │   │   └── files.py         # /api/files, /api/files/download
│   │   ├── agent/               # Orchestration layer (future LangGraph loop)
│   │   │   └── runner.py        # Turn runner using the tool registry
│   │   ├── tools/               # Modular agent tools (register new tools in __init__.py)
│   │   │   ├── base.py          # AgentTool, ToolContext, ToolRegistry
│   │   │   ├── email.py         # find_emails tool and direct /email commands
│   │   │   └── files.py         # find_files tool and direct command matching
│   │   └── providers/           # Model adapters (OllamaProvider, future API providers)
│   └── tests/                   # Backend unit tests
└── frontend/
    └── src/
        ├── components/          # UI views (Chat, Files, Trace, Controls, Dialogs)
        ├── hooks/               # Model discovery and workspace state
        ├── lib/                 # API client, stream decoder, types, prompts
        └── styles/              # Modular CSS
```

To add a new agent tool, define an `AgentTool` in a new file under `backend/app/tools/` and register it in `TOOLS` inside `backend/app/tools/__init__.py`.

### Extension points

| Component | Responsibility |
| --- | --- |
| `backend/app/api/` and `schemas.py` | Keep HTTP validation and transport separate from orchestration. `api/chat.py` serves `GET /api/health`, `POST /api/models` and `POST /api/chat` (newline-delimited JSON). `api/files.py` serves `/api/files` and `/api/files/download`. |
| `backend/app/agent/runner.py` | A single turn emits `accepted`, optional `generating`, `tool_start` and `tool_result`, then `delta` and `done` or `error`. A LangGraph runner can extend or replace this layer. |
| `backend/app/tools/` | `base.py` defines `AgentTool`, `ToolContext` and `ToolRegistry`. `files.py` implements `find_files`. Register new tools or MCP-backed wrappers in `TOOLS` inside `tools/__init__.py`. |
| `backend/app/storage.py` | Local flat object storage (`LocalBucket`). Replace or extend behind `get_bucket` for cloud storage or a database-backed catalog. |
| `backend/app/providers/` | Implement `ChatProvider` and inject it via `get_provider` for another inference service. Keep any future credentials on the server. |
| `frontend/src/lib/` | Stream decoder, shared types, conversation context, presets and event updates. |
| `frontend/src/hooks/` | Model discovery, local settings and conversation state. A future storage API can replace browser persistence here. |
| `frontend/src/components/Trace.tsx` | Renders run stages and usage. Extend the event types and view together when adding tools. |

A database, LangGraph, MCP tools and WhatsApp are future work. Tool clients can sit behind the orchestration layer, and an authenticated messaging webhook can call the same runner without using React.
#   p e r s o n a l - a i - a g e n t  
 