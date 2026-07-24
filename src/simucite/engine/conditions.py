"""Evaluation of structured event and objective conditions."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable

from simucite.domain.effects import ConditionSpec
from simucite.domain.enums import (
    BuildingCategory,
    BuildingLevel,
    ComparisonOperator,
    ConditionId,
    Resource,
)
from simucite.domain.models import BuildingDefinition
from simucite.domain.state import GameState
from simucite.engine.actions import GameRuleError

BuildingLookup = Callable[[str], BuildingDefinition]


def compare(left: int, operator: ComparisonOperator, right: int) -> bool:
    """Apply a validated comparison operator."""
    comparisons = {
        ComparisonOperator.EQUAL: left == right,
        ComparisonOperator.GREATER_THAN: left > right,
        ComparisonOperator.GREATER_THAN_OR_EQUAL: left >= right,
        ComparisonOperator.LESS_THAN: left < right,
        ComparisonOperator.LESS_THAN_OR_EQUAL: left <= right,
    }
    return comparisons[operator]


def built_buildings(
    state: GameState,
    lookup: BuildingLookup,
) -> tuple[BuildingDefinition, ...]:
    """Return every building currently present on the board."""
    return tuple(
        lookup(slot.building_id)
        for neighborhood in state.neighborhoods
        for slot in neighborhood.slots
        if slot.building_id is not None
    )


def evaluate_condition(
    condition: ConditionSpec,
    state: GameState,
    lookup: BuildingLookup,
) -> bool:
    """Evaluate any condition identifier present in the master workbook."""
    condition_id = condition.condition_id
    buildings = built_buildings(state, lookup)

    if condition_id is ConditionId.RESOURCE_THRESHOLD:
        resource, operator, value = _threshold_parts(condition)
        threshold_met = compare(
            getattr(state.resources, resource.value),
            operator,
            value,
        )
        return threshold_met and (
            condition.count is None or len(buildings) >= condition.count
        )
    if condition_id is ConditionId.RESOURCE_COMPARISON:
        resource, operator = _comparison_parts(condition)
        if condition.other_resource is None:
            raise GameRuleError("La condition doit préciser une seconde ressource.")
        left = getattr(state.resources, resource.value)
        resource_comparison = compare(
            left,
            operator,
            getattr(state.resources, condition.other_resource.value),
        )
        threshold_comparison = condition.value is None or compare(
            left, operator, condition.value
        )
        return (
            resource_comparison
            and threshold_comparison
            and (condition.count is None or len(buildings) >= condition.count)
        )
    if condition_id is ConditionId.FULL_NEIGHBORHOOD_COUNT:
        required = _required_count(condition)
        actual = sum(
            1
            for neighborhood in state.neighborhoods
            if neighborhood.built
            and all(slot.building_id is not None for slot in neighborhood.slots)
        )
        return actual >= required
    if condition_id is ConditionId.BUILDING_LEVEL_COUNT:
        required = _required_count(condition)
        level = condition.level or _level_from_parameter(condition.parameter)
        return sum(building.level is level for building in buildings) >= required
    if condition_id is ConditionId.BUILDING_CATEGORY_COMPARISON:
        if condition.operator is None or not condition.parameter:
            raise GameRuleError("Comparaison de catégories incomplète.")
        left_name, right_name = condition.parameter.split(",", maxsplit=1)
        counts = Counter(building.category for building in buildings)
        return compare(
            counts[BuildingCategory(left_name)],
            condition.operator,
            counts[BuildingCategory(right_name)],
        )
    if condition_id is ConditionId.BUILDING_CATEGORY_LEVEL_SET:
        required_pairs = {
            (BuildingCategory(category), BuildingLevel(level))
            for category, level in (
                item.split(":", maxsplit=1)
                for item in _required_parameter(condition).split(",")
            )
        }
        actual_pairs = {(building.category, building.level) for building in buildings}
        return required_pairs <= actual_pairs and (
            condition.count is None or len(buildings) >= condition.count
        )
    if condition_id is ConditionId.SAME_CATEGORY_IN_NEIGHBORHOOD:
        required = _required_count(condition)
        required_neighborhoods = int(condition.parameter or "1")
        category_neighborhoods_met = (
            sum(
                max(
                    Counter(
                        lookup(slot.building_id).category
                        for slot in neighborhood.slots
                        if slot.building_id is not None
                    ).values(),
                    default=0,
                )
                >= required
                for neighborhood in state.neighborhoods
                if neighborhood.built
            )
            >= required_neighborhoods
        )
        return category_neighborhoods_met and (
            condition.value is None or len(buildings) >= condition.value
        )
    if condition_id is ConditionId.SPECIALIZED_NEIGHBORHOOD_SET:
        required_categories = tuple(
            BuildingCategory(value)
            for value in _required_parameter(condition).split(",")
        )
        required_each = condition.count or 1
        actual_categories = Counter(
            neighborhood.category
            for neighborhood in state.neighborhoods
            if neighborhood.built
            and neighborhood.category is not None
            and all(
                slot.building_id is not None
                and lookup(slot.building_id).category is neighborhood.category
                for slot in neighborhood.slots
            )
        )
        categories_met = all(
            actual_categories[category] >= required_each
            for category in required_categories
        )
        return categories_met and (
            condition.value is None or len(buildings) >= condition.value
        )
    if condition_id is ConditionId.BUILDING_COUNT:
        return len(buildings) >= _required_count(condition)
    if condition_id is ConditionId.RESOURCE_PAIR_THRESHOLD:
        thresholds_met = all(
            compare(
                getattr(state.resources, resource_name),
                ComparisonOperator(operator),
                int(value),
            )
            for resource_name, operator, value in (
                item.split(":", maxsplit=2)
                for item in _required_parameter(condition).split(",")
            )
        )
        return thresholds_met and (
            condition.count is None or len(buildings) >= condition.count
        )
    if condition_id is ConditionId.UNIQUE_BUILDING_COUNT:
        return sum(
            building.category is BuildingCategory.UNIQUE for building in buildings
        ) >= _required_count(condition)
    raise GameRuleError(f"Condition non prise en charge: {condition_id.value}.")


def _threshold_parts(
    condition: ConditionSpec,
) -> tuple[Resource, ComparisonOperator, int]:
    if (
        condition.resource is None
        or condition.operator is None
        or condition.value is None
    ):
        raise GameRuleError("Condition de seuil incomplète.")
    return condition.resource, condition.operator, condition.value


def _comparison_parts(
    condition: ConditionSpec,
) -> tuple[Resource, ComparisonOperator]:
    if condition.resource is None or condition.operator is None:
        raise GameRuleError("Condition de comparaison incomplète.")
    return condition.resource, condition.operator


def _required_count(condition: ConditionSpec) -> int:
    count = condition.count if condition.count is not None else condition.value
    if count is None:
        raise GameRuleError("La condition doit préciser une quantité.")
    return count


def _required_parameter(condition: ConditionSpec) -> str:
    if not condition.parameter:
        raise GameRuleError("La condition doit préciser un paramètre.")
    return condition.parameter


def _level_from_parameter(parameter: str | None) -> BuildingLevel:
    if not parameter:
        raise GameRuleError("La condition doit préciser un niveau.")
    value = parameter.removeprefix("level:")
    return BuildingLevel(value)
