"""Enumerations shared by data loading and game rules."""

from enum import Enum


class StringEnum(str, Enum):
    """Python 3.10-compatible string enum."""


class Resource(StringEnum):
    """District-wide resources."""

    POPULATION = "population"
    MONEY = "money"
    HAPPINESS = "happiness"
    POLLUTION = "pollution"
    CRIME = "crime"
    EMPLOYMENT = "employment"


class BuildingCategory(StringEnum):
    """Building and neighborhood specializations."""

    RESIDENTIAL = "residential"
    COMMERCIAL = "commercial"
    INDUSTRIAL = "industrial"
    UNIQUE = "unique"


class BuildingLevel(StringEnum):
    """Building levels."""

    LEVEL_I = "I"
    LEVEL_II = "II"
    LEVEL_III = "III"
    UNIQUE = "unique"


class NeighborhoodOrientation(StringEnum):
    """Fixed orientation of the three building positions on a neighborhood."""

    UP = "up"
    DOWN = "down"


class NeighborScope(StringEnum):
    """Explicit scopes supported by neighborhood effects."""

    LINKED = "linked"
    LOCAL = "local"


class NeighborFilter(StringEnum):
    """Building categories accepted by a neighborhood effect."""

    RESIDENTIAL = "residential"
    COMMERCIAL = "commercial"
    INDUSTRIAL = "industrial"
    RESIDENTIAL_OR_COMMERCIAL = "residential_or_commercial"


class ComparisonOperator(StringEnum):
    """Operators available to structured conditions."""

    EQUAL = "eq"
    GREATER_THAN = "gt"
    GREATER_THAN_OR_EQUAL = "gte"
    LESS_THAN = "lt"
    LESS_THAN_OR_EQUAL = "lte"


class EffectId(StringEnum):
    """Effect handlers supported by the deterministic engine contract."""

    RESOURCE_CHANGE = "resource_change"
    RESOURCE_PER_BUILDING = "resource_per_building"
    RESOURCE_PER_NEIGHBORHOOD_WITH_CATEGORY = "resource_per_neighborhood_with_category"
    RESOURCE_PER_SPECIALIZED_NEIGHBORHOOD = "resource_per_specialized_neighborhood"
    PAY_RESOURCE = "pay_resource"
    DISABLE_BUILDING = "disable_building"
    DISABLE_NEIGHBOR_EFFECTS_BY_LEVEL = "disable_neighbor_effects_by_level"
    DISABLE_BUILDING_BY_LEVEL = "disable_building_by_level"
    IGNORE_POPULATION_COST = "ignore_population_cost"
    IGNORE_EVENTS = "ignore_events"
    IGNORE_RESOURCE_INCREASE_ONCE_PER_TURN = "ignore_resource_increase_once_per_turn"
    OBJECTIVE_REWARD = "objective_reward"
    IGNORE_EMPLOYMENT_COST = "ignore_employment_cost"
    SET_MAX_DRAWS_PER_TURN = "set_max_draws_per_turn"


class ConditionId(StringEnum):
    """Condition handlers supported by the deterministic engine contract."""

    RESOURCE_THRESHOLD = "resource_threshold"
    RESOURCE_COMPARISON = "resource_comparison"
    FULL_NEIGHBORHOOD_COUNT = "full_neighborhood_count"
    BUILDING_LEVEL_COUNT = "building_level_count"
    BUILDING_CATEGORY_COMPARISON = "building_category_comparison"
    BUILDING_CATEGORY_LEVEL_SET = "building_category_level_set"
    SAME_CATEGORY_IN_NEIGHBORHOOD = "same_category_in_neighborhood"
    SPECIALIZED_NEIGHBORHOOD_SET = "specialized_neighborhood_set"
    BUILDING_COUNT = "building_count"
    RESOURCE_PAIR_THRESHOLD = "resource_pair_threshold"
    UNIQUE_BUILDING_COUNT = "unique_building_count"


class TurnPhase(StringEnum):
    """Phases implemented by the game engine."""

    NEIGHBORHOOD = "neighborhood"
    BUILDING = "building"
    OBJECTIVES = "objectives"
    ENDED = "ended"


class LogAction(StringEnum):
    """Machine-readable resolution log actions."""

    GAME_STARTED = "game_started"
    NEIGHBORHOOD_BUILT = "neighborhood_built"
    NEIGHBORHOOD_SKIPPED = "neighborhood_skipped"
    COST_PAID = "cost_paid"
    COST_WAIVED = "cost_waived"
    BUILDING_PLACED = "building_placed"
    BUILDING_SKIPPED = "building_skipped"
    RESOURCE_CHANGED = "resource_changed"
    POPULATION_EMPLOYMENT_SYNC = "population_employment_sync"
    NEIGHBOR_EFFECT = "neighbor_effect"
    DISTRICT_EFFECT = "district_effect"
    CARD_DRAWN = "card_drawn"
    CARD_DISCARDED = "card_discarded"
    EVENT_RESOLVED = "event_resolved"
    EFFECT_IGNORED = "effect_ignored"
    CHOICE_REQUIRED = "choice_required"
    CHOICE_RESOLVED = "choice_resolved"
    OBJECTIVE_COMPLETED = "objective_completed"
    OBJECTIVE_REPLACED = "objective_replaced"
    GAME_WON = "game_won"
    GAME_LOST = "game_lost"
    TURN_INCOME = "turn_income"
    TURN_PRESSURE = "turn_pressure"
    TURN_ENDED = "turn_ended"


class CardKind(StringEnum):
    """Kinds of cards sharing the draw pile."""

    BUILDING = "building"
    EVENT = "event"


class ChoiceContext(StringEnum):
    """Resolution to continue after an A/B choice."""

    BUILDING = "building"
    EVENT = "event"


class GameOutcome(StringEnum):
    """Terminal solo outcomes."""

    VICTORY = "victory"
    DEFEAT = "defeat"


class StrategyProfile(StringEnum):
    """Deterministic automated-player profiles available for J7."""

    RANDOM = "random"
    BALANCED = "balanced"
    PRUDENT = "prudent"
    GROWTH = "growth"
    SPECIALIST = "specialist"
