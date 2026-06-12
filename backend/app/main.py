"""FastAPI app: Google OAuth + subscription scan / unsubscribe / trash."""
import os

# Google expands email/profile into userinfo.* scopes on return; relax oauthlib's
# strict equality check so fetch_token doesn't raise "Scope has changed".
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

from dataclasses import asdict

import json
import traceback

import msal
from fastapi import Cookie, Depends, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from google_auth_oauthlib.flow import Flow
from itsdangerous import BadSignature, URLSafeSerializer
from pydantic import BaseModel

from .config import get_settings
from .db import get_account, init_db, save_account, update_token
from . import cache
from .providers.gmail import GmailProvider
from .providers.microsoft import MicrosoftProvider
from .unsubscribe import run_unsubscribe

settings = get_settings()
app = FastAPI(title="Unsubscriber API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
_signer = URLSafeSerializer(settings.session_secret, salt="session")


@app.exception_handler(Exception)
async def _unhandled(request, exc):
    """Surface the real error to the browser (with CORS headers) instead of an
    opaque 500 that the CORS layer can't annotate. Full trace goes to the console."""
    traceback.print_exc()
    return JSONResponse(
        status_code=500,
        content={"detail": f"{type(exc).__name__}: {exc}"},
        headers={
            "Access-Control-Allow-Origin": settings.frontend_origin,
            "Access-Control-Allow-Credentials": "true",
        },
    )


@app.on_event("startup")
def _startup() -> None:
    init_db()


@app.get("/")
def root():
    return {"service": "Unsubscriber API", "ok": True}


@app.get("/health")
def health():
    return {"status": "ok"}


# --- session helpers --------------------------------------------------------
def _set_session(resp: Response, account_id: int) -> None:
    resp.set_cookie(
        "session",
        _signer.dumps({"aid": account_id}),
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 7,
    )


def current_account(session: str | None = Cookie(default=None)) -> dict:
    if not session:
        raise HTTPException(401, "Not connected")
    try:
        aid = _signer.loads(session)["aid"]
    except (BadSignature, KeyError, TypeError):
        raise HTTPException(401, "Bad session")
    acct = get_account(aid)
    if not acct:
        raise HTTPException(401, "Account not found")
    return acct


def _provider(acct: dict):
    on_refresh = lambda t: update_token(acct["id"], t if isinstance(t, dict) else json.loads(t))
    if acct["provider"] == "microsoft":
        return MicrosoftProvider(token=acct["token"], email=acct["email"], on_token_refresh=on_refresh)
    return GmailProvider(token=acct["token"], email=acct["email"], on_token_refresh=on_refresh)


def _flow(state: str | None = None) -> Flow:
    client_config = {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.google_redirect_uri],
        }
    }
    flow = Flow.from_client_config(client_config, scopes=settings.google_scopes, state=state)
    flow.redirect_uri = settings.google_redirect_uri
    return flow


# --- auth -------------------------------------------------------------------
@app.get("/auth/google/login")
def google_login():
    auth_url, _ = _flow().authorization_url(
        access_type="offline", include_granted_scopes="true", prompt="consent"
    )
    return RedirectResponse(auth_url)


@app.get("/auth/google/callback")
def google_callback(code: str, state: str | None = None):
    try:
        flow = _flow(state)
        flow.fetch_token(code=code)
        creds = flow.credentials

        # Identify the mailbox.
        from googleapiclient.discovery import build

        profile = (
            build("gmail", "v1", credentials=creds, cache_discovery=False)
            .users()
            .getProfile(userId="me")
            .execute()
        )
        email = profile["emailAddress"]

        account_id = save_account(email, "gmail", json.loads(creds.to_json()))
        resp = RedirectResponse(settings.frontend_origin)
        _set_session(resp, account_id)
        return resp
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Google OAuth callback failed: {type(e).__name__}: {e}")


# --- Microsoft / Outlook OAuth ---------------------------------------------
def _msal_client() -> msal.ConfidentialClientApplication:
    return msal.ConfidentialClientApplication(
        settings.microsoft_client_id,
        authority=settings.microsoft_authority,
        client_credential=settings.microsoft_client_secret,
    )


@app.get("/auth/microsoft/login")
def microsoft_login():
    url = _msal_client().get_authorization_request_url(
        settings.microsoft_scopes, redirect_uri=settings.microsoft_redirect_uri
    )
    return RedirectResponse(url)


@app.get("/auth/microsoft/callback")
def microsoft_callback(code: str):
    result = _msal_client().acquire_token_by_authorization_code(
        code, scopes=settings.microsoft_scopes, redirect_uri=settings.microsoft_redirect_uri
    )
    if "access_token" not in result:
        raise HTTPException(400, result.get("error_description", "Microsoft OAuth failed"))
    if "refresh_token" not in result:
        raise HTTPException(400, "No refresh token returned (offline_access scope required)")
    claims = result.get("id_token_claims", {})
    email = claims.get("preferred_username") or claims.get("email") or "unknown"
    account_id = save_account(email, "microsoft", {"refresh_token": result["refresh_token"]})
    resp = RedirectResponse(settings.frontend_origin)
    _set_session(resp, account_id)
    return resp


@app.get("/api/me")
def me(acct: dict = Depends(current_account)):
    return {"email": acct["email"], "provider": acct["provider"]}


@app.post("/auth/logout")
def logout(resp: Response):
    resp.delete_cookie("session")
    return {"ok": True}


# --- subscriptions ----------------------------------------------------------
def _get_subscriptions(acct: dict, force: bool = False, provider=None):
    """Return (subscriptions, from_cache, age_seconds), serving a cached scan when fresh."""
    if not force:
        cached = cache.get(acct["id"])
        if cached is not None:
            return cached, True, cache.age(acct["id"]) or 0.0
    p = provider or _provider(acct)
    subs = p.scan_subscriptions(settings.scan_max_messages)
    cache.set(acct["id"], subs)
    return subs, False, 0.0


@app.get("/api/subscriptions")
def list_subscriptions(refresh: bool = False, acct: dict = Depends(current_account)):
    subs, from_cache, age = _get_subscriptions(acct, force=refresh)
    return {
        "subscriptions": [_sub_view(s) for s in subs],
        "cached": from_cache,
        "age_seconds": int(age),
        "ttl_seconds": cache.TTL,
    }


def _sub_view(s) -> dict:
    d = asdict(s)
    d["unsub_kind"] = s.unsub.best_kind
    d.pop("message_ids", None)  # keep payload light
    return d


class ActionRequest(BaseModel):
    senders: list[str]  # sender_email values
    delete_past: bool = False  # also move existing mail from these senders to Trash


@app.post("/api/unsubscribe")
def unsubscribe(req: ActionRequest, acct: dict = Depends(current_account)):
    provider = _provider(acct)
    # Use the cached scan if available — avoids re-hitting Gmail just to look up methods.
    subs_list, _, _ = _get_subscriptions(acct, provider=provider)
    subs = {s.sender_email: s for s in subs_list}
    results = []
    for sender in req.senders:
        sub = subs.get(sender)
        if not sub:
            results.append({"sender_email": sender, "status": "not_found"})
            continue
        res = run_unsubscribe(provider, sub)
        if req.delete_past:
            res["trashed"] = provider.trash_from_sender(sender)
        results.append(res)
    cache.invalidate(acct["id"])  # counts/senders changed
    return {"results": results}


@app.post("/api/delete")
def delete_past(req: ActionRequest, acct: dict = Depends(current_account)):
    provider = _provider(acct)
    out = [{"sender_email": s, "trashed": provider.trash_from_sender(s)} for s in req.senders]
    cache.invalidate(acct["id"])
    return {"results": out}
