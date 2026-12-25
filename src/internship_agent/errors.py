"""What to say about errors. Every message is safe to show, and safe in a log."""

import traceback
from pathlib import Path
from typing import Literal

from .texts import Texts

Period = Literal["day", "month"]
AiProblem = Literal[
    "sign_in", "key", "permission", "credit", "model", "busy", "connection", "other"
]


class AssistantError(Exception):
    """The assistant could not answer this request."""

    def __init__(self, message: str, kind: AiProblem = "other") -> None:
        super().__init__(message)
        self.kind: AiProblem = kind


class AssistantUnavailable(AssistantError):
    """The next request would fail too: no credentials, a wrong model name, no connection."""


class KnownUnusable(AssistantError):
    """Exactly this was asked before and the answer could not be used. Nothing was sent."""


class BudgetExhausted(AssistantError):
    """The student's own limit is reached. Nothing was sent."""

    def __init__(self, period: Period) -> None:
        super().__init__(f"the AI limit for this {period} is reached")
        self.period: Period = period


def explain(error: AssistantError, text: Texts) -> str:
    return text(f"budget_{error.period}") if isinstance(error, BudgetExhausted) else str(error)


def place_of(error: Exception) -> str:
    """Without the message, which could quote an email or a listing."""
    steps = traceback.extract_tb(error.__traceback__)[-4:]
    places = " > ".join(f"{Path(step.filename).name}:{step.lineno}" for step in steps)
    return f"{type(error).__name__} at {places}"
