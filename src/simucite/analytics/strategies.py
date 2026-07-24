"""Typed J7 strategies and their legal-action adapter."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass, field
from random import Random

from simucite.domain.effects import ChoiceOption
from simucite.domain.enums import (
    BuildingCategory,
    BuildingLevel,
    CardKind,
    ConditionId,
    EffectId,
    NeighborhoodOrientation,
    Resource,
    StrategyProfile,
    TurnPhase,
)
from simucite.domain.models import BuildingDefinition, MasterData
from simucite.domain.state import GameState, SlotAddress
from simucite.engine.game import GameEngine


@dataclass(frozen=True)
class NeighborhoodDecision:
    """One legal neighborhood construction proposed to a strategy."""

    neighborhood_id: str
    category: BuildingCategory
    orientation: NeighborhoodOrientation
    connectivity: int


@dataclass(frozen=True)
class BuildingDecision:
    """One payable placement and optional matching-cost exemption."""

    address: SlotAddress
    free_cost_resource: Resource | None
    matching_category: bool
    local_same_category: int
    connectivity: int


@dataclass(frozen=True)
class ChoiceDecision:
    """One payable A/B option."""

    label: str
    option: ChoiceOption


@dataclass
class StrategyTelemetry:
    """Mutable counters explaining automated decisions without changing rules."""

    building_draws: Counter[str] = field(default_factory=Counter)
    building_built: Counter[str] = field(default_factory=Counter)
    building_discarded_strategy: Counter[str] = field(default_factory=Counter)
    building_unaffordable: Counter[str] = field(default_factory=Counter)
    building_no_slot: Counter[str] = field(default_factory=Counter)
    event_draws: Counter[str] = field(default_factory=Counter)
    choices: Counter[str] = field(default_factory=Counter)
    neighborhood_categories: Counter[str] = field(default_factory=Counter)


class AutomatedStrategy(ABC):
    """Pure decision contract; the adapter supplies only legal actions."""

    profile: StrategyProfile

    def __init__(self, data: MasterData, rng: Random, player_index: int) -> None:
        self.data = data
        self.rng = rng
        self.player_index = player_index
        self.objectives = {objective.id: objective for objective in data.objectives}

    @abstractmethod
    def choose_neighborhood(
        self,
        state: GameState,
        options: tuple[NeighborhoodDecision, ...],
    ) -> NeighborhoodDecision:
        """Choose one legal neighborhood configuration."""

    @abstractmethod
    def choose_building(
        self,
        state: GameState,
        building: BuildingDefinition,
        options: tuple[BuildingDecision, ...],
    ) -> BuildingDecision | None:
        """Choose a legal placement or deliberately discard the card."""

    def choose_choice(
        self,
        state: GameState,
        source_id: str,
        options: tuple[ChoiceDecision, ...],
    ) -> ChoiceDecision:
        """Choose the option with the best weighted resource effect."""
        del source_id
        return max(
            options,
            key=lambda decision: (
                self._choice_score(decision.option, state),
                decision.label == "A",
            ),
        )

    def _choice_score(self, option: ChoiceOption, state: GameState) -> float:
        del state
        if option.effect_id is EffectId.PAY_RESOURCE:
            assert option.resource is not None
            assert option.amount is not None
            return -option.amount * self._resource_weight(option.resource)
        if option.effect_id is EffectId.RESOURCE_CHANGE:
            assert option.resource is not None
            assert option.amount is not None
            return option.amount * self._resource_weight(option.resource)
        if option.effect_id in {
            EffectId.IGNORE_EVENTS,
            EffectId.IGNORE_POPULATION_COST,
            EffectId.IGNORE_EMPLOYMENT_COST,
            EffectId.IGNORE_RESOURCE_INCREASE_ONCE_PER_TURN,
            EffectId.SET_MAX_DRAWS_PER_TURN,
        }:
            return 8
        if option.effect_id in {
            EffectId.DISABLE_BUILDING,
            EffectId.DISABLE_BUILDING_BY_LEVEL,
            EffectId.DISABLE_NEIGHBOR_EFFECTS_BY_LEVEL,
        }:
            return -5
        return 0

    def _building_score(
        self,
        state: GameState,
        building: BuildingDefinition,
        option: BuildingDecision,
    ) -> float:
        score = 0.0
        for resource in Resource:
            weight = self._resource_weight(resource)
            score += getattr(building.immediate, resource.value) * weight
            cost = getattr(building.cost, resource.value)
            if option.free_cost_resource is resource:
                score += cost * weight
            else:
                score -= cost * weight
        score += 3 if option.matching_category else 0
        score += option.local_same_category * 0.7
        score += option.connectivity * 0.15
        if building.is_unique:
            score += 6
        score += len(building.unique_effects) * 3
        score += len(building.neighbor_effects)
        score += self._objective_bonus(state, building, option)
        return score

    def _objective_bonus(
        self,
        state: GameState,
        building: BuildingDefinition,
        option: BuildingDecision,
    ) -> float:
        score = 0.0
        for objective_id in state.visible_objectives:
            condition = self.objectives[objective_id].condition
            if condition.condition_id is ConditionId.BUILDING_COUNT:
                score += 1
            elif (
                condition.condition_id is ConditionId.UNIQUE_BUILDING_COUNT
                and building.is_unique
            ):
                score += 6
            elif (
                condition.condition_id is ConditionId.BUILDING_LEVEL_COUNT
                and condition.level is building.level
            ):
                score += 5
            elif (
                condition.condition_id is ConditionId.BUILDING_CATEGORY_LEVEL_SET
                and building.level is BuildingLevel.LEVEL_III
            ) or (
                condition.condition_id
                in {
                    ConditionId.SAME_CATEGORY_IN_NEIGHBORHOOD,
                    ConditionId.SPECIALIZED_NEIGHBORHOOD_SET,
                }
                and option.matching_category
            ):
                score += 4
            elif (
                condition.condition_id
                in {
                    ConditionId.RESOURCE_THRESHOLD,
                    ConditionId.RESOURCE_COMPARISON,
                }
                and condition.resource is not None
            ):
                score += max(
                    0,
                    getattr(building.immediate, condition.resource.value),
                )
        return score

    def _resource_weight(self, resource: Resource) -> float:
        return {
            Resource.POPULATION: 1.4,
            Resource.MONEY: 1.2,
            Resource.HAPPINESS: 1.3,
            Resource.EMPLOYMENT: 1.1,
            Resource.POLLUTION: -1.5,
            Resource.CRIME: -1.4,
        }[resource]


class BalancedStrategy(AutomatedStrategy):
    """Diversify neighborhoods and maximize total weighted card value."""

    profile = StrategyProfile.BALANCED

    def choose_neighborhood(
        self,
        state: GameState,
        options: tuple[NeighborhoodDecision, ...],
    ) -> NeighborhoodDecision:
        category_counts = Counter(
            neighborhood.category
            for neighborhood in state.neighborhoods
            if neighborhood.built
        )
        return max(
            options,
            key=lambda option: (
                -category_counts[option.category],
                option.connectivity,
                option.orientation is NeighborhoodOrientation.UP,
                option.neighborhood_id,
            ),
        )

    def choose_building(
        self,
        state: GameState,
        building: BuildingDefinition,
        options: tuple[BuildingDecision, ...],
    ) -> BuildingDecision | None:
        best = max(
            options,
            key=lambda option: self._building_score(state, building, option),
        )
        return best if self._building_score(state, building, best) >= -5 else None


class PrudentStrategy(BalancedStrategy):
    """Protect vital resources and avoid approaching risk-track limits."""

    profile = StrategyProfile.PRUDENT

    def choose_neighborhood(
        self,
        state: GameState,
        options: tuple[NeighborhoodDecision, ...],
    ) -> NeighborhoodDecision:
        category_counts = Counter(
            neighborhood.category
            for neighborhood in state.neighborhoods
            if neighborhood.built
        )

        def safety_score(category: BuildingCategory) -> float:
            score = -category_counts[category] * 2
            if category is BuildingCategory.RESIDENTIAL:
                score += 1
            elif category is BuildingCategory.COMMERCIAL:
                score -= state.resources.crime / 8
            else:
                score -= state.resources.pollution / 6
            return score

        return max(
            options,
            key=lambda option: (
                safety_score(option.category),
                option.connectivity,
                option.neighborhood_id,
            ),
        )

    def choose_building(
        self,
        state: GameState,
        building: BuildingDefinition,
        options: tuple[BuildingDecision, ...],
    ) -> BuildingDecision | None:
        projected_pollution = state.resources.pollution + building.immediate.pollution
        projected_crime = state.resources.crime + building.immediate.crime
        if (
            building.immediate.pollution > 0
            and projected_pollution >= self.data.settings.pollution_limit - 2
        ) or (
            building.immediate.crime > 0
            and projected_crime >= self.data.settings.crime_limit - 3
        ):
            return None
        best = max(
            options,
            key=lambda option: self._building_score(state, building, option),
        )
        return best

    def _resource_weight(self, resource: Resource) -> float:
        return {
            Resource.POPULATION: 2.0,
            Resource.MONEY: 1.8,
            Resource.HAPPINESS: 2.2,
            Resource.EMPLOYMENT: 1.5,
            Resource.POLLUTION: -3.0,
            Resource.CRIME: -2.8,
        }[resource]


class GrowthStrategy(BalancedStrategy):
    """Build aggressively to maximize population, employment and income."""

    profile = StrategyProfile.GROWTH

    def choose_neighborhood(
        self,
        state: GameState,
        options: tuple[NeighborhoodDecision, ...],
    ) -> NeighborhoodDecision:
        preferred = (
            BuildingCategory.RESIDENTIAL
            if state.resources.population <= state.resources.money
            else BuildingCategory.COMMERCIAL
        )
        return max(
            options,
            key=lambda option: (
                option.category is preferred,
                option.connectivity,
                option.neighborhood_id,
            ),
        )

    def choose_building(
        self,
        state: GameState,
        building: BuildingDefinition,
        options: tuple[BuildingDecision, ...],
    ) -> BuildingDecision | None:
        return max(
            options,
            key=lambda option: self._building_score(state, building, option),
        )

    def _resource_weight(self, resource: Resource) -> float:
        return {
            Resource.POPULATION: 2.3,
            Resource.MONEY: 2.0,
            Resource.HAPPINESS: 0.8,
            Resource.EMPLOYMENT: 1.8,
            Resource.POLLUTION: -0.6,
            Resource.CRIME: -0.5,
        }[resource]


class SpecialistStrategy(BalancedStrategy):
    """Concentrate construction in one data category while taking uniques."""

    profile = StrategyProfile.SPECIALIST

    def __init__(self, data: MasterData, rng: Random, player_index: int) -> None:
        super().__init__(data, rng, player_index)
        categories = (
            BuildingCategory.RESIDENTIAL,
            BuildingCategory.COMMERCIAL,
            BuildingCategory.INDUSTRIAL,
        )
        self.target_category = categories[(rng.randrange(3) + player_index) % 3]

    def choose_neighborhood(
        self,
        state: GameState,
        options: tuple[NeighborhoodDecision, ...],
    ) -> NeighborhoodDecision:
        return max(
            options,
            key=lambda option: (
                option.category is self.target_category,
                option.connectivity,
                option.neighborhood_id,
            ),
        )

    def choose_building(
        self,
        state: GameState,
        building: BuildingDefinition,
        options: tuple[BuildingDecision, ...],
    ) -> BuildingDecision | None:
        best = max(
            options,
            key=lambda option: (
                building.category is self.target_category or building.is_unique,
                self._building_score(state, building, option),
            ),
        )
        if (
            building.category is not self.target_category
            and not building.is_unique
            and state.draws_this_turn < self.data.settings.max_draws_per_turn
        ):
            return None
        return best


class RandomStrategy(AutomatedStrategy):
    """Reproducible J6 reference making no value-based decision."""

    profile = StrategyProfile.RANDOM

    def __init__(self, data: MasterData, rng: Random, player_index: int) -> None:
        super().__init__(data, rng, player_index)
        self._decision_turn: int | None = None
        self._build_this_turn = True

    def choose_neighborhood(
        self,
        state: GameState,
        options: tuple[NeighborhoodDecision, ...],
    ) -> NeighborhoodDecision:
        del state
        return self.rng.choice(options)

    def choose_building(
        self,
        state: GameState,
        building: BuildingDefinition,
        options: tuple[BuildingDecision, ...],
    ) -> BuildingDecision | None:
        del building
        if self._decision_turn != state.turn:
            self._decision_turn = state.turn
            self._build_this_turn = self.rng.random() < 0.95
        return self.rng.choice(options) if self._build_this_turn else None

    def choose_choice(
        self,
        state: GameState,
        source_id: str,
        options: tuple[ChoiceDecision, ...],
    ) -> ChoiceDecision:
        del state, source_id
        return self.rng.choice(options)


STRATEGY_TYPES: dict[StrategyProfile, type[AutomatedStrategy]] = {
    StrategyProfile.RANDOM: RandomStrategy,
    StrategyProfile.BALANCED: BalancedStrategy,
    StrategyProfile.PRUDENT: PrudentStrategy,
    StrategyProfile.GROWTH: GrowthStrategy,
    StrategyProfile.SPECIALIST: SpecialistStrategy,
}


def create_strategy(
    profile: StrategyProfile,
    data: MasterData,
    rng: Random,
    player_index: int,
) -> AutomatedStrategy:
    """Create one deterministic strategy implementation."""
    return STRATEGY_TYPES[profile](data, rng, player_index)


class StrategicBot:
    """Translate strategy decisions into legal engine actions and telemetry."""

    def __init__(
        self,
        engine: GameEngine,
        state: GameState,
        strategy: AutomatedStrategy,
    ) -> None:
        self.engine = engine
        self.state = state
        self.strategy = strategy
        self.telemetry = StrategyTelemetry()
        self.buildings = {building.id: building for building in engine.data.buildings}

    def step(self) -> None:
        """Resolve exactly one legal action."""
        state = self.state
        if state.phase is TurnPhase.NEIGHBORHOOD:
            options = self._neighborhood_options()
            if not options:
                self.engine.skip_neighborhood(state)
                return
            decision = self.strategy.choose_neighborhood(state, options)
            self.engine.build_neighborhood(
                state,
                decision.neighborhood_id,
                decision.category,
                decision.orientation,
            )
            self.telemetry.neighborhood_categories[decision.category.value] += 1
            return

        if state.phase is TurnPhase.BUILDING:
            if state.pending_choice is not None:
                available = self.engine.available_choices(state)
                if not available:
                    return
                pending = state.pending_choice
                decisions = tuple(
                    ChoiceDecision(
                        label=label,
                        option=pending.options[0 if label == "A" else 1],
                    )
                    for label in available
                )
                decision = self.strategy.choose_choice(
                    state,
                    pending.source_id,
                    decisions,
                )
                key = f"{pending.source_id}:{decision.label}"
                self.telemetry.choices[key] += 1
                self.engine.resolve_choice(state, decision.label)
                return

            if state.current_card is not None:
                if state.current_card.kind is CardKind.EVENT:
                    return
                building_id = state.current_card.id
                building = self.buildings[building_id]
                valid_slots = self.engine.valid_building_slots(state, building_id)
                if not valid_slots:
                    self.telemetry.building_no_slot[building_id] += 1
                    self.engine.discard_current_building(state)
                    return
                options = self._building_options(building, valid_slots)
                if not options:
                    self.telemetry.building_unaffordable[building_id] += 1
                    self.engine.discard_current_building(state)
                    return
                decision = self.strategy.choose_building(state, building, options)
                if decision is None:
                    self.telemetry.building_discarded_strategy[building_id] += 1
                    self.engine.discard_current_building(state)
                    return
                self.engine.build_current_building(
                    state,
                    decision.address,
                    decision.free_cost_resource,
                )
                self.telemetry.building_built[building_id] += 1
                return

            if state.draws_this_turn < self.engine.max_draws(state):
                card = self.engine.draw_card(state)
                if card.kind is CardKind.BUILDING:
                    self.telemetry.building_draws[card.id] += 1
                else:
                    self.telemetry.event_draws[card.id] += 1
                return
            self.engine.skip_building(state)
            return

        if state.phase is TurnPhase.OBJECTIVES:
            self.engine.end_turn(state)

    def _neighborhood_options(self) -> tuple[NeighborhoodDecision, ...]:
        state = self.state
        unbuilt_ids = {
            neighborhood.id
            for neighborhood in state.neighborhoods
            if not neighborhood.built
        }
        return tuple(
            NeighborhoodDecision(
                neighborhood_id=neighborhood_id,
                category=category,
                orientation=orientation,
                connectivity=sum(
                    len(slot.facing_neighborhood_ids)
                    for slot in self.engine.data.neighborhood_slots
                    if slot.neighborhood_id == neighborhood_id
                    and slot.orientation is orientation
                ),
            )
            for neighborhood_id in sorted(unbuilt_ids)
            for category in (
                BuildingCategory.RESIDENTIAL,
                BuildingCategory.COMMERCIAL,
                BuildingCategory.INDUSTRIAL,
            )
            for orientation in (
                NeighborhoodOrientation.UP,
                NeighborhoodOrientation.DOWN,
            )
        )

    def _building_options(
        self,
        building: BuildingDefinition,
        valid_slots: tuple[SlotAddress, ...],
    ) -> tuple[BuildingDecision, ...]:
        options: list[BuildingDecision] = []
        for address in valid_slots:
            free_options = self.engine.free_cost_options(
                self.state,
                building.id,
                address.neighborhood_id,
            )
            resources: tuple[Resource | None, ...] = free_options or (None,)
            neighborhood = self.state.neighborhood(address.neighborhood_id)
            local_same_category = sum(
                self.buildings[slot.building_id].category is building.category
                for slot in neighborhood.slots
                if slot.building_id is not None
            )
            slot = neighborhood.slots[address.slot_index]
            for free_resource in resources:
                if self.engine.can_build(
                    self.state,
                    building.id,
                    address,
                    free_resource,
                ):
                    options.append(
                        BuildingDecision(
                            address=address,
                            free_cost_resource=free_resource,
                            matching_category=(
                                neighborhood.category is building.category
                            ),
                            local_same_category=local_same_category,
                            connectivity=len(slot.facing_neighborhood_ids),
                        )
                    )
        return tuple(options)
