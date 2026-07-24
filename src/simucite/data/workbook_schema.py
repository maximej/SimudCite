"""Pydantic schemas matching the normalized workbook sheets."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from simucite.domain.enums import (
    BuildingCategory,
    BuildingLevel,
    ComparisonOperator,
    ConditionId,
    EffectId,
    NeighborFilter,
    NeighborScope,
    Resource,
)
from simucite.domain.models import CARD_ID_PATTERN


class WorkbookRow(BaseModel):
    """Strict base model for one spreadsheet row."""

    model_config = ConfigDict(extra="forbid")


class SettingRow(WorkbookRow):
    """One typed setting."""

    key: str = Field(pattern=CARD_ID_PATTERN)
    value: object
    type: str = Field(pattern=r"^(int|bool|str)$")
    description: str


class BuildingRow(WorkbookRow):
    """Flat representation of a building definition."""

    id: str = Field(pattern=CARD_ID_PATTERN)
    name: str = Field(min_length=1)
    category: BuildingCategory
    level: BuildingLevel
    copies: int = Field(ge=0)
    enabled: bool
    is_unique: bool
    cost_population: int = Field(ge=0)
    cost_money: int = Field(ge=0)
    cost_happiness: int = Field(ge=0)
    cost_pollution: int = Field(ge=0)
    cost_crime: int = Field(ge=0)
    cost_employment: int = Field(ge=0)
    immediate_population: int
    immediate_money: int
    immediate_happiness: int
    immediate_pollution: int
    immediate_crime: int
    immediate_employment: int
    neighbor_resource: Resource | None = None
    neighbor_amount: int | None = None
    neighbor_filter: NeighborFilter | None = None
    neighbor_scope: NeighborScope | None = None
    choice_a_label: str | None = None
    choice_a_effect_id: EffectId | None = None
    choice_a_resource: Resource | None = None
    choice_a_amount: int | None = None
    choice_a_parameter: str | None = None
    choice_b_label: str | None = None
    choice_b_effect_id: EffectId | None = None
    choice_b_resource: Resource | None = None
    choice_b_amount: int | None = None
    choice_b_parameter: str | None = None
    district_effect_id: EffectId | None = None
    district_resource: Resource | None = None
    district_amount: int | None = None
    district_parameter: str | None = None
    unique_effect_id: EffectId | None = None
    unique_effect_parameter: str | None = None
    preferred_neighborhood: BuildingCategory | None = None
    notes: str | None = None


class EventRow(WorkbookRow):
    """Flat representation of an event definition."""

    id: str = Field(pattern=CARD_ID_PATTERN)
    name: str = Field(min_length=1)
    copies: int = Field(gt=0)
    enabled: bool
    general_effect_id: EffectId
    general_resource: Resource | None = None
    general_amount: int | None = None
    general_parameter: str | None = None
    aggravation_condition_id: ConditionId
    condition_resource: Resource | None = None
    condition_operator: ComparisonOperator | None = None
    condition_value: int | None = None
    condition_other_resource: Resource | None = None
    condition_parameter: str | None = None
    aggravated_effect_id: EffectId
    aggravated_resource: Resource | None = None
    aggravated_amount: int | None = None
    aggravated_parameter: str | None = None
    choice_a_label: str
    choice_a_effect_id: EffectId
    choice_a_resource: Resource | None = None
    choice_a_amount: int | None = None
    choice_a_parameter: str | None = None
    choice_b_label: str
    choice_b_effect_id: EffectId
    choice_b_resource: Resource | None = None
    choice_b_amount: int | None = None
    choice_b_parameter: str | None = None
    notes: str | None = None
    base_penalty_resource: Resource
    base_penalty_amount: int


class ObjectiveRow(WorkbookRow):
    """Flat representation of an objective definition."""

    id: str = Field(pattern=CARD_ID_PATTERN)
    name: str = Field(min_length=1)
    copies: int = Field(gt=0)
    enabled: bool
    condition_id: ConditionId
    condition_resource: Resource | None = None
    condition_operator: ComparisonOperator | None = None
    condition_value: int | None = None
    condition_other_resource: Resource | None = None
    condition_category: BuildingCategory | None = None
    condition_level: BuildingLevel | None = None
    condition_count: int | None = Field(default=None, ge=0)
    condition_parameter: str | None = None
    description: str = Field(min_length=1)
    notes: str | None = None


class NeighborhoodRow(WorkbookRow):
    """Flat representation of an explicit neighborhood slot."""

    neighborhood_id: str = Field(pattern=CARD_ID_PATTERN)
    category: BuildingCategory | None = None
    slot_index: int = Field(ge=0, lt=6)
    adjacent_neighborhood_id: str | None = Field(
        default=None,
        pattern=CARD_ID_PATTERN,
    )
    adjacent_slot_index: int | None = Field(default=None, ge=0, lt=6)
    x: int
    y: int
