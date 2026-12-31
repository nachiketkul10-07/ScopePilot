# ScopePilot

**From client conversations to confident scope.**

ScopePilot helps freelancers and digital agencies transform ambiguous client requests into evidence-backed requirements, resolved decisions, safe-to-start deliverables, immutable project briefs, and tracked scope versions.

## Architecture

- **Frontend (`frontend/`)**: React 19, TypeScript, Vite, Tailwind CSS, Framer Motion, Lucide React
- **Backend (`backend/`)**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, PostgreSQL 16 (with local SQLite dev fallback via `DATABASE_URL`)
- **Rules Engine (`backend/app/rules/`)**:
  - `span_validator.py`: Strict Unicode code-point verbatim span verification (`text[start:end] == quote`)
  - `decision_engine.py`: Versioned Decision Dependency Engine (`cake_ecommerce_v1`) computing Safe-to-Start, On-Hold, and Conditional deliverables (unverified AI links never block work)
  - `scope_diff.py`: Follow-up message comparator against immutable approved baselines
- **LLM Adapter (`backend/app/llm/adapter.py`)**: Provider-independent adapter (45s timeout, 1 retry) with a transparent deterministic rules extractor (`deterministic-rules-v1`) when no external `LLM_API_KEY` is configured.

## Quick Start (Local)

### 1. Backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
API docs: http://localhost:8000/docs

### 2. Frontend
```powershell
cd frontend
npm run dev
```
Open: http://localhost:5173

### 3. PostgreSQL via Docker Compose (Optional)
```powershell
docker compose up --build
```

## Running Tests
```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests\test_api.py -v
```

## Seeded Judge Demo
The backend automatically seeds the **Hearth & Crumb Bakery** cake-order project on startup:
> "I need a website where customers can order cakes and pay online. Keep it simple, and I want it before the festival season."

Use the floating **Judge Demo Guide** inside `/app/*` to step through:
1. Evidence Review (click findings to highlight verbatim quotes; missing items have no fake quote)
2. Decision Workspace (resolve **D-01: When should customers pay?** to unlock Payment Processing & Order Confirmation)
3. Project Brief (review items marked "To be confirmed" and approve immutable Baseline v1)
4. Scope Comparison (compare `"Please also add home delivery."`, accept it, and create v2)
5. Version History & Audit Log (verify v1 is preserved as superseded)
