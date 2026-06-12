"""Gmail concrete provider built on the Gmail REST API."""
import base64
import random
import re
import time
from collections import defaultdict
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .base import EmailProvider, Subscription, UnsubMethods

_ANGLE = re.compile(r"<([^>]+)>")
_BATCH = 25          # sub-requests per batch (smaller = gentler burst on the per-user quota)
_CHUNK_PAUSE = 0.3   # seconds between batch chunks
_MAX_ROUNDS = 5      # batch retry rounds for dropped / rate-limited items


def _creds_from_token(token: dict) -> Credentials:
    creds = Credentials.from_authorized_user_info(token)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return creds


def _is_rate_limit(e: HttpError) -> bool:
    status = getattr(getattr(e, "resp", None), "status", None) or getattr(e, "status_code", None)
    if status == 429:
        return True
    if status == 403:
        s = str(e).lower()
        return "ratelimit" in s or "rate limit" in s or "quota" in s or "userratelimit" in s
    return False


def _exec(request, retries: int = 5):
    """Execute a single Gmail request with exponential backoff on rate-limit (403/429)."""
    delay = 1.0
    for attempt in range(retries + 1):
        try:
            return request.execute()
        except HttpError as e:
            if _is_rate_limit(e) and attempt < retries:
                time.sleep(delay + random.uniform(0, 0.4))
                delay = min(delay * 2, 30)
                continue
            raise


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

    # --- generic rate-limit-aware batch runner ------------------------------
    def _run_batched(self, request_ids, make_request, handle, rounds: int = _MAX_ROUNDS):
        """Run many requests in small batches. make_request(rid)->Gmail request;
        handle(rid, response) on success (must be idempotent — items may be retried).
        Retries dropped/rate-limited items across rounds with exponential backoff."""
        pending = list(request_ids)
        delay = 2.0
        for rnd in range(rounds):
            if not pending:
                break
            failed: list = []

            def _cb(rid, response, exception, _failed=failed):
                if exception is not None or not response:
                    _failed.append(rid)
                    return
                handle(rid, response)

            for i in range(0, len(pending), _BATCH):
                chunk = pending[i : i + _BATCH]
                batch = self._svc.new_batch_http_request(callback=_cb)
                for rid in chunk:
                    batch.add(make_request(rid), request_id=str(rid))
                try:
                    batch.execute()
                except HttpError as e:
                    if _is_rate_limit(e):
                        failed.extend(chunk)  # whole chunk; idempotent handlers make retry safe
                    else:
                        raise
                time.sleep(_CHUNK_PAUSE)

            pending = list(dict.fromkeys(failed))  # de-dupe, preserve order
            if pending and rnd < rounds - 1:
                time.sleep(delay + random.uniform(0, 0.5))
                delay = min(delay * 2, 30)

    # --- scan ---------------------------------------------------------------
    def _list_message_ids(self, max_messages: int, query: str = "") -> list[str]:
        ids: list[str] = []
        page = None
        while len(ids) < max_messages:
            resp = _exec(
                self._svc.users().messages().list(
                    userId="me", q=query, maxResults=min(500, max_messages - len(ids)), pageToken=page
                )
            )
            ids.extend(m["id"] for m in resp.get("messages", []))
            page = resp.get("nextPageToken")
            if not page:
                break
        return ids[:max_messages]

    def _fetch_metadata(self, ids: list[str]) -> dict:
        """Batch-get message headers (rate-limit-aware, retries dropped items)."""
        results: dict[str, dict] = {}

        def _make(rid):
            return self._svc.users().messages().get(
                userId="me",
                id=rid,
                format="metadata",
                metadataHeaders=["From", "Subject", "Date", "List-Unsubscribe", "List-Unsubscribe-Post"],
            )

        self._run_batched(ids, _make, lambda rid, resp: results.__setitem__(rid, resp))
        return results

    def _accurate_counts(self, senders: list[str]) -> dict[str, int]:
        """Exact total message count per sender (resultSizeEstimate is unreliable):
        one batched 500-result page per sender, then paginate the high-volume ones."""
        counts: dict[str, int] = {}
        more: dict[str, str] = {}
        idx_to_addr = {str(i): a for i, a in enumerate(senders)}

        def _make(rid):
            return self._svc.users().messages().list(userId="me", q=f"from:{idx_to_addr[rid]}", maxResults=500)

        def _handle(rid, resp):
            addr = idx_to_addr[rid]
            counts[addr] = len(resp.get("messages", []))
            tok = resp.get("nextPageToken")
            if tok:
                more[addr] = tok
            else:
                more.pop(addr, None)

        self._run_batched(list(idx_to_addr.keys()), _make, _handle)

        max_pages = 12  # cap: up to ~6,500 counted per sender
        for addr, tok in more.items():
            pages = 0
            while tok and pages < max_pages:
                r = _exec(
                    self._svc.users().messages().list(
                        userId="me", q=f"from:{addr}", maxResults=500, pageToken=tok
                    )
                )
                counts[addr] += len(r.get("messages", []))
                tok = r.get("nextPageToken")
                pages += 1
        return counts

    def scan_subscriptions(self, max_messages: int) -> list[Subscription]:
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
        _exec(self._svc.users().messages().send(userId="me", body={"raw": raw}))

    # --- trash --------------------------------------------------------------
    def trash_from_sender(self, sender_email: str) -> int:
        ids = self._list_message_ids(100000, query=f"from:{sender_email}")
        trashed = 0
        for i in range(0, len(ids), 1000):
            chunk = ids[i : i + 1000]
            _exec(
                self._svc.users().messages().batchModify(
                    userId="me", body={"ids": chunk, "addLabelIds": ["TRASH"], "removeLabelIds": ["INBOX"]}
                )
            )
            trashed += len(chunk)
        return trashed
