"""Versioned JSON save games."""

from __future__ import annotations

import ast
import json
import random
from datetime import datetime, timezone
from pathlib import Path

from pydantic import Field, ValidationError

from simucite.domain.effects import ImmutableModel
from simucite.domain.enums import CardKind
from simucite.domain.models import MasterData
from simucite.domain.multiplayer import MultiplayerGameState
from simucite.domain.state import GameState
from simucite.engine.game import GameEngine
from simucite.engine.multiplayer import MultiplayerEngine

SAVE_SCHEMA_VERSION = 2


class SaveGameError(ValueError):
    """Raised when a save cannot be trusted or restored."""


class SaveGameEnvelope(ImmutableModel):
    """JSON envelope containing state and deterministic RNG position."""

    schema_version: int = Field(gt=0)
    saved_at: datetime
    workbook_name: str
    state: GameState
    rng_state: str


class MultiplayerSaveEnvelope(ImmutableModel):
    """Versioned local multiplayer state and shared RNG position."""

    schema_version: int = Field(gt=0)
    mode: str = "multiplayer"
    saved_at: datetime
    workbook_name: str
    state: MultiplayerGameState
    rng_state: str


def save_game(
    engine: GameEngine,
    state: GameState,
    path: str | Path,
) -> Path:
    """Atomically write a versioned save game."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    envelope = SaveGameEnvelope(
        schema_version=SAVE_SCHEMA_VERSION,
        saved_at=datetime.now(timezone.utc),
        workbook_name=engine.data.source.name,
        state=state,
        rng_state=repr(engine.random.getstate()),
    )
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(
        envelope.model_dump_json(indent=2),
        encoding="utf-8",
    )
    temporary.replace(target)
    return target


def load_game(
    data: MasterData,
    path: str | Path,
) -> tuple[GameEngine, GameState]:
    """Validate and restore a game and its exact RNG state."""
    source = Path(path)
    if not source.is_file():
        raise SaveGameError(f"Sauvegarde introuvable: {source}")
    try:
        envelope = SaveGameEnvelope.model_validate_json(
            source.read_text(encoding="utf-8")
        )
    except (OSError, ValidationError, json.JSONDecodeError) as exc:
        raise SaveGameError(f"Sauvegarde invalide: {exc}") from exc
    if envelope.schema_version != SAVE_SCHEMA_VERSION:
        raise SaveGameError(
            f"Version de sauvegarde {envelope.schema_version} non prise en "
            f"charge; version attendue: {SAVE_SCHEMA_VERSION}."
        )
    _validate_references(data, envelope.state)
    engine = GameEngine(data, envelope.state.seed)
    try:
        rng_state = ast.literal_eval(envelope.rng_state)
        engine.random.setstate(rng_state)
    except (SyntaxError, ValueError, TypeError) as exc:
        raise SaveGameError("État aléatoire invalide dans la sauvegarde.") from exc
    return engine, envelope.state


def save_multiplayer_game(
    match: MultiplayerEngine,
    path: str | Path,
) -> Path:
    """Atomically save a local multiplayer match."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    envelope = MultiplayerSaveEnvelope(
        schema_version=SAVE_SCHEMA_VERSION,
        saved_at=datetime.now(timezone.utc),
        workbook_name=match.data.source.name,
        state=match.state,
        rng_state=repr(match.engine.random.getstate()),
    )
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(envelope.model_dump_json(indent=2), encoding="utf-8")
    temporary.replace(target)
    return target


def load_multiplayer_game(
    data: MasterData,
    path: str | Path,
) -> MultiplayerEngine:
    """Validate and restore a local multiplayer match."""
    source = Path(path)
    if not source.is_file():
        raise SaveGameError(f"Sauvegarde introuvable: {source}")
    try:
        envelope = MultiplayerSaveEnvelope.model_validate_json(
            source.read_text(encoding="utf-8")
        )
    except (OSError, ValidationError, json.JSONDecodeError) as exc:
        raise SaveGameError(f"Sauvegarde multijoueur invalide: {exc}") from exc
    if envelope.schema_version != SAVE_SCHEMA_VERSION:
        raise SaveGameError(
            f"Version de sauvegarde {envelope.schema_version} non prise en "
            f"charge; version attendue: {SAVE_SCHEMA_VERSION}."
        )
    for player in envelope.state.players:
        _validate_references(data, player.game)
    shared_state = envelope.state.active_player.game.model_copy(
        update={
            "draw_pile": envelope.state.draw_pile,
            "discard_pile": envelope.state.discard_pile,
        }
    )
    _validate_references(data, shared_state)
    try:
        rng = random.Random()
        rng.setstate(ast.literal_eval(envelope.rng_state))
    except (SyntaxError, ValueError, TypeError) as exc:
        raise SaveGameError("État aléatoire invalide dans la sauvegarde.") from exc
    return MultiplayerEngine.restore(data, envelope.state, rng)


def _validate_references(data: MasterData, state: GameState) -> None:
    building_ids = {building.id for building in data.buildings}
    event_ids = {event.id for event in data.events}
    objective_ids = {objective.id for objective in data.objectives}

    for neighborhood in state.neighborhoods:
        for slot in neighborhood.slots:
            if slot.building_id is not None and slot.building_id not in building_ids:
                raise SaveGameError(
                    f"Bâtiment inconnu dans la sauvegarde: {slot.building_id}."
                )
    cards = [*state.draw_pile, *state.discard_pile]
    if state.current_card is not None:
        cards.append(state.current_card)
    for card in cards:
        valid_ids = building_ids if card.kind is CardKind.BUILDING else event_ids
        if card.id not in valid_ids:
            raise SaveGameError(f"Carte inconnue dans la sauvegarde: {card.id}.")
    if state.pending_choice is not None:
        source_ids = building_ids | event_ids
        if state.pending_choice.source_id not in source_ids:
            raise SaveGameError(
                "Source de choix inconnue dans la sauvegarde: "
                f"{state.pending_choice.source_id}."
            )
    for objective_id in (
        *state.objective_deck,
        *state.visible_objectives,
        *state.won_objectives,
    ):
        if objective_id not in objective_ids:
            raise SaveGameError(f"Objectif inconnu dans la sauvegarde: {objective_id}.")
