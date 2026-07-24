"""Engine action values and rule errors."""

from simucite.domain.state import SlotAddress

__all__ = ["GameRuleError", "SlotAddress"]


class GameRuleError(ValueError):
    """Raised when a requested action violates a game rule."""
