"""Minimal deterministic SimuCité game engine."""

from __future__ import annotations

import random
from collections import defaultdict

from simucite.domain.effects import EffectSpec, ResourceCost
from simucite.domain.enums import (
    BuildingCategory,
    BuildingLevel,
    CardKind,
    ChoiceContext,
    EffectId,
    GameOutcome,
    LogAction,
    NeighborFilter,
    NeighborhoodOrientation,
    Resource,
    TurnPhase,
)
from simucite.domain.models import (
    BuildingDefinition,
    EventDefinition,
    MasterData,
    NeighborhoodSlotDefinition,
    ObjectiveDefinition,
)
from simucite.domain.state import (
    CardRef,
    GameState,
    NeighborhoodState,
    PendingChoice,
    ResolutionLogEntry,
    SlotAddress,
    SlotState,
)
from simucite.engine.actions import GameRuleError
from simucite.engine.events import is_aggravated
from simucite.engine.objectives import is_completed
from simucite.engine.resolver import ResolutionEngine


class GameEngine:
    """Orchestrate the J2 construction and turn rules."""

    def __init__(
        self,
        data: MasterData,
        seed: int,
        *,
        objectives_to_win: int | None = None,
    ) -> None:
        self.data = data
        self.seed = seed
        self.objectives_to_win = (
            objectives_to_win
            if objectives_to_win is not None
            else data.settings.objectives_to_win
        )
        self.random = random.Random(seed)
        self.resolver = ResolutionEngine(data.settings)
        self._buildings = {building.id: building for building in data.buildings}
        self._events = {event.id: event for event in data.events}
        self._objectives = {objective.id: objective for objective in data.objectives}
        self._neighborhood_variants: defaultdict[
            tuple[str, NeighborhoodOrientation],
            list[NeighborhoodSlotDefinition],
        ] = defaultdict(list)
        for slot in data.neighborhood_slots:
            self._neighborhood_variants[
                (slot.neighborhood_id, slot.orientation)
            ].append(slot)

    def new_game(
        self,
        *,
        initialize_draw_pile: bool = True,
        initialize_objectives: bool = True,
    ) -> GameState:
        """Create a game from validated workbook data."""
        neighborhood_ids = dict.fromkeys(
            slot.neighborhood_id for slot in self.data.neighborhood_slots
        )
        neighborhoods = [
            NeighborhoodState(
                id=neighborhood_id,
                slots=self._slot_states(
                    self._neighborhood_variants[
                        (neighborhood_id, NeighborhoodOrientation.UP)
                    ]
                ),
            )
            for neighborhood_id in neighborhood_ids
        ]
        draw_pile = (
            [
                CardRef(kind=CardKind.BUILDING, id=building.id)
                for building in self.data.buildings
                if building.enabled
                for _ in range(building.copies)
            ]
            + [
                CardRef(kind=CardKind.EVENT, id=event.id)
                for event in self.data.events
                if event.enabled
                for _ in range(event.copies)
            ]
            if initialize_draw_pile
            else []
        )
        objective_deck = (
            [
                objective.id
                for objective in self.data.objectives
                if objective.enabled
                for _ in range(objective.copies)
            ]
            if initialize_objectives
            else []
        )
        self.random.shuffle(draw_pile)
        self.random.shuffle(objective_deck)
        visible_objectives = [
            objective_deck.pop() for _ in range(min(3, len(objective_deck)))
        ]
        state = GameState(
            seed=self.seed,
            resources=self.data.settings.starting_resources,
            neighborhoods=neighborhoods,
            draw_pile=draw_pile,
            objective_deck=objective_deck,
            visible_objectives=visible_objectives,
        )
        self.resolver.append_log(
            state,
            action=LogAction.GAME_STARTED,
            message=f"Nouvelle partie avec la graine {self.seed}.",
        )
        return state

    def build_neighborhood(
        self,
        state: GameState,
        neighborhood_id: str,
        category: BuildingCategory,
        orientation: NeighborhoodOrientation = NeighborhoodOrientation.UP,
    ) -> tuple[ResolutionLogEntry, ...]:
        """Build the turn's free neighborhood and enter building phase."""
        log_start = len(state.log)
        self._require_phase(state, TurnPhase.NEIGHBORHOOD)
        neighborhood = self._neighborhood(state, neighborhood_id)
        if neighborhood.built:
            raise GameRuleError("Ce quartier est déjà construit.")
        definitions = self._neighborhood_variants.get((neighborhood_id, orientation))
        if not definitions:
            raise GameRuleError(
                f"L'orientation {orientation.value} n'est pas définie "
                f"pour le quartier {neighborhood_id}."
            )
        updated_neighborhood = NeighborhoodState(
            id=neighborhood.id,
            built=True,
            category=category,
            orientation=orientation,
            slots=self._slot_states(definitions),
        )
        neighborhood_index = state.neighborhoods.index(neighborhood)
        state.neighborhoods[neighborhood_index] = updated_neighborhood
        state.phase = TurnPhase.BUILDING
        self.resolver.append_log(
            state,
            action=LogAction.NEIGHBORHOOD_BUILT,
            message=(
                f"Quartier {neighborhood_id} construit gratuitement "
                f"en catégorie {category.value}, orientation "
                f"{orientation.value}."
            ),
            neighborhood_id=neighborhood_id,
        )
        return tuple(state.log[log_start:])

    @staticmethod
    def _slot_states(
        definitions: list[NeighborhoodSlotDefinition],
    ) -> list[SlotState]:
        return [
            SlotState(
                index=slot.slot_index,
                facing_neighborhood_ids=slot.facing_neighborhood_ids,
                x=slot.x,
                y=slot.y,
            )
            for slot in sorted(
                definitions,
                key=lambda definition: definition.slot_index,
            )
        ]

    def skip_neighborhood(
        self,
        state: GameState,
    ) -> tuple[ResolutionLogEntry, ...]:
        """Skip the optional neighborhood construction."""
        log_start = len(state.log)
        self._require_phase(state, TurnPhase.NEIGHBORHOOD)
        state.phase = TurnPhase.BUILDING
        self.resolver.append_log(
            state,
            action=LogAction.NEIGHBORHOOD_SKIPPED,
            message="Construction de quartier ignorée pour ce tour.",
        )
        return tuple(state.log[log_start:])

    def draw_card(self, state: GameState) -> CardRef:
        """Draw one building or event and resolve immediate event steps."""
        self._require_phase(state, TurnPhase.BUILDING)
        if state.current_card is not None or state.pending_choice is not None:
            raise GameRuleError("La carte actuelle doit d’abord être résolue.")
        if state.draws_this_turn >= self._max_draws(state):
            raise GameRuleError("Le nombre maximal de cartes est atteint.")
        self._refill_draw_pile(state)
        if not state.draw_pile:
            raise GameRuleError("La pioche et la défausse sont vides.")

        card = state.draw_pile.pop()
        state.current_card = card
        state.draws_this_turn += 1
        self.resolver.append_log(
            state,
            action=LogAction.CARD_DRAWN,
            message=f"Carte tirée: {card.id}.",
            source_id=card.id,
        )
        if card.kind is CardKind.EVENT:
            self._resolve_drawn_event(state, self._event(card.id))
        return card

    def discard_current_building(
        self,
        state: GameState,
    ) -> tuple[ResolutionLogEntry, ...]:
        """Discard a drawn building and continue drawing when allowed."""
        self._require_phase(state, TurnPhase.BUILDING)
        log_start = len(state.log)
        card = state.current_card
        if card is None or card.kind is not CardKind.BUILDING:
            raise GameRuleError("Aucun bâtiment tiré ne peut être défaussé.")
        state.discard_pile.append(card)
        state.current_card = None
        self.resolver.append_log(
            state,
            action=LogAction.CARD_DISCARDED,
            message=f"{card.id} placé dans la défausse.",
            source_id=card.id,
        )
        self._finish_draws_if_limit_reached(state)
        return tuple(state.log[log_start:])

    def build_current_building(
        self,
        state: GameState,
        address: SlotAddress,
        free_cost_resource: Resource | None = None,
    ) -> tuple[ResolutionLogEntry, ...]:
        """Build the currently drawn building."""
        card = state.current_card
        if card is None or card.kind is not CardKind.BUILDING:
            raise GameRuleError("Aucun bâtiment n’attend d’être construit.")
        log_start = len(state.log)
        self.build_building(
            state,
            card.id,
            address,
            free_cost_resource=free_cost_resource,
        )
        state.current_card = None
        return tuple(state.log[log_start:])

    def available_choices(self, state: GameState) -> tuple[str, ...]:
        """Return currently payable option labels A and/or B."""
        pending = state.pending_choice
        if pending is None:
            return ()
        labels = []
        for label, option in zip(("A", "B"), pending.options, strict=True):
            if self._choice_is_payable(state, pending.context, option):
                labels.append(label)
        return tuple(labels)

    def max_draws(self, state: GameState) -> int:
        """Return the current data-driven draw limit."""
        return self._max_draws(state)

    def resolve_choice(
        self,
        state: GameState,
        option_label: str,
    ) -> tuple[ResolutionLogEntry, ...]:
        """Resolve the pending A/B choice and continue the turn."""
        self._require_phase(state, TurnPhase.BUILDING)
        pending = state.pending_choice
        normalized = option_label.upper()
        if pending is None or normalized not in {"A", "B"}:
            raise GameRuleError("Aucun choix A/B valide n’est en attente.")
        if normalized not in self.available_choices(state):
            raise GameRuleError("Cette option ne peut pas être payée.")
        log_start = len(state.log)
        option = pending.options[0 if normalized == "A" else 1]
        self._apply_effect(state, option, source_id=pending.source_id)
        state.pending_choice = None
        self.resolver.append_log(
            state,
            action=LogAction.CHOICE_RESOLVED,
            message=f"Choix {normalized}: {option.label}.",
            source_id=pending.source_id,
        )
        if pending.context is ChoiceContext.BUILDING:
            state.phase = TurnPhase.OBJECTIVES
        else:
            if state.current_card is not None:
                state.discard_pile.append(state.current_card)
            state.current_card = None
            self._finish_draws_if_limit_reached(state)
        return tuple(state.log[log_start:])

    def valid_building_slots(
        self,
        state: GameState,
        building_id: str,
    ) -> tuple[SlotAddress, ...]:
        """Return built, empty slots valid for the requested building."""
        building = self._building(building_id)
        if building.is_unique and self._is_built(state, building.id):
            return ()
        return tuple(
            SlotAddress(
                neighborhood_id=neighborhood.id,
                slot_index=slot.index,
            )
            for neighborhood in state.neighborhoods
            if neighborhood.built
            for slot in neighborhood.slots
            if slot.building_id is None
        )

    def can_build(
        self,
        state: GameState,
        building_id: str,
        address: SlotAddress,
        free_cost_resource: Resource | None = None,
    ) -> bool:
        """Return whether placement and payment are currently valid."""
        try:
            self._validate_placement(state, building_id, address)
        except GameRuleError:
            return False
        building = self._building(building_id)
        free_options = self.free_cost_options(
            state,
            building_id,
            address.neighborhood_id,
        )
        if free_cost_resource is None and free_options:
            return any(
                self.resolver.can_pay(
                    state,
                    self._effective_cost(
                        state,
                        building,
                        address.neighborhood_id,
                        option,
                    ),
                )
                for option in free_options
            )
        try:
            effective_cost = self._effective_cost(
                state,
                building,
                address.neighborhood_id,
                free_cost_resource,
            )
        except GameRuleError:
            return False
        return self.resolver.can_pay(
            state,
            effective_cost,
        )

    def free_cost_options(
        self,
        state: GameState,
        building_id: str,
        neighborhood_id: str,
    ) -> tuple[Resource, ...]:
        """Return costs that can be waived in a matching neighborhood."""
        building = self._building(building_id)
        neighborhood = self._neighborhood(state, neighborhood_id)
        if (
            building.category
            not in {
                BuildingCategory.RESIDENTIAL,
                BuildingCategory.COMMERCIAL,
                BuildingCategory.INDUSTRIAL,
            }
            or neighborhood.category is not building.category
        ):
            return ()
        cost = self._cost_after_unique_exemptions(state, building)
        return tuple(
            resource for resource in Resource if getattr(cost, resource.value) > 0
        )

    def build_building(
        self,
        state: GameState,
        building_id: str,
        address: SlotAddress,
        free_cost_resource: Resource | None = None,
    ) -> tuple[ResolutionLogEntry, ...]:
        """Pay, place, and resolve a building except its J3 choices."""
        log_start = len(state.log)
        self._require_phase(state, TurnPhase.BUILDING)
        self._validate_placement(state, building_id, address)
        building = self._building(building_id)
        free_options = self.free_cost_options(
            state,
            building_id,
            address.neighborhood_id,
        )
        if free_options and free_cost_resource is None:
            raise GameRuleError("Choisissez une variable de coût à rendre gratuite.")
        effective_cost = self._effective_cost(
            state,
            building,
            address.neighborhood_id,
            free_cost_resource,
        )
        self.resolver.pay(
            state,
            effective_cost,
            source_id=building.id,
        )
        if free_cost_resource is not None:
            self.resolver.append_log(
                state,
                action=LogAction.COST_WAIVED,
                message=(
                    f"Coût en {free_cost_resource.value} annulé dans le "
                    f"quartier {address.neighborhood_id}."
                ),
                source_id=building.id,
                neighborhood_id=address.neighborhood_id,
                resource=free_cost_resource,
            )

        neighborhood = self._neighborhood(state, address.neighborhood_id)
        slot = neighborhood.slots[address.slot_index]
        slot.building_id = building.id
        self.resolver.append_log(
            state,
            action=LogAction.BUILDING_PLACED,
            message=(
                f"{building.name} construit dans {address.neighborhood_id}, "
                f"emplacement {address.slot_index}."
            ),
            source_id=building.id,
            neighborhood_id=address.neighborhood_id,
            slot_index=address.slot_index,
        )
        for resource in Resource:
            amount = getattr(building.immediate, resource.value)
            if amount:
                self._change_resource(
                    state,
                    resource,
                    amount,
                    source_id=building.id,
                    action=LogAction.RESOURCE_CHANGED,
                )
        self._resolve_neighbor_effects(state, building, address)
        self._resolve_district_effects(state, building)
        if building.choices:
            if len(building.choices) != 2:
                raise GameRuleError("Un bâtiment doit proposer exactement deux choix.")
            state.pending_choice = PendingChoice(
                context=ChoiceContext.BUILDING,
                source_id=building.id,
                options=(building.choices[0], building.choices[1]),
            )
            self.resolver.append_log(
                state,
                action=LogAction.CHOICE_REQUIRED,
                message=f"{building.name}: choix A/B requis.",
                source_id=building.id,
            )
        else:
            state.phase = TurnPhase.OBJECTIVES
        return tuple(state.log[log_start:])

    def skip_building(
        self,
        state: GameState,
    ) -> tuple[ResolutionLogEntry, ...]:
        """Finish the building phase without constructing a card."""
        log_start = len(state.log)
        self._require_phase(state, TurnPhase.BUILDING)
        if state.current_card is not None or state.pending_choice is not None:
            raise GameRuleError("La carte actuelle doit d’abord être résolue.")
        state.phase = TurnPhase.OBJECTIVES
        self.resolver.append_log(
            state,
            action=LogAction.BUILDING_SKIPPED,
            message="Aucun bâtiment construit pendant ce tour.",
        )
        return tuple(state.log[log_start:])

    def end_turn(self, state: GameState) -> tuple[ResolutionLogEntry, ...]:
        """Apply income, objectives, defeat, then begin the next turn."""
        log_start = len(state.log)
        self._require_phase(state, TurnPhase.OBJECTIVES)
        building_count = len(self._built_definitions(state))
        neighborhood_count = sum(
            neighborhood.built for neighborhood in state.neighborhoods
        )
        income_unit_count = building_count + neighborhood_count
        pair_income = income_unit_count // 2
        if pair_income:
            self._change_resource(
                state,
                Resource.MONEY,
                pair_income,
                source_id="pair_income",
                action=LogAction.TURN_INCOME,
            )
        else:
            self.resolver.append_log(
                state,
                action=LogAction.TURN_INCOME,
                message=(
                    f"Revenu du tour: {building_count} bâtiment(s) et "
                    f"{neighborhood_count} quartier(s), "
                    "donc aucune paire complète et 0 Argent."
                ),
                source_id="pair_income",
            )
        population_income = max(
            0,
            state.resources.population
            - self.data.settings.population_money_bonus_threshold,
        )
        if population_income:
            self._change_resource(
                state,
                Resource.MONEY,
                population_income,
                source_id="population_income",
                action=LogAction.TURN_INCOME,
            )
        self._resolve_turn_pressures(state)
        self._resolve_objectives(state)
        if state.outcome is not None:
            return tuple(state.log[log_start:])
        self._resolve_full_board_victory(state)
        if state.outcome is not None:
            return tuple(state.log[log_start:])
        self._resolve_defeat(state)
        if state.outcome is not None:
            return tuple(state.log[log_start:])
        self.resolver.append_log(
            state,
            action=LogAction.TURN_ENDED,
            message=f"Tour {state.turn} terminé.",
        )
        state.turn += 1
        state.draws_this_turn = 0
        state.current_card = None
        state.pending_choice = None
        state.used_once_per_turn_effects.clear()
        state.phase = TurnPhase.NEIGHBORHOOD
        return tuple(state.log[log_start:])

    def _resolve_turn_pressures(self, state: GameState) -> None:
        """Apply threshold-based social and environmental end-turn effects."""
        settings = self.data.settings
        money_crime_growth = max(
            0,
            state.resources.money - settings.money_crime_growth_threshold,
        )
        if money_crime_growth:
            self._change_resource(
                state,
                Resource.CRIME,
                money_crime_growth,
                source_id="money_crime_pressure",
                action=LogAction.TURN_PRESSURE,
            )
        if state.resources.crime == 0:
            self._change_resource(
                state,
                Resource.HAPPINESS,
                1,
                source_id="zero_crime_happiness_bonus",
                action=LogAction.TURN_PRESSURE,
            )
        crime_money_loss = max(
            0,
            state.resources.crime - settings.crime_money_penalty_threshold,
        )
        if crime_money_loss:
            self._change_resource(
                state,
                Resource.MONEY,
                -crime_money_loss,
                source_id="crime_money_pressure",
                action=LogAction.TURN_PRESSURE,
            )
        if state.resources.crime > settings.crime_happiness_penalty_threshold:
            self._change_resource(
                state,
                Resource.HAPPINESS,
                -1,
                source_id="crime_happiness_pressure",
                action=LogAction.TURN_PRESSURE,
            )
        if state.resources.pollution > settings.pollution_population_penalty_threshold:
            self._change_resource(
                state,
                Resource.POPULATION,
                -1,
                source_id="pollution_population_pressure",
                action=LogAction.TURN_PRESSURE,
            )
        if state.resources.pollution > settings.pollution_happiness_penalty_threshold:
            self._change_resource(
                state,
                Resource.HAPPINESS,
                -1,
                source_id="pollution_happiness_pressure",
                action=LogAction.TURN_PRESSURE,
            )
        if state.resources.employment > settings.employment_happiness_bonus_threshold:
            self._change_resource(
                state,
                Resource.HAPPINESS,
                1,
                source_id="employment_happiness_bonus",
                action=LogAction.TURN_PRESSURE,
            )
        if (
            state.resources.employment
            <= settings.employment_happiness_penalty_threshold
        ):
            self._change_resource(
                state,
                Resource.HAPPINESS,
                -1,
                source_id="low_employment_pressure",
                action=LogAction.TURN_PRESSURE,
            )
        if state.resources.population >= settings.population_happiness_bonus_threshold:
            self._change_resource(
                state,
                Resource.HAPPINESS,
                1,
                source_id="population_happiness_bonus",
                action=LogAction.TURN_PRESSURE,
            )
        if state.resources.happiness <= settings.happiness_population_penalty_threshold:
            self._change_resource(
                state,
                Resource.POPULATION,
                -1,
                source_id="low_happiness_pressure",
                action=LogAction.TURN_PRESSURE,
            )
        employment_growth = (
            state.resources.employment > settings.population_growth_employment_threshold
        )
        happiness_growth = (
            state.resources.happiness > settings.population_growth_happiness_threshold
        )
        if employment_growth:
            self._change_resource(
                state,
                Resource.POPULATION,
                1,
                source_id="employment_population_growth",
                action=LogAction.TURN_PRESSURE,
            )
        if happiness_growth:
            self._change_resource(
                state,
                Resource.POPULATION,
                1,
                source_id="happiness_population_growth",
                action=LogAction.TURN_PRESSURE,
            )

    def _resolve_full_board_victory(self, state: GameState) -> None:
        slots = [
            slot for neighborhood in state.neighborhoods for slot in neighborhood.slots
        ]
        if not slots or any(slot.building_id is None for slot in slots):
            return
        state.outcome = GameOutcome.VICTORY
        state.end_reason = f"Plateau complété avec {len(slots)} bâtiments."
        state.phase = TurnPhase.ENDED
        self.resolver.append_log(
            state,
            action=LogAction.GAME_WON,
            message=state.end_reason,
            source_id="full_board",
        )

    def _resolve_drawn_event(
        self,
        state: GameState,
        event: EventDefinition,
    ) -> None:
        if self._event_is_ignored(state, event.id):
            self.resolver.append_log(
                state,
                action=LogAction.EFFECT_IGNORED,
                message=f"Événement {event.name} ignoré.",
                source_id=event.id,
            )
            if state.current_card is not None:
                state.discard_pile.append(state.current_card)
            state.current_card = None
            self._finish_draws_if_limit_reached(state)
            return

        self._apply_effect(state, event.general_effect, source_id=event.id)
        self._apply_effect(state, event.base_penalty, source_id=event.id)
        aggravated = is_aggravated(event, state, self._building)
        if aggravated:
            self._apply_effect(state, event.aggravated_effect, source_id=event.id)
        self.resolver.append_log(
            state,
            action=LogAction.EVENT_RESOLVED,
            message=(
                f"{event.name} résolu" + (" avec aggravation." if aggravated else ".")
            ),
            source_id=event.id,
        )
        state.pending_choice = PendingChoice(
            context=ChoiceContext.EVENT,
            source_id=event.id,
            options=(event.choice_a, event.choice_b),
        )
        self.resolver.append_log(
            state,
            action=LogAction.CHOICE_REQUIRED,
            message=f"{event.name}: choix A/B requis.",
            source_id=event.id,
        )
        self._defeat_if_no_event_choice(state, event)

    def _apply_effect(
        self,
        state: GameState,
        effect: EffectSpec,
        *,
        source_id: str,
    ) -> None:
        if effect.effect_id is EffectId.RESOURCE_CHANGE:
            if effect.resource is None or effect.amount is None:
                raise GameRuleError("Variation de ressource incomplète.")
            self._change_resource(
                state,
                effect.resource,
                effect.amount,
                source_id=source_id,
                action=LogAction.RESOURCE_CHANGED,
            )
            return
        if effect.effect_id is EffectId.PAY_RESOURCE:
            if effect.resource is None or effect.amount is None:
                raise GameRuleError("Paiement de ressource incomplet.")
            self.resolver.change_resource(
                state,
                effect.resource,
                -effect.amount,
                source_id=source_id,
                action=LogAction.COST_PAID,
                is_cost=True,
            )
            return
        if effect.effect_id is EffectId.DISABLE_BUILDING:
            self._disable_random_building(state, source_id=source_id)
            return
        if effect.effect_id is EffectId.DISABLE_BUILDING_BY_LEVEL:
            level = self._parameter_level(effect.parameter)
            self._disable_random_building(
                state,
                source_id=source_id,
                level=level,
            )
            return
        if effect.effect_id is EffectId.DISABLE_NEIGHBOR_EFFECTS_BY_LEVEL:
            state.disabled_neighbor_level = self._parameter_level(effect.parameter)
            state.disabled_neighbor_until_turn = state.turn
            return
        raise GameRuleError(
            f"Effet immédiat non pris en charge: {effect.effect_id.value}."
        )

    def _change_resource(
        self,
        state: GameState,
        resource: Resource,
        amount: int,
        *,
        source_id: str,
        action: LogAction,
    ) -> None:
        if amount > 0:
            for building, effect in self._active_unique_effects(state):
                if (
                    effect.effect_id is EffectId.IGNORE_RESOURCE_INCREASE_ONCE_PER_TURN
                    and effect.parameter == resource.value
                ):
                    usage_key = f"{building.id}:{effect.effect_id.value}"
                    if usage_key not in state.used_once_per_turn_effects:
                        state.used_once_per_turn_effects.add(usage_key)
                        self.resolver.append_log(
                            state,
                            action=LogAction.EFFECT_IGNORED,
                            message=(
                                f"Augmentation de {resource.value} ignorée "
                                f"par {building.name}."
                            ),
                            source_id=building.id,
                        )
                        return
        self.resolver.change_resource(
            state,
            resource,
            amount,
            source_id=source_id,
            action=action,
        )

    def _effective_cost(
        self,
        state: GameState,
        building: BuildingDefinition,
        neighborhood_id: str,
        free_cost_resource: Resource | None,
    ) -> ResourceCost:
        cost = self._cost_after_unique_exemptions(state, building)
        free_options = self.free_cost_options(
            state,
            building.id,
            neighborhood_id,
        )
        if free_cost_resource is not None and free_cost_resource not in free_options:
            raise GameRuleError(
                "Cette variable de coût ne peut pas être rendue gratuite ici."
            )
        if free_cost_resource is None:
            return cost
        return ResourceCost(
            **(
                cost.model_dump()
                | {
                    free_cost_resource.value: 0,
                }
            )
        )

    def _cost_after_unique_exemptions(
        self,
        state: GameState,
        building: BuildingDefinition,
    ) -> ResourceCost:
        updates: dict[str, int] = {}
        active_ids = {
            effect.effect_id for _, effect in self._active_unique_effects(state)
        }
        if EffectId.IGNORE_POPULATION_COST in active_ids:
            updates["population"] = 0
        if EffectId.IGNORE_EMPLOYMENT_COST in active_ids:
            updates["employment"] = 0
        return ResourceCost(**(building.cost.model_dump() | updates))

    @staticmethod
    def _choice_is_payable(
        state: GameState,
        context: ChoiceContext,
        option: EffectSpec,
    ) -> bool:
        if option.resource is None or option.amount is None:
            return option.effect_id is not EffectId.PAY_RESOURCE
        available = getattr(state.resources, option.resource.value)
        if option.effect_id is EffectId.PAY_RESOURCE:
            return available >= option.amount
        if (
            context is ChoiceContext.EVENT
            and option.effect_id is EffectId.RESOURCE_CHANGE
            and option.amount < 0
        ):
            return available >= abs(option.amount)
        return True

    def _defeat_if_no_event_choice(
        self,
        state: GameState,
        event: EventDefinition,
    ) -> None:
        if self.available_choices(state):
            return
        state.outcome = GameOutcome.DEFEAT
        state.end_reason = f"Aucun choix de l’événement {event.name} ne peut être payé."
        state.phase = TurnPhase.ENDED
        self.resolver.append_log(
            state,
            action=LogAction.GAME_LOST,
            message=state.end_reason,
            source_id=event.id,
        )

    def _active_unique_effects(
        self,
        state: GameState,
    ) -> tuple[tuple[BuildingDefinition, EffectSpec], ...]:
        active: list[tuple[BuildingDefinition, EffectSpec]] = []
        for neighborhood in state.neighborhoods:
            for slot in neighborhood.slots:
                if (
                    slot.building_id is None
                    or slot.disabled_until_turn is not None
                    and state.turn <= slot.disabled_until_turn
                ):
                    continue
                building = self._building(slot.building_id)
                active.extend((building, effect) for effect in building.unique_effects)
        return tuple(active)

    def _event_is_ignored(self, state: GameState, event_id: str) -> bool:
        return any(
            effect.effect_id is EffectId.IGNORE_EVENTS
            and effect.parameter is not None
            and event_id in effect.parameter.split(",")
            for _, effect in self._active_unique_effects(state)
        )

    def _max_draws(self, state: GameState) -> int:
        maximum = self.data.settings.max_draws_per_turn
        for _, effect in self._active_unique_effects(state):
            if effect.effect_id is EffectId.SET_MAX_DRAWS_PER_TURN:
                maximum = max(maximum, int(effect.parameter or maximum))
        return maximum

    def _disable_random_building(
        self,
        state: GameState,
        *,
        source_id: str,
        level: BuildingLevel | None = None,
    ) -> None:
        candidates = [
            (neighborhood, slot)
            for neighborhood in state.neighborhoods
            for slot in neighborhood.slots
            if slot.building_id is not None
            and (
                slot.disabled_until_turn is None
                or slot.disabled_until_turn < state.turn
            )
            and (level is None or self._building(slot.building_id).level is level)
        ]
        if not candidates:
            self.resolver.append_log(
                state,
                action=LogAction.EFFECT_IGNORED,
                message="Aucun bâtiment valide à désactiver.",
                source_id=source_id,
            )
            return
        neighborhood, slot = self.random.choice(candidates)
        slot.disabled_until_turn = state.turn
        self.resolver.append_log(
            state,
            action=LogAction.EVENT_RESOLVED,
            message=(f"{slot.building_id} désactivé jusqu’au prochain tour."),
            source_id=source_id,
            neighborhood_id=neighborhood.id,
            slot_index=slot.index,
        )

    @staticmethod
    def _parameter_level(parameter: str | None) -> BuildingLevel:
        if not parameter:
            raise GameRuleError("L’effet doit préciser un niveau.")
        parts = dict(item.split(":", maxsplit=1) for item in parameter.split(";"))
        return BuildingLevel(parts["level"])

    def _resolve_objectives(self, state: GameState) -> None:
        while True:
            completed_id = next(
                (
                    objective_id
                    for objective_id in state.visible_objectives
                    if is_completed(
                        self._objective(objective_id),
                        state,
                        self._building,
                    )
                ),
                None,
            )
            if completed_id is None:
                return
            state.visible_objectives.remove(completed_id)
            state.won_objectives.append(completed_id)
            self.resolver.append_log(
                state,
                action=LogAction.OBJECTIVE_COMPLETED,
                message=f"Objectif remporté: {completed_id}.",
                source_id=completed_id,
            )
            self._apply_objective_rewards(state)
            if len(state.won_objectives) >= self.objectives_to_win:
                state.outcome = GameOutcome.VICTORY
                state.end_reason = f"{self.objectives_to_win} objectifs remportés."
                state.phase = TurnPhase.ENDED
                self.resolver.append_log(
                    state,
                    action=LogAction.GAME_WON,
                    message=state.end_reason,
                )
                return
            if state.objective_deck:
                replacement = state.objective_deck.pop()
                state.visible_objectives.append(replacement)
                self.resolver.append_log(
                    state,
                    action=LogAction.OBJECTIVE_REPLACED,
                    message=f"Nouvel objectif visible: {replacement}.",
                    source_id=replacement,
                )

    def _apply_objective_rewards(self, state: GameState) -> None:
        for building, effect in self._active_unique_effects(state):
            if effect.effect_id is not EffectId.OBJECTIVE_REWARD:
                continue
            if not effect.parameter:
                raise GameRuleError("Récompense d’objectif incomplète.")
            resource_name, amount = effect.parameter.split(":", maxsplit=1)
            self._change_resource(
                state,
                Resource(resource_name),
                int(amount),
                source_id=building.id,
                action=LogAction.RESOURCE_CHANGED,
            )

    def _resolve_defeat(self, state: GameState) -> None:
        risk_at_maximum = (
            state.resources.pollution >= self.data.settings.pollution_limit
            or state.resources.crime >= self.data.settings.crime_limit
        )
        vital_at_minimum = state.resources.money == 0 or state.resources.population == 0
        if not (risk_at_maximum and vital_at_minimum):
            return
        state.outcome = GameOutcome.DEFEAT
        state.end_reason = (
            "Une variable de risque est au maximum et une variable vitale "
            "est au minimum."
        )
        state.phase = TurnPhase.ENDED
        self.resolver.append_log(
            state,
            action=LogAction.GAME_LOST,
            message=state.end_reason,
        )

    def _refill_draw_pile(self, state: GameState) -> None:
        if state.draw_pile or not state.discard_pile:
            return
        state.draw_pile = list(state.discard_pile)
        state.discard_pile.clear()
        self.random.shuffle(state.draw_pile)

    def _finish_draws_if_limit_reached(self, state: GameState) -> None:
        if state.draws_this_turn >= self._max_draws(state):
            state.phase = TurnPhase.OBJECTIVES

    def _validate_placement(
        self,
        state: GameState,
        building_id: str,
        address: SlotAddress,
    ) -> None:
        building = self._building(building_id)
        if not building.enabled:
            raise GameRuleError("Ce bâtiment est désactivé.")
        neighborhood = self._neighborhood(state, address.neighborhood_id)
        if not neighborhood.built:
            raise GameRuleError("Le quartier doit être construit.")
        slot = neighborhood.slots[address.slot_index]
        if slot.building_id is not None:
            raise GameRuleError("Cet emplacement est déjà occupé.")
        if building.is_unique and self._is_built(state, building.id):
            raise GameRuleError("Ce bâtiment unique est déjà construit.")

    def _resolve_neighbor_effects(
        self,
        state: GameState,
        building: BuildingDefinition,
        address: SlotAddress,
    ) -> None:
        if (
            state.disabled_neighbor_level is building.level
            and state.disabled_neighbor_until_turn is not None
            and state.turn <= state.disabled_neighbor_until_turn
        ):
            self.resolver.append_log(
                state,
                action=LogAction.EFFECT_IGNORED,
                message=f"Effet de voisinage de {building.name} désactivé.",
                source_id=building.id,
            )
            return
        for effect in building.neighbor_effects:
            count = self._count_neighbors(
                state,
                address,
                effect.category_filter,
            )
            if count == 0:
                continue
            self._change_resource(
                state,
                effect.resource,
                effect.amount_per_building * count,
                source_id=building.id,
                action=LogAction.NEIGHBOR_EFFECT,
            )

    def _resolve_district_effects(
        self,
        state: GameState,
        building: BuildingDefinition,
    ) -> None:
        for effect in building.district_effects:
            multiplier = self._district_multiplier(state, effect)
            if multiplier == 0 or effect.resource is None or effect.amount is None:
                continue
            self._change_resource(
                state,
                effect.resource,
                effect.amount * multiplier,
                source_id=building.id,
                action=LogAction.DISTRICT_EFFECT,
            )

    def _district_multiplier(
        self,
        state: GameState,
        effect: EffectSpec,
    ) -> int:
        category = (
            BuildingCategory(effect.parameter) if effect.parameter is not None else None
        )
        if effect.effect_id is EffectId.RESOURCE_PER_BUILDING:
            return sum(
                1
                for built in self._built_definitions(state)
                if built.category is category
            )
        if effect.effect_id is EffectId.RESOURCE_PER_NEIGHBORHOOD_WITH_CATEGORY:
            return sum(
                1
                for neighborhood in state.neighborhoods
                if neighborhood.built
                and any(
                    slot.building_id is not None
                    and self._building(slot.building_id).category is category
                    for slot in neighborhood.slots
                )
            )
        if effect.effect_id is EffectId.RESOURCE_PER_SPECIALIZED_NEIGHBORHOOD:
            return sum(
                1
                for neighborhood in state.neighborhoods
                if neighborhood.built and neighborhood.category is category
            )
        raise GameRuleError(
            f"Effet d’arrondissement non pris en charge: {effect.effect_id.value}."
        )

    def _count_neighbors(
        self,
        state: GameState,
        address: SlotAddress,
        category_filter: NeighborFilter | None,
    ) -> int:
        neighborhood = self._neighborhood(state, address.neighborhood_id)
        candidate_categories = [
            self._building(slot.building_id).category
            for slot in neighborhood.slots
            if slot.index != address.slot_index and slot.building_id is not None
        ]
        if neighborhood.category is not None:
            candidate_categories.append(neighborhood.category)
        placed_slot = neighborhood.slots[address.slot_index]
        for facing_id in placed_slot.facing_neighborhood_ids:
            facing_neighborhood = self._neighborhood(state, facing_id)
            candidate_categories.extend(
                self._building(slot.building_id).category
                for slot in facing_neighborhood.slots
                if slot.building_id is not None
            )
            if facing_neighborhood.category is not None:
                candidate_categories.append(facing_neighborhood.category)
        return sum(
            1
            for category in candidate_categories
            if self._matches_filter(category, category_filter)
        )

    @staticmethod
    def _matches_filter(
        category: BuildingCategory,
        category_filter: NeighborFilter | None,
    ) -> bool:
        if category_filter is None:
            return True
        if category_filter is NeighborFilter.RESIDENTIAL_OR_COMMERCIAL:
            return category in {
                BuildingCategory.RESIDENTIAL,
                BuildingCategory.COMMERCIAL,
            }
        return category.value == category_filter.value

    def _built_definitions(self, state: GameState) -> tuple[BuildingDefinition, ...]:
        return tuple(
            self._building(slot.building_id)
            for neighborhood in state.neighborhoods
            for slot in neighborhood.slots
            if slot.building_id is not None
        )

    def _is_built(self, state: GameState, building_id: str) -> bool:
        return any(
            slot.building_id == building_id
            for neighborhood in state.neighborhoods
            for slot in neighborhood.slots
        )

    def _building(self, building_id: str) -> BuildingDefinition:
        try:
            return self._buildings[building_id]
        except KeyError as exc:
            raise GameRuleError(f"Bâtiment inconnu: {building_id!r}.") from exc

    def _event(self, event_id: str) -> EventDefinition:
        try:
            return self._events[event_id]
        except KeyError as exc:
            raise GameRuleError(f"Événement inconnu: {event_id!r}.") from exc

    def _objective(self, objective_id: str) -> ObjectiveDefinition:
        try:
            return self._objectives[objective_id]
        except KeyError as exc:
            raise GameRuleError(f"Objectif inconnu: {objective_id!r}.") from exc

    @staticmethod
    def _neighborhood(
        state: GameState,
        neighborhood_id: str,
    ) -> NeighborhoodState:
        try:
            return state.neighborhood(neighborhood_id)
        except KeyError as exc:
            raise GameRuleError(f"Quartier inconnu: {neighborhood_id!r}.") from exc

    @staticmethod
    def _require_phase(state: GameState, expected: TurnPhase) -> None:
        if state.phase is not expected:
            raise GameRuleError(
                f"Action impossible pendant la phase {state.phase.value!r}; "
                f"phase attendue: {expected.value!r}."
            )
