# Dua API

Backend for the [My Dua Collection](https://github.com/Hikmahx/my-dua-collection) mobile app. It handles accounts, library sync, kindred, shares and the AI features (scan, generate).

Built with FastAPI and Supabase Postgres. Sign-in is handled by this API (Google, Facebook, Apple), which issues its own tokens; Supabase Auth is not used.

## Run it

Create a virtual environment and install the dependencies:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt || ./venv/bin/python -m pip install -r requirements.txt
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

## Generate the secrets

Run these in your terminal and paste each result into `.env`:

```bash
# JWT_SECRET
python3 -c "import secrets; print(secrets.token_urlsafe(48))"

# ENCRYPTION_KEY (only needed for Apple sign-in)
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Each line in `.env` must look like `NAME=value`. A line that doesn't parse is skipped along with everything after it, and the server fails to start with `JWT_SECRET Field required`. After editing `.env`, stop the server and start it again, because `--reload` only watches `.py` files.

## Environment

| Variable | What it is |
|---|---|
| `DATABASE_URL` | Supabase Postgres connection string (required) |
| `JWT_SECRET` | Signs access tokens, 32+ characters (required) |
| `ENCRYPTION_KEY` | Fernet key that encrypts the Apple refresh token |
| `GOOGLE_CLIENT_IDS_STR` | Google OAuth client ids, comma-separated (web, iOS, Android) |
| `FACEBOOK_APP_ID`, `FACEBOOK_APP_SECRET` | Facebook app credentials |
| `APPLE_BUNDLE_ID`, `APPLE_TEAM_ID`, `APPLE_KEY_ID`, `APPLE_PRIVATE_KEY` | Apple sign-in; the key is the `.p8` contents with `\n` for line breaks |
| `ACCESS_TOKEN_EXPIRE_SECONDS`, `REFRESH_TOKEN_EXPIRE_DAYS` | Token lifetimes (900 and 60) |
| `AUTH_RATE_LIMIT_PER_MINUTE` | Max sign-in requests per IP per minute (10) |
| `ALLOWED_ORIGINS_STR` | Comma-separated browser origins for CORS |
| `APP_NAME`, `DEBUG` | Optional |

## Structure

```
app/
├── __init__.py
├── main.py                 App, CORS, startup, error format and routers
├── dependencies.py         get_current_user, get_own_user
├── routers/
│   ├── auth.py             /api/auth
│   ├── users.py            /api/users
│   └── health.py           /api/health
├── core/
│   ├── config.py           Settings from .env
│   ├── security.py         Access and refresh tokens
│   ├── rate_limit.py       Per-IP rate limiter
│   └── encryption.py       Encrypts the Apple refresh token
├── db/
│   └── database.py         Engine, session, init_db
├── models/
│   ├── user.py
│   └── refresh_token.py
├── schemas/
│   ├── base.py
│   ├── auth.py
│   └── user.py
└── services/
    ├── auth.py             Sign in, refresh, logout
    ├── user.py             Edit profile, reset user code, delete account
    ├── providers.py        Google, Facebook and Apple token checks
    └── user_code.py        User code rules
```

Tables are created on startup by `init_db()`. It only creates missing tables, so when you change an existing table later, alter it in the Supabase SQL editor.

## How auth works

- The app sends the provider's token; the server verifies it with the provider and ignores any profile data in the request.
- The account is found by `(provider, provider user id)`, or created with a user code.
- The server replies with a 15-minute access token and a rotating refresh token (stored hashed).
- Reusing an old refresh token revokes the whole family and answers `401 token_reused`.
- Protected routes use `Depends(get_current_user)`. Scope every query by `user.id`, and answer 404 (not 403) for other people's rows.
- Routes like `/users/{user_id}` use `Depends(get_own_user)`, which only lets a person reach their own account and answers 404 for any other id.
- Errors: routes and services raise `HTTPException(status_code=..., detail="some_code")` and the app receives `{ "error": { "code": "some_code" } }`.

## Endpoints

All routes live under `/api`. Right now:

- `GET /auth` gets the logged in user
- `POST /auth/google`, `POST /auth/facebook`, `POST /auth/apple`
- `POST /auth/refresh`, `POST /auth/logout`
- `PATCH /users/{user_id}` edits the profile: `firstName`, `lastName`, `email`, `avatar`. Send only what changes. An empty `lastName` removes it, and `email` can only be set while the account has none.
- `POST /users/{user_id}/user-code/reset` makes a new user code and the old one stops working.
- `DELETE /users/{user_id}` deletes the account. For Apple accounts the Apple token is revoked first; if that fails the account is kept and the API answers `503`.
- `GET /health` checks the server, `GET /health/db` checks the database connection.

## Rate limits

- `POST /auth/google`, `/facebook`, `/apple`, `/refresh` and `/logout` share one limit per IP (`AUTH_RATE_LIMIT_PER_MINUTE`). Past it, the API answers `429 rate_limited` with a `Retry-After` header.
- Counters live in memory, so they reset on restart and are per process.
- Behind a proxy or host load balancer, the server sees the proxy's IP unless uvicorn trusts the forwarded headers. If your host sets `X-Forwarded-For` itself, start uvicorn with `--proxy-headers --forwarded-allow-ips="*"`.

## User codes

Two initials and 6 random characters (for example `BG7K3M9A`). The length is `USER_CODE_SUFFIX_LENGTH` in `app/services/user_code.py`, and the app must use the same value.

## Docker

```bash
docker build -t dua-api .
docker run -p 8000:8000 --env-file .env dua-api
```