"""Integration tests for local shared-deck multiplayer."""

from pathlib import Path

import pytest

from simucite.analytics.multiplayer_simulation import (
    simulate_multiplayer_game,
)
from simucite.data.workbook_loader import load_workbook
from simucite.domain.enums import (
    BuildingCategory,
    CardKind,
    NeighborhoodOrientation,
    TurnPhase,
)
from simucite.domain.models import MasterData
from simucite.domain.state import CardRef
from simucite.engine.multiplayer import MultiplayerEngine

MASTER_WORKBOOK = Path("data/Simulation de cités - Cartes.ods")


@pytest.fixture(scope="module")
def master_data() -> MasterData:
    return load_workbook(MASTER_WORKBOOK)


def test_multiplayer_starts_with_shared_deck_and_isolated_players(
    master_data: MasterData,
) -> None:
    match = MultiplayerEngine(master_data, seed=700, player_count=2)

    assert len(match.state.players) == 2
    assert len(match.state.draw_pile) == 90
    assert match.active_player.id == "player_1"
    assert match.state.players[0].game.resources == (
        match.state.players[1].game.resources
    )
    assert match.state.players[0].game.neighborhoods is not (
        match.state.players[1].game.neighborhoods
    )
    assert match.state.players[0].game.visible_objectives
    assert (
        match.state.players[0].game.visible_objectives
        == match.state.players[1].game.visible_objectives
        == match.state.visible_objectives
    )
    assert (
        match.state.players[0].game.objective_deck
        == match.state.players[1].game.objective_deck
        == match.state.objective_deck
    )


def test_multiplayer_rotates_and_preserves_board_isolation(
    master_data: MasterData,
) -> None:
    match = MultiplayerEngine(master_data, seed=701, player_count=2)
    match.act(
        lambda engine, state: engine.build_neighborhood(
            state,
            "west",
            BuildingCategory.RESIDENTIAL,
            NeighborhoodOrientation.UP,
        )
    )
    match.act(lambda engine, state: engine.skip_building(state))
    match.act(
        lambda engine, state: engine.end_turn(state),
        rotate_after=True,
    )

    assert match.active_player.id == "player_2"
    assert match.state.total_player_turns == 1
    assert match.state.players[0].game.neighborhood("west").built
    assert not match.state.players[1].game.neighborhood("west").built


def test_multiplayer_draw_and_discard_are_shared(
    master_data: MasterData,
) -> None:
    match = MultiplayerEngine(master_data, seed=702, player_count=2)
    initial_cards = len(match.state.draw_pile)
    match.state.draw_pile[-1] = CardRef(
        kind=CardKind.BUILDING,
        id="boutique",
    )
    match.act(lambda engine, state: engine.skip_neighborhood(state))
    match.act(lambda engine, state: engine.draw_card(state))
    match.act(lambda engine, state: engine.discard_current_building(state))

    assert len(match.state.draw_pile) < initial_cards
    assert match.state.discard_pile


def test_completed_objective_is_removed_and_replaced_for_every_player(
    master_data: MasterData,
) -> None:
    match = MultiplayerEngine(master_data, seed=705, player_count=2)
    match.state.visible_objectives = ["prosperite"]
    match.state.objective_deck = ["metropole"]
    game = match.active_state
    game.resources = game.resources.model_copy(update={"money": 18})
    game.phase = TurnPhase.OBJECTIVES

    match.act(
        lambda engine, state: engine.end_turn(state),
        rotate_after=True,
    )

    assert match.state.players[0].game.won_objectives == ["prosperite"]
    assert match.state.players[1].game.won_objectives == []
    assert match.state.visible_objectives == ["metropole"]
    assert all(
        player.game.visible_objectives == ["metropole"]
        for player in match.state.players
    )


def test_two_player_defeat_awards_match_to_survivor(
    master_data: MasterData,
) -> None:
    match = MultiplayerEngine(master_data, seed=703, player_count=2)
    game = match.active_state
    game.resources = game.resources.model_copy(update={"pollution": 15, "money": 0})
    game.phase = TurnPhase.OBJECTIVES

    match.act(
        lambda engine, state: engine.end_turn(state),
        rotate_after=True,
    )

    assert match.state.ended
    assert match.state.players[0].eliminated
    assert match.state.winner_player_id == "player_2"


def test_multiplayer_bot_match_is_reproducible(
    master_data: MasterData,
) -> None:
    first = simulate_multiplayer_game(master_data, seed=704)
    second = simulate_multiplayer_game(master_data, seed=704)

    assert first == second
    assert len(first.players) == 2
    assert first.total_player_turns > 0
