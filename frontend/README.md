# Job Search frontend

React + Vite + TypeScript UI for the JobSpy API. Uses Tailwind CSS, shadcn-style components, React Router, and TanStack Query.

## Local development

The FastAPI backend should already be running on port 8000.

```bash
npm install
npm run dev
```

Open http://127.0.0.1:5173. API requests are proxied to http://127.0.0.1:8000.

## Serve from FastAPI

```bash
npm run build:app
```

Then open http://127.0.0.1:8000/app.
