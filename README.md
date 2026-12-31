# ScopePilot

**From client conversations to confident scope.**

ScopePilot helps freelancers and digital agencies transform ambiguous client requests into evidence-backed requirements, resolved decisions, safe-to-start deliverables, immutable project briefs, and tracked scope versions.

## Combined build

- The React frontend lives in `frontend/`.
- The combined FastAPI backend lives in the root `app/`. It includes Gemini, Contextual Decision Discovery, and the approval and scope-comparison rules.
- The earlier prototype and its original Docker Compose setup remain in `backend/`. Use a separate database for the combined backend.

### Run locally on Windows

From the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m alembic upgrade head
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [ScopePilot](http://127.0.0.1:8000). Sign in, register, or open the workspace to try an isolated demo. Add a fresh Gemini key to your local `.env` for live analysis. Use `DATABASE_URL` to select a different database before running migrations.

### Run the combined backend tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Seeded Judge Demo
Opening an empty workspace seeds the **Hearth & Crumb Bakery** cake-order project:
> "I need a website where customers can order cakes and pay online. Keep it simple, and I want it before the festival season."

Use the floating **Judge Demo Guide** inside `/app/*` to step through:
1. Evidence Review (click findings to highlight verbatim quotes; missing items have no fake quote)
2. Decision Workspace (resolve **D-01: When should customers pay?** to unlock Payment Processing & Order Confirmation)
3. Project Brief (review items marked "To be confirmed" and approve immutable Baseline v1)
4. Scope Comparison (compare `"Please also add home delivery."`, accept it, and create v2)
5. Version History & Audit Log (verify v1 is preserved as superseded)
