"""Local multiplayer orchestration over the deterministic solo rules."""

from __future__ import annotations

from collections.abc import Callable
from random import Random
from typing import TypeVar

from simucite.domain.enums import GameOutcome
from simucite.domain.models import MasterData
from simucite.domain.multiplayer import MultiplayerGameState, PlayerState
from simucite.domain.state import GameState
from simucite.engine.actions import GameRuleError
from simucite.engine.game import GameEngine

ResultType = TypeVar("ResultType")


class MultiplayerEngine:
    """Share the deck while isolating each player's personal arrondissement."""

    def __init__(
        self,
        data: MasterData,
        seed: int,
        *,
        player_count: int = 2,
    ) -> None:
        if not 2 <= player_count <= 4:
            raise ValueError("Le nombre de joueurs doit être compris entre 2 et 4.")
        self.data = data
        self.engine = GameEngine(
            data,
            seed,
            objectives_to_win=data.settings.multiplayer_objectives_to_win,
        )
        first_game = self.engine.new_game()
        shared_draw_pile = list(first_game.draw_pile)
        shared_objective_deck = list(first_game.objective_deck)
        shared_visible_objectives = list(first_game.visible_objectives)
        first_game.draw_pile = []
        players = [
            PlayerState(
                id="player_1",
                name="Joueur 1",
                game=first_game,
            )
        ]
        for index in range(1, player_count):
            players.append(
                PlayerState(
                    id=f"player_{index + 1}",
                    name=f"Joueur {index + 1}",
                    game=self.engine.new_game(
                        initialize_draw_pile=False,
                        initialize_objectives=False,
                    ),
                )
            )
        self.state = MultiplayerGameState(
            seed=seed,
            players=players,
            draw_pile=shared_draw_pile,
            objective_deck=shared_objective_deck,
            visible_objectives=shared_visible_objectives,
        )
        self._load_shared_piles()
        self._load_shared_objectives()

    @classmethod
    def restore(
        cls,
        data: MasterData,
        state: MultiplayerGameState,
        rng: Random,
    ) -> MultiplayerEngine:
        """Restore an already validated match without rebuilding its deck."""
        match = cls.__new__(cls)
        match.data = data
        match.engine = GameEngine(
            data,
            state.seed,
            objectives_to_win=data.settings.multiplayer_objectives_to_win,
        )
        match.engine.random = rng
        match.state = state
        if not state.ended:
            match._load_shared_piles()
            match._load_shared_objectives()
        return match

    @property
    def active_player(self) -> PlayerState:
        return self.state.active_player

    @property
    def active_state(self) -> GameState:
        return self.active_player.game

    def act(
        self,
        operation: Callable[[GameEngine, GameState], ResultType],
        *,
        rotate_after: bool = False,
    ) -> ResultType:
        """Execute one active-player action and update shared match state."""
        if self.state.ended:
            raise GameRuleError("La partie multijoueur est terminée.")
        self._load_shared_piles()
        self._load_shared_objectives()
        game = self.active_state
        result = operation(self.engine, game)
        self._save_shared_piles()
        self._save_shared_objectives()
        if rotate_after or game.outcome is not None:
            self.state.total_player_turns += 1
        if game.outcome is GameOutcome.VICTORY:
            self.state.winner_player_id = self.active_player.id
            self.state.end_reason = game.end_reason
        elif game.outcome is GameOutcome.DEFEAT:
            self.active_player.eliminated = True
            remaining = [
                player for player in self.state.players if not player.eliminated
            ]
            if len(remaining) == 1:
                self.state.winner_player_id = remaining[0].id
                self.state.end_reason = (
                    f"{remaining[0].name} est le dernier joueur encore en jeu."
                )
            elif remaining:
                self._rotate_active_player()
        elif rotate_after:
            self._rotate_active_player()
        if not self.state.ended:
            self._load_shared_piles()
        return result

    def _rotate_active_player(self) -> None:
        for offset in range(1, len(self.state.players) + 1):
            candidate = (self.state.active_player_index + offset) % len(
                self.state.players
            )
            if not self.state.players[candidate].eliminated:
                self.state.active_player_index = candidate
                self._load_shared_piles()
                self._load_shared_objectives()
                return
        raise RuntimeError("Aucun joueur actif ne peut recevoir le tour.")

    def _load_shared_piles(self) -> None:
        game = self.active_state
        game.draw_pile = list(self.state.draw_pile)
        game.discard_pile = list(self.state.discard_pile)

    def _save_shared_piles(self) -> None:
        game = self.active_state
        self.state.draw_pile = list(game.draw_pile)
        self.state.discard_pile = list(game.discard_pile)
        game.draw_pile = []
        game.discard_pile = []

    def _load_shared_objectives(self) -> None:
        for player in self.state.players:
            player.game.objective_deck = list(self.state.objective_deck)
            player.game.visible_objectives = list(self.state.visible_objectives)

    def _save_shared_objectives(self) -> None:
        game = self.active_state
        self.state.objective_deck = list(game.objective_deck)
        self.state.visible_objectives = list(game.visible_objectives)
        self._load_shared_objectives()
