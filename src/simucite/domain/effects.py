"""Typed effect and condition specifications."""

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


class ImmutableModel(BaseModel):
    """Base class for immutable domain values."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class ResourceValues(ImmutableModel):
    """Values for all six district resources."""

    population: int = 0
    money: int = 0
    happiness: int = 0
    pollution: int = 0
    crime: int = 0
    employment: int = 0


class ResourceCost(ResourceValues):
    """A fully payable building cost."""

    population: int = Field(default=0, ge=0)
    money: int = Field(default=0, ge=0)
    happiness: int = Field(default=0, ge=0)
    pollution: int = Field(default=0, ge=0)
    crime: int = Field(default=0, ge=0)
    employment: int = Field(default=0, ge=0)


class NeighborEffect(ImmutableModel):
    """Resource variation multiplied by matching neighboring buildings."""

    resource: Resource
    amount_per_building: int
    scope: NeighborScope
    category_filter: NeighborFilter | None = None


class EffectSpec(ImmutableModel):
    """An explicitly identified effect with typed common parameters."""

    effect_id: EffectId
    resource: Resource | None = None
    amount: int | None = None
    parameter: str | None = None


class ChoiceOption(EffectSpec):
    """A labelled player choice."""

    label: str


class ConditionSpec(ImmutableModel):
    """An explicitly identified condition with typed common parameters."""

    condition_id: ConditionId
    resource: Resource | None = None
    operator: ComparisonOperator | None = None
    value: int | None = None
    other_resource: Resource | None = None
    category: BuildingCategory | None = None
    level: BuildingLevel | None = None
    count: int | None = None
    parameter: str | None = None
