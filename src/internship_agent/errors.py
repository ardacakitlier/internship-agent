"""Why the AI gave no answer. Every message is safe to show to the student."""

from typing import Literal

from .texts import Texts

Period = Literal["day", "month"]


class AssistantError(Exception):
    """The assistant could not answer this request."""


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
