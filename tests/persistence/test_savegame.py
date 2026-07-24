"""Tests for versioned deterministic save games."""

import json
from pathlib import Path

import pytest

from simucite.data.workbook_loader import load_workbook
from simucite.domain.enums import BuildingCategory
from simucite.engine.game import GameEngine
from simucite.engine.multiplayer import MultiplayerEngine
from simucite.persistence.savegame import (
    SaveGameError,
    load_game,
    load_multiplayer_game,
    save_game,
    save_multiplayer_game,
)

MASTER_WORKBOOK = Path("data/Simulation de cités - Cartes.ods")


def test_save_and_load_preserve_state_and_rng(tmp_path: Path) -> None:
    data = load_workbook(MASTER_WORKBOOK)
    engine = GameEngine(data, seed=3030)
    state = engine.new_game()
    engine.build_neighborhood(state, "west", BuildingCategory.RESIDENTIAL)
    target = tmp_path / "game.json"

    save_game(engine, state, target)
    expected_next_random = engine.random.random()
    loaded_engine, loaded_state = load_game(data, target)

    assert loaded_state == state
    assert loaded_engine.random.random() == expected_next_random
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 2
    assert payload["state"]["schema_version"] == 2


def test_unknown_save_schema_is_rejected(tmp_path: Path) -> None:
    data = load_workbook(MASTER_WORKBOOK)
    engine = GameEngine(data, seed=3031)
    target = tmp_path / "future.json"
    save_game(engine, engine.new_game(), target)
    payload = json.loads(target.read_text(encoding="utf-8"))
    payload["schema_version"] = 999
    target.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(SaveGameError, match="999"):
        load_game(data, target)


def test_unknown_current_card_is_rejected(tmp_path: Path) -> None:
    data = load_workbook(MASTER_WORKBOOK)
    engine = GameEngine(data, seed=3032)
    target = tmp_path / "unknown_card.json"
    save_game(engine, engine.new_game(), target)
    payload = json.loads(target.read_text(encoding="utf-8"))
    payload["state"]["current_card"] = {
        "kind": "building",
        "id": "batiment_inconnu",
    }
    target.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(SaveGameError, match="batiment_inconnu"):
        load_game(data, target)


def test_multiplayer_save_preserves_players_shared_deck_and_rng(
    tmp_path: Path,
) -> None:
    data = load_workbook(MASTER_WORKBOOK)
    match = MultiplayerEngine(data, seed=4040, player_count=2)
    match.act(
        lambda engine, state: engine.build_neighborhood(
            state,
            "west",
            BuildingCategory.RESIDENTIAL,
        )
    )
    target = tmp_path / "multiplayer.json"

    save_multiplayer_game(match, target)
    expected_next_random = match.engine.random.random()
    loaded = load_multiplayer_game(data, target)

    assert loaded.state == match.state
    assert loaded.active_player.game.neighborhood("west").built
    assert not loaded.state.players[1].game.neighborhood("west").built
    assert loaded.engine.random.random() == expected_next_random
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["mode"] == "multiplayer"
