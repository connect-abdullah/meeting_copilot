# Meeting Copilot

Automatically turn **Google Meet** meetings into structured meeting intelligence (summary, key points, decisions, action items, open questions).

Pipeline:

```text
Google Meet → Workspace Events (transcript.fileGenerated)
  → Pub/Sub push → FastAPI webhook → Celery ingest (Meet API)
  → Celery AI (OpenAI) → PostgreSQL → Next.js dashboard
```

## Prerequisites

- Docker + Docker Compose
- Node.js 20+ (optional, for native frontend)
- Python 3.11+ (optional, for native backend)
- Google Cloud project with billing
- **Google Workspace account** with Google Meet (consumer Gmail alone is not enough for Meet REST / Workspace Events)
- OpenAI API key
- Public HTTPS tunnel for local Pub/Sub push (ngrok, Cloudflare Tunnel, etc.)

## Quick start (Docker Compose — full stack)

```bash
cp .env.example .env
# Fill Google + OpenAI secrets (and keep TOKEN_ENCRYPTION_KEY / SESSION_SECRET set)

docker compose up --build -d
```

Services:

| Service | URL |
|---------|-----|
| Frontend | http://localhost:3000 |
| API | http://localhost:8000 |
| Postgres | localhost:5432 |
| Redis | localhost:6379 |

API health: `curl http://localhost:8000/api/health`

Stop:

```bash
docker compose down
```

## Environment variables

Copy `.env.example` → `.env`. Never commit `.env` or service-account JSON.

| Variable | Meaning |
|----------|---------|
| `PUBLIC_BASE_URL` | Public HTTPS base Google Pub/Sub can reach (tunnel URL in local dev) |
| `FRONTEND_URL` | Browser origin (e.g. `http://localhost:3000`) |
| `INTERNAL_API_URL` | Server-side API base for Next proxy (`http://api:8000` in Compose) |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | OAuth web client |
| `GOOGLE_REDIRECT_URI` | Must be `http://localhost:3000/api/auth/google/callback` for local Compose (proxied) |
| `GOOGLE_PROJECT_ID` | GCP project id |
| `GOOGLE_PUBSUB_TOPIC` | Pub/Sub topic name |
| `GOOGLE_PUBSUB_SUBSCRIPTION` | Push subscription name |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path to SA JSON inside container (`/secrets/gcp-sa.json`) |
| `TOKEN_ENCRYPTION_KEY` | Fernet key for encrypting Google tokens at rest |
| `SESSION_SECRET` | JWT signing secret for app session cookie |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | AI processing |
| `DATABASE_URL` / `REDIS_URL` / `CELERY_*` | Infra (Compose overrides hostnames) |

Generate a Fernet key:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## Google Cloud setup

1. Create a Google Cloud project and enable billing.
2. Enable APIs:
   - Google Meet REST API
   - Google Workspace Events API
   - People API
   - Cloud Pub/Sub API
3. Configure the OAuth consent screen (Internal for Workspace testing).
4. Create an **OAuth 2.0 Web client**:
   - Authorized redirect URI: `http://localhost:3000/api/auth/google/callback`
   - Put client id/secret in `.env`
5. Create a Pub/Sub **topic** (name = `GOOGLE_PUBSUB_TOPIC`).
6. Grant the Workspace Events service agent permission to publish:
   - Principal similar to: `service-{PROJECT_NUMBER}@gcp-sa-workspaceevents.iam.gserviceaccount.com`
   - Role: `Pub/Sub Publisher` on the topic  
   (See [Create a Google Workspace subscription](https://developers.google.com/workspace/events/guides/create-subscription).)
7. Start a public HTTPS tunnel to the API port:

```bash
# example
ngrok http 8000
```

Set `PUBLIC_BASE_URL` to the tunnel HTTPS origin (no trailing slash).

8. Create a Pub/Sub **push** subscription:
   - Endpoint: `{PUBLIC_BASE_URL}/api/webhooks/google/pubsub`
   - Enable authentication (OIDC) with audience = that same push URL when possible
9. Place an optional service-account JSON under `./secrets/gcp-sa.json` if you need GCP admin tooling from the container (Meet/Events calls use **user OAuth**, not the SA).

### Scopes requested

- `openid` `email` `profile`
- `https://www.googleapis.com/auth/meetings.space.readonly`
- `https://www.googleapis.com/auth/userinfo.profile`

### Subscription model

After Connect Google, the backend creates a **user-level** Workspace Events subscription:

- Target: `//cloudidentity.googleapis.com/users/{peopleId}`
- Events include `google.workspace.meet.transcript.v2.fileGenerated`
- Delivery: your Pub/Sub topic
- TTL: max (~7 days without resource payload); Celery Beat renews subscriptions

**Note:** User subscriptions receive events for meeting spaces the user **owns** (typically calendar organizer). Invitees may only see a subset of events per Google’s docs.

## End-to-end test

1. `docker compose up --build -d`
2. Open http://localhost:3000 → **Connect Google** → approve scopes
3. Confirm `/api/auth/me` shows `google_connected: true` and a subscription status
4. Start a real Google Meet (as the connected user / organizer), enable **transcription**, talk for a minute, end the meeting
5. Wait for Google to generate the transcript and emit `google.workspace.meet.transcript.v2.fileGenerated`
6. Watch API logs for `Pub/Sub event received` and worker logs for ingestion + AI
7. Refresh the dashboard — meeting appears with summary, decisions, action items, transcript

No manual transcript upload is required.

## Native development (optional)

```bash
docker compose up -d postgres redis

# backend
cd backend
poetry install
poetry run alembic upgrade head
poetry run uvicorn app.main:app --reload --port 8000

# worker + beat (separate terminals)
poetry run celery -A app.workers.celery_app.celery_app worker -l INFO
poetry run celery -A app.workers.celery_app.celery_app beat -l INFO

# frontend
cd frontend
npm install
INTERNAL_API_URL=http://localhost:8000 npm run dev
```

## Tests

```bash
cd backend
poetry install
poetry run pytest
```

Google and OpenAI are mocked / not called in unit tests.

## Security notes

- Google refresh tokens are encrypted at rest (`TOKEN_ENCRYPTION_KEY`)
- App session is an HttpOnly cookie; Google tokens never go to the browser
- Pub/Sub push validates OIDC in non-development environments
- Meeting endpoints are scoped to the authenticated user

## Project layout

```text
frontend/   Next.js App Router + BFF proxy
backend/    FastAPI + Celery + Alembic
docker-compose.yml
.env.example
```
