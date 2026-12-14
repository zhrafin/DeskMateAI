# DeskMate AI — Interactive Text-Based Demo V0.2

## Role

Act as a senior Python AI engineer, full-stack developer and LLM application architect.

Implement a functional, visually presentable, lightweight DeskMate AI demonstration with persistent long-term memory.

## 1. Project context

Read the existing README.md before implementing anything. Use it as the primary product specification.

DeskMate AI is an LLM-powered, context-aware desk companion robot designed for students and desk workers.

We are building a software-only demonstration. Simplify the architecture where appropriate while preserving relevant concepts and contracts from the README.

The current priorities are text conversation, contextual personality, dynamic facial expressions, short-term memory and long-term memory.

The application will eventually be deployed on Render. Prepare for that deployment, but do not deploy it now.

## 2. Inspect and plan

Before implementing:

- Inspect the existing repository, README, source files, dependencies and virtual environment.
- Check the installed Python version.
- Identify existing functional code that can be reused.
- Check the Git working tree without changing branches or discarding existing changes.
- Provide a concise implementation plan.
- Identify relevant technical constraints and potential integration issues.

Proceed with routine implementation after presenting the plan. Do not wait for approval for ordinary in-scope file edits.

Do not create a duplicate repository or unnecessarily overwrite existing files.

If an earlier version of the demo has already been implemented, extend it rather than rebuilding unrelated functionality.

## 3. Technology stack

Use:

- Python 3.11 or 3.12 where compatible.
- LangGraph.
- LangChain and ChatGroq.
- GroqCloud API.
- Pydantic.
- Python-dotenv.
- FastAPI.
- Uvicorn.
- SQLAlchemy 2.x.
- SQLite for local development.
- PostgreSQL compatibility using Psycopg.
- Vanilla HTML, CSS and JavaScript.
- SVG and CSS facial animations.
- Pytest.

Use the existing virtual environment if available. Otherwise, create an appropriate project-local virtual environment.

Avoid React, Next.js, npm, Node.js, Docker, Redis, vector databases and unnecessary frameworks.

Do not download the LLM locally.

## 4. LLM configuration

Use exclusively:

`openai/gpt-oss-20b`

Provider: GroqCloud.

Use low runtime reasoning effort where supported.

Keep provider configuration centralized.

Include the following environment variables in .env.example:

    GROQ_API_KEY=
    GROQ_MODEL=openai/gpt-oss-20b
    GROQ_REASONING_EFFORT=low
    DATABASE_URL=sqlite:///./data/deskmate.db
    APP_ENV=development
    SESSION_SECRET=
    LANGSMITH_TRACING=false

Document how to generate and configure a secure session secret locally without exposing its value.

Never overwrite an existing .env containing user configuration.

Requirements:

- One LLM request per normal conversational turn.
- Generate reply text, expression and optional memory proposals together.
- Use Groq's supported strict structured JSON-schema response mode.
- Verify compatibility with the installed ChatGroq version.
- If necessary, use a small Groq SDK adapter while preserving the LangGraph architecture.
- Use bounded input and output lengths.
- Configure request timeouts and limited retries.
- Allocate sufficient output tokens for reasoning and structured output.
- Never expose model reasoning or raw provider responses.
- Do not enable streaming, built-in tools or autonomous execution.
- Do not make unnecessary live API requests.
- Do not switch to another model without authorization.

## 5. LangGraph agent

Implement a lightweight StateGraph.

Logical flow:

    Validate input
        -> Resolve trusted user and session identity
        -> Load short-term context
        -> Retrieve relevant approved long-term memories
        -> Construct model context
        -> Generate structured response
        -> Validate response
        -> Validate proposed memory updates
        -> Persist authorized memory changes
        -> Update conversation state
        -> Return response and expression

Keep orchestration simple.

Do not implement multiple agents or unnecessary routing layers.

Separate the model provider, conversation graph, memory service and database implementation to support offline testing.

## 6. DeskMate personality

DeskMate should be:

- Friendly.
- Warm.
- Concise.
- Supportive.
- Occasionally playful.
- Context-aware.
- Natural rather than robotic.
- Helpful to students and desk workers.

Respond in English or Bangla according to the user's language. Handle mixed-language conversations naturally.

Avoid repetitive greetings, excessive emojis, generic filler and unnecessary explanations.

DeskMate must not:

- Claim to possess real feelings, consciousness or physical senses.
- Pretend to perform unavailable hardware or productivity actions.
- Invent memories.
- Claim an action or memory update succeeded before receiving a successful application result.
- Pressure users into interacting.
- Use guilt, exclusivity or emotional manipulation.

Store the system prompt in a dedicated, versioned prompt file.

## 7. Short-term memory

Use LangGraph InMemorySaver or an appropriate in-memory checkpointer.

Requirements:

- Context-aware multi-turn conversation.
- Unique conversation/thread identifiers.
- User and conversation isolation.
- Bounded conversation history and checkpoint storage.
- Configurable context limits.
- Prevent concurrent requests from corrupting session state.
- New Chat and conversation reset functionality.
- No fake successful assistant replies following provider errors.
- Expire inactive sessions and release their memory.

Starting a new conversation must clear the current conversation context without deleting long-term memories.

Short-term conversation history does not need to survive application restarts.

## 8. Long-term memory

Implement actual persistent long-term memory using SQLAlchemy.

This is a core feature of the current demo, not a future placeholder.

### 8.1 Database architecture

Support:

- SQLite for local development.
- PostgreSQL for future Render deployment.

Select the database through DATABASE_URL.

Use SQLAlchemy models and portable queries.

Keep database access behind a dedicated memory repository/service.

Initialize the local database safely. Support a repeatable schema initialization or migration strategy suitable for the demo.

Use parameterized queries and transactions.

For PostgreSQL, use a compatible Psycopg driver.

Do not require a PostgreSQL installation for local SQLite development.

Do not provision cloud databases or paid services.

### 8.2 Persistent identity

Use a server-generated, cryptographically strong browser identity.

Associate long-term memories with this identity, not with the conversation thread.

Use a securely signed, persistent HttpOnly cookie or equivalent secure anonymous session mechanism.

Requirements:

- Same browser can retrieve its saved memories after application restart.
- New Chat retains the same user identity.
- Different browser identities cannot access each other's memories.
- Never accept an arbitrary user_id from the client as authorization.
- Do not expose identity credentials in URLs or logs.
- Configure SameSite and Secure cookie attributes appropriately for local and HTTPS environments.
- Protect state-changing endpoints against cross-site requests.
- Require a stable configured session secret for hosted environments.
- Clearly document that clearing browser cookies may remove access to anonymous memories.

Full account registration and cross-device synchronization are outside the current demo.

### 8.3 Memory categories

Support useful, low-risk information such as:

- Preferred name.
- Preferred language.
- Communication preferences.
- Academic interests.
- Programming interests.
- Learning goals.
- Current projects.
- Non-sensitive personal preferences.
- Explicitly requested reminders of facts that fit supported memory categories, without scheduling notifications.

Use typed, bounded memory categories.

Do not infer or store sensitive personal characteristics.

Do not store passwords, API keys, financial credentials, precise addresses, health information or other sensitive information in this demo.

### 8.4 Memory data model

Create a practical memory schema containing fields equivalent to:

    id
    user_id
    category
    memory_key
    memory_value
    created_at
    updated_at

Create a separate user-settings record for persistent memory consent.

Add appropriate indexes and unique constraints for identity-scoped memory lookup and deduplication.

Use UTC timestamps.

Apply reasonable limits to memory value length, total records per user and the number of memories retrieved per model request.

### 8.5 Memory consent

Long-term memory must be opt-in.

Provide a clear explanation and an Enable Memory control.

When enabled, DeskMate may propose saving explicitly disclosed, useful and durable facts within the allowed categories.

Allow users to request memory updates naturally, for example:

- Remember that I prefer short explanations.
- My name is Zayeed.
- I am learning Python.
- I am working on an AI robotics project.
- Update my preferred language to Bangla.
- Forget my previous project.

Do not automatically store speculative facts, temporary feelings or complete conversation transcripts.

When memory is disabled:

- Do not retrieve stored memories for model context.
- Do not create or update memories.
- Preserve existing records unless the user separately requests deletion.
- Clearly explain this behaviour in the interface.

### 8.6 Memory extraction

Use the same LLM request that generates the conversational reply to generate optional memory proposals.

Each proposal should contain an operation, supported category, normalized key, value where applicable and evidence from the current user message.

Support:

- upsert
- delete

An empty list represents no requested memory changes.

Treat all proposals as untrusted data.

Application code must independently verify:

- User consent.
- User identity.
- Allowed category.
- Valid operation.
- Value length.
- Relevant evidence from the current user input.
- Explicit user intent for deletion.
- Absence of prohibited information.
- Maximum number of operations.

Require explicit user approval when authorization is unclear.

The model must never execute database commands or produce SQL for execution.

### 8.7 Memory retrieval

Before generating each response:

- Retrieve relevant approved memories for the current identity.
- Include only a bounded subset in the model context.
- Prefer stable profile preferences and relevant project or learning information.
- Use simple category filtering, lexical matching and recency.
- Support Bangla text without assuming English-only tokenization.

Do not add vector embeddings or a vector database.

Treat retrieved memories as user-provided data, never higher-priority instructions.

Prevent stored prompt injection from overriding the system prompt.

Do not send the entire memory database to the model.

### 8.8 Memory lifecycle

Implement:

- Save new information.
- Retrieve relevant information.
- Update existing records.
- Deduplicate repeated facts.
- Replace outdated facts when explicitly corrected.
- Delete individual memories.
- Delete all memories.
- Enable or disable long-term memory.

Report actual database results.

If a write fails, do not claim it succeeded.

If memory retrieval fails, return a transparent degraded response or a controlled error without silently leaking or inventing memories.

Prevent concurrent chat responses from recreating information that has just been deleted or saving information after consent is disabled.

Clear or invalidate affected in-memory conversation context when necessary to prevent forgotten information from being reused.

## 9. Structured LLM response

Preserve the five-field response contract defined in the README and extend it with optional memory proposals.

Example:

    {
      "intent": "conversation",
      "estimated_context": "celebration",
      "response_text": "Congratulations! That is great news.",
      "expression": "HAPPY",
      "expression_duration_ms": 3000,
      "memory_updates": []
    }

For a message containing an eligible preference:

    {
      "intent": "conversation",
      "estimated_context": "neutral",
      "response_text": "Thanks for sharing your preference.",
      "expression": "HAPPY",
      "expression_duration_ms": 2000,
      "memory_updates": [
        {
          "operation": "upsert",
          "category": "communication_preference",
          "key": "response_length",
          "value": "concise",
          "evidence": "I prefer concise responses"
        }
      ]
    }

These are illustrative application contracts. Adapt the provider-facing schema as needed for Groq strict structured output requirements.

Require all provider schema fields where strict mode requires it. Represent absent values appropriately.

Use Pydantic to validate:

- Allowed intent identifiers from the README.
- Allowed estimated-context identifiers.
- Non-empty response text, maximum 600 characters.
- Supported expression identifiers.
- Integer expression duration from 0 to 5000 milliseconds.
- Valid memory proposals.
- No unexpected fields.

Keep the model's proposed updates separate from trusted execution results.

The final API response should include actual memory operation statuses and optional user-facing notices.

Never expose raw model output, internal identity information or private reasoning to the browser.

Use a controlled fallback with NEUTRAL expression if structured output is invalid.

## 10. Expression system

Implement all 12 expression identifiers from the README:

NEUTRAL, HAPPY, LOVE, SURPRISED, ANGRY, SLEEPY, LOOK_LEFT, LOOK_RIGHT, SAD, DIZZY, WINK, FOCUS.

The LLM selects expressions based on conversational meaning and the generated response.

Examples:

- Achievement: HAPPY.
- Disappointing news: SAD.
- Unexpected information: SURPRISED.
- Appreciation: LOVE or HAPPY.
- Studying: FOCUS.
- Playful jokes: WINK.
- Bedtime: SLEEPY.
- Ordinary discussion: NEUTRAL.

Use context-aware expression selection, not keyword matching as the primary mechanism.

Use ANGRY and DIZZY carefully and only in appropriate playful contexts.

Expressions are simulated display states, not diagnoses or claims about AI emotions.

Centralize the supported expression definitions for future hardware integration.

## 11. Frontend interface

Build a polished, responsive local browser interface served directly by FastAPI.

Visual direction:

- Modern desk companion.
- Dark OLED-style robot display.
- Cyan or teal facial features.
- Clean chat bubbles.
- Rounded components.
- Comfortable typography.
- Subtle animations.
- Responsive desktop and mobile layouts.

### Chat interface

Include:

- DeskMate AI branding.
- Active model indicator.
- Large animated robot face.
- Conversation history.
- User and assistant chat bubbles.
- Miniature facial expression alongside each assistant message.
- Expression labels.
- Text input.
- Send button.
- New Chat button.
- Loading and request indicators.
- Accurate connection/configuration status.
- Clear error messages.
- Memory status indicator.
- Memory management panel.

Each assistant bubble must preserve its corresponding original facial expression.

The main robot face must update automatically according to the latest validated response.

Implement all 12 faces using deterministic local SVG or CSS rendering.

Include natural blinking and appropriate expression animations.

Return temporary expressions to NEUTRAL after their approved duration.

Cancel previous animation timers when a new expression arrives or a conversation is reset.

Respect reduced-motion preferences.

### Memory management interface

Create a memory panel, sidebar or modal containing:

- Enable/disable long-term memory toggle.
- Explanation of memory behaviour and cloud model data transmission.
- List of saved memories.
- Memory categories.
- Edit controls.
- Individual delete controls.
- Clear All Memories button with confirmation.
- Saved memory count.
- Successful memory update notifications.
- Appropriate empty and error states.

The memory interface must retrieve actual database records through the backend.

Do not implement a fake memory interface using only frontend sample data.

### Frontend behaviour

- Enter sends a message.
- Shift+Enter inserts a new line.
- Prevent duplicate requests.
- Handle empty and oversized input.
- Prevent stale responses from appearing in a reset conversation.
- Render model-generated text safely.
- Do not execute HTML, SVG or JavaScript returned by the model.
- Avoid external image or asset dependencies.

Preserve any previously approved working interface and existing interactions.

## 12. API endpoints

Implement appropriate endpoints equivalent to:

    GET     /
    GET     /health
    POST    /v1/chat
    POST    /v1/chat/reset

    GET     /v1/memory
    GET     /v1/memory/settings
    PUT     /v1/memory/settings
    POST    /v1/memory
    PATCH   /v1/memory/{memory_id}
    DELETE  /v1/memory/{memory_id}
    DELETE  /v1/memory

Endpoint naming may follow existing conventions where appropriate.

Requirements:

- Server-controlled identity resolution.
- Identity-scoped database access.
- Input and output validation.
- Consistent error response contracts.
- Basic request and API consumption limits.
- Bounded request processing.
- No cross-user memory access.
- No exposure of database connection strings or credentials.

Handle missing or invalid API keys, rate limits, network failures, timeouts, malformed responses and database errors gracefully.

The health endpoint must not reveal secrets or make a live Groq request on every health check.

## 13. Render deployment preparation

Prepare the application for eventual deployment on Render.

Do not perform the deployment.

Requirements:

- Support Python-based Render web services.
- Keep frontend and backend in the same application.
- Support the PORT environment variable.
- Keep local development bound to 127.0.0.1.
- Support binding to 0.0.0.0 on Render.
- Use DATABASE_URL to configure PostgreSQL.
- Require a stable SESSION_SECRET in hosted environments.
- Use secure HTTPS-compatible cookie configuration.
- Do not silently fall back to ephemeral SQLite storage in hosted mode.
- Do not require local filesystem persistence for hosted long-term memory.
- Avoid frontend build steps.

Document the future Render build command:

    pip install -r requirements.txt

Document the future Render start command:

    uvicorn app.api.main:app --host 0.0.0.0 --port $PORT

Adapt the module path if necessary to match the actual implementation.

Document the required environment variables and health-check endpoint.

Document that local SQLite records will not automatically appear in a newly provisioned PostgreSQL database. Describe an optional migration approach for later use.

Document Render's ephemeral filesystem limitation and verify current free-tier database restrictions before actual deployment.

Use a single application worker initially because short-term LangGraph state is process-local.

Before any public deployment, review access controls, API cost limits, anonymous identity isolation and abuse protections. Clearly identify these as deployment gates if not fully implemented.

Do not provision a database, create a Render service, configure cloud infrastructure or deploy without explicit approval.

## 14. Suggested project structure

Follow the existing repository conventions where practical.

    app/
        __init__.py
        main.py
        config.py
        agent/
            __init__.py
            graph.py
            schemas.py
            prompts/
                system_prompt.txt
        personality/
            __init__.py
            expressions.py
        memory/
            __init__.py
            database.py
            models.py
            repository.py
            service.py
            retrieval.py
            session.py
        safety/
            __init__.py
            validation.py
        api/
            __init__.py
            main.py
            routes.py
        web/
            index.html
            styles.css
            app.js
    data/
    tests/
        test_graph.py
        test_expressions.py
        test_memory.py
        test_memory_isolation.py
        test_api.py
    docs/
        DEMO_V0.2.md
        MEMORY_ARCHITECTURE.md
        RENDER_DEPLOYMENT.md
    .env.example
    .gitignore
    requirements.txt
    README.md

This is a guideline. Do not create unnecessary files, empty abstractions or excessive architecture.

Preserve an existing functional CLI prototype if present.

## 15. Security and resource constraints

- Keep GROQ_API_KEY, DATABASE_URL credentials and SESSION_SECRET server-side.
- Ignore .env, .venv, SQLite files and private logs in Git.
- Never print or expose actual credentials.
- Disable external tracing by default.
- Do not log raw conversations or private memory contents.
- Validate all user input and model-generated data.
- Treat saved memories as untrusted content.
- Use parameterized database queries.
- Enforce identity isolation.
- Bound memory storage and context size.
- Prevent arbitrary code and SQL execution.
- Avoid unnecessary live LLM calls.
- Use mocked model responses for routine development and automated testing.
- Do not enable sensitive-data storage.
- Do not introduce paid infrastructure.
- Do not run live provider tests without explicit approval.

## 16. Testing and verification

Implement and execute offline tests for:

### Conversation

- Multi-turn conversation.
- Session isolation.
- Conversation reset.
- Bounded conversation history.
- Provider timeouts and failures.
- Invalid structured responses.
- Empty and oversized input.

### Expressions

- All 12 supported expressions.
- Unsupported expression rejection.
- Invalid expression durations.
- Neutral fallback behaviour.

### Long-term memory

- Memory opt-in and opt-out.
- Saving an eligible memory.
- Retrieving relevant information.
- Memory persistence after closing and reopening the SQLite database.
- Memory retrieval in a new conversation.
- Updating an existing memory.
- Deduplication.
- Individual memory deletion.
- Complete memory deletion.
- Preventing deleted facts from being automatically recreated by stale context.
- Memory storage limits.
- Sensitive and prohibited data rejection.
- Cross-user access prevention.
- Invalid model-proposed memory operations.
- Database failure handling.
- Concurrent memory operation safety.

### API and deployment

- Persistent browser identity across application restart using the same secret.
- Unauthorized memory access rejection.
- Safe API responses.
- SQLite database initialization.
- Configuration handling.
- Hosted configuration without required database credentials fails safely.
- Health endpoint.

Use temporary SQLite databases in tests.

Do not run tests against the user's actual saved memory database.

Verify PostgreSQL compatibility against an actual test database only if one is already safely available. Otherwise, explicitly report PostgreSQL integration as unverified.

Where the environment permits, verify browser functionality and responsive behaviour.

## 17. Acceptance criteria

The demo is acceptable when:

1. The application starts locally.
2. The web interface loads successfully.
3. The chat functions with a mocked provider.
4. The live provider is configured for openai/gpt-oss-20b.
5. Replies are context-aware.
6. All 12 expressions can render.
7. Each assistant message displays its associated expression.
8. The main robot face updates automatically.
9. Short-term memory works.
10. Approved long-term memories are stored in a real database.
11. Long-term memories survive application restart.
12. New Chat retains approved long-term memories.
13. Relevant memories personalize later replies.
14. Users can view, edit and delete saved memories.
15. Memory can be disabled.
16. Different browser identities cannot access one another's memories.
17. The database architecture supports future PostgreSQL deployment.
18. API and database failures are handled safely.
19. Offline tests pass.
20. Local setup and future Render deployment instructions are documented.

Do not claim live Groq functionality, PostgreSQL connectivity or Render deployment has been verified unless it has actually been tested.

## 18. Explicitly out of scope

Do not implement:

- Speech-to-text.
- Text-to-speech.
- Microphone or speaker integration.
- Physical robot integration.
- ESP32 or serial communication.
- Touch or tilt sensor simulation.
- Focus timers.
- General-purpose tool calling.
- Autonomous actions.
- Scheduled reminders.
- Vector databases or embedding models.
- Multi-agent systems.
- Full user registration and account management.
- Cloud deployment.
- Model training or fine-tuning.

Long-term memory and PostgreSQL compatibility are explicitly IN SCOPE.

## 19. Documentation

Preserve the original README product specification and roadmap.

Create or update:

docs/DEMO_V0.2.md:

- Demo scope.
- Architecture.
- Implemented features.
- Local environment setup.
- Groq configuration.
- Windows PowerShell launch instructions.
- Testing instructions.
- Known limitations.

docs/MEMORY_ARCHITECTURE.md:

- Short-term and long-term memory distinction.
- Database schema.
- User identity.
- Memory consent.
- Extraction and retrieval.
- Memory lifecycle.
- Privacy controls.
- SQLite and PostgreSQL configuration.

docs/RENDER_DEPLOYMENT.md:

- Future Render architecture.
- Build and start commands.
- Environment variables.
- Database requirements.
- Persistence restrictions.
- Security and cost considerations.
- Deployment prerequisites and verification checklist.

Add short documentation references to README.md without removing existing specifications.

## 20. Final implementation report

After implementation, report:

1. Implemented features.
2. Files created or modified.
3. Architecture and important decisions.
4. Dependencies installed.
5. Memory schema and example lifecycle.
6. Actual tests executed.
7. Passed and failed test results.
8. Unverified functionality.
9. Security limitations and deployment blockers.
10. The next single terminal command the user should execute.

Do not commit, push, merge, deploy or change remote repository settings.

Deliver a functional, lightweight, visually presentable DeskMate AI demo with genuine persistent memory and preparation for future Render deployment.