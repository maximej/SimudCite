"""Typed mutable game state and immutable resolution logs."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from simucite.domain.effects import ChoiceOption, ImmutableModel, ResourceValues
from simucite.domain.enums import (
    BuildingCategory,
    BuildingLevel,
    CardKind,
    ChoiceContext,
    GameOutcome,
    LogAction,
    NeighborhoodOrientation,
    Resource,
    TurnPhase,
)
from simucite.domain.models import CARD_ID_PATTERN, SLOTS_PER_NEIGHBORHOOD


class SlotAddress(ImmutableModel):
    """Stable address of one building slot."""

    neighborhood_id: str = Field(pattern=CARD_ID_PATTERN)
    slot_index: int = Field(ge=0, lt=SLOTS_PER_NEIGHBORHOOD)


class SlotState(BaseModel):
    """Mutable content of one explicit board slot."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    index: int = Field(ge=0, lt=SLOTS_PER_NEIGHBORHOOD)
    facing_neighborhood_ids: tuple[str, ...] = Field(default=(), max_length=2)
    x: int
    y: int
    building_id: str | None = Field(default=None, pattern=CARD_ID_PATTERN)
    disabled_until_turn: int | None = Field(default=None, gt=0)


class NeighborhoodState(BaseModel):
    """Mutable construction state of one neighborhood."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    id: str = Field(pattern=CARD_ID_PATTERN)
    orientation: NeighborhoodOrientation | None = None
    built: bool = False
    category: BuildingCategory | None = None
    slots: list[SlotState]

    @model_validator(mode="after")
    def validate_slots(self) -> NeighborhoodState:
        indexes = [slot.index for slot in self.slots]
        if sorted(indexes) != list(range(SLOTS_PER_NEIGHBORHOOD)):
            raise ValueError("a neighborhood must contain slots 0 through 2")
        if len(set(indexes)) != SLOTS_PER_NEIGHBORHOOD:
            raise ValueError("slot indexes must be unique")
        if not self.built and self.category is not None:
            raise ValueError("an unbuilt neighborhood cannot have a category")
        if not self.built and self.orientation is not None:
            raise ValueError("an unbuilt neighborhood cannot have an orientation")
        if self.built and self.category is None:
            raise ValueError("a built neighborhood must have a category")
        if self.built and self.orientation is None:
            raise ValueError("a built neighborhood must have an orientation")
        return self


class ResolutionLogEntry(ImmutableModel):
    """One structured and display-ready resolution step."""

    sequence: int = Field(gt=0)
    turn: int = Field(gt=0)
    action: LogAction
    message: str = Field(min_length=1)
    source_id: str | None = None
    neighborhood_id: str | None = None
    slot_index: int | None = Field(
        default=None,
        ge=0,
        lt=SLOTS_PER_NEIGHBORHOOD,
    )
    resource: Resource | None = None
    before: int | None = None
    delta: int | None = None
    after: int | None = None


class CardRef(ImmutableModel):
    """One concrete card in the shuffled draw pile."""

    kind: CardKind
    id: str = Field(pattern=CARD_ID_PATTERN)


class PendingChoice(ImmutableModel):
    """A required A/B resolution."""

    context: ChoiceContext
    source_id: str = Field(pattern=CARD_ID_PATTERN)
    options: tuple[ChoiceOption, ChoiceOption]


class GameState(BaseModel):
    """Serializable state for the minimal deterministic engine."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    schema_version: int = Field(default=2, gt=0)
    seed: int
    turn: int = Field(default=1, gt=0)
    phase: TurnPhase = TurnPhase.NEIGHBORHOOD
    resources: ResourceValues
    neighborhoods: list[NeighborhoodState]
    draw_pile: list[CardRef] = Field(default_factory=list)
    discard_pile: list[CardRef] = Field(default_factory=list)
    current_card: CardRef | None = None
    draws_this_turn: int = Field(default=0, ge=0)
    pending_choice: PendingChoice | None = None
    objective_deck: list[str] = Field(default_factory=list)
    visible_objectives: list[str] = Field(default_factory=list)
    won_objectives: list[str] = Field(default_factory=list)
    disabled_neighbor_level: BuildingLevel | None = None
    disabled_neighbor_until_turn: int | None = Field(default=None, gt=0)
    used_once_per_turn_effects: set[str] = Field(default_factory=set)
    outcome: GameOutcome | None = None
    end_reason: str | None = None
    log: list[ResolutionLogEntry] = Field(default_factory=list)

    def neighborhood(self, neighborhood_id: str) -> NeighborhoodState:
        """Return a neighborhood by stable identifier."""
        for neighborhood in self.neighborhoods:
            if neighborhood.id == neighborhood_id:
                return neighborhood
        raise KeyError(neighborhood_id)
