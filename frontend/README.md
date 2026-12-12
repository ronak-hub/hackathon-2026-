# Kirana Connect frontend

This Next.js App Router application provides the mobile-first Kirana Connect interface. The full project handbook lives in the repository root at [`PROJECT_HANDBOOK.md`](../PROJECT_HANDBOOK.md).

## Run locally

From the repository root in PowerShell:

```powershell
Copy-Item frontend\.env.example frontend\.env.local
npm --prefix frontend ci
npm --prefix frontend run dev
```

Open `http://localhost:3000`. To use API-backed features, start the FastAPI backend and set `NEXT_PUBLIC_API_URL` in `frontend/.env.local`, normally to `http://localhost:8000/api/v1`. The browser-only demo is available without an API URL, but it does not persist data to the backend and some workspaces require the API.

## Checks

```powershell
npm --prefix frontend run lint
frontend\node_modules\.bin\tsc.cmd --noEmit -p frontend\tsconfig.json
npm --prefix frontend run build
```
