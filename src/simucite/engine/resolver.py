"""Resource, cost, and effect resolution."""

from __future__ import annotations

from collections.abc import Iterable

from simucite.domain.effects import EffectSpec, ResourceCost, ResourceValues
from simucite.domain.enums import EffectId, LogAction, Resource
from simucite.domain.models import GameSettings
from simucite.domain.state import GameState, ResolutionLogEntry
from simucite.engine.actions import GameRuleError


class ResolutionEngine:
    """Apply resource rules and append structured logs."""

    def __init__(self, settings: GameSettings) -> None:
        self.settings = settings

    def can_pay(self, state: GameState, cost: ResourceCost) -> bool:
        """Return whether every component of a cost is available."""
        return all(
            getattr(state.resources, resource.value) >= getattr(cost, resource.value)
            for resource in Resource
        )

    def pay(
        self,
        state: GameState,
        cost: ResourceCost,
        *,
        source_id: str,
    ) -> tuple[ResolutionLogEntry, ...]:
        """Pay a complete cost or leave state untouched."""
        log_start = len(state.log)
        if not self.can_pay(state, cost):
            raise GameRuleError("Le coût ne peut pas être payé intégralement.")
        for resource in Resource:
            amount = getattr(cost, resource.value)
            if amount:
                self.change_resource(
                    state,
                    resource,
                    -amount,
                    source_id=source_id,
                    action=LogAction.COST_PAID,
                    is_cost=True,
                )
        return tuple(state.log[log_start:])

    def apply_values(
        self,
        state: GameState,
        values: ResourceValues,
        *,
        source_id: str,
        action: LogAction = LogAction.RESOURCE_CHANGED,
    ) -> tuple[ResolutionLogEntry, ...]:
        """Apply every non-zero resource variation in enum order."""
        log_start = len(state.log)
        for resource in Resource:
            amount = getattr(values, resource.value)
            if amount:
                self.change_resource(
                    state,
                    resource,
                    amount,
                    source_id=source_id,
                    action=action,
                )
        return tuple(state.log[log_start:])

    def apply_effects(
        self,
        state: GameState,
        effects: Iterable[EffectSpec],
        *,
        source_id: str,
        multiplier: int = 1,
        action: LogAction = LogAction.RESOURCE_CHANGED,
    ) -> tuple[ResolutionLogEntry, ...]:
        """Apply supported resource effects."""
        log_start = len(state.log)
        for effect in effects:
            if effect.effect_id is not EffectId.RESOURCE_CHANGE:
                raise GameRuleError(
                    f"L’effet {effect.effect_id.value!r} n’est pas une "
                    "variation directe."
                )
            if effect.resource is None or effect.amount is None:
                raise GameRuleError("Une variation doit préciser ressource et valeur.")
            self.change_resource(
                state,
                effect.resource,
                effect.amount * multiplier,
                source_id=source_id,
                action=action,
            )
        return tuple(state.log[log_start:])

    def change_resource(
        self,
        state: GameState,
        resource: Resource,
        amount: int,
        *,
        source_id: str,
        action: LogAction,
        is_cost: bool = False,
        synchronize_population: bool = True,
    ) -> tuple[ResolutionLogEntry, ...]:
        """Apply a variation, clamp it to the track, and synchronize population."""
        log_start = len(state.log)
        before = getattr(state.resources, resource.value)
        after = min(self.settings.resource_max, max(0, before + amount))
        state.resources = state.resources.model_copy(
            update={resource.value: after},
        )
        self._append_resource_log(
            state,
            action=action,
            source_id=source_id,
            resource=resource,
            before=before,
            amount=amount,
            after=after,
        )

        should_sync = (
            resource is Resource.POPULATION
            and synchronize_population
            and self.settings.population_syncs_employment
            and (not is_cost or self.settings.population_cost_syncs_employment)
        )
        if should_sync:
            self.change_resource(
                state,
                Resource.EMPLOYMENT,
                amount,
                source_id=source_id,
                action=LogAction.POPULATION_EMPLOYMENT_SYNC,
                is_cost=is_cost,
                synchronize_population=False,
            )
        return tuple(state.log[log_start:])

    def append_log(
        self,
        state: GameState,
        *,
        action: LogAction,
        message: str,
        source_id: str | None = None,
        neighborhood_id: str | None = None,
        slot_index: int | None = None,
        resource: Resource | None = None,
    ) -> ResolutionLogEntry:
        """Append a non-resource resolution step."""
        entry = ResolutionLogEntry(
            sequence=len(state.log) + 1,
            turn=state.turn,
            action=action,
            message=message,
            source_id=source_id,
            neighborhood_id=neighborhood_id,
            slot_index=slot_index,
            resource=resource,
        )
        state.log.append(entry)
        return entry

    def _append_resource_log(
        self,
        state: GameState,
        *,
        action: LogAction,
        source_id: str,
        resource: Resource,
        before: int,
        amount: int,
        after: int,
    ) -> ResolutionLogEntry:
        entry = ResolutionLogEntry(
            sequence=len(state.log) + 1,
            turn=state.turn,
            action=action,
            message=(f"{resource.value}: {before} {amount:+d} → {after}"),
            source_id=source_id,
            resource=resource,
            before=before,
            delta=amount,
            after=after,
        )
        state.log.append(entry)
        return entry
