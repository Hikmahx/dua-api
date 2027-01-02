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
│   ├── kindred.py          /api/kindred
│   ├── shares.py           /api/shares
│   ├── duas.py             /api/duas (scan and generate)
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
│   ├── kindred.py          Saved people
│   ├── share.py            Things sent between users
│   └── library.py          Synced duas, collections, favorites, sync numbers
├── schemas/
│   ├── base.py
│   ├── auth.py
│   ├── library.py          What a sync push accepts
│   ├── kindred.py          What other people can see of you
│   ├── share.py            What a share request and reply hold
│   ├── ai.py               What scan and generate take and return
│   └── user.py
└── services/
    ├── auth.py             Creates the profile
    ├── user.py             Edit profile, reset user code, delete account
    ├── kindred.py          Code lookup and saved people
    ├── share.py            Sends, lists and answers shares
    ├── ai.py               Prompts and drafts
    ├── reference.py        Finds a dua in the Quran and hadith books
    ├── apple.py            Apple token revocation
    ├── supabase_admin.py   Deletes auth users
    ├── user_code.py        User code rules
    └── library.py          Saves and returns library changes
```

Tables are created on startup by `init_db()`. It only creates missing tables, so when you change an existing table later, alter it in the Supabase SQL editor.

## Library sync

The app works offline and keeps everything on the phone. Sync keeps a copy on the server, so your other phones can get it.

Your own and received duas, your collections, your favorites and your Dua journal are synced. Built-in duas stay in the app, so the server only stores their ids.

Phones send changes with `POST /api/library/batch` and download them with `GET /api/library`. The app is not connected to either yet.

### How a request moves through the code

| Step | File | What it does |
|---|---|---|
| 1. Route | `routers/library.py` | Receives the request, checks the size and who is signed in |
| 2. Schema | `schemas/library.py` | Describes what the request must look like. Anything else is rejected |
| 3. Service | `services/library.py` | Decides what to save or return |
| 4. Model | `models/library.py` | Describes the database tables. Each class is a table |

### Tables

| Table | One row is |
|---|---|
| `duas` | one dua a user added or received |
| `collections` | one collection, with its dua ids in order |
| `favorites` | a user's whole favorites list |
| `journal_lists` | one journal list: its name and the order of its duas |
| `journal_duas` | one dua written in a list |
| `journal_order` | the order of a user's journal lists |
| `sync_numbers` | a user's sync number |

Deleting a user deletes their rows. A deleted dua or collection keeps an empty row marked `deleted_at`, so other phones can learn about it.

### Sending changes

The phone sends a list of **operations**. Each one is a single change:

| Field | Meaning |
|---|---|
| `op` | `put` (create or replace) or `delete` |
| `type` | `dua`, `collection`, `favorites`, `journalList`, `journalDua` or `journalOrder` |
| `id` | which item. `favorites` and `journalOrder` have none |
| `data` | the item itself (`put` only) |
| `deletedAt` | when it was deleted (`delete` only) |

```json
{ "operations": [
  { "op": "delete", "type": "collection", "id": "user-abc", "deletedAt": "2026-12-26T10:00:00Z" },
  { "op": "put", "type": "dua", "id": "dua-abc", "data": {
      "title": "For ease", "arabicText": "...", "translations": { "en": "..." },
      "origin": "manual", "updatedAt": "2026-12-26T10:00:00Z" } },
  { "op": "put", "type": "collection", "id": "user-def", "data": {
      "name": "Morning", "iconKey": "sun", "isUserCreated": true,
      "duaIds": ["dua-abc", "1"], "updatedAt": "2026-12-26T10:00:00Z" } },
  { "op": "put", "type": "favorites", "data": {
      "duaIds": ["1"], "updatedAt": "2026-12-26T10:00:00Z" } }
] }
```

### What `data` holds

| For | Required | Optional |
|---|---|---|
| dua | `title`, `arabicText`, `translations`, `origin`, `updatedAt` | `transliteration`, `tags`, `source` with `reference`, `info`, `repeat`, `sharedBy` |
| collection | `name`, `iconKey`, `isUserCreated`, `duaIds`, `updatedAt` | `sharedBy` |
| favorites | `duaIds`, `updatedAt` | |
| journalList | `name` or `nameKey`, `updatedAt` | `duaIds`, `sharedBy` |
| journalDua | `listId`, `text`, `updatedAt` | |
| journalOrder | `listIds`, `updatedAt` | |

### The reply

```json
{ "results": [{ "type": "dua", "id": "dua-abc", "status": "applied" }], "cursor": "7" }
```

- `applied`: saved.
- `superseded`: the server's copy is different and wins. It is in `current`, and the phone should use it.
- `cursor`: the user's sync number after this request. It goes up by one each time. Do not save this one for downloading, or the phone could skip another phone's changes. Save the cursor from `GET /library` instead.

### Downloading changes

One path, with an optional `since`:

| Request | You get | When the app uses it |
|---|---|---|
| `GET /api/library` | everything | a new phone, a reinstall, or your first sign-in on another phone |
| `GET /api/library?since=7` | only what changed after sync number 7 | every other sync, such as opening the app |

The app sends `since` if it has a saved `cursor`, and leaves it off if it doesn't.

A reply looks like this:

```json
{ "cursor": "9", "full": false,
  "duas": [], "collections": [],
  "favorites": { "duaIds": ["1"], "updatedAt": "2026-12-26T10:00:00.000Z" },
  "deleted": { "duas": [{ "id": "dua-abc", "deletedAt": "2026-12-26T11:00:00.000Z" }], "collections": [] } }
```

- The phone saves `cursor` and sends it as `since` next time.
- The journal comes back as `journalLists`, `journalDuas` and `journalOrder`, with its deletes in `deleted`.
- `full: true` means this is everything, so it replaces the phone's synced data. The delete lists are empty.
- `favorites` is left out when it has not changed.
- A dua in `deleted` must also be removed from the phone's favorites and collections.

### Rules

- The newest change wins. On a tie the server wins, and a time in the future counts as now.
- All operations are saved, or none.
- A collection name already in use is saved as "Name (2)". Journal list names are saved as sent.
- Each journal dua is saved on its own, so two phones adding to one list keep both. A list's `duaIds` may miss one, so the app must show it at the end.
- Deleting a journal list deletes its duas. A dua sent later for that list is refused as `superseded`, unless the list was saved again after it was deleted.
- An account holds at most 10 journal lists. A list beyond that is answered `rejected`, and so is a dua whose list the server does not have. Edits and deletes of saved lists still work.
- Operations run in order: send deletes first, then duas, collections and favorites, then journal lists, journal duas and their order.

### Errors

| Status | Code | What happened |
|---|---|---|
| 401 | `unauthorized` | Not signed in |
| 413 | `payload_too_large` | The request is over 1 MB |
| 422 | `validation_failed` | Something is missing or wrong, or there are more than 100 operations |

On any error nothing is saved. The changes stay on the phone. A request that is too big will fail every time it is sent unchanged, so the app must split it into smaller requests.

## Kindred

Kindred are the people you save so you can share with them.

| Request | What it does | When the app uses it |
|---|---|---|
| `GET /api/users/by-code/{code}` | finds a person | someone gives you their code |
| `GET /api/kindred` | your saved people, A to Z | the share sheet and Manage kindred |
| `PUT /api/kindred/{user_id}` | saves a person or changes their groups | after a lookup, or editing groups |
| `DELETE /api/kindred/{user_id}` | removes them | Manage kindred |

`PUT` takes `{ "groups": ["family", "mosque"] }`. The groups are `family`, `friends`, `mosque` and `classmates`, and the list can be empty.

- Saving is one way. If you save Sara, she does not get you in her kindred.
- Nobody sees your email or user code. A code lookup shows your first name, the first letter of your last name and your avatar. Saved people and shares show your full last name.
- Lookups are limited to 10 a minute and 100 a day for each user. The count is kept in memory, so it starts again when the server restarts.
- Deleting an account removes it from everyone's kindred.

| Code | What happened |
|---|---|
| `invalid_user_code` | the text cannot be a code |
| `user_code_not_found` | no one has that code, or it is your own |
| `cannot_add_self` | you tried to save yourself |
| `user_not_found` | that account does not exist |
| `rate_limited` | too many lookups |

## Shares

A share sends a copy of a dua, collection or journal list. Nothing is added to the other person's library until they accept.

| Request | What it does | When the app uses it |
|---|---|---|
| `POST /api/shares` | sends to up to 50 people | the Send button |
| `GET /api/shares/inbox` | shares waiting for you | opening the app, notifications |
| `GET /api/shares/sent` | what you sent and the answers (`?status=accepted` to filter) | Sent shares, notifications |
| `POST /api/shares/{share_id}/accept` | accepts a **journal list** | accepting it again is fine, so a lost reply can be retried |
| `POST /api/shares/{share_id}/decline` | declines any share | Decline button |

Sending:

```json
{ "type": "dua", "targetId": "dua-abc", "recipientIds": ["<user id>"] }
```

For `"type": "journal"`, also send `"journal": { "name": "Arafah", "duas": [{ "text": "..." }] }`.

The reply lists the `shares` created and who was `skipped` (`self`, `already_pending` or `user_not_found`).

**Accepting a dua or collection** happens in `POST /api/library/batch`, so the copy and the answer are saved together. Put `sharedBy` (the sender's id) and, for a dua, `"origin": "shared"` on the copy, and add:

```json
{ "op": "acceptShare", "shareId": "<share id>" }
```

If the share was declined or no longer exists, its result is `rejected`. The rest of the batch is still saved, including the copy.

- Duas and collections must be synced before they can be sent.
- The copy is made when you send it. Editing or deleting yours later does not change it.
- You can send 100 shares a day.
- Both lists return 50 at a time. Send `nextCursor` back as `?cursor=` for more.
- Deleting an account removes the shares it sent and received. Accepted copies stay.

| Code | What happened |
|---|---|
| `target_not_found` | the dua or collection is not on the server |
| `share_already_answered` | it was already accepted or declined |
| `not_found` | that share was not sent to you |
| `rate_limited` | you reached the daily limit |

## Blocking

| Endpoint | What it does |
|---|---|
| `GET /api/blocks` | the people you have blocked |
| `PUT /api/blocks/{user_id}` | blocks a person |
| `DELETE /api/blocks/{user_id}` | unblocks them |

- A blocked person cannot send you shares. They are not told: their share shows as `declined`.
- Shares from them that were waiting are declined. Unblocking does not bring them back.
- To someone you blocked, your user code is "not found", they cannot save you, you are left out of their kindred list, and their sent shares no longer show your last name. Unblocking undoes this.
- Blocking is one way. It does not remove them from your own kindred.
- Blocking yourself returns `400 cannot_block_self`.

## AI

Both requests return a draft that fills the Add dua form. The AI is asked for the title, transliteration, translation, info and tags, and scan asks twice if any is missing. Whatever is still missing, including the source and reference, is left for the user to fill in.

**Tags.** At most two, of one or two words and up to 20 characters each. The AI picks from the `TAGS` list in `app/services/ai.py` and only makes its own when none fits. Keep that list in step with the pre-made duas. Nothing is saved until the user saves it.

| Request | Send | When the app uses it |
|---|---|---|
| `POST /api/duas/scan` | a picture (`image`) and `language`, as a form | adding a dua from a photo |
| `POST /api/duas/generate` | `{ "prompt": "before an exam", "language": "en" }` | asking for a dua |

Setup, once:

```bash
python scripts/download_sources.py   # about 55 MB of Quran and hadith text
```

Then set `GROQ_API_KEY` in `.env`. The code that calls Groq is in `app/llm/groq.py`.

**How references are checked.** The AI never gives the source. The server searches the Arabic in the Quran, then Bukhari, Muslim, Abu Dawud, Tirmidhi, Nasai, Ibn Majah and Muwatta Malik. A Quran match needs at least three words and a hadith match five, so very short adhkar found only in hadith get no reference. Vowel signs and small spelling differences are ignored, and the Quran is searched in everyday, Uthmani and IndoPak spelling.

- Scan: the draft keeps the text from the picture. `source` and `reference` are added only if the words are found.
- Generate: only a dua found in the Quran, Bukhari or Muslim is returned, with the Arabic copied from the source. Otherwise the answer is `no_verified_dua`.

A match means those words are in that place. It does not grade a hadith, and the last four books, which only scan searches, include some weak ones. Users should check a reference before saving.

| Code | What happened |
|---|---|
| `no_text` | no Arabic in the picture |
| `no_verified_dua` | nothing suggested could be found in the sources |
| `validation_failed` | not a JPEG, PNG or WebP, or over 5 MB |
| `rate_limited` | more than 3 drafts an hour or 5 a day, or more than 10 tries an hour or 20 a day |
| `ai_unavailable` | Groq failed, or there is no API key |

The vision model is a Groq preview, so it can be withdrawn at short notice. Change `GROQ_VISION_MODEL` if that happens.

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
- `GET /users/by-code/{code}` finds someone by their user code
- `GET /kindred`, `PUT /kindred/{user_id}`, `DELETE /kindred/{user_id}` (see Kindred)
- `POST /shares`, `GET /shares/inbox`, `GET /shares/sent` (see Shares)
- `POST /shares/{share_id}/accept`, `POST /shares/{share_id}/decline`
- `GET /blocks`, `PUT /blocks/{user_id}`, `DELETE /blocks/{user_id}` (see Blocking)
- `POST /duas/scan`, `POST /duas/generate` (see AI)
- `GET /library?since=` returns what changed (see Library sync)
- `POST /library/batch` saves a phone's changes
- `GET /health`, `GET /health/db`

## Rate limits

`POST /auth/session` is limited per IP. Sign-in and refresh limits are set in Supabase. The counters are in memory. Behind a proxy, set `FORWARDED_ALLOW_IPS` to the proxy's IP, or every user shares the proxy's limit. Use `*` only if the server can't be reached except through the proxy, and note that the client can then fake its IP if the proxy passes on a forwarded header the client sent. Uvicorn reads this from the real environment (your host's settings or `docker run --env-file`), not from `.env` when you run `uvicorn` directly.

## User codes

Two initials and 6 random characters (for example `BG7K3M9A`). The length is `USER_CODE_SUFFIX_LENGTH` in `app/services/user_code.py`, and the app must use the same value.

## Request size

A request over 6 MB is refused with `413 payload_too_large` (`app/core/body_limit.py`). `POST /api/library/batch` stops at 1 MB.

## Docker

```bash
docker build -t dua-api .
docker run -p 8000:8000 --env-file .env dua-api
```
