"""Tests for resource costs and effects."""

from pathlib import Path

from simucite.data.workbook_loader import load_workbook
from simucite.domain.effects import ResourceCost
from simucite.domain.enums import LogAction, Resource
from simucite.engine.game import GameEngine

MASTER_WORKBOOK = Path("data/Simulation de cités - Cartes.ods")


def test_negative_effect_is_clamped_at_zero() -> None:
    data = load_workbook(MASTER_WORKBOOK)
    engine = GameEngine(data, seed=10)
    state = engine.new_game()

    engine.resolver.change_resource(
        state,
        Resource.HAPPINESS,
        -10,
        source_id="test_effect",
        action=LogAction.RESOURCE_CHANGED,
    )

    assert state.resources.happiness == 0
    entry = state.log[-1]
    assert entry.before == 4
    assert entry.delta == -10
    assert entry.after == 0


def test_positive_effect_is_clamped_at_track_maximum() -> None:
    data = load_workbook(MASTER_WORKBOOK)
    engine = GameEngine(data, seed=12)
    state = engine.new_game()

    engine.resolver.change_resource(
        state,
        Resource.MONEY,
        50,
        source_id="test_effect",
        action=LogAction.RESOURCE_CHANGED,
    )

    assert state.resources.money == 20
    assert state.log[-1].after == 20


def test_cost_requires_every_resource_component() -> None:
    data = load_workbook(MASTER_WORKBOOK)
    engine = GameEngine(data, seed=11)
    state = engine.new_game()

    assert engine.resolver.can_pay(state, ResourceCost(money=6, population=1))
    assert not engine.resolver.can_pay(
        state,
        ResourceCost(money=6, population=2),
    )
