"""Typed state for local turn-based multiplayer matches."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from simucite.domain.models import CARD_ID_PATTERN
from simucite.domain.state import CardRef, GameState


class PlayerState(BaseModel):
    """One player's isolated arrondissement and personal progression."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    id: str = Field(pattern=CARD_ID_PATTERN)
    name: str = Field(min_length=1)
    game: GameState
    eliminated: bool = False


class MultiplayerGameState(BaseModel):
    """Shared match state around two to four personal game states."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    schema_version: int = Field(default=2, gt=0)
    seed: int
    players: list[PlayerState] = Field(min_length=2, max_length=4)
    active_player_index: int = Field(default=0, ge=0)
    draw_pile: list[CardRef]
    discard_pile: list[CardRef] = Field(default_factory=list)
    objective_deck: list[str]
    visible_objectives: list[str] = Field(min_length=1, max_length=3)
    total_player_turns: int = Field(default=0, ge=0)
    winner_player_id: str | None = Field(default=None, pattern=CARD_ID_PATTERN)
    end_reason: str | None = None

    @model_validator(mode="after")
    def validate_match(self) -> MultiplayerGameState:
        if self.active_player_index >= len(self.players):
            raise ValueError("active_player_index must reference a player")
        ids = [player.id for player in self.players]
        if len(ids) != len(set(ids)):
            raise ValueError("player identifiers must be unique")
        if self.winner_player_id is not None and self.winner_player_id not in ids:
            raise ValueError("winner_player_id must reference a player")
        return self

    @property
    def ended(self) -> bool:
        return self.winner_player_id is not None

    @property
    def active_player(self) -> PlayerState:
        return self.players[self.active_player_index]
