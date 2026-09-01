# Enterprise AI Knowledge Assistant

Backend API for an enterprise document knowledge assistant. The application lets users register, upload documents, index them into a RAG pipeline, and chat with an assistant that answers only from the user's indexed documents.

The current codebase is a FastAPI backend located in `backend/`. There is no frontend application in this repository yet.

## What It Does

- User registration, login, JWT access tokens, refresh-token rotation, and logout
- Redis-backed refresh-token session storage, so refresh tokens can be revoked
- Redis-backed fixed-window rate limiting on sensitive routes
- Authenticated document upload, listing, lookup, and deletion
- Background document ingestion after upload
- Text extraction for PDF, DOCX, TXT, Markdown, and CSV files
- Chunking with LangChain recursive text splitting
- Local embeddings through `sentence-transformers/all-MiniLM-L6-v2`
- Persistent Chroma vector store with user/document metadata filters
- Hybrid retrieval using vector search plus BM25 with Reciprocal Rank Fusion
- Optional cross-encoder reranking with `cross-encoder/ms-marco-MiniLM-L-6-v2`
- RAG chat sessions with persisted user/assistant messages and citations
- LLM routing with a primary provider and automatic fallback between Groq and Gemini
- Admin-only platform stats endpoint

## Tech Stack

- Python, FastAPI, Uvicorn
- Pydantic Settings
- SQLAlchemy async ORM
- PostgreSQL with `asyncpg`
- Alembic migrations
- Redis
- LangChain
- ChromaDB
- HuggingFace sentence-transformers
- Groq and Google Gemini via LangChain providers
- Pytest, pytest-asyncio, HTTPX, fakeredis

## Project Structure

```text
backend/
  app/
    api/v1/                 FastAPI route modules
    config/                 Pydantic settings
    core/                   security, Redis, logging, exception handling
    database/               async SQLAlchemy engine/session
    middleware/             Redis rate limiter
    models/                 SQLAlchemy ORM models
    repositories/           database access layer
    schemas/                request/response models
    services/
      auth/                 authentication business logic
      llm/                  Gemini/Groq providers and router
      rag/                  ingestion, loading, splitting, retrieval, prompts, Chroma
    utils/                  upload validation
  alembic/                  database migrations
  tests/                    async API tests
  requirements.txt          Python dependencies
  pytest.ini                pytest configuration
```

## Requirements

- Python 3.11 recommended
- PostgreSQL database
- Redis server
- At least one LLM API key:
  - `GROQ_API_KEY` for Groq
  - `GEMINI_API_KEY` for Gemini

The embedding and reranking models are downloaded on first use by HuggingFace/sentence-transformers, so the first document ingestion or rerank can take longer than normal.

## Environment Variables

Create `backend/.env` with values like this:

```env
APP_NAME="Enterprise AI Knowledge Assistant"
ENVIRONMENT=local
DEBUG=false
API_V1_PREFIX=/api/v1

DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/enterprise_ai_assistant
JWT_SECRET_KEY=change-this-to-a-long-random-secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

CORS_ORIGINS=["http://localhost:5173"]

REDIS_URL=redis://localhost:6379/0

UPLOAD_DIR=./uploads
MAX_UPLOAD_SIZE_MB=20

CHROMA_PERSIST_DIR=./chroma_store
EMBEDDING_MODEL_NAME=sentence-transformers/all-MiniLM-L6-v2

PRIMARY_LLM_PROVIDER=groq
GROQ_API_KEY=your-groq-api-key
GROQ_MODEL=openai/gpt-oss-120b
GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL=gemini-1.5-flash

DEFAULT_CHUNK_SIZE=1000
DEFAULT_CHUNK_OVERLAP=150
DEFAULT_TOP_K=5

HYBRID_SEARCH_ENABLED=true
HYBRID_CANDIDATE_K=20
RRF_K=60
RERANK_ENABLED=true
RERANK_MODEL_NAME=cross-encoder/ms-marco-MiniLM-L-6-v2
```

`DATABASE_URL` and `JWT_SECRET_KEY` are required by `app/config/settings.py`. The app defaults to Groq as the primary LLM provider and Gemini as the fallback. If the primary provider fails, the router automatically tries the other provider.

## Setup

Run these commands from the repository root:

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Apply database migrations from inside `backend/`:

```powershell
alembic upgrade head
```

Start Redis separately, then run the API:

```powershell
uvicorn app.main:app --reload
```

The API will be available at:

- Root: `http://localhost:8000/`
- Swagger docs: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/api/v1/health`

## API Overview

All versioned endpoints are mounted under `/api/v1`.

### Auth

| Method | Endpoint | Auth | Purpose |
| --- | --- | --- | --- |
| `POST` | `/auth/register` | No | Create a user |
| `POST` | `/auth/login` | No | Return access and refresh tokens |
| `POST` | `/auth/refresh` | No | Rotate refresh token and issue a new token pair |
| `POST` | `/auth/logout` | No | Revoke a refresh token |
| `GET` | `/auth/me` | Bearer token | Return the current user |

Register request:

```json
{
  "email": "user@example.com",
  "password": "StrongPass123",
  "full_name": "Example User"
}
```

Login request:

```json
{
  "email": "user@example.com",
  "password": "StrongPass123"
}
```

### Documents

| Method | Endpoint | Auth | Purpose |
| --- | --- | --- | --- |
| `POST` | `/documents/upload` | Bearer token | Upload and schedule ingestion |
| `GET` | `/documents?limit=50&offset=0` | Bearer token | List the current user's documents |
| `GET` | `/documents/{document_id}` | Bearer token | Get one document |
| `DELETE` | `/documents/{document_id}` | Bearer token | Delete document, uploaded file, and Chroma chunks |

Supported upload types:

- `.pdf`
- `.docx`
- `.txt`
- `.md`
- `.csv`

Document statuses:

- `uploaded`
- `processing`
- `indexed`
- `failed`

### Chat

| Method | Endpoint | Auth | Purpose |
| --- | --- | --- | --- |
| `POST` | `/chat` | Bearer token | Send a message, creating a session if needed |
| `GET` | `/chat/history` | Bearer token | List chat sessions |
| `GET` | `/chat/{session_id}` | Bearer token | Get a chat session with messages |
| `DELETE` | `/chat/{session_id}` | Bearer token | Delete a chat session |

Send message request:

```json
{
  "session_id": null,
  "content": "What does the uploaded policy say about data retention?",
  "document_ids": null
}
```

`document_ids` is optional. When omitted, retrieval searches all indexed documents owned by the current user. When provided, retrieval is scoped to those documents.

### Admin

| Method | Endpoint | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/admin/stats` | Admin bearer token | Return platform-wide user, document, message, and document status counts |

Admin access is controlled by the `users.is_admin` database field. There is no API endpoint that promotes a user to admin.

### Health

| Method | Endpoint | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/health` | No | Return API and database status |

## RAG Flow

1. A user uploads a supported file through `/documents/upload`.
2. `DocumentService.upload()` validates the MIME type and size, stores the file under `UPLOAD_DIR`, and creates a `documents` row.
3. The route schedules `DocumentService.run_ingestion_task()` as a FastAPI background task.
4. The ingestion task marks the document as `processing`.
5. `ingestion_service.ingest_document()` loads text, splits it into chunks, embeds it, and stores it in Chroma.
6. Chroma metadata includes `user_id`, `document_id`, `filename`, `chunk_index`, and page number when available.
7. The document is marked `indexed` with its chunk count, or `failed` if ingestion raises.
8. Chat retrieval searches only chunks owned by the requesting user.
9. Hybrid search combines vector candidates with BM25 candidates using Reciprocal Rank Fusion.
10. If enabled, reranking scores candidate chunks with a cross-encoder and keeps the final top K.
11. The LLM receives a system prompt containing only retrieved context.
12. Assistant messages are saved with citations for the chunks used.

If retrieval finds no relevant context, the app skips the LLM call and returns a fixed "no relevant information" response.

## Rate Limits

The app uses `RateLimiter` as a FastAPI dependency. Limits are IP scoped and route scoped by default.

Current route limits:

- `POST /auth/register`: 10 requests per 60 seconds
- `POST /auth/login`: 5 requests per 60 seconds
- `POST /auth/refresh`: 10 requests per 60 seconds
- `POST /documents/upload`: 10 requests per 60 seconds
- `POST /chat`: 20 requests per 60 seconds

## Database Models

- `User`
  - email, hashed password, full name, active flag, admin flag
- `Document`
  - owner, original/stored filename, file path, MIME type, file size, status, chunk count, metadata
- `ChatSession`
  - owner, title, timestamps
- `Message`
  - session, role, content, optional citations

Repository classes scope user-owned resources by `user_id`, so guessing another user's document or chat session UUID does not bypass access control.

## Testing

Tests live in `backend/tests`.

Run tests from inside `backend/`:

```powershell
pytest
```

The test suite uses:

- A real PostgreSQL test database through `TEST_DATABASE_URL`
- `fakeredis` for Redis-dependent behavior
- HTTPX `ASGITransport` for async API calls

Optional test environment variable:

```env
TEST_DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/enterprise_ai_assistant_test
```

Covered areas include auth lifecycle, refresh-token rotation, logout revocation, document upload/background ingestion plumbing, Redis rate limiting, and admin authorization.

## Generated Runtime Data

These directories are created at runtime and are ignored by git:

- `backend/uploads/`
- `backend/chroma_store/`
- `backend/.pytest_cache/`
- `backend/venv/`

## Notes

- Run Alembic commands from `backend/`, because `alembic.ini` and the `app` package are located there.
- The app reads `.env` from the current working directory, so start Uvicorn from `backend/`.
- Access tokens are stateless and remain valid until they expire. Logout revokes the refresh token session, not already issued access tokens.
- Chroma uses one persistent collection named `documents`; user isolation is enforced through metadata filters.
- The current repository contains backend code only. A frontend can call this API using the configured `CORS_ORIGINS`.
