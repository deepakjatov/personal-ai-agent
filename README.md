# Orbit - Personal AI

Live app: [orbit.deepakjatov.space](https://orbit.deepakjatov.space)

Orbit - Personal AI is a multi-user chat app built with the Next.js App Router, FastAPI, PostgreSQL and support for Ollama, OpenAI, Gemini, Mistral and Groq models. Sign in with Google to create a private workspace. Each account starts on the free plan. There is no billing integration.

## Configure Google sign-in

1. In [Google Auth Platform](https://console.cloud.google.com/auth/clients), select the project, configure branding and choose **External** for users outside your organization. While the project is in Testing, add the accounts you want to test under **Audience**.
2. Create or edit a **Web application** OAuth client. Add this exact authorized redirect URI for development.

   ```text
   http://127.0.0.1:5173/api/auth/google/callback
   ```

3. On this computer, the backend automatically reads a single Web client file matching `.local/client_secret_*.json` when running on loopback. Alternatively copy `backend/.env.example` to `backend/.env` and set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. Keep these on the server. A Desktop client will not work for this flow.
4. Start Orbit and use [the configured address](http://127.0.0.1:5173/). Use the same hostname throughout. Google requires an [exact redirect match](https://developers.google.com/identity/openid-connect/openid-connect) including scheme, host, port and path. Restart after changing environment variables.
5. Sign in with **Continue with Google**. This requests identity, email and profile only. Gmail requires a separate action in Settings.

If you see **Error 400 — redirect_uri_mismatch**, edit the same Web client Orbit is using. Add the URL above under **Authorized redirect URIs**. Adding it to JavaScript origins or editing the downloaded JSON does not register the callback. Keep any existing redirect URIs used by other applications. Save the change and start a fresh sign-in from Orbit.

## Start

On this machine, open PowerShell in the project folder and run the following command.

```powershell
python dev.py
```

Open [Orbit](http://127.0.0.1:5173/). [FastAPI docs](http://127.0.0.1:8000/docs) describe the API. The launcher reuses running services. If needed it starts the private PostgreSQL database, Ollama on the loopback interface, then FastAPI and Next.js. Next.js reloads frontend edits automatically and forwards `/api/*` requests to FastAPI on port 8000. Restart the launcher after Python changes.

Use a second PowerShell window in the project folder to check, stop or restart Orbit.

```powershell
python dev.py status
python dev.py stop
python dev.py restart
```

Ctrl+C stops Orbit in the terminal that started it. Both Ctrl+C and `python dev.py stop` only stop services launched by `dev.py`. Externally started services stay running. `python dev.py restart` stops the running launcher and starts a new one in the current terminal.

### First setup on another Windows machine

Install Python 3.11 or newer, Node.js 22.12 or newer, Ollama and PostgreSQL 16 or newer. Use a separate database URL and key as described below if using hosted PostgreSQL. This project was tested with Python 3.12 and Node.js 22.19.

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
Set-Location frontend
npm.cmd ci
Set-Location ..
python dev.py
```

If no models are installed, run `ollama pull gpt-oss:20b` in another terminal and refresh the model picker. This downloads the model. Orbit prefers that model when available and otherwise chooses the smallest local chat model. The model picker uses Ollama capabilities to exclude embedding-only models.

## Use the workspace

- **New chat** starts a fresh conversation. Use Ctrl+Shift+O or search existing chats with Ctrl+K. Shift+Enter inserts a line break. Attach one UTF-8 text or code file up to 80,000 bytes with the paperclip.
- **Configure** applies changes to the next request across chats. Adjust system instructions, temperature, top P, output limit, previous turns, context window, repetition penalty and seed. Set previous turns to zero for independent requests. A model may truncate prompts beyond its context window.
- **Settings** controls the local Ollama HTTP address, appearance, send shortcut, animation and automatic trace display. Use **Test connection** to check the model list.
- **Trace** follows each request from message submission to model output. First-token time includes model loading. Generation speed uses the evaluation duration reported by Ollama and is not shown for cloud providers. The timing excludes transit between the browser and FastAPI. Token counts include the supplied context. Some Ollama versions omit some measurements.
- **Run history** reopens past turns with their model and settings. **Stop** cancels a stream. Regenerate retries the last prompt with the current configuration. Older versions stay in the trace panel under **Prompt and response**. Only the current completed answers enter future model context.

## Model providers

Orbit streams from five providers through one router: local **Ollama**, plus **OpenAI**, **Gemini**, **Mistral** and **Groq** over their HTTP APIs. Add your own API key for a cloud provider in Orbit's model provider settings, then choose a model in the model picker. Keys are Fernet-encrypted per user and workspace. Prompts, chat context and any tool results summarized by the model are sent to the provider you select.

## Voice mode

Switch from **Chat** to **Voice** in the header for hands-free conversation. It uses the browser's speech recognition and speech synthesis, and you can interrupt a spoken answer by talking. Use Chrome or Edge if your browser does not support speech recognition.

## Orbit Storage

Open **Orbit Storage** in the sidebar or the folder icon beside the paperclip. Drop one or more files, or click **browse**. Each upload is limited to 100 MiB. Orbit keeps the original filename and rejects duplicates. Each workspace has a separate file bucket in `data/organizations/<workspace UUID>/` (override with `ORBIT_DATA_DIR`). All members of that workspace can upload and download files. Subfolders, hidden dotfiles and links are excluded.

| Chat request | Result |
| --- | --- |
| `/files` | The newest 12 files with download buttons |
| `/files invoice` | Filenames matching invoice |
| `Give me March invoice.pdf` | The requested file |
| `/files .csv` | Search by file extension |

The read-only `find_files` tool returns filenames, sizes and versioned download cards. Open **Trace** to see the query and result count. **Settings → Let the agent find files** controls lookup. Ollama models with tool support can request a search in natural language after model discovery. Direct commands also work with models that lack tool calling. File contents are only included as model input when you explicitly attach text. Click the paperclip beside a UTF-8 text file up to 80,000 bytes in the library to use it as chat context.

The file library survives clearing browser data. Uploads are excluded from Git. Move a file out of its workspace directory to remove it. If you replace a file on disk, request it again to get its new download link.

## Gmail & Google Drive

Enable the Gmail API in the Google Cloud project and add the `gmail.readonly` and `gmail.compose` scopes for optional Gmail access. Open **Integrations → Gmail → Connect** and approve access with the same Google account you used to sign in. Each connection is encrypted in PostgreSQL and belongs to one user in one workspace. Read-only consent allows searching and summarizing. Grant compose access to save drafts or send after confirmation.

To enable Google Drive, enable the Drive API in the Google Cloud project and add the `https://www.googleapis.com/auth/drive.file` and `https://www.googleapis.com/auth/drive.readonly` scopes. Open **Integrations → Google Drive → Connect** to authorize access separately from sign-in and Gmail. Orbit lists, downloads, and reads existing Drive files and Google Docs/Sheets/Slides (exported as plain text or CSV) while keeping uploads and confirmed replacements (up to 5 MB each) scoped to files uploaded through the current account and workspace. If you only grant `drive.file`, use **Grant full read access** under **Manage** later to add existing-file read access.

Click any email card in chat to read the full message and click **Summarize** for an AI summary from the selected model.

| Chat request | Result |
| --- | --- |
| `/email` | Latest 8 emails |
| `/email unread 5` | Latest 5 unread emails (`is:unread`) |
| `give latest 5 emails` | Latest 5 emails |
| `/email summarize unread` | Clickable email cards + streamed AI digest |
| `summarize my latest 5 emails` | Clickable email cards + streamed AI digest |
| `/draft to:a@b.com subject:Hi body:Hello` | Editable draft card (Save Draft / Send with confirmation / Discard) |
| `Draft an email to alice@example.com about ...` | Editable draft card generated by the model |
| `/drive` | Latest accessible Drive files |
| `/drive invoice` | Search accessible Drive files |
| `/drive read notes.md` | Read an accessible Drive file and summarize it in chat |

With only `drive.file` access, Drive tools see just the files uploaded through Orbit. Full read access includes existing files.

**Settings → Let the agent access Gmail** toggles Gmail tools, **Settings → Let the agent access Google Drive** toggles the read-only Drive tools (`find_drive_files`, `read_drive_file`), and **Settings → Let the agent use MCP tools** toggles enabled tools from connected MCP servers. Sending (`POST /api/email/send`) is never exposed directly as an autonomous agent tool. Open **Integrations**, select a service, and click **Disconnect** to remove its stored grant for this workspace without affecting sign-in or other integrations. To withdraw authorization at Google, visit your Google Account permissions.

## MCP Client (Streamable HTTP)

Open **Integrations → MCP Servers → Manage** to connect any Streamable HTTP MCP server (`initialize` → `tools/list` → `tools/call`) — such as Google Drive/Docs/Sheets MCP, GitHub, Slack, or Notion, or a local dev server at `http://127.0.0.1`.

- Each server belongs to your account and workspace in PostgreSQL (`mcp_servers`). Optional bearer tokens are Fernet-encrypted and never returned to the browser.
- Remote servers must use HTTPS (private/link-local IP literals are blocked). HTTP is allowed only on loopback for local learning/testing.
- Newly added servers start with **no tools enabled** — expand **Choose tools** and enable only the specific tools you want your model to see.
- Google Workspace remote MCP servers (e.g., `https://drivemcp.googleapis.com/mcp/v1`) require a separate OAuth client flagged as an **AI-powered agent** in Google Cloud Console.

## Accounts, privacy and deployment

- FastAPI uses Authlib's authorization code flow with PKCE, one-time state bound to a browser cookie and a nonce. Google’s verifier checks the ID token. Accounts are linked by Google subject ID. Each signup requires a verified email. PostgreSQL stores memberships, sessions, rate limits and authentication events. Sessions expire after seven days. Sign out from the account menu to revoke the current session.
- The account menu shows the current workspace, role and account ID. To share files, ask another signed-in Orbit user for their account ID. Open **Manage workspace access** in your own workspace, paste their ID and select **Add member**. They can reload and switch workspaces from their account menu. Only owners manage membership. Removing a member ends their sessions and clears Gmail grants in that workspace. Private history stays associated with the original account and workspace.
- PostgreSQL stores a private, versioned document per account and workspace, up to 16 MiB. It includes settings, messages, text attachments, email cards, drafts and traces. Changes auto-save. A stale tab receives a conflict instead of overwriting newer changes. Copy unsaved text before reloading. Database administrators can access stored chat content. Google credentials, model provider API keys and MCP bearer tokens receive application-level encryption. Chat content does not.
- **Upgrading from the single-user version** leaves original browser storage, flat files in `data/` and `.local/gmail_token.json` untouched. The web app never assigns those to the first person who signs in. Upload the files you want through **Files** in the appropriate workspace. Reconnect Gmail under **Settings**.
- Local startup uses installed PostgreSQL binaries to initialize a separate loopback-only cluster under `.local/postgres` on port 55432, with random SCRAM credentials and a dedicated Orbit database role. It leaves an existing PostgreSQL service alone. Preserve `.local/database.env` and `.local/postgres-admin` securely. FastAPI applies numbered `backend/app/schema_*.sql` migrations at startup under a PostgreSQL advisory lock.
- For a managed database, set `DATABASE_URL` to a dedicated PostgreSQL database and `ORBIT_TOKEN_KEY` to a persistent Fernet key. The role needs permission to create tables and indexes in its schema. Generate the key once in your backend environment with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Store it securely outside source control. Losing it requires reconnecting Google services and re-entering provider API keys and MCP tokens. Back up PostgreSQL, the key and uploaded files.
- For a public installation, build the frontend and serve it from FastAPI or the same HTTPS origin behind a reverse proxy. Set `ORBIT_ORIGIN=https://your-domain.example`, both Google credentials, the database URL and token key. Register `https://your-domain.example/api/auth/google/callback` in Google. Use a public OAuth audience when ready and complete any [required Google verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification) for Gmail. Keep the Next.js development server, PostgreSQL, Ollama and private files off the public network. Disable query-string logging on OAuth routes, configure request size and concurrency limits and trust forwarded headers only from your proxy. HTTPS mode sets Secure host-only cookies. For multiple app instances use shared persistent file storage and identical configuration.
- The browser uses same-origin `/api` endpoints. The session cookie is HttpOnly. Send the current `session` value from `GET /api/auth/session` in `X-Orbit-Session` on writes including chat and model requests. The frontend does this automatically. `ORBIT_OLLAMA_PORTS` controls which loopback model servers users can select. The default is 11434. Orbit never downloads models automatically.

## Development and tests

```powershell
Set-Location frontend
npm.cmd run check
npm.cmd test
npm.cmd run build
Set-Location ../backend
.venv/Scripts/python.exe -m unittest discover -s tests -v
Set-Location ..
```

The default tests use a mock Ollama server. To include PostgreSQL and simulated Google sign-ins, start `python dev.py` and use a second PowerShell in the project root. These tests create and remove temporary schemas and use temporary file storage.

```powershell
Set-Location backend
$env:ORBIT_PG_TESTS = "1"
.venv/Scripts/python.exe -m unittest discover -s tests -v
Set-Location ..
```

For backend hot reload, start Ollama and PostgreSQL (use `backend/.venv/Scripts/python.exe backend/local_db.py start` and later `stop` for the private database) and run the next two commands in separate terminals from the project root instead of the launcher.

```powershell
backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --reload --reload-dir backend/app --no-access-log
```

```powershell
Set-Location frontend
npm.cmd run dev
```

For a single web server, run `npm.cmd run build` in `frontend`. Next.js exports the site to `frontend/dist`. Start FastAPI with PostgreSQL and Ollama running. FastAPI serves the exported UI and the API at [port 8000](http://127.0.0.1:8000/) without a separate Node.js server. Set `ORBIT_ORIGIN=http://127.0.0.1:8000` and register the corresponding Google callback for that port first.

## Cloud deployment (Docker / Railway)

The root [Dockerfile](Dockerfile) performs a multi-stage build: Node 22 exports the Next.js frontend to `frontend/dist`, and Python 3.12 runs FastAPI (serving both the UI and `/api/*` from the same origin, plus the Gmail notification worker).

1. Provision PostgreSQL and attach a persistent volume mounted at `/data`.
2. Set `DATABASE_URL`, `ORBIT_ORIGIN=https://your-domain.example`, `ORBIT_DATA_DIR=/data/organizations`, `ORBIT_TOKEN_KEY`, `GOOGLE_CLIENT_ID`, and `GOOGLE_CLIENT_SECRET`.
3. For Web Push, also set `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`, and `ORBIT_NOTIFICATION_WORKER=1`.
4. Add `https://your-domain.example/api/auth/google/callback` to your Google OAuth Web client's authorized redirect URIs.
5. To connect a laptop's local Ollama models to the cloud deployment, run `python start_ollama.py` and set `ORBIT_OLLAMA_URLS` to the printed HTTPS URL.

### Project structure

```text
orbit/
├── dev.py                       # Start, stop, restart, and status launcher
├── start_ollama.py              # Expose local Ollama over HTTPS for cloud Orbit
├── Dockerfile                   # Multi-stage build (Next.js static export + FastAPI)
├── data/                        # Workspace file buckets (ignored by Git except .gitkeep)
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app wiring, lifespan, middleware, static mount
│   │   ├── schemas.py           # Shared Pydantic request/response models
│   │   ├── storage.py           # LocalBucket flat file storage
│   │   ├── database.py          # PostgreSQL, migration runner and configuration
│   │   ├── auth.py              # Account creation, sessions and membership checks
│   │   ├── google_grants.py     # Encrypted per-user, per-workspace Google grants
│   │   ├── account_gmail.py     # Account-scoped Gmail credentials
│   │   ├── gmail.py             # Gmail REST adapter
│   │   ├── drive.py             # Google Drive REST adapter (drive.file + drive.readonly)
│   │   ├── provider_keys.py     # Encrypted cloud provider API keys
│   │   ├── mcp_client.py        # Streamable HTTP MCP client
│   │   ├── mcp_store.py         # Encrypted MCP server store and AgentTool adapter
│   │   ├── schema_001..007.sql  # Versioned PostgreSQL migrations
│   │   ├── api/                 # HTTP routers (one module per domain)
│   │   │   ├── google.py        # OAuth sign-in, callback, Gmail & Drive grants
│   │   │   ├── accounts.py      # Session, membership and workspace APIs
│   │   │   ├── chat.py          # /api/health, /api/models, /api/chat
│   │   │   ├── email.py         # /api/email/* status, connect, search, read, send
│   │   │   ├── drive.py         # /api/drive/* status, connect, list, upload, download
│   │   │   ├── mcp.py           # /api/mcp/servers CRUD and refresh
│   │   │   ├── providers.py     # /api/providers API key management
│   │   │   ├── tools.py         # /api/tools list with JSON schemas
│   │   │   ├── notifications.py # /api/notifications/* preferences, history, push devices
│   │   │   ├── gmail_events.py  # Verified Google Pub/Sub webhook wakeup
│   │   │   └── files.py         # /api/files, /api/files/download
│   │   ├── notifications/       # Durable Gmail monitor, classifier, push queue & worker
│   │   ├── agent/               # Turn orchestration (runner.py)
│   │   ├── tools/               # Modular agent tools (base, files, email, drive)
│   │   └── providers/           # Router plus Ollama, Gemini and OpenAI-compatible adapters
│   └── tests/                   # Backend unit and PostgreSQL integration tests
└── frontend/
    ├── next.config.ts           # Development API proxy and production static export
    ├── public/                  # PWA manifest, service worker, offline page & icons
    ├── src/
    │   ├── app/                 # Next.js root layout, metadata and home page
    │   ├── components/          # Chat, Orbit Storage, Integrations, MCP, Trace, Dialogs
    │   ├── features/            # Notifications UI/push and PWA install helpers
    │   ├── hooks/               # Model discovery and workspace state
    │   ├── lib/                 # API client, stream decoder, types, MCP catalog
    │   └── styles/              # Modular CSS
    └── tests/                   # Frontend unit tests
```

To add a new agent tool, define an `AgentTool` in a new file under `backend/app/tools/` and register it in `TOOLS` inside `backend/app/tools/__init__.py`.

### Extension points

| Component | Responsibility |
| --- | --- |
| `backend/app/api/` and `schemas.py` | Keep HTTP validation and transport separate from orchestration. `api/chat.py` serves `GET /api/health`, `POST /api/models` and `POST /api/chat` (newline-delimited JSON). `api/files.py` serves `/api/files` and `/api/files/download`. |
| `backend/app/agent/runner.py` | A single turn emits `accepted`, optional `generating`, `tool_start` and `tool_result`, then `delta` and `done` or `error`. A LangGraph runner can extend or replace this layer. |
| `backend/app/tools/` | `base.py` defines `AgentTool`, `ToolContext` and `ToolRegistry`. `files.py`, `email.py` and `drive.py` implement the built-in tools, and `mcp_store.py` adapts MCP tools. Register new built-in tools in `TOOLS` inside `tools/__init__.py`. |
| `backend/app/storage.py` | Local flat object storage (`LocalBucket`). Replace or extend behind `get_bucket` for cloud storage or a database-backed catalog. |
| `backend/app/providers/` | `router.py` dispatches to the Ollama, Gemini and OpenAI-compatible (OpenAI, Mistral, Groq) adapters. Add an adapter and route it there for another service. Keep credentials on the server. |
| `frontend/src/lib/` | Stream decoder, shared types, conversation context, presets and event updates. |
| `frontend/src/hooks/` | Model discovery and account-scoped chat and settings state. `lib/session.ts` handles server persistence. |
| `frontend/src/components/Trace.tsx` | Renders run stages and usage. Extend the event types and view together when adding tools. |

### Future work

Each chat turn currently runs at most one tool call. A multi-step agent loop (for example with LangGraph) and messaging channels such as WhatsApp are planned. An authenticated messaging webhook could call the same runner without using the web frontend.
