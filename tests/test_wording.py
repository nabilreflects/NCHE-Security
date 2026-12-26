import asyncio

from shield.engines import Message
from shield.models import ScanInput, EngineResult


def score(text: str) -> EngineResult:
    return asyncio.run(Message(lambda _: 0.5).scan(ScanInput(text=text)))


def test_loss_language_does_not_dismiss_a_warning() -> None:
    for text in ("Pay now to avoid disconnection.", "Suspension pending. Verify your details."):
        hit = score(text)
        assert "Demand linked to a threatened loss" in hit.reasons
        assert "Cautionary wording" not in hit.reasons
    assert score("To avoid delays, review your timetable.").log_odds == 0.5


def test_protective_advice_and_routine_notices() -> None:
    for text in ("Never share your code.", "Avoid sharing credentials.", "Do not send money."):
        assert score(text).log_odds < 0
    assert "Demand linked to a threatened loss" not in score("Reminder to avoid late fees.").reasons
