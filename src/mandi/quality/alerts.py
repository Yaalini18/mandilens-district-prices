"""Turn check results into an alert message and (optionally) send it to Telegram."""
from __future__ import annotations

import os

import httpx

from mandi.quality.checks import CheckResult


def failures(results: list[CheckResult]) -> list[CheckResult]:
    return [r for r in results if not r.passed]


def format_alert(results: list[CheckResult], run: str) -> str | None:
    """None when everything passed (no alert needed); errors are listed before warnings."""
    bad = sorted(failures(results), key=lambda r: (r.severity != "error", r.name))
    if not bad:
        return None
    errors = sum(r.severity == "error" for r in bad)
    lines = [f"mandilens {run}: {errors} error(s), {len(bad) - errors} warning(s)"]
    lines += [f"- [{r.severity}] {r.name}: {r.message}" for r in bad]
    return "\n".join(lines)


def send_telegram(text: str, token: str | None = None, chat_id: str | None = None,
                  transport: httpx.BaseTransport | None = None) -> bool:
    """Send via the Telegram Bot API. Returns False (and sends nothing) if not configured."""
    token = token or os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = chat_id or os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        return False
    with httpx.Client(transport=transport, timeout=15) as c:
        r = c.post(f"https://api.telegram.org/bot{token}/sendMessage",
                   json={"chat_id": chat_id, "text": text[:4000]})
    return r.is_success
