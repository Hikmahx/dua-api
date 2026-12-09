# Dua API

Backend for the [My Dua Collection](https://github.com/Hikmahx/my-dua-collection) mobile app. It handles accounts, library sync, kindred, shares and the AI features (scan, generate, Ask DuaAI).

Built with FastAPI and Supabase (Postgres and Auth).

## Run it

Create a virtual environment and install the dependencies:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Copy the example env file, then open `.env` and set `DATABASE_URL` to your Supabase connection string:

```bash
cp .env.example .env
```

Start the server:

```bash
uvicorn app.main:app --reload
```

The docs are at http://localhost:8000/docs. If `python` or `pip` points outside the venv (a shell alias, for example), call them through `./venv/bin/python -m ...` instead.

## Environment

| Variable | What it is |
|---|---|
| `DATABASE_URL` | Supabase Postgres connection string (required) |
| `ALLOWED_ORIGINS_STR` | Comma-separated browser origins for CORS |
| `APP_NAME`, `DEBUG` | Optional |

## Structure

```
app/
  main.py        App, CORS and routers
  core/
    config.py    Settings from .env
    database.py  Engine, session and Base
  api/
    health.py    Health checks
```

## Endpoints

All routes live under `/api/v1`. Right now:

- `GET /api/v1/health` checks the server.
- `GET /api/v1/health/db` checks the database connection.

The full plan is in the API contract.

## Docker

```bash
docker build -t dua-api .
docker run -p 8000:8000 --env-file .env dua-api
```