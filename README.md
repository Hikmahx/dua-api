# Dua API

Backend for the [My Dua Collection](https://github.com/Hikmahx/my-dua-collection) mobile app. It handles accounts, library sync, kindred, shares and the AI features (scan, generate).

Built with FastAPI and Supabase Postgres. Sign-in (Google, Facebook, Apple) is handled by Supabase Auth; this API verifies Supabase's access tokens and stores the app profile. The earlier self-issued-token version is on the `backend-signin` branch.

## Run it

Create a virtual environment and install the dependencies:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Copy the example env file and fill it in (see Environment):

```bash
cp .env.example .env
```

Start the server (tables are created on startup):

```bash
uvicorn app.main:app --reload
```

The docs are at http://localhost:8000/docs. If `python` or `pip` points outside the venv (a shell alias, for example), call them through `./venv/bin/python -m ...` instead.

## Supabase setup

1. Create a project at supabase.com and save the database password.
2. Click **Connect** at the top of the dashboard, choose **Session pooler**, and copy the string (port 5432).
3. Paste it into `DATABASE_URL` in `.env`.

Why the session pooler: the direct connection is IPv6 only, and the session pooler works on IPv4 too. Use it for the server.

## Environment

| Variable | What it is |
|---|---|
| `DATABASE_URL` | Supabase Postgres connection string (required) |
| `SUPABASE_URL` | `https://<project-ref>.supabase.co` (required) |
| `SUPABASE_SECRET_KEY` | Secret API key, used to delete accounts (required, server only) |
| `ENCRYPTION_KEY` | Fernet key that encrypts the Apple refresh token |
| `APPLE_BUNDLE_ID`, `APPLE_TEAM_ID`, `APPLE_KEY_ID`, `APPLE_PRIVATE_KEY` | Apple token revocation; the key is the `.p8` contents with `\n` for line breaks |
| `AUTH_RATE_LIMIT_PER_MINUTE` | Max session requests per IP per minute (10) |
| `FORWARDED_ALLOW_IPS` | Proxy IPs that uvicorn trusts for the client's IP (see Rate limits) |
| `ALLOWED_ORIGINS_STR` | Comma-separated browser origins for CORS |
| `APP_NAME`, `DEBUG` | Optional |

Supabase must use asymmetric JWT signing keys (ES256 or RS256).

## Structure

```
app/
├── __init__.py
├── main.py                 App, CORS, startup, error format and routers
├── dependencies.py         get_current_user, get_own_user
├── routers/
│   ├── auth.py             /api/auth
│   ├── users.py            /api/users
│   ├── library.py          /api/library
│   └── health.py           /api/health
├── core/
│   ├── config.py           Settings from .env
│   ├── security.py         Verifies Supabase access tokens
│   ├── rate_limit.py       Per-IP rate limiter
│   └── encryption.py       Encrypts the Apple refresh token
├── db/
│   └── database.py         Engine, session, init_db
├── models/
│   ├── user.py
│   └── library.py          Synced duas, collections, favorites, change counter
├── schemas/
│   ├── base.py
│   ├── auth.py
│   ├── library.py          What a sync push accepts
│   └── user.py
└── services/
    ├── auth.py             Creates the profile
    ├── user.py             Edit profile, reset user code, delete account
    ├── apple.py            Apple token revocation
    ├── supabase_admin.py   Deletes auth users
    ├── user_code.py        User code rules
    └── library.py          Applies a batch of library changes
```

Tables are created on startup by `init_db()`. It only creates missing tables, so when you change an existing table later, alter it in the Supabase SQL editor.

## Library tables

`duas`, `collections`, `favorites` and `user_counters` are keyed by owner and deleted with the user. Built-in duas are not stored: their ids are plain text. Pushing changes works; pulling them (`GET /library`) is not built yet.

## How auth works

- The app signs in with Supabase Auth, which issues, refreshes and revokes the tokens.
- After signing in, the app calls `POST /api/auth/session` to get or create the profile.
- Every request sends `Authorization: Bearer <Supabase access token>`.
- The profile id is the Supabase user id. Supabase links providers that share a verified email.
- Protected routes use `Depends(get_current_user)`. Scope every query by `user.id`, and answer 404 (not 403) for other people's rows.

## Endpoints

All routes live under `/api`.

- `GET /auth` gets the logged in user
- `POST /auth/session` gets or creates the profile (Apple may send `fullName`, `appleAuthorizationCode`)
- `PATCH /users/{user_id}` edits the profile
- `POST /users/{user_id}/user-code/reset` makes a new user code
- `DELETE /users/{user_id}` deletes the profile and the Supabase auth user
- `POST /library/batch` saves a phone's changes (see below)
- `GET /health`, `GET /health/db`

## Pushing changes

```json
{ "operations": [
  { "op": "delete", "type": "collection", "id": "user-abc", "deletedAt": "2026-12-26T10:00:00Z" },
  { "op": "put", "type": "dua", "id": "dua-abc", "data": { "title": "...", "arabicText": "...", "translations": { "en": "..." }, "origin": "manual", "updatedAt": "2026-12-26T10:00:00Z" } },
  { "op": "put", "type": "collection", "id": "user-def", "data": { "name": "Morning", "iconKey": "sun", "isUserCreated": true, "duaIds": ["dua-abc", "1"], "updatedAt": "2026-12-26T10:00:00Z" } },
  { "op": "put", "type": "favorites", "data": { "duaIds": ["1"], "updatedAt": "2026-12-26T10:00:00Z" } }
] }
```

The reply is `{ "results": [{ "type", "id", "status", "current" }], "cursor" }`.

- All operations are saved, or none. One invalid item answers 422 and saves nothing.
- The latest change wins, and a tie goes to the server. `superseded` means: replace the phone's copy with `current`.
- A collection name that is already used is saved as "Name (2)" and returned as `superseded`.
- A time in the future is treated as the time the request arrived.
- Operations run in order, so send deletes first, then duas, collections and favorites.
- At most 100 operations and 1 MB per request. A bigger first sync must be split.

## Rate limits

`POST /auth/session` is limited per IP. Sign-in and refresh limits are set in Supabase. The counters are in memory. Behind a proxy, set `FORWARDED_ALLOW_IPS` to the proxy's IP, or every user shares the proxy's limit. Use `*` only if the server can't be reached except through the proxy, and note that the client can then fake its IP if the proxy passes on a forwarded header the client sent. Uvicorn reads this from the real environment (your host's settings or `docker run --env-file`), not from `.env` when you run `uvicorn` directly.

## User codes

Two initials and 6 random characters (for example `BG7K3M9A`). The length is `USER_CODE_SUFFIX_LENGTH` in `app/services/user_code.py`, and the app must use the same value.

## Docker

```bash
docker build -t dua-api .
docker run -p 8000:8000 --env-file .env dua-api
```