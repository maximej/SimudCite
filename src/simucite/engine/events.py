"""Structured event helpers."""

from simucite.domain.models import EventDefinition
from simucite.domain.state import GameState
from simucite.engine.conditions import BuildingLookup, evaluate_condition


def is_aggravated(
    event: EventDefinition,
    state: GameState,
    lookup: BuildingLookup,
) -> bool:
    """Return whether an event's aggravation condition is met."""
    return evaluate_condition(event.aggravation_condition, state, lookup)
