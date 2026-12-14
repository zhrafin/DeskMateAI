# Memory architecture

## Conversation context

A LangGraph `InMemorySaver` keeps one turn's checkpoint set per active browser. A completed turn starts a fresh checkpoint thread and discards the preceding set. The new checkpoint carries up to six preceding message pairs by default. `CONTEXT_TURNS` accepts 1–12. The app caps active sessions at 128. Idle entries expire after 30 minutes and are swept every 30 seconds. New Chat rotates the logical conversation ID and clears checkpoints while preserving persistent consent and facts.

## Persistent records

| Table | Fields and constraints |
| --- | --- |
| `memory_settings` | Browser `user_id` primary key and `enabled` flag. Missing settings mean consent is off. |
| `memories` | `id`, indexed `user_id`, `category`, `memory_key`, `memory_value`, and UTC `created_at` and `updated_at`. Unique per browser, category and key. |

The app generates a random browser identity and signs it with `SESSION_SECRET` in a one-year HttpOnly, SameSite=Lax cookie. Hosted mode requires HTTPS and uses a Secure, host-only cookie. Writes require a custom same-origin request header, with browser Origin and Fetch Metadata checks where supplied. Every query that returns or changes a fact is scoped to the signed identity. Clearing the cookie, changing the hostname or rotating the secret may remove access to existing records. There is no account recovery.

SQLAlchemy initializes the schema with repeatable `create_all`. The local default is `sqlite:///./data/deskmate.db`. For hosted use, set a PostgreSQL `DATABASE_URL`; `postgres://` and `postgresql://` are normalized to Psycopg. Add schema migrations before evolving the deployed database.

## Consent and lifecycle

1. Enable memory in the panel. Chat can propose up to two operations alongside a reply.
2. For a disclosure such as “My name is Sam”, the service verifies the current message, category, normalized key, eligible value and consent. It records the actual result after the transaction commits. Repeating the same fact deduplicates it.
3. In a new chat, retrieval ranks at most four saved facts using category, lexical overlap and recency. Unicode letters and combining marks support Bangla token matching. Retrieved facts are included as untrusted data.
4. Use Edit to replace a fact, or use a recognized explicit correction such as “Update my preferred language to Bangla”. Each of the eight categories holds one current fact of up to 180 characters. Ambiguous chat changes require an explicit action in the panel.
5. Disable memory to stop recall and chat writes while retaining records. The panel still supports viewing and deletion. Use Delete or Clear All to erase records while keeping the consent setting. A recognized request such as “Forget my previous project” can also delete that category when memory is enabled.

Changes that can leave stale checkpoint data clear the conversation. Same-browser mutations and model turns are serialized within the worker. A competing mutation receives a retryable conflict before it changes persistent state. This prevents a turn from committing after a successful delete or opt-out. Use one worker and one instance.

The app stores typed facts, with conservative application checks for sensitive data and ambiguous text. Those checks cannot recognize every sensitive free-text disclosure. Do not enter secrets or sensitive information. The cloud provider receives chat text, recent conversation context and selected memories when enabled. Database deletion applies to app records. Provider-side retention depends on the Groq account and policies.
