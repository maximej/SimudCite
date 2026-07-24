"""UI controller translating user gestures into engine actions."""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable
from pathlib import Path
from random import Random
from typing import TypeVar

from pydantic import Field

from simucite.analytics.metrics import export_summary_json, summarize_game
from simucite.analytics.strategies import StrategicBot, create_strategy
from simucite.data.workbook_loader import load_workbook
from simucite.domain.effects import ImmutableModel
from simucite.domain.enums import (
    BuildingCategory,
    CardKind,
    NeighborhoodOrientation,
    Resource,
    StrategyProfile,
    TurnPhase,
)
from simucite.domain.models import (
    BuildingDefinition,
    EventDefinition,
    ObjectiveDefinition,
)
from simucite.domain.state import GameState, SlotAddress
from simucite.engine.game import GameEngine
from simucite.engine.multiplayer import MultiplayerEngine
from simucite.persistence.savegame import (
    load_game,
    load_multiplayer_game,
    save_game,
    save_multiplayer_game,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_WORKBOOK = PROJECT_ROOT / "data" / "Simulation de cités - Cartes.ods"
DEFAULT_SAVE = PROJECT_ROOT / "saves" / "current_game.json"
DEFAULT_EXPORT = PROJECT_ROOT / "exports" / "last_game.json"

ResultType = TypeVar("ResultType")


class DebugCommandRecord(ImmutableModel):
    """Verbose trace of one controller command."""

    sequence: int = Field(gt=0)
    command: str
    success: bool
    turn_before: int
    turn_after: int
    phase_before: TurnPhase
    phase_after: TurnPhase
    log_entries_added: int = Field(ge=0)
    message: str


class GameController:
    """Session-scoped adapter for the NiceGUI page."""

    def __init__(
        self,
        workbook_path: Path = DEFAULT_WORKBOOK,
        *,
        seed: int | None = None,
    ) -> None:
        self.workbook_path = workbook_path
        self.debug_verbose = True
        self.command_history: list[DebugCommandRecord] = []
        self.last_error: str | None = None
        self.data = load_workbook(workbook_path)
        self.multiplayer: MultiplayerEngine | None = None
        self.opponent_strategy: StrategyProfile | None = None
        self.ai_bots: dict[str, StrategicBot] = {}
        self.engine = GameEngine(self.data, self._seed(seed))
        self.state = self.engine.new_game()
        self._index_data()

    def new_game(
        self,
        seed: int | None = None,
        *,
        player_count: int = 1,
        opponent_strategy: StrategyProfile | None = None,
    ) -> None:
        """Start a fresh game from currently loaded data."""
        chosen_seed = self._seed(seed)

        def operation() -> None:
            if player_count == 1:
                self.multiplayer = None
                self.opponent_strategy = None
                self.ai_bots = {}
                self.engine = GameEngine(self.data, chosen_seed)
                self.state = self.engine.new_game()
            else:
                self.multiplayer = MultiplayerEngine(
                    self.data,
                    chosen_seed,
                    player_count=player_count,
                )
                self.engine = self.multiplayer.engine
                self.state = self.multiplayer.active_state
                self._configure_ai_opponents(opponent_strategy)

        self._run("new_game", operation)

    def reload_workbook(self) -> None:
        """Reload the ODS source and restart with the current seed."""
        current_seed = self.state.seed
        player_count = len(self.multiplayer.state.players) if self.multiplayer else 1
        opponent_strategy = self.opponent_strategy

        def operation() -> None:
            self.data = load_workbook(self.workbook_path)
            if player_count == 1:
                self.engine = GameEngine(self.data, current_seed)
                self.state = self.engine.new_game()
            else:
                self.multiplayer = MultiplayerEngine(
                    self.data,
                    current_seed,
                    player_count=player_count,
                )
                self.engine = self.multiplayer.engine
                self.state = self.multiplayer.active_state
                self._configure_ai_opponents(opponent_strategy)
            self._index_data()

        self._run("reload_workbook", operation)

    def save_current_game(self, path: Path = DEFAULT_SAVE) -> Path:
        """Save this session to a versioned JSON file."""
        return self._run(
            f"save_game:{path}",
            lambda: (
                save_multiplayer_game(self.multiplayer, path)
                if self.multiplayer is not None
                else save_game(self.engine, self.state, path)
            ),
        )

    def load_saved_game(self, path: Path = DEFAULT_SAVE) -> None:
        """Load a versioned JSON save into this session."""

        def operation() -> None:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if payload.get("mode") == "multiplayer":
                self.multiplayer = load_multiplayer_game(self.data, path)
                self.engine = self.multiplayer.engine
                self.state = self.multiplayer.active_state
                self.opponent_strategy = None
                self.ai_bots = {}
            else:
                self.multiplayer = None
                self.opponent_strategy = None
                self.ai_bots = {}
                self.engine, self.state = load_game(self.data, path)

        self._run(f"load_game:{path}", operation)

    def export_current_summary(self, path: Path = DEFAULT_EXPORT) -> Path:
        """Export current game statistics as JSON."""
        return self._run(
            f"export_summary:{path}",
            lambda: export_summary_json(
                summarize_game(self.state, self.data),
                path,
            ),
        )

    def build_neighborhood(
        self,
        neighborhood_id: str,
        category: BuildingCategory,
        orientation: NeighborhoodOrientation = NeighborhoodOrientation.UP,
    ) -> None:
        self._run(
            (
                f"build_neighborhood:{neighborhood_id}:{category.value}:"
                f"{orientation.value}"
            ),
            lambda: self._game_action(
                lambda engine, state: engine.build_neighborhood(
                    state,
                    neighborhood_id,
                    category,
                    orientation,
                )
            ),
        )

    def skip_neighborhood(self) -> None:
        self._run(
            "skip_neighborhood",
            lambda: self._game_action(
                lambda engine, state: engine.skip_neighborhood(state)
            ),
        )

    def draw_card(self) -> None:
        self._run(
            "draw_card",
            lambda: self._game_action(lambda engine, state: engine.draw_card(state)),
        )

    def discard_current_building(self) -> None:
        self._run(
            "discard_current_building",
            lambda: self._game_action(
                lambda engine, state: engine.discard_current_building(state)
            ),
        )

    def build_current_building(
        self,
        address: SlotAddress,
        free_cost_resource: Resource | None = None,
    ) -> None:
        free_cost_label = (
            free_cost_resource.value if free_cost_resource is not None else "none"
        )
        self._run(
            (
                f"build_current_building:{address.neighborhood_id}:"
                f"{address.slot_index}:{free_cost_label}"
            ),
            lambda: self._game_action(
                lambda engine, state: engine.build_current_building(
                    state, address, free_cost_resource
                )
            ),
        )

    def resolve_choice(self, option: str) -> None:
        self._run(
            f"resolve_choice:{option.upper()}",
            lambda: self._game_action(
                lambda engine, state: engine.resolve_choice(state, option)
            ),
        )

    def skip_building(self) -> None:
        self._run(
            "skip_building",
            lambda: self._game_action(
                lambda engine, state: engine.skip_building(state)
            ),
        )

    def end_turn(self) -> None:
        self._run(
            "end_turn",
            self._end_human_turn,
        )

    def _end_human_turn(self) -> None:
        self._game_action(
            lambda engine, state: engine.end_turn(state),
            rotate_after=True,
        )
        self._play_ai_turns()

    def multiplayer_label(self) -> str:
        """Return the current local match/player label for the header."""
        if self.multiplayer is None:
            return "Mode solo"
        match = self.multiplayer.state
        return (
            f"{match.active_player.name} · "
            f"{len(match.players)} joueurs · "
            f"tour joueur {match.total_player_turns + 1}"
        )

    def player_strategy_label(self, player_id: str) -> str:
        """Return the editorial label of one automated opponent."""
        bot = self.ai_bots.get(player_id)
        return bot.strategy.profile.value if bot is not None else "humain"

    def current_building(self) -> BuildingDefinition | None:
        card = self.state.current_card
        if card is None or card.kind is not CardKind.BUILDING:
            return None
        return self.buildings[card.id]

    def current_event(self) -> EventDefinition | None:
        card = self.state.current_card
        if card is None or card.kind is not CardKind.EVENT:
            return None
        return self.events[card.id]

    def visible_objective_definitions(self) -> tuple[ObjectiveDefinition, ...]:
        return tuple(
            self.objectives[objective_id]
            for objective_id in self.state.visible_objectives
        )

    def can_build_at(self, address: SlotAddress) -> bool:
        building = self.current_building()
        return building is not None and self.engine.can_build(
            self.state,
            building.id,
            address,
        )

    def free_cost_options_at(
        self,
        address: SlotAddress,
    ) -> tuple[Resource, ...]:
        building = self.current_building()
        if building is None:
            return ()
        return self.engine.free_cost_options(
            self.state,
            building.id,
            address.neighborhood_id,
        )

    def current_free_cost_options(self) -> tuple[Resource, ...]:
        """Return the union of exemptions available on empty matching slots."""
        building = self.current_building()
        if building is None:
            return ()
        options: set[Resource] = set()
        for address in self.engine.valid_building_slots(self.state, building.id):
            options.update(self.free_cost_options_at(address))
        return tuple(resource for resource in Resource if resource in options)

    def action_diagnostics(self) -> tuple[str, ...]:
        """Explain current state and available next actions."""
        state = self.state
        diagnostics = [
            self.multiplayer_label(),
            f"Tour: {state.turn}",
            f"Phase moteur: {state.phase.value}",
            f"Graine: {state.seed}",
            (f"Tirages: {state.draws_this_turn}/{self.engine.max_draws(state)}"),
            f"Pioche: {len(state.draw_pile)} carte(s)",
            f"Défausse: {len(state.discard_pile)} carte(s)",
            f"Objectifs gagnés: {len(state.won_objectives)}",
        ]
        if state.phase is TurnPhase.NEIGHBORHOOD:
            diagnostics.append(
                "Action attendue: construire gratuitement un quartier ou passer."
            )
        elif state.phase is TurnPhase.BUILDING:
            if state.pending_choice is not None:
                diagnostics.append(
                    "Action attendue: résoudre obligatoirement le choix A/B."
                )
            elif state.current_card is None:
                diagnostics.append(
                    "Action attendue: tirer une carte ou terminer la phase."
                )
            elif state.current_card.kind is CardKind.BUILDING:
                diagnostics.append(
                    "Action attendue: cliquer un emplacement vert ou défausser."
                )
            else:
                diagnostics.append("Événement en cours de résolution.")
        elif state.phase is TurnPhase.OBJECTIVES:
            diagnostics.append(
                "Action attendue: terminer le tour pour vérifier objectifs "
                "puis défaite."
            )
        else:
            diagnostics.append(f"Partie terminée: {state.end_reason}")
        if self.last_error:
            diagnostics.append(f"Dernière erreur: {self.last_error}")
        return tuple(diagnostics)

    def debug_snapshot_json(self) -> str:
        """Return an abundant JSON snapshot for the debug panel."""
        payload = {
            "workbook": str(self.workbook_path),
            "data_counts": {
                "buildings": len(self.data.buildings),
                "events": len(self.data.events),
                "objectives": len(self.data.objectives),
                "active_slot_capacity": sum(
                    len(neighborhood.slots) for neighborhood in self.state.neighborhoods
                ),
                "geometry_variants": len(self.data.neighborhood_slots),
            },
            "state": self.state.model_dump(mode="json"),
            "multiplayer": (
                self.multiplayer.state.model_dump(mode="json")
                if self.multiplayer is not None
                else None
            ),
            "command_history": [
                record.model_dump(mode="json") for record in self.command_history
            ],
            "diagnostics": self.action_diagnostics(),
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)

    def _game_action(
        self,
        operation: Callable[[GameEngine, GameState], ResultType],
        *,
        rotate_after: bool = False,
    ) -> ResultType:
        if self.multiplayer is None:
            return operation(self.engine, self.state)
        result = self.multiplayer.act(operation, rotate_after=rotate_after)
        self.state = self.multiplayer.active_state
        return result

    def _configure_ai_opponents(
        self,
        profile: StrategyProfile | None,
    ) -> None:
        self.opponent_strategy = profile
        self.ai_bots = {}
        if self.multiplayer is None or profile is None:
            return
        for player_index, player in enumerate(
            self.multiplayer.state.players[1:],
            start=1,
        ):
            strategy = create_strategy(
                profile,
                self.data,
                Random(
                    (self.multiplayer.state.seed + 1) * 10_007
                    + player_index * 101
                    + list(StrategyProfile).index(profile) * 1_009
                ),
                player_index,
            )
            self.ai_bots[player.id] = StrategicBot(
                self.engine,
                player.game,
                strategy,
            )

    def _play_ai_turns(self) -> None:
        if self.multiplayer is None:
            return
        actions = 0
        while (
            not self.multiplayer.state.ended
            and self.multiplayer.active_player.id in self.ai_bots
        ):
            if actions >= 100:
                raise RuntimeError("Un tour IA dépasse 100 actions élémentaires.")
            active_id = self.multiplayer.active_player.id
            phase = self.multiplayer.active_state.phase
            self.multiplayer.act(
                lambda _engine, _state, player_id=active_id: self.ai_bots[
                    player_id
                ].step(),
                rotate_after=phase is TurnPhase.OBJECTIVES,
            )
            actions += 1
        self.state = self.multiplayer.active_state

    def deck_preview(self, count: int = 15) -> tuple[str, ...]:
        """Return the next cards from top to bottom for verbose debug."""
        return tuple(
            f"{card.kind.value}:{card.id}"
            for card in reversed(self.state.draw_pile[-count:])
        )

    def _run(
        self,
        command: str,
        operation: Callable[[], ResultType],
    ) -> ResultType:
        turn_before = self.state.turn
        phase_before = self.state.phase
        state_before = self.state
        log_before = len(self.state.log)
        try:
            result = operation()
        except Exception as exc:
            self.last_error = str(exc)
            self.command_history.append(
                DebugCommandRecord(
                    sequence=len(self.command_history) + 1,
                    command=command,
                    success=False,
                    turn_before=turn_before,
                    turn_after=self.state.turn,
                    phase_before=phase_before,
                    phase_after=self.state.phase,
                    log_entries_added=(
                        len(self.state.log) - log_before
                        if self.state is state_before
                        else len(self.state.log)
                    ),
                    message=f"{type(exc).__name__}: {exc}",
                )
            )
            raise
        self.last_error = None
        self.command_history.append(
            DebugCommandRecord(
                sequence=len(self.command_history) + 1,
                command=command,
                success=True,
                turn_before=turn_before,
                turn_after=self.state.turn,
                phase_before=phase_before,
                phase_after=self.state.phase,
                log_entries_added=(
                    len(self.state.log) - log_before
                    if self.state is state_before
                    else len(self.state.log)
                ),
                message="Commande exécutée.",
            )
        )
        return result

    def _index_data(self) -> None:
        self.buildings = {building.id: building for building in self.data.buildings}
        self.events = {event.id: event for event in self.data.events}
        self.objectives = {
            objective.id: objective for objective in self.data.objectives
        }

    @staticmethod
    def _seed(seed: int | None) -> int:
        return seed if seed is not None else secrets.randbelow(2_147_483_647)
