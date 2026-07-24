"""Immutable business models loaded from the editorial workbook."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, model_validator

from simucite.domain.effects import (
    ChoiceOption,
    ConditionSpec,
    EffectSpec,
    ImmutableModel,
    NeighborEffect,
    ResourceCost,
    ResourceValues,
)
from simucite.domain.enums import (
    BuildingCategory,
    BuildingLevel,
    NeighborhoodOrientation,
)

CARD_ID_PATTERN = r"^[a-z][a-z0-9_]*$"
NEIGHBORHOOD_COUNT = 7
SLOTS_PER_NEIGHBORHOOD = 3


class GameSettings(ImmutableModel):
    """Configurable game settings from the workbook."""

    starting_money: int = Field(ge=0)
    starting_happiness: int = Field(ge=0)
    starting_population: int = Field(ge=0)
    starting_employment: int = Field(ge=0)
    starting_crime: int = Field(ge=0)
    starting_pollution: int = Field(ge=0)
    max_draws_per_turn: int = Field(gt=0)
    pollution_limit: int = Field(gt=0)
    crime_limit: int = Field(gt=0)
    resource_max: int = Field(gt=0)
    objectives_to_win: int = Field(gt=0)
    multiplayer_objectives_to_win: int = Field(gt=0)
    population_syncs_employment: bool
    population_cost_syncs_employment: bool
    crime_money_penalty_threshold: int = Field(ge=0)
    crime_happiness_penalty_threshold: int = Field(ge=0)
    money_crime_growth_threshold: int = Field(ge=0)
    pollution_population_penalty_threshold: int = Field(ge=0)
    pollution_happiness_penalty_threshold: int = Field(ge=0)
    population_money_bonus_threshold: int = Field(ge=0)
    population_happiness_bonus_threshold: int = Field(ge=0)
    population_growth_employment_threshold: int = Field(ge=0)
    population_growth_happiness_threshold: int = Field(ge=0)
    employment_happiness_bonus_threshold: int = Field(ge=0)
    employment_happiness_penalty_threshold: int = Field(ge=0)
    happiness_population_penalty_threshold: int = Field(ge=0)

    @property
    def starting_resources(self) -> ResourceValues:
        """Return starting values in the common resource representation."""
        return ResourceValues(
            money=self.starting_money,
            happiness=self.starting_happiness,
            population=self.starting_population,
            employment=self.starting_employment,
            crime=self.starting_crime,
            pollution=self.starting_pollution,
        )


class BuildingDefinition(ImmutableModel):
    """A building card definition."""

    id: str = Field(pattern=CARD_ID_PATTERN)
    name: str = Field(min_length=1)
    category: BuildingCategory
    level: BuildingLevel
    copies: int = Field(ge=0)
    cost: ResourceCost
    immediate: ResourceValues
    neighbor_effects: tuple[NeighborEffect, ...] = ()
    choices: tuple[ChoiceOption, ...] = ()
    district_effects: tuple[EffectSpec, ...] = ()
    unique_effects: tuple[EffectSpec, ...] = ()
    preferred_neighborhood: BuildingCategory | None = None
    is_unique: bool = False
    enabled: bool = True
    notes: str = ""

    @model_validator(mode="after")
    def validate_unique_identity(self) -> BuildingDefinition:
        """Keep unique category, level, and flag consistent."""
        unique_markers = (
            self.category is BuildingCategory.UNIQUE,
            self.level is BuildingLevel.UNIQUE,
            self.is_unique,
        )
        if len(set(unique_markers)) != 1:
            raise ValueError(
                "category, level and is_unique must consistently identify "
                "a unique building"
            )
        return self


class EventDefinition(ImmutableModel):
    """An event card definition."""

    id: str = Field(pattern=CARD_ID_PATTERN)
    name: str = Field(min_length=1)
    copies: int = Field(gt=0)
    general_effect: EffectSpec
    base_penalty: EffectSpec
    aggravation_condition: ConditionSpec
    aggravated_effect: EffectSpec
    choice_a: ChoiceOption
    choice_b: ChoiceOption
    enabled: bool = True
    notes: str = ""


class ObjectiveDefinition(ImmutableModel):
    """An objective card definition."""

    id: str = Field(pattern=CARD_ID_PATTERN)
    name: str = Field(min_length=1)
    copies: int = Field(gt=0)
    condition: ConditionSpec
    description: str = Field(min_length=1)
    enabled: bool = True
    notes: str = ""


class NeighborhoodSlotDefinition(ImmutableModel):
    """One V2 building slot and the neighborhoods it faces."""

    neighborhood_id: str = Field(pattern=CARD_ID_PATTERN)
    category: BuildingCategory | None = None
    orientation: NeighborhoodOrientation
    slot_index: int = Field(ge=0, lt=SLOTS_PER_NEIGHBORHOOD)
    facing_neighborhood_ids: tuple[str, ...] = Field(max_length=2)
    x: int
    y: int


class MasterData(ImmutableModel):
    """Complete validated data used to create game sessions."""

    source: Path
    settings: GameSettings
    buildings: tuple[BuildingDefinition, ...]
    events: tuple[EventDefinition, ...]
    objectives: tuple[ObjectiveDefinition, ...]
    neighborhood_slots: tuple[NeighborhoodSlotDefinition, ...]
