"""Gmail concrete provider built on the Gmail REST API."""
import base64
import re
from collections import defaultdict
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from .base import EmailProvider, Subscription, UnsubMethods

_ANGLE = re.compile(r"<([^>]+)>")
_BATCH = 50  # Gmail metadata.get batch size


def _creds_from_token(token: dict) -> Credentials:
    creds = Credentials.from_authorized_user_info(token)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return creds


def _parse_list_unsub(raw: str | None, post: str | None) -> UnsubMethods:
    m = UnsubMethods()
    if not raw:
        return m
    for token in _ANGLE.findall(raw):
        token = token.strip()
        if token.lower().startswith("mailto:"):
            m.mailto = token
        elif token.lower().startswith("http"):
            m.http_url = token
    # RFC 8058 one-click: header List-Unsubscribe-Post present AND an https target.
    if post and "one-click" in post.lower() and m.http_url:
        m.one_click_url = m.http_url
    return m


class GmailProvider(EmailProvider):
    def __init__(self, token: dict, email: str, on_token_refresh=None):
        self._creds = _creds_from_token(token)
        self._email = email
        self._svc = build("gmail", "v1", credentials=self._creds, cache_discovery=False)
        # Persist a refreshed access token if it changed.
        if on_token_refresh:
            on_token_refresh(self._creds.to_json())

    def account_email(self) -> str:
        return self._email

    # --- scan ---------------------------------------------------------------
    def _list_message_ids(self, max_messages: int, query: str = "") -> list[str]:
        ids: list[str] = []
        page = None
        while len(ids) < max_messages:
            resp = (
                self._svc.users()
                .messages()
                .list(userId="me", q=query, maxResults=min(500, max_messages - len(ids)), pageToken=page)
                .execute()
            )
            ids.extend(m["id"] for m in resp.get("messages", []))
            page = resp.get("nextPageToken")
            if not page:
                break
        return ids[:max_messages]

    def scan_subscriptions(self, max_messages: int) -> list[Subscription]:
        # Only messages that carry an unsubscribe header are subscriptions.
        ids = self._list_message_ids(max_messages, query="list:unsubscribe OR unsubscribe")
        groups: dict[str, dict] = defaultdict(
            lambda: {"count": 0, "last": None, "subject": "", "name": "", "raw_unsub": None, "post": None, "ids": []}
        )

        def _handle(_id, response, exception):
            if exception or not response:
                return
            headers = {h["name"].lower(): h["value"] for h in response.get("payload", {}).get("headers", [])}
            raw_unsub = headers.get("list-unsubscribe")
            if not raw_unsub:
                return
            name, addr = parseaddr(headers.get("from", ""))
            addr = addr.lower()
            if not addr:
                return
            g = groups[addr]
            g["count"] += 1
            g["ids"].append(response["id"])
            if not g["name"]:
                g["name"] = name or addr.split("@")[0]
            if not g["subject"]:
                g["subject"] = headers.get("subject", "")
            if g["raw_unsub"] is None:
                g["raw_unsub"] = raw_unsub
                g["post"] = headers.get("list-unsubscribe-post")
            try:
                dt = parsedate_to_datetime(headers["date"]) if "date" in headers else None
                if dt and (g["last"] is None or dt > g["last"]):
                    g["last"] = dt
            except (TypeError, ValueError, KeyError):
                pass

        for i in range(0, len(ids), _BATCH):
            batch = self._svc.new_batch_http_request(callback=_handle)
            for mid in ids[i : i + _BATCH]:
                batch.add(
                    self._svc.users().messages().get(
                        userId="me",
                        id=mid,
                        format="metadata",
                        metadataHeaders=["From", "Subject", "Date", "List-Unsubscribe", "List-Unsubscribe-Post"],
                    ),
                    request_id=mid,
                )
            batch.execute()

        subs: list[Subscription] = []
        for addr, g in groups.items():
            subs.append(
                Subscription(
                    sender_email=addr,
                    sender_name=g["name"],
                    sender_domain=addr.split("@")[-1],
                    message_count=g["count"],
                    last_received=g["last"].isoformat() if g["last"] else None,
                    sample_subject=g["subject"],
                    unsub=_parse_list_unsub(g["raw_unsub"], g["post"]),
                    message_ids=g["ids"],
                )
            )
        subs.sort(key=lambda s: s.message_count, reverse=True)
        return subs

    # --- send ---------------------------------------------------------------
    def send_email(self, to: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["To"] = to
        msg["From"] = self._email
        msg["Subject"] = subject or "unsubscribe"
        msg.set_content(body or "Please unsubscribe me from this list.")
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        self._svc.users().messages().send(userId="me", body={"raw": raw}).execute()

    # --- trash --------------------------------------------------------------
    def trash_from_sender(self, sender_email: str) -> int:
        ids = self._list_message_ids(100000, query=f"from:{sender_email}")
        trashed = 0
        for i in range(0, len(ids), 1000):
            chunk = ids[i : i + 1000]
            self._svc.users().messages().batchModify(
                userId="me", body={"ids": chunk, "addLabelIds": ["TRASH"], "removeLabelIds": ["INBOX"]}
            ).execute()
            trashed += len(chunk)
        return trashed
