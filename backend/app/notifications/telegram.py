"""Real phone alerts through a Telegram bot.

Set TELEGRAM_BOT_TOKEN (from @BotFather) and store each user's chat id in
users.telegram_chat_id. Sending never raises: a failed alert is logged and
the in-app notification still exists, so the workflow is never blocked.
Messages carry a case token and a link, not patient-identifying details.
"""

import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"


def telegram_enabled() -> bool:
    return bool(settings.TELEGRAM_BOT_TOKEN)


def send_telegram(chat_id: str, text: str) -> bool:
    if not telegram_enabled() or not chat_id:
        return False
    try:
        response = httpx.post(
            f"{TELEGRAM_API}/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": chat_id, "text": text,
                  "disable_web_page_preview": True},
            timeout=8,
        )
        if response.status_code != 200:
            logger.warning("Telegram send failed: %s %s",
                           response.status_code, response.text[:200])
            return False
        return True
    except httpx.HTTPError as exc:
        logger.warning("Telegram send error: %s", exc)
        return False
