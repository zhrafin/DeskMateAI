# Future Render deployment

Use one Python web service and one worker with a persistent PostgreSQL database. FastAPI serves the browser assets directly.

| Setting | Value |
| --- | --- |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn app.api.main:app --host 0.0.0.0 --port $PORT` |
| Python version | Set `PYTHON_VERSION` to a supported Python 3.12 patch |
| Health check | `/health` checks the database and reports whether a provider key is configured |
| `APP_ENV` | `production` |
| `APP_ORIGIN` | Canonical HTTPS origin. Render's `RENDER_EXTERNAL_URL` is the default when present. |
| `DATABASE_URL` | PostgreSQL connection URL with credentials. Hosted startup requires it. |
| `SESSION_SECRET` | Stable random signing secret of at least 32 characters |
| `GROQ_API_KEY` | Store as a secret in Render |
| `GROQ_MODEL` | `openai/gpt-oss-20b` |
| `GROQ_REASONING_EFFORT` | `low` |
| `LANGSMITH_TRACING` | `false` |

Render web services use an ephemeral filesystem by default. Local SQLite files can disappear on restart, redeploy or idle spin-down. Render currently documents one active Free Postgres database per workspace, 1 GB of storage, a 30-day expiration and a 14-day upgrade grace period before deletion. Recheck the plan before deployment. [Render Free instances](https://render.com/docs/free)

Local SQLite records stay local unless explicitly migrated. For a later migration, pause writes, back up SQLite, initialize the PostgreSQL schema, migrate consent and memory rows in a transaction, and reconcile counts, identifiers, sequence values, timestamps and access. Browser cookies are scoped to their origin. Moving data alone does not link a local browser identity to the hosted origin. Plan a verified transfer for identities before moving existing user records.

## Deployment prerequisites

- Verify the strict structured response against Groq with a non-sensitive authorized smoke test. Review provider data handling and configure account spend limits. [Groq structured outputs](https://console.groq.com/docs/structured-outputs)
- Exercise startup, consent, isolation, updates and deletion against an actual PostgreSQL test database. Verify secure cookies behind Render's HTTPS proxy and check the intended canonical origin.
- Review access controls before exposing the demo. Anonymous clients can acquire new identities and the one-process request limits reset after restart. Add a deployment-level access gate, abuse controls and monitoring appropriate to the audience.
- Define retention, backup recovery and deletion policies for anonymous data, including data orphaned when users clear their cookies.
- Keep one worker and one instance until conversation checkpoints, per-browser mutation coordination and rate limits have shared backing.
