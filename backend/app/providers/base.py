"""Provider-agnostic interface.

Gmail is the first concrete implementation. A unified email API (Nylas,
Aurinko, ...) can implement this same interface later with zero changes to
the scanner / unsubscribe / delete services or the API routes.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class UnsubMethods:
    one_click_url: str | None = None  # RFC 8058 List-Unsubscribe-Post (HTTPS POST, no human)
    http_url: str | None = None       # generic https unsubscribe link (often needs a click)
    mailto: str | None = None         # mailto: unsubscribe address

    @property
    def best_kind(self) -> str:
        if self.one_click_url:
            return "one_click"
        if self.mailto:
            return "mailto"
        if self.http_url:
            return "http_link"
        return "none"


@dataclass
class Subscription:
    sender_email: str
    sender_name: str
    sender_domain: str
    message_count: int
    last_received: str | None
    sample_subject: str
    unsub: UnsubMethods
    message_ids: list[str] = field(default_factory=list)


class EmailProvider(ABC):
    @abstractmethod
    def account_email(self) -> str: ...

    @abstractmethod
    def scan_subscriptions(self, max_messages: int) -> list[Subscription]: ...

    @abstractmethod
    def send_email(self, to: str, subject: str, body: str) -> None: ...

    @abstractmethod
    def trash_from_sender(self, sender_email: str) -> int:
        """Move all messages from sender to Trash. Returns count trashed."""
        ...
