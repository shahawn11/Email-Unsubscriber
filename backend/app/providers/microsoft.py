"""Outlook / Microsoft 365 provider built on Microsoft Graph + MSAL."""
from collections import defaultdict

import msal
import requests

from ..config import get_settings
from .base import EmailProvider, Subscription, UnsubMethods
from .gmail import _parse_list_unsub  # reuse the same List-Unsubscribe parser

GRAPH = "https://graph.microsoft.com/v1.0"
_TIMEOUT = 30


def _msal_app() -> "msal.ConfidentialClientApplication":
    s = get_settings()
    return msal.ConfidentialClientApplication(
        s.microsoft_client_id,
        authority=s.microsoft_authority,
        client_credential=s.microsoft_client_secret,
    )


class MicrosoftProvider(EmailProvider):
    def __init__(self, token: dict, email: str, on_token_refresh=None):
        s = get_settings()
        result = _msal_app().acquire_token_by_refresh_token(token["refresh_token"], scopes=s.microsoft_scopes)
        if "access_token" not in result:
            raise RuntimeError(result.get("error_description", "Microsoft token refresh failed"))
        self._access = result["access_token"]
        self._email = email
        # Persist a rotated refresh token if Microsoft issued a new one.
        if on_token_refresh and result.get("refresh_token"):
            on_token_refresh({"refresh_token": result["refresh_token"]})

    @property
    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._access}"}

    def _get(self, url: str) -> dict:
        r = requests.get(url, headers=self._headers, timeout=_TIMEOUT)
        r.raise_for_status()
        return r.json()

    def account_email(self) -> str:
        return self._email

    # --- scan ---------------------------------------------------------------
    def scan_subscriptions(self, max_messages: int) -> list[Subscription]:
        url = (
            f"{GRAPH}/me/messages?$top=50"
            "&$select=id,subject,from,receivedDateTime,internetMessageHeaders"
        )
        groups: dict[str, dict] = defaultdict(
            lambda: {"count": 0, "last": None, "subject": "", "name": "", "raw": None, "post": None, "ids": []}
        )
        fetched = 0
        while url and fetched < max_messages:
            data = self._get(url)
            for msg in data.get("value", []):
                fetched += 1
                headers = {h["name"].lower(): h["value"] for h in (msg.get("internetMessageHeaders") or [])}
                raw_unsub = headers.get("list-unsubscribe")
                if not raw_unsub:
                    continue
                sender = (msg.get("from") or {}).get("emailAddress") or {}
                addr = (sender.get("address") or "").lower()
                if not addr:
                    continue
                g = groups[addr]
                g["count"] += 1
                g["ids"].append(msg["id"])
                if not g["name"]:
                    g["name"] = sender.get("name") or addr.split("@")[0]
                if not g["subject"]:
                    g["subject"] = msg.get("subject", "")
                if g["raw"] is None:
                    g["raw"] = raw_unsub
                    g["post"] = headers.get("list-unsubscribe-post")
                rcv = msg.get("receivedDateTime")
                if rcv and (g["last"] is None or rcv > g["last"]):
                    g["last"] = rcv
            url = data.get("@odata.nextLink")

        subs = [
            Subscription(
                sender_email=addr,
                sender_name=g["name"],
                sender_domain=addr.split("@")[-1],
                message_count=g["count"],
                last_received=g["last"],
                sample_subject=g["subject"],
                unsub=_parse_list_unsub(g["raw"], g["post"]),
                message_ids=g["ids"],
            )
            for addr, g in groups.items()
        ]
        subs.sort(key=lambda s: s.message_count, reverse=True)
        return subs

    # --- send ---------------------------------------------------------------
    def send_email(self, to: str, subject: str, body: str) -> None:
        payload = {
            "message": {
                "subject": subject or "unsubscribe",
                "body": {"contentType": "Text", "content": body or "Please unsubscribe me from this list."},
                "toRecipients": [{"emailAddress": {"address": to}}],
            },
            "saveToSentItems": True,
        }
        r = requests.post(f"{GRAPH}/me/sendMail", headers=self._headers, json=payload, timeout=_TIMEOUT)
        r.raise_for_status()

    # --- trash (move to Deleted Items, recoverable) -------------------------
    def trash_from_sender(self, sender_email: str) -> int:
        safe = sender_email.replace("'", "''")
        url = f"{GRAPH}/me/messages?$filter=from/emailAddress/address eq '{safe}'&$select=id&$top=100"
        ids: list[str] = []
        while url:
            data = self._get(url)
            ids.extend(m["id"] for m in data.get("value", []))
            url = data.get("@odata.nextLink")

        for i in range(0, len(ids), 20):  # Graph $batch caps at 20 requests
            chunk = ids[i : i + 20]
            batch = {
                "requests": [
                    {
                        "id": str(j),
                        "method": "POST",
                        "url": f"/me/messages/{mid}/move",
                        "headers": {"Content-Type": "application/json"},
                        "body": {"destinationId": "deleteditems"},
                    }
                    for j, mid in enumerate(chunk)
                ]
            }
            r = requests.post(f"{GRAPH}/$batch", headers=self._headers, json=batch, timeout=_TIMEOUT)
            r.raise_for_status()
        return len(ids)
