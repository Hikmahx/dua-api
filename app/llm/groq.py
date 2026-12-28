"""The one place that talks to Groq."""
import json
import logging

from fastapi import HTTPException
from groq import Groq, GroqError

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def ask_for_json(model: str, messages: list, max_tokens: int, **options) -> dict:
    api_key = get_settings().GROQ_API_KEY
    if not api_key:
        raise HTTPException(status_code=503, detail="ai_unavailable")
    try:
        response = Groq(api_key=api_key, timeout=30, max_retries=1).chat.completions.create(
            model=model,
            messages=messages,
            max_completion_tokens=max_tokens,
            temperature=0.2,
            response_format={"type": "json_object"},
            **options,
        )
        reply = json.loads(response.choices[0].message.content or "")
        if not isinstance(reply, dict):
            raise ValueError("not an object")
        return reply
    except (GroqError, ValueError) as error:
        # only the kind of error: the message can repeat the user's prompt
        logger.warning("Groq request failed: %s", type(error).__name__)
        raise HTTPException(status_code=503, detail="ai_unavailable")
