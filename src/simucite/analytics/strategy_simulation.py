"""J7 comparative campaigns with per-profile and per-card telemetry."""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
from random import Random

from pydantic import Field

from simucite.analytics.strategies import (
    StrategicBot,
    StrategyTelemetry,
    create_strategy,
)
from simucite.domain.effects import ImmutableModel, ResourceValues
from simucite.domain.enums import GameOutcome, LogAction, StrategyProfile, TurnPhase
from simucite.domain.models import MasterData
from simucite.domain.multiplayer import PlayerState
from simucite.engine.multiplayer import MultiplayerEngine


class StrategicPlayerSummary(ImmutableModel):
    """One automated player's result and decision telemetry."""

    player_id: str
    strategy: StrategyProfile
    result: str
    turns: int = Field(ge=0)
    objectives_won: int = Field(ge=0)
    objective_ids: tuple[str, ...]
    buildings_built: int = Field(ge=0)
    building_ids: tuple[str, ...]
    final_resources: ResourceValues
    telemetry: dict[str, dict[str, int]]


class StrategicMatchSummary(ImmutableModel):
    """One deterministic two-strategy match."""

    seed: int
    lineup: tuple[StrategyProfile, StrategyProfile]
    winner_player_id: str
    victory_type: str
    total_player_turns: int = Field(gt=0)
    rounds: int = Field(gt=0)
    players: tuple[StrategicPlayerSummary, StrategicPlayerSummary]
    end_reason: str


class ProfileMetrics(ImmutableModel):
    """Aggregate performance of one strategy across balanced lineups."""

    strategy: StrategyProfile
    appearances: int = Field(gt=0)
    wins: int = Field(ge=0)
    win_rate: float = Field(ge=0, le=1)
    wins_as_player_1: int = Field(ge=0)
    wins_as_player_2: int = Field(ge=0)
    eliminations: int = Field(ge=0)
    average_turns: float = Field(ge=0)
    average_buildings: float = Field(ge=0)
    construction_frequency: float = Field(ge=0, le=1)
    average_objectives: float = Field(ge=0)
    average_final_resources: dict[str, float]
    objective_completion_counts: dict[str, int]


class BuildingCardMetrics(ImmutableModel):
    """Construction funnel and outcome association for one building/profile."""

    strategy: StrategyProfile
    building_id: str
    building_name: str
    category: str
    level: str
    copies: int = Field(gt=0)
    draws: int = Field(ge=0)
    builds: int = Field(ge=0)
    build_rate_when_drawn: float = Field(ge=0, le=1)
    voluntary_discards: int = Field(ge=0)
    unaffordable_discards: int = Field(ge=0)
    no_slot_discards: int = Field(ge=0)
    choice_a: int = Field(ge=0)
    choice_b: int = Field(ge=0)
    matches_with_building: int = Field(ge=0)
    wins_with_building: int = Field(ge=0)
    win_rate_when_built: float = Field(ge=0, le=1)


class EventCardMetrics(ImmutableModel):
    """Encounter, choice and defeat association for one event/profile."""

    strategy: StrategyProfile
    event_id: str
    event_name: str
    encounters: int = Field(ge=0)
    choice_a: int = Field(ge=0)
    choice_b: int = Field(ge=0)
    matches_encountered: int = Field(ge=0)
    eliminations_after_encounter: int = Field(ge=0)


class MatchupMetrics(ImmutableModel):
    """Seat-sensitive result of one ordered strategy confrontation."""

    player_1_strategy: StrategyProfile
    player_2_strategy: StrategyProfile
    matches: int = Field(gt=0)
    player_1_wins: int = Field(ge=0)
    player_2_wins: int = Field(ge=0)
    player_1_win_rate: float = Field(ge=0, le=1)
    average_rounds: float = Field(ge=0)
    average_player_1_buildings: float = Field(ge=0)
    average_player_2_buildings: float = Field(ge=0)
    elimination_victories: int = Field(ge=0)


class StrategyCampaignReport(ImmutableModel):
    """Complete J7 report suitable for JSON and CSV exports."""

    games_per_lineup: int = Field(gt=0)
    total_matches: int = Field(gt=0)
    matchups: tuple[MatchupMetrics, ...]
    profiles: tuple[ProfileMetrics, ...]
    buildings: tuple[BuildingCardMetrics, ...]
    events: tuple[EventCardMetrics, ...]


def _telemetry_payload(telemetry: StrategyTelemetry) -> dict[str, dict[str, int]]:
    return {
        field_name: dict(sorted(getattr(telemetry, field_name).items()))
        for field_name in (
            "building_draws",
            "building_built",
            "building_discarded_strategy",
            "building_unaffordable",
            "building_no_slot",
            "event_draws",
            "choices",
            "neighborhood_categories",
        )
    }


def _player_summary(
    player: PlayerState,
    bot: StrategicBot,
    *,
    winner_player_id: str,
) -> StrategicPlayerSummary:
    game = player.game
    turns = sum(entry.action is LogAction.TURN_ENDED for entry in game.log)
    if game.outcome is not None:
        turns += 1
    building_ids = tuple(
        slot.building_id
        for neighborhood in game.neighborhoods
        for slot in neighborhood.slots
        if slot.building_id is not None
    )
    result = (
        "victory"
        if player.id == winner_player_id
        else ("defeat" if player.eliminated else "unfinished")
    )
    return StrategicPlayerSummary(
        player_id=player.id,
        strategy=bot.strategy.profile,
        result=result,
        turns=turns,
        objectives_won=len(game.won_objectives),
        objective_ids=tuple(game.won_objectives),
        buildings_built=len(building_ids),
        building_ids=building_ids,
        final_resources=game.resources,
        telemetry=_telemetry_payload(bot.telemetry),
    )


def simulate_strategy_match(
    data: MasterData,
    seed: int,
    lineup: tuple[StrategyProfile, StrategyProfile],
    *,
    max_player_turns: int = 500,
) -> StrategicMatchSummary:
    """Play one match with separate deterministic RNG streams per strategy."""
    match = MultiplayerEngine(data, seed, player_count=2)
    bots: dict[str, StrategicBot] = {}
    profile_order = {profile: index for index, profile in enumerate(StrategyProfile)}
    for player_index, (player, profile) in enumerate(
        zip(match.state.players, lineup, strict=True)
    ):
        strategy_seed = (
            (seed + 1) * 10_007 + player_index * 101 + profile_order[profile] * 1_009
        )
        strategy = create_strategy(
            profile,
            data,
            Random(strategy_seed),
            player_index,
        )
        bots[player.id] = StrategicBot(match.engine, player.game, strategy)

    while not match.state.ended:
        if match.state.total_player_turns >= max_player_turns:
            raise RuntimeError(
                f"Partie stratégique sans fin après {max_player_turns} tours."
            )
        active_id = match.active_player.id
        phase_before = match.active_state.phase
        match.act(
            lambda _engine, _state, player_id=active_id: bots[player_id].step(),
            rotate_after=phase_before is TurnPhase.OBJECTIVES,
        )

    winner_id = match.state.winner_player_id
    if winner_id is None:
        raise RuntimeError("La partie stratégique terminée n'a aucun gagnant.")
    players = tuple(
        _player_summary(
            player,
            bots[player.id],
            winner_player_id=winner_id,
        )
        for player in match.state.players
    )
    winner = next(player for player in match.state.players if player.id == winner_id)
    victory_type = (
        "objective_or_board"
        if winner.game.outcome is GameOutcome.VICTORY
        else "last_player"
    )
    return StrategicMatchSummary(
        seed=seed,
        lineup=lineup,
        winner_player_id=winner_id,
        victory_type=victory_type,
        total_player_turns=match.state.total_player_turns,
        rounds=max(player.turns for player in players),
        players=players,
        end_reason=match.state.end_reason or "Partie terminée.",
    )


def calculate_strategy_report(
    data: MasterData,
    summaries: tuple[StrategicMatchSummary, ...],
    *,
    games_per_lineup: int,
    profiles: tuple[StrategyProfile, ...],
) -> StrategyCampaignReport:
    """Aggregate comparable profile, building and event indicators."""
    appearances: dict[StrategyProfile, list[StrategicPlayerSummary]] = defaultdict(list)
    for summary in summaries:
        for player in summary.players:
            appearances[player.strategy].append(player)

    profile_metrics = []
    building_metrics = []
    event_metrics = []
    for profile in profiles:
        players = appearances[profile]
        total_turns = sum(player.turns for player in players)
        total_buildings = sum(player.buildings_built for player in players)
        objective_counts = Counter(
            objective_id for player in players for objective_id in player.objective_ids
        )
        profile_metrics.append(
            ProfileMetrics(
                strategy=profile,
                appearances=len(players),
                wins=sum(player.result == "victory" for player in players),
                win_rate=(
                    sum(player.result == "victory" for player in players) / len(players)
                ),
                wins_as_player_1=sum(
                    player.result == "victory" and player.player_id == "player_1"
                    for player in players
                ),
                wins_as_player_2=sum(
                    player.result == "victory" and player.player_id == "player_2"
                    for player in players
                ),
                eliminations=sum(player.result == "defeat" for player in players),
                average_turns=sum(player.turns for player in players) / len(players),
                average_buildings=total_buildings / len(players),
                construction_frequency=(
                    total_buildings / total_turns if total_turns else 0
                ),
                average_objectives=(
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
            )
        )

        for building in data.buildings:
            draws = sum(
                player.telemetry["building_draws"].get(building.id, 0)
                for player in players
            )
            builds = sum(
                player.telemetry["building_built"].get(building.id, 0)
                for player in players
            )
            matches_with = sum(building.id in player.building_ids for player in players)
            wins_with = sum(
                player.result == "victory" and building.id in player.building_ids
                for player in players
            )
            building_metrics.append(
                BuildingCardMetrics(
                    strategy=profile,
                    building_id=building.id,
                    building_name=building.name,
                    category=building.category.value,
                    level=building.level.value,
                    copies=building.copies,
                    draws=draws,
                    builds=builds,
                    build_rate_when_drawn=builds / draws if draws else 0,
                    voluntary_discards=sum(
                        player.telemetry["building_discarded_strategy"].get(
                            building.id, 0
                        )
                        for player in players
                    ),
                    unaffordable_discards=sum(
                        player.telemetry["building_unaffordable"].get(building.id, 0)
                        for player in players
                    ),
                    no_slot_discards=sum(
                        player.telemetry["building_no_slot"].get(building.id, 0)
                        for player in players
                    ),
                    choice_a=sum(
                        player.telemetry["choices"].get(f"{building.id}:A", 0)
                        for player in players
                    ),
                    choice_b=sum(
                        player.telemetry["choices"].get(f"{building.id}:B", 0)
                        for player in players
                    ),
                    matches_with_building=matches_with,
                    wins_with_building=wins_with,
                    win_rate_when_built=(
                        wins_with / matches_with if matches_with else 0
                    ),
                )
            )

        for event in data.events:
            encounters = sum(
                player.telemetry["event_draws"].get(event.id, 0) for player in players
            )
            encountered_players = [
                player
                for player in players
                if player.telemetry["event_draws"].get(event.id, 0)
            ]
            event_metrics.append(
                EventCardMetrics(
                    strategy=profile,
                    event_id=event.id,
                    event_name=event.name,
                    encounters=encounters,
                    choice_a=sum(
                        player.telemetry["choices"].get(f"{event.id}:A", 0)
                        for player in players
                    ),
                    choice_b=sum(
                        player.telemetry["choices"].get(f"{event.id}:B", 0)
                        for player in players
                    ),
                    matches_encountered=len(encountered_players),
                    eliminations_after_encounter=sum(
                        player.result == "defeat" for player in encountered_players
                    ),
                )
            )

    matchup_metrics = []
    for player_1_profile, player_2_profile in product(profiles, repeat=2):
        matches = [
            summary
            for summary in summaries
            if summary.lineup == (player_1_profile, player_2_profile)
        ]
        matchup_metrics.append(
            MatchupMetrics(
                player_1_strategy=player_1_profile,
                player_2_strategy=player_2_profile,
                matches=len(matches),
                player_1_wins=sum(
                    summary.winner_player_id == "player_1" for summary in matches
                ),
                player_2_wins=sum(
                    summary.winner_player_id == "player_2" for summary in matches
                ),
                player_1_win_rate=(
                    sum(summary.winner_player_id == "player_1" for summary in matches)
                    / len(matches)
                ),
                average_rounds=(
                    sum(summary.rounds for summary in matches) / len(matches)
                ),
                average_player_1_buildings=(
                    sum(summary.players[0].buildings_built for summary in matches)
                    / len(matches)
                ),
                average_player_2_buildings=(
                    sum(summary.players[1].buildings_built for summary in matches)
                    / len(matches)
                ),
                elimination_victories=sum(
                    summary.victory_type == "last_player" for summary in matches
                ),
            )
        )

    return StrategyCampaignReport(
        games_per_lineup=games_per_lineup,
        total_matches=len(summaries),
        matchups=tuple(matchup_metrics),
        profiles=tuple(profile_metrics),
        buildings=tuple(building_metrics),
        events=tuple(event_metrics),
    )


def run_strategy_campaign(
    data: MasterData,
    *,
    games_per_lineup: int,
    start_seed: int,
    output_directory: str | Path,
    profiles: tuple[StrategyProfile, ...] = tuple(StrategyProfile),
) -> tuple[tuple[StrategicMatchSummary, ...], StrategyCampaignReport]:
    """Run every ordered two-player lineup on the same seed range."""
    if games_per_lineup <= 0:
        raise ValueError("Le nombre de parties par confrontation doit être positif.")
    if not profiles:
        raise ValueError("Au moins un profil stratégique est requis.")
    lineups = tuple(product(profiles, repeat=2))
    summaries = tuple(
        simulate_strategy_match(
            data,
            start_seed + game_index,
            lineup,
        )
        for lineup in lineups
        for game_index in range(games_per_lineup)
    )
    report = calculate_strategy_report(
        data,
        summaries,
        games_per_lineup=games_per_lineup,
        profiles=profiles,
    )
    target = Path(output_directory)
    target.mkdir(parents=True, exist_ok=True)
    _export_matches(summaries, target / "matches.csv")
    _export_models(report.matchups, target / "matchups.csv")
    _export_models(report.buildings, target / "buildings.csv")
    _export_models(report.events, target / "events.csv")
    (target / "report.json").write_text(
        report.model_dump_json(indent=2),
        encoding="utf-8",
    )
    return summaries, report


def _export_matches(
    summaries: tuple[StrategicMatchSummary, ...],
    path: Path,
) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    columns = (
        "seed",
        "player_id",
        "strategy",
        "seat",
        "opponent_strategy",
        "result",
        "turns",
        "buildings",
        "objectives",
        "victory_type",
        "end_reason",
    )
    with temporary.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for summary in summaries:
            for seat, player in enumerate(summary.players, start=1):
                writer.writerow(
                    {
                        "seed": summary.seed,
                        "player_id": player.player_id,
                        "strategy": player.strategy.value,
                        "seat": seat,
                        "opponent_strategy": summary.lineup[1 - (seat - 1)].value,
                        "result": player.result,
                        "turns": player.turns,
                        "buildings": player.buildings_built,
                        "objectives": player.objectives_won,
                        "victory_type": summary.victory_type,
                        "end_reason": summary.end_reason,
                    }
                )
    temporary.replace(path)


def _export_models(models: tuple[ImmutableModel, ...], path: Path) -> None:
    if not models:
        return
    temporary = path.with_suffix(path.suffix + ".tmp")
    columns = tuple(models[0].model_dump(mode="json"))
    with temporary.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for model in models:
            writer.writerow(model.model_dump(mode="json"))
    temporary.replace(path)
