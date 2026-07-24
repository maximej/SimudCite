"""Deterministic local multiplayer simulations and J6 metrics."""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from pydantic import Field

from simucite.analytics.batch_simulation import RandomBot
from simucite.domain.effects import ImmutableModel, ResourceValues
from simucite.domain.enums import GameOutcome, LogAction, TurnPhase
from simucite.domain.models import MasterData
from simucite.domain.multiplayer import PlayerState
from simucite.engine.multiplayer import MultiplayerEngine


class MultiplayerPlayerSummary(ImmutableModel):
    """One player's result inside a multiplayer match."""

    player_id: str
    result: str
    turns: int = Field(ge=0)
    objectives_won: int = Field(ge=0)
    buildings_built: int = Field(ge=0)
    construction_frequency: float = Field(ge=0)
    objective_ids: tuple[str, ...]
    building_ids: tuple[str, ...]
    final_resources: ResourceValues
    end_reason: str


class MultiplayerMatchSummary(ImmutableModel):
    """Stable summary of one local multiplayer match."""

    seed: int
    winner_player_id: str
    victory_type: str
    total_player_turns: int = Field(gt=0)
    rounds: int = Field(gt=0)
    players: tuple[MultiplayerPlayerSummary, ...]
    end_reason: str


class MultiplayerBatchMetrics(ImmutableModel):
    """Aggregate integration and balance metrics for multiplayer games."""

    games: int = Field(gt=0)
    average_player_turns_per_match: float = Field(ge=0)
    average_rounds: float = Field(ge=0)
    average_buildings_per_player: float = Field(ge=0)
    construction_frequency: float = Field(ge=0, le=1)
    objective_victories: int = Field(ge=0)
    elimination_victories: int = Field(ge=0)
    early_defeat_matches: int = Field(ge=0)
    player_win_counts: dict[str, int]
    average_objectives_per_player: float = Field(ge=0)
    average_final_resources: dict[str, float]
    objective_completion_counts: dict[str, int]
    building_construction_counts: dict[str, int]


def _player_summary(
    player: PlayerState,
    *,
    winner_player_id: str,
) -> MultiplayerPlayerSummary:
    game = player.game
    completed_turns = sum(entry.action is LogAction.TURN_ENDED for entry in game.log)
    if game.outcome is not None:
        completed_turns += 1
    building_ids = tuple(
        slot.building_id
        for neighborhood in game.neighborhoods
        for slot in neighborhood.slots
        if slot.building_id is not None
    )
    buildings = len(building_ids)
    if player.id == winner_player_id:
        result = "victory"
    elif player.eliminated:
        result = "defeat"
    else:
        result = "unfinished"
    return MultiplayerPlayerSummary(
        player_id=player.id,
        result=result,
        turns=completed_turns,
        objectives_won=len(game.won_objectives),
        buildings_built=buildings,
        construction_frequency=(buildings / completed_turns if completed_turns else 0),
        objective_ids=tuple(game.won_objectives),
        building_ids=building_ids,
        final_resources=game.resources,
        end_reason=game.end_reason or result,
    )


def simulate_multiplayer_game(
    data: MasterData,
    seed: int,
    *,
    player_count: int = 2,
    max_player_turns: int = 500,
) -> MultiplayerMatchSummary:
    """Play one match with reproducible random bots."""
    match = MultiplayerEngine(data, seed, player_count=player_count)
    bots = {
        player.id: RandomBot(match.engine, player.game)
        for player in match.state.players
    }
    while not match.state.ended:
        if match.state.total_player_turns >= max_player_turns:
            raise RuntimeError(
                f"Partie multijoueur sans fin après {max_player_turns} tours."
            )
        phase_before = match.active_state.phase
        match.act(
            lambda _engine, _state: bots[match.active_player.id].step(),
            rotate_after=phase_before is TurnPhase.OBJECTIVES,
        )
    winner_id = match.state.winner_player_id
    if winner_id is None:
        raise RuntimeError("La partie terminée ne possède aucun gagnant.")
    players = tuple(
        _player_summary(player, winner_player_id=winner_id)
        for player in match.state.players
    )
    winner = next(player for player in match.state.players if player.id == winner_id)
    victory_type = (
        "objective_or_board"
        if winner.game.outcome is GameOutcome.VICTORY
        else "last_player"
    )
    return MultiplayerMatchSummary(
        seed=seed,
        winner_player_id=winner_id,
        victory_type=victory_type,
        total_player_turns=match.state.total_player_turns,
        rounds=max(player.turns for player in players),
        players=players,
        end_reason=match.state.end_reason or "Partie terminée.",
    )


def calculate_multiplayer_metrics(
    summaries: tuple[MultiplayerMatchSummary, ...],
) -> MultiplayerBatchMetrics:
    """Aggregate multiplayer duration, construction and outcome indicators."""
    if not summaries:
        raise ValueError("Au moins un résultat multijoueur est requis.")
    games = len(summaries)
    players = tuple(player for summary in summaries for player in summary.players)
    total_turns = sum(player.turns for player in players)
    total_buildings = sum(player.buildings_built for player in players)
    objective_counts = Counter(
        objective_id for player in players for objective_id in player.objective_ids
    )
    building_counts = Counter(
        building_id for player in players for building_id in player.building_ids
    )
    return MultiplayerBatchMetrics(
        games=games,
        average_player_turns_per_match=(
            sum(summary.total_player_turns for summary in summaries) / games
        ),
        average_rounds=sum(summary.rounds for summary in summaries) / games,
        average_buildings_per_player=total_buildings / len(players),
        construction_frequency=(total_buildings / total_turns if total_turns else 0),
        objective_victories=sum(
            summary.victory_type == "objective_or_board" for summary in summaries
        ),
        elimination_victories=sum(
            summary.victory_type == "last_player" for summary in summaries
        ),
        early_defeat_matches=sum(
            any(
                player.result == "defeat" and player.turns <= 10
                for player in summary.players
            )
            for summary in summaries
        ),
        player_win_counts=dict(
            sorted(Counter(summary.winner_player_id for summary in summaries).items())
        ),
        average_objectives_per_player=(
            sum(player.objectives_won for player in players) / len(players)
        ),
        average_final_resources={
            resource: sum(
                getattr(player.final_resources, resource) for player in players
            )
            / len(players)
            for resource in ResourceValues.model_fields
        },
        objective_completion_counts=dict(sorted(objective_counts.items())),
        building_construction_counts=dict(sorted(building_counts.items())),
    )


def run_multiplayer_batch(
    data: MasterData,
    *,
    games: int,
    start_seed: int,
    output: str | Path,
    player_count: int = 2,
) -> tuple[
    tuple[MultiplayerMatchSummary, ...],
    MultiplayerBatchMetrics,
]:
    """Run and export a deterministic multiplayer batch."""
    if games <= 0:
        raise ValueError("Le nombre de parties doit être strictement positif.")
    summaries = tuple(
        simulate_multiplayer_game(
            data,
            start_seed + index,
            player_count=player_count,
        )
        for index in range(games)
    )
    metrics = calculate_multiplayer_metrics(summaries)
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=(
                "seed",
                "winner_player_id",
                "victory_type",
                "total_player_turns",
                "rounds",
                "player_1_turns",
                "player_1_buildings",
                "player_2_turns",
                "player_2_buildings",
                "end_reason",
            ),
        )
        writer.writeheader()
        for summary in summaries:
            first, second = summary.players[:2]
            writer.writerow(
                {
                    "seed": summary.seed,
                    "winner_player_id": summary.winner_player_id,
                    "victory_type": summary.victory_type,
                    "total_player_turns": summary.total_player_turns,
                    "rounds": summary.rounds,
                    "player_1_turns": first.turns,
                    "player_1_buildings": first.buildings_built,
                    "player_2_turns": second.turns,
                    "player_2_buildings": second.buildings_built,
                    "end_reason": summary.end_reason,
                }
            )
    temporary.replace(target)
    target.with_suffix(".metrics.json").write_text(
        metrics.model_dump_json(indent=2),
        encoding="utf-8",
    )
    return summaries, metrics
