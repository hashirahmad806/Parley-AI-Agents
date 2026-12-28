"""When the model provider's limit is used up, say so instead of stopping without a word."""

from collections.abc import AsyncIterable, AsyncIterator
from typing import cast

import anthropic
import groq
from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.sse import ServerSentEvent

RATE_LIMITS = (groq.RateLimitError, anthropic.RateLimitError)
USED_UP = "The free AI limit is used up for now. Please try again later."


async def said_plainly[T](events: AsyncIterable[T]) -> AsyncIterator[T]:
    """A stream has already answered 200, so the reason has to travel as its last event."""
    try:
        async for event in events:
            yield event
    except RATE_LIMITS:
        # FastAPI sends a ServerSentEvent as it is, so the stream keeps its declared event type.
        yield cast("T", ServerSentEvent(data={"type": "error", "message": USED_UP}))


def too_many_requests(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": USED_UP}, status_code=429)
