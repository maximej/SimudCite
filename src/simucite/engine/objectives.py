"""Structured objective helpers."""

from simucite.domain.models import ObjectiveDefinition
from simucite.domain.state import GameState
from simucite.engine.conditions import BuildingLookup, evaluate_condition


def is_completed(
    objective: ObjectiveDefinition,
    state: GameState,
    lookup: BuildingLookup,
) -> bool:
    """Return whether an objective is currently fulfilled."""
    return evaluate_condition(objective.condition, state, lookup)
