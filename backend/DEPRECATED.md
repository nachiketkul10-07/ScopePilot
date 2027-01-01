# Deprecated Prototype

This directory contains the earlier ScopePilot prototype backend (`backend/app`).

**Do NOT use this for active development or demos.**
The combined, production backend lives at the repository root in `app/` and is started with:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The 25-request evaluation dataset from this prototype has been preserved at `eval/legacy_requests.json`.
