"""SMS sending (TQ1: provider not chosen). The interface is fixed; providers plug in by name in settings.

`log` (default) writes messages to the server log and a local file instead of sending, so the whole flow can be
tested end to end. A real provider is added as one class once TQ1 is decided.
"""
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from ..config import get_settings

log = logging.getLogger("tt.sms")


class SmsError(Exception):
    """Sending failed; the caller retries later."""


@dataclass
class SmsResult:
    provider_ref: str


class SmsProvider(Protocol):
    def send(self, to: str, text: str) -> SmsResult: ...


class LogProvider:
    """Doesn't send anything. Appends to `sms_outbox_file` (if set) so testers can read what would have gone out."""

    def send(self, to: str, text: str) -> SmsResult:
        line = {"at": datetime.now(UTC).isoformat(), "to": to, "text": text}
        log.info("SMS (not sent, log provider) to %s: %s", to, text)
        path = get_settings().sms_outbox_file
        if path:
            with Path(path).open("a") as f:
                f.write(json.dumps(line) + "\n")
        return SmsResult(provider_ref=f"log-{line['at']}")


class FailingProvider:
    """For tests and drills: every send fails, as with no signal."""

    def send(self, to: str, text: str) -> SmsResult:
        raise SmsError("No signal")


_PROVIDERS: dict[str, type] = {"log": LogProvider, "failing": FailingProvider}


def get_provider() -> SmsProvider:
    name = get_settings().sms_provider
    if name not in _PROVIDERS:
        raise ValueError(f"Unknown SMS provider {name!r}. Known: {', '.join(_PROVIDERS)}")
    return _PROVIDERS[name]()
