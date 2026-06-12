# Unsubscriber

Connect your email, see every subscription, opt out of the ones you don't want,
and (optionally) move all past mail from those senders to Trash.

- **Find** subscriptions via the `List-Unsubscribe` header (RFC 2369).
- **Opt out** with a 3-tier engine: one-click POST (RFC 8058) → mailto → manual link.
- **Delete** = move-to-Trash (recoverable), never permanent.

Provider-abstracted (`app/providers/base.py`). Gmail is implemented first; a unified
email API (Nylas/Aurinko/Unipile) can implement the same interface later.

## Backend setup

### 1. Google Cloud (one-time)
1. Create a project at https://console.cloud.google.com
2. **APIs & Services → Library →** enable **Gmail API**.
3. **OAuth consent screen:** External. While testing, add your Google account under
   **Test users** (Google allows up to 100 test users without the full verification /
   CASA security assessment — that review is required only for public launch).
4. **Credentials → Create OAuth client ID → Web application.**
   - Authorized redirect URI: `http://localhost:8000/auth/google/callback`
5. Copy the client ID + secret into `.env`.

### 1b. Microsoft / Outlook (one-time, for the Connect Outlook button)
1. https://portal.azure.com → **Microsoft Entra ID → App registrations → New registration.**
   - Supported account types: **personal + work/school** (matches `authority=common`).
   - Redirect URI (Web): `http://localhost:8000/auth/microsoft/callback`
2. **API permissions → Microsoft Graph → Delegated:** `Mail.ReadWrite`, `Mail.Send`, `User.Read`, `offline_access`.
3. **Certificates & secrets → New client secret** → copy the *Value*.
4. Put the Application (client) ID + secret value into `.env` (`MICROSOFT_CLIENT_ID` / `MICROSOFT_CLIENT_SECRET`).

> Same model as Google: this is **one** app registration owned by you. Every Outlook
> user connects their own mailbox through it — you never hold their password.

### 2. Environment
```bash
cd backend
cp .env.example .env
# fill in GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET
python -c "import secrets; print(secrets.token_urlsafe(48))"   # -> SESSION_SECRET
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # -> FERNET_KEY
```

### 3. Install & run
> ⚠️ On this Mac, the global `PYTHONPATH` leaks the meshclaw toolbox into venvs and
> breaks compiled wheels. Build the venv from a real mise interpreter and clear
> `PYTHONPATH` for every command:
```bash
/Users/shahawn/.local/share/mise/installs/python/3.12.13/bin/python3 -m venv .venv
env PYTHONPATH= .venv/bin/pip install -r requirements.txt
env PYTHONPATH= .venv/bin/uvicorn app.main:app --reload --port 8000
```

Then open `http://localhost:8000/auth/google/login` to connect a mailbox.

## API
| Method | Path | Purpose |
|--------|------|---------|
| GET  | `/auth/google/login` | Start OAuth |
| GET  | `/auth/google/callback` | OAuth return → sets session cookie |
| GET  | `/api/me` | Current connected mailbox |
| GET  | `/api/subscriptions` | Scan + group senders with unsub methods |
| POST | `/api/unsubscribe` | `{senders: [...], delete_past: bool}` |
| POST | `/api/delete` | `{senders: [...]}` → Trash past mail |

## Security notes
- OAuth tokens are encrypted at rest (Fernet). Email **bodies are never stored** —
  only metadata headers are read during a scan.
- Bind to `127.0.0.1` only in local dev.
- Public-SaaS hardening still TODO: real per-user auth (Supabase/Clerk), key rotation,
  Postgres, rate limiting, and Google restricted-scope verification.
