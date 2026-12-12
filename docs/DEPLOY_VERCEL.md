# Deploy on Vercel (public demo)

Two Vercel projects from the same GitHub repo: the **API** (FastAPI, repo root) and the **web app** (Vite, `frontend/`).

> A public deployment runs with `PUBLIC_MODE=true`: the synthetic demo and live Codeforces *metadata* only.
> Pasting private source, importing receipts and LLM calls are disabled, as the project brief requires for unauthenticated deployments.

## Why the database setting matters

Vercel functions can only write to `/tmp`, and each instance gets its own `/tmp` that disappears later.
`AUTO_SEED_DEMO=true` makes every instance load the same demo profile on startup, so the demo always works.
Live Codeforces imports on Vercel are **temporary** (they can vanish between requests). For lasting data, point `DATABASE_URL`
at a hosted Postgres (for example Neon) and add a driver such as `psycopg[binary]` to `requirements.txt`. That path is not tested yet.

## 1. API project

1. Vercel → **Add New… → Project** → import the `skill-issue` repo.
2. **Root Directory:** leave as the repo root, preset **FastAPI**. The entrypoint is set in `pyproject.toml` (`backend.app.main:app`), deps come from `pyproject.toml` / `requirements.txt`,
   and the Python version from `.python-version`. If the framework isn't auto-detected, set **Framework Preset → FastAPI**.
3. **Environment Variables:**

   | Name | Value |
   |---|---|
   | `PUBLIC_MODE` | `true` |
   | `AUTO_SEED_DEMO` | `true` |
   | `DATABASE_URL` | `sqlite:////tmp/skill_issue.db` |
   | `CORS_ORIGINS` | `https://<your-web-project>.vercel.app` (set after step 2; redeploy) |

4. Deploy. Check `https://<api>.vercel.app/health` → `{"status":"ok"}` and `/api/profiles` → the `demo_coder` profile.

## 2. Web project

1. **Add New… → Project** → the same repo again.
2. **Root Directory:** `frontend` (Vite is detected; `frontend/vercel.json` adds the client-side route fallback).
3. **Environment Variable:** `VITE_API_BASE` = `https://<api>.vercel.app` (no trailing slash).
4. Deploy, then go back to the API project, set `CORS_ORIGINS` to this web URL, and **Redeploy** the API.

## Without GitHub: Vercel CLI from your computer

```bash
npm i -g vercel
vercel login
# API (from the repo root)
vercel --prod -e PUBLIC_MODE=true -e AUTO_SEED_DEMO=true -e DATABASE_URL=sqlite:////tmp/skill_issue.db
# Web (from frontend/)
cd frontend
vercel --prod -e VITE_API_BASE=https://<api>.vercel.app
```

Then set `CORS_ORIGINS` on the API project in the dashboard and redeploy it.

## Troubleshooting

- **Web app shows "backend unreachable" or a CORS error:** `VITE_API_BASE` is wrong or missing a redeploy, or `CORS_ORIGINS` doesn't exactly match the web URL.
- **404 when refreshing `/p/1/receipts`:** the web project's Root Directory isn't `frontend`, so `frontend/vercel.json` wasn't applied.
- **"profile_not_found" after a live import:** expected with the `/tmp` database (see above). Use the demo, or a hosted Postgres.
