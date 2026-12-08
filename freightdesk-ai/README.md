# FreightDesk AI

Natural language ERP query assistant for freight forwarding professionals.

## Quick Start

### Prerequisites
- Python 3.11+
- Node.js 18+
- A Gemini API key (free tier) or another LLM provider

---

### Backend

```powershell
cd backend

# Create virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -e ".[dev]"

# Configure environment
copy .env.example .env
# Edit .env — set GEMINI_API_KEY at minimum

# Run tests
pytest tests/ -v

# Start the server (development)
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at `http://localhost:8000`.
Interactive docs: `http://localhost:8000/docs`

---

### Frontend

```powershell
cd frontend

# Install dependencies
npm install

# Configure environment
copy .env.example .env.local
# Edit .env.local if your backend runs on a different port

# Start development server
npm run dev
```

The UI will be available at `http://localhost:5173`.

---

### Database Connection

By default `DB_ENABLED=false` and the system runs in demo mode (no DB required).

To connect a database:
1. Get **explicitly approved** development database credentials from the owner
2. Set in `backend/.env`:
   ```
   DB_ENABLED=true
   DB_SERVER=your-server
   DB_DATABASE=your-database
   DB_USERNAME=your-read-only-user
   DB_PASSWORD=your-password
   ```
3. Confirm the credentials are **read-only** before connecting

**Never connect to a production database directly.**

---

## Architecture

```
frontend (React + Vite)
    │  HTTP/JSON
    ▼
backend (FastAPI)
    ├── /health                    — System health check
    ├── POST /api/chat/session     — Create conversation session
    ├── POST /api/chat/message     — Send message, receive answer
    └── DELETE /api/chat/session   — End session

backend internals:
    ChatAPI → QueryPlanner (LLM) → QueryCompiler → SQLGateway → DB
                                      ↕
                              SemanticRegistry (YAML entities)
                                      ↕
                              ViewAllowlist (approved views only)
```

## Key Files

| File | Purpose |
|------|---------|
| `backend/app/core/config.py` | All configuration, validated at startup |
| `backend/app/database/allowlist.py` | Approved views — add new views here |
| `backend/app/semantic/entities/*.yaml` | Entity definitions — add new entities here |
| `backend/app/query/planner.py` | LLM → structured query plan |
| `backend/app/query/compiler.py` | Plan → safe parameterized SQL |
| `backend/app/database/gateway.py` | SQL safety validation + execution |
| `frontend/src/hooks/useChat.ts` | Frontend chat state management |

## Security Notes

- The backend is the only system that can execute database queries
- The LLM never writes SQL or decides permissions
- All queries run against approved views only — raw tables are never exposed
- UserCountry is always injected from the session, never from the LLM
- Financial formulas marked CANDIDATE require business owner approval before trusting results
- Never commit `.env` files to source control

## Current Status

| Component | Status |
|-----------|--------|
| Backend API | ✅ Working |
| Frontend UI | ✅ Working |
| Semantic registry (3 entities) | ✅ Working |
| View allowlist (11 views) | ✅ Working |
| SQL safety validation | ✅ 26/26 tests passing |
| DB connection | 🔄 Ready — awaiting approved credentials |
| LLM integration | 🔄 Ready — awaiting GEMINI_API_KEY |

## Next Steps

1. Add `GEMINI_API_KEY` to `backend/.env` to enable AI features
2. Add approved development database credentials when available
3. Add remaining entity definitions (Container, Party, PurchaseBill)
4. Validate financial formulas with business owner
5. Test with real queries against the ERP data
