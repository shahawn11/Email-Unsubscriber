"""Gmail concrete provider built on the Gmail REST API."""
import base64
import re
import time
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

    def _fetch_metadata(self, ids: list[str], retries: int = 2) -> dict:
        """Batch-get message headers, retrying any sub-requests that error so a
        transient failure doesn't silently drop emails (a source of count jitter)."""
        results: dict[str, dict] = {}
        pending = list(ids)
        for attempt in range(retries + 1):
            if not pending:
                break
            failed: list[str] = []

            def _cb(rid, response, exception):
                if exception is not None or not response:
                    failed.append(rid)
                    return
                results[rid] = response

            for i in range(0, len(pending), _BATCH):
                batch = self._svc.new_batch_http_request(callback=_cb)
                for mid in pending[i : i + _BATCH]:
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
            pending = failed
            if pending and attempt < retries:
                time.sleep(0.5 * (attempt + 1))  # backoff before retrying dropped items
        return results

    def _accurate_counts(self, senders: list[str]) -> dict[str, int]:
        """Exact total message count per sender. resultSizeEstimate is unreliable
        (returns wildly wrong values), so we count real message ids: one batched
        500-result page per sender, then paginate only the high-volume ones."""
        counts: dict[str, int] = {}
        more: dict[str, str] = {}  # senders with a next page to finish
        idx_to_addr = {str(i): a for i, a in enumerate(senders)}

        pending = list(idx_to_addr.items())  # (rid, addr)
        for attempt in range(3):
            if not pending:
                break
            failed: list[str] = []

            def _cb(rid, response, exception):
                if exception is not None or not response:
                    failed.append(rid)
                    return
                addr = idx_to_addr[rid]
                counts[addr] = len(response.get("messages", []))
                tok = response.get("nextPageToken")
                if tok:
                    more[addr] = tok

            for i in range(0, len(pending), _BATCH):
                batch = self._svc.new_batch_http_request(callback=_cb)
                for rid, addr in pending[i : i + _BATCH]:
                    batch.add(
                        self._svc.users().messages().list(userId="me", q=f"from:{addr}", maxResults=500),
                        request_id=rid,
                    )
                batch.execute()
            pending = [(rid, idx_to_addr[rid]) for rid in failed]
            if pending and attempt < 2:
                time.sleep(0.5 * (attempt + 1))

        max_pages = 12  # cap: 500 + 12*500 = up to 6500 counted per sender
        for addr, tok in more.items():
            pages = 0
            while tok and pages < max_pages:
                r = self._svc.users().messages().list(
                    userId="me", q=f"from:{addr}", maxResults=500, pageToken=tok
                ).execute()
                counts[addr] += len(r.get("messages", []))
                tok = r.get("nextPageToken")
                pages += 1
        return counts

    def scan_subscriptions(self, max_messages: int) -> list[Subscription]:
        # Sample the most recent messages to discover subscription senders + methods.
        ids = self._list_message_ids(max_messages, query="list:unsubscribe OR unsubscribe")
        groups: dict[str, dict] = defaultdict(
            lambda: {"count": 0, "last": None, "subject": "", "name": "", "raw_unsub": None, "post": None, "ids": []}
        )

        for response in self._fetch_metadata(ids).values():
            headers = {h["name"].lower(): h["value"] for h in response.get("payload", {}).get("headers", [])}
            raw_unsub = headers.get("list-unsubscribe")
            if not raw_unsub:
                continue
            name, addr = parseaddr(headers.get("from", ""))
            addr = addr.lower()
            if not addr:
                continue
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

        # Replace sampled counts with accurate per-sender totals (stable run-to-run).
        accurate = self._accurate_counts(list(groups.keys()))

        subs: list[Subscription] = []
        for addr, g in groups.items():
            subs.append(
                Subscription(
                    sender_email=addr,
                    sender_name=g["name"],
                    sender_domain=addr.split("@")[-1],
                    message_count=accurate.get(addr, g["count"]),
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
