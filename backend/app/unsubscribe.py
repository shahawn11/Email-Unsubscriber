"""3-tier unsubscribe engine.

Order of preference:
  1. one_click  -> RFC 8058 HTTPS POST. Fully automated, no human needed.
  2. mailto      -> send an unsubscribe email via the provider.
  3. http_link   -> cannot safely automate; return the URL for the user to click.
"""
from urllib.parse import unquote, urlparse, parse_qs

import requests

from .providers.base import EmailProvider, Subscription

_TIMEOUT = 15


def _do_one_click(url: str) -> dict:
    resp = requests.post(
        url,
        data="List-Unsubscribe=One-Click",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=_TIMEOUT,
    )
    ok = 200 <= resp.status_code < 300
    return {"method": "one_click", "status": "success" if ok else "failed", "http_status": resp.status_code}


def _do_mailto(provider: EmailProvider, mailto: str) -> dict:
    parsed = urlparse(mailto)
    to = parsed.path
    qs = parse_qs(parsed.query)
    subject = unquote(qs.get("subject", ["unsubscribe"])[0])
    body = unquote(qs.get("body", ["Please unsubscribe me from this list."])[0])
    provider.send_email(to=to, subject=subject, body=body)
    return {"method": "mailto", "status": "success", "to": to}


def run_unsubscribe(provider: EmailProvider, sub: Subscription) -> dict:
    base = {"sender_email": sub.sender_email, "sender_name": sub.sender_name}
    kind = sub.unsub.best_kind
    try:
        if kind == "one_click":
            return {**base, **_do_one_click(sub.unsub.one_click_url)}
        if kind == "mailto":
            return {**base, **_do_mailto(provider, sub.unsub.mailto)}
        if kind == "http_link":
            return {**base, "method": "http_link", "status": "manual_required", "url": sub.unsub.http_url}
        return {**base, "method": "none", "status": "no_method"}
    except Exception as e:  # noqa: BLE001 - surface failure per-sender, don't abort the batch
        return {**base, "method": kind, "status": "error", "detail": str(e)}
