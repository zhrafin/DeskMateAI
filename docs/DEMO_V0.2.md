# DeskMate AI browser demo

DeskMate is a text companion for students and desk workers. It replies in English, Bangla or mixed language, selects one of 12 locally rendered display expressions and remembers eligible facts with consent. FastAPI serves the same-origin browser UI and API. A LangGraph state graph loads memory, calls Groq, validates the reply and applies authorized memory changes. The browser displays a miniature face on each assistant message.

## Local setup on Windows

Use Python 3.12 or 3.11 and run these commands from the repository root. Use an existing compatible virtual environment if available.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Enter your Groq API key in the local `.env` file. Keep `GROQ_MODEL=openai/gpt-oss-20b` and `GROQ_REASONING_EFFORT=low`. Generate a stable local session secret and copy it into `SESSION_SECRET` without printing it to the terminal.

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48), end='')" | Set-Clipboard
```

Paste into the file with a local editor, save it and run `Set-Clipboard -Value ''` to clear the clipboard. Keep the secret and the key out of Git and shared output. With an empty secret in development, the app generates a temporary signing key and existing browser identities become inaccessible after a restart.

```powershell
.\.venv\Scripts\python.exe -m app.main
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The launch command accepts `PORT` and binds to loopback. The interface and saved-memory controls work without a Groq key. Chat is unavailable until a key is configured. The status indicator shows key presence and whether the API can reach the database. Authentication is checked during a chat request. The Windows development workspace used `.venv312` because its existing `.venv` uses Python 3.15.

## Offline tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

Tests substitute a fake provider or intercept the underlying Groq client. SQLite files are temporary. If your Windows sandbox blocks the default temporary path, run:

```powershell
$deskMateTestDir = 'data/pytest-' + [guid]::NewGuid().ToString('N')
New-Item -ItemType Directory -Path data -Force | Out-Null
.\.venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider --basetemp $deskMateTestDir
```

## Demo limits

Each browser has one active conversation shared across its tabs. Conversation context expires after 30 minutes of inactivity and is cleared on restart. Memory extraction deliberately requires recognizable disclosures. Open the memory panel to confirm a change when wording is ambiguous. LangSmith tracing is disabled for chat execution. Live Groq, PostgreSQL integration and Render deployment require separate verification.

See [Memory architecture](MEMORY_ARCHITECTURE.md) and [Render deployment](RENDER_DEPLOYMENT.md).
