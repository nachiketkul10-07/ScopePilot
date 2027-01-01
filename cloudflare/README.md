# ScopePilot — Non-Destructive Cloudflare Adapter

This folder lets you run **100% of ScopePilot's existing Python `app/` backend on Cloudflare** without rewriting business logic into TypeScript and without losing parity with Mrunal's active Python branch.

## Architecture (No R2 Required)
- **Frontend:** Cloudflare Pages (`frontend/dist`, with `frontend/public/_redirects` for SPA routing)
- **API:** Cloudflare Python Worker (`cloudflare/worker.py` wrapping `app.main:app` via `workers.asgi`)
- **Database:** Cloudflare D1 (`cloudflare/d1/schema.sql`, auto-generated from `app.db.base.Base.metadata` — **20 tables, 26 indexes**, 100% idempotent)
- **Local Dev:** Unchanged (`uvicorn app.main:app --host 127.0.0.1 --port 8000`)

## Files
- `wrangler.toml` — Worker config with `python_workers` flag and `DB` D1 binding
- `worker.py` — Thin ASGI wrapper around `app.main:app` (does **not** modify `app/`)
- `d1/schema.sql` — Verified idempotent SQLite/D1 schema matching Alembic `0001–0005`

## When You're Ready to Deploy (Do Not Run Until Approved)

1. **Create D1 database & apply schema**
   ```powershell
   npx wrangler d1 create scopepilot-db
   # Paste the returned database_id into cloudflare/wrangler.toml
   npx wrangler d1 execute scopepilot-db --file cloudflare/d1/schema.sql --remote
   ```

2. **Set production secrets**
   ```powershell
   npx wrangler secret put SECRET_KEY --config cloudflare/wrangler.toml
   npx wrangler secret put GEMINI_API_KEY --config cloudflare/wrangler.toml
   ```

3. **Test Worker locally**
   ```powershell
   npx wrangler dev --config cloudflare/wrangler.toml
   ```

4. **Deploy Worker API & Pages Frontend**
   ```powershell
   npx wrangler deploy --config cloudflare/wrangler.toml
   npm.cmd --prefix frontend run build
   npx wrangler pages deploy frontend/dist --project-name scopepilot
   ```

## Compatibility Checklist (For Pyodide / Workers Runtime)
1. **`psycopg[binary]`** — Not needed on Workers (D1 is used instead).
2. **`argon2-cffi`** — C extension; verify bundling with `pywrangler`, or add a pure-Python/WebCrypto fallback only inside the Worker environment.
3. **`google-genai`** — Verify bundling with `pywrangler`; if needed, swap only the HTTP transport call in `app/ai/providers/gemini.py` to direct HTTPS `fetch` while keeping all prompts and validation identical.
4. **D1 Engine** — Install `sqlalchemy-cloudflare-d1` in the Worker environment so `worker.py`'s `_bind_d1_if_available()` attaches the native `DB` binding automatically.
