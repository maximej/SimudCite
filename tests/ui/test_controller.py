"""Tests for the NiceGUI-facing controller."""

from pathlib import Path

import pytest

from simucite.domain.enums import (
    BuildingCategory,
    NeighborhoodOrientation,
    StrategyProfile,
    TurnPhase,
)
from simucite.engine.actions import GameRuleError
from simucite.ui.controller import GameController

MASTER_WORKBOOK = Path("data/Simulation de cités - Cartes.ods")


def test_controller_starts_reproducible_debug_session() -> None:
    first = GameController(MASTER_WORKBOOK, seed=4242)
    second = GameController(MASTER_WORKBOOK, seed=4242)

    assert first.debug_verbose
    assert first.state.draw_pile == second.state.draw_pile
    assert first.state.visible_objectives == second.state.visible_objectives
    assert "Tour: 1" in first.action_diagnostics()
    assert '"draw_pile"' in first.debug_snapshot_json()
    assert len(first.deck_preview()) == 15


def test_controller_records_successful_command() -> None:
    controller = GameController(MASTER_WORKBOOK, seed=7)

    controller.build_neighborhood(
        "west",
        BuildingCategory.RESIDENTIAL,
        NeighborhoodOrientation.DOWN,
    )

    assert controller.state.phase is TurnPhase.BUILDING
    assert (
        controller.state.neighborhood("west").orientation
        is NeighborhoodOrientation.DOWN
    )
    record = controller.command_history[-1]
    assert record.success
    assert record.command.startswith("build_neighborhood")
    assert record.command.endswith(":down")
    assert record.log_entries_added == 1


def test_controller_records_rule_error_before_reraising() -> None:
    controller = GameController(MASTER_WORKBOOK, seed=8)
    controller.build_neighborhood("west", BuildingCategory.RESIDENTIAL)

    with pytest.raises(GameRuleError):
        controller.build_neighborhood("center", BuildingCategory.COMMERCIAL)

    record = controller.command_history[-1]
    assert not record.success
    assert "GameRuleError" in record.message
    assert controller.last_error is not None


def test_reload_workbook_restarts_same_seed() -> None:
    controller = GameController(MASTER_WORKBOOK, seed=9)
    initial_deck = tuple(controller.state.draw_pile)
    controller.build_neighborhood("west", BuildingCategory.RESIDENTIAL)

    controller.reload_workbook()

    assert controller.state.seed == 9
    assert tuple(controller.state.draw_pile) == initial_deck
    assert controller.state.phase is TurnPhase.NEIGHBORHOOD


def test_controller_saves_loads_and_exports(tmp_path: Path) -> None:
    controller = GameController(MASTER_WORKBOOK, seed=10)
    controller.build_neighborhood("west", BuildingCategory.RESIDENTIAL)
    save_path = tmp_path / "current_game.json"
    export_path = tmp_path / "summary.json"

    assert controller.save_current_game(save_path) == save_path
    saved_state = controller.state
    controller.new_game(seed=11)
    controller.load_saved_game(save_path)
    assert controller.state == saved_state

    assert controller.export_current_summary(export_path) == export_path
    assert export_path.is_file()


def test_controller_rotates_between_local_multiplayer_boards() -> None:
    controller = GameController(MASTER_WORKBOOK, seed=12)
    controller.new_game(seed=12, player_count=2)
    match = controller.multiplayer
    assert match is not None
    first_deck_size = len(match.state.draw_pile)

    controller.build_neighborhood("west", BuildingCategory.RESIDENTIAL)
    controller.skip_building()
    controller.end_turn()

    assert match.state.active_player.id == "player_2"
    assert controller.state is match.state.players[1].game
    assert match.state.players[0].game.neighborhood("west").built
    assert not match.state.players[1].game.neighborhood("west").built
    assert len(controller.state.draw_pile) == first_deck_size
    assert controller.multiplayer_label().startswith("Joueur 2")


def test_controller_automatically_plays_configured_opponent_turn() -> None:
    controller = GameController(MASTER_WORKBOOK, seed=13)
    controller.new_game(
        seed=13,
        player_count=2,
        opponent_strategy=StrategyProfile.BALANCED,
    )
    match = controller.multiplayer
    assert match is not None

    controller.skip_neighborhood()
    controller.skip_building()
    controller.end_turn()

    assert match.state.total_player_turns == 2
    assert match.active_player.id == "player_1"
    assert controller.state is match.state.players[0].game
    assert controller.player_strategy_label("player_2") == "balanced"
    assert match.state.players[1].game.turn == 2
