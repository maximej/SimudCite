"""Seeded random bot and CSV batch simulations."""

from __future__ import annotations

import csv
from pathlib import Path

from simucite.analytics.metrics import (
    BatchMetrics,
    GameSummary,
    calculate_batch_metrics,
    export_batch_metrics_json,
    summarize_game,
)
from simucite.domain.enums import (
    BuildingCategory,
    CardKind,
    NeighborhoodOrientation,
    TurnPhase,
)
from simucite.domain.models import MasterData
from simucite.domain.state import GameState
from simucite.engine.game import GameEngine

CSV_COLUMNS = (
    "seed",
    "result",
    "turns",
    "objectives_won",
    "population",
    "money",
    "happiness",
    "pollution",
    "crime",
    "employment",
    "buildings_built",
    "events_encountered",
    "end_reason",
)


class RandomBot:
    """Minimal reproducible bot using the game's seeded RNG."""

    def __init__(
        self,
        engine: GameEngine,
        state: GameState,
        *,
        construction_probability: float = 0.95,
    ) -> None:
        if not 0 <= construction_probability <= 1:
            raise ValueError(
                "La probabilité de construction doit être comprise entre 0 et 1."
            )
        self.engine = engine
        self.state = state
        self.construction_probability = construction_probability
        self._construction_decision_turn: int | None = None
        self._construction_allowed = True

    def play(self, max_turns: int | None = None) -> GameSummary:
        """Play until a terminal result or an optional diagnostic turn limit."""
        while self.state.outcome is None and (
            max_turns is None or self.state.turn <= max_turns
        ):
            self.step()
        if self.state.outcome is not None:
            return summarize_game(self.state, self.engine.data)
        if max_turns is None:
            raise RuntimeError("La partie s’est interrompue sans résultat terminal.")
        return summarize_game(
            self.state,
            self.engine.data,
            result="turn_limit",
            turns=max_turns,
            end_reason=f"Limite de {max_turns} tours atteinte.",
        )

    def step(self) -> None:
        """Resolve exactly one available engine action."""
        state = self.state
        if state.phase is TurnPhase.NEIGHBORHOOD:
            unbuilt = [
                neighborhood
                for neighborhood in state.neighborhoods
                if not neighborhood.built
            ]
            if not unbuilt:
                self.engine.skip_neighborhood(state)
                return
            neighborhood = self.engine.random.choice(unbuilt)
            category = self.engine.random.choice(
                (
                    BuildingCategory.RESIDENTIAL,
                    BuildingCategory.COMMERCIAL,
                    BuildingCategory.INDUSTRIAL,
                )
            )
            orientation = self.engine.random.choice(
                (
                    NeighborhoodOrientation.UP,
                    NeighborhoodOrientation.DOWN,
                )
            )
            self.engine.build_neighborhood(
                state,
                neighborhood.id,
                category,
                orientation,
            )
            return

        if state.phase is TurnPhase.BUILDING:
            if state.pending_choice is not None:
                choices = self.engine.available_choices(state)
                if choices:
                    self.engine.resolve_choice(
                        state,
                        self.engine.random.choice(choices),
                    )
                return
            if state.current_card is not None:
                if state.current_card.kind is CardKind.EVENT:
                    return
                building_id = state.current_card.id
                if self._construction_decision_turn != state.turn:
                    self._construction_decision_turn = state.turn
                    self._construction_allowed = (
                        self.engine.random.random() < self.construction_probability
                    )
                valid_slots = [
                    address
                    for address in self.engine.valid_building_slots(
                        state,
                        building_id,
                    )
                    if self.engine.can_build(state, building_id, address)
                ]
                if valid_slots and self._construction_allowed:
                    address = self.engine.random.choice(valid_slots)
                    free_options = tuple(
                        option
                        for option in self.engine.free_cost_options(
                            state,
                            building_id,
                            address.neighborhood_id,
                        )
                        if self.engine.can_build(
                            state,
                            building_id,
                            address,
                            option,
                        )
                    )
                    self.engine.build_current_building(
                        state,
                        address,
                        (
                            self.engine.random.choice(free_options)
                            if free_options
                            else None
                        ),
                    )
                else:
                    self.engine.discard_current_building(state)
                return
            if state.draws_this_turn < self.engine.max_draws(state):
                self.engine.draw_card(state)
            else:
                self.engine.skip_building(state)
            return

        if state.phase is TurnPhase.OBJECTIVES:
            self.engine.end_turn(state)


def simulate_game(
    data: MasterData,
    seed: int,
    *,
    max_turns: int | None = None,
) -> GameSummary:
    """Run one headless random game."""
    engine = GameEngine(data, seed)
    state = engine.new_game()
    bot = RandomBot(engine, state)
    return bot.play(max_turns)


def run_batch(
    data: MasterData,
    *,
    games: int,
    start_seed: int,
    output: str | Path,
    max_turns: int | None = None,
) -> tuple[tuple[GameSummary, ...], BatchMetrics]:
    """Run sequential seeds and export their summaries to CSV."""
    if games <= 0:
        raise ValueError("Le nombre de parties doit être strictement positif.")
    summaries = tuple(
        simulate_game(
            data,
            start_seed + index,
            max_turns=max_turns,
        )
        for index in range(games)
    )
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for summary in summaries:
            resources = summary.final_resources
            writer.writerow(
                {
                    "seed": summary.seed,
                    "result": summary.result,
                    "turns": summary.turns,
                    "objectives_won": summary.objectives_won,
                    "population": resources.population,
                    "money": resources.money,
                    "happiness": resources.happiness,
                    "pollution": resources.pollution,
                    "crime": resources.crime,
                    "employment": resources.employment,
                    "buildings_built": ";".join(summary.buildings_built),
                    "events_encountered": ";".join(summary.events_encountered),
                    "end_reason": summary.end_reason,
                }
            )
    temporary.replace(target)
    metrics = calculate_batch_metrics(
        summaries,
        objective_ids=tuple(
            objective.id for objective in data.objectives if objective.enabled
        ),
        building_ids=tuple(
            building.id for building in data.buildings if building.enabled
        ),
        event_ids=tuple(event.id for event in data.events if event.enabled),
    )
    export_batch_metrics_json(
        metrics,
        target.with_suffix(".metrics.json"),
    )
    return summaries, metrics
