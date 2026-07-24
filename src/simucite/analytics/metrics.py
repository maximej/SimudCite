"""Game summaries and balance indicators."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from pydantic import Field

from simucite.domain.effects import ImmutableModel, ResourceValues
from simucite.domain.enums import LogAction
from simucite.domain.models import MasterData
from simucite.domain.state import GameState


class GameSummary(ImmutableModel):
    """Stable result format for one game or simulation."""

    seed: int
    result: str
    turns: int = Field(ge=0)
    objectives_won: int = Field(ge=0)
    objective_ids: tuple[str, ...]
    final_resources: ResourceValues
    buildings_built: tuple[str, ...]
    events_encountered: tuple[str, ...]
    end_reason: str


class BatchMetrics(ImmutableModel):
    """Aggregate indicators for a batch of games."""

    games: int = Field(gt=0)
    victories: int = Field(ge=0)
    defeats: int = Field(ge=0)
    turn_limits: int = Field(ge=0)
    victory_rate: float = Field(ge=0, le=1)
    average_turns: float = Field(ge=0)
    average_objectives: float = Field(ge=0)
    average_buildings: float = Field(ge=0)
    average_events: float = Field(ge=0)
    average_final_resources: dict[str, float]
    objective_completion_counts: dict[str, int]
    objective_completion_rates: dict[str, float]
    building_construction_counts: dict[str, int]
    event_encounter_counts: dict[str, int]
    end_reason_counts: dict[str, int]


def summarize_game(
    state: GameState,
    data: MasterData,
    *,
    result: str | None = None,
    turns: int | None = None,
    end_reason: str | None = None,
) -> GameSummary:
    """Build a JSON-ready summary without changing game state."""
    event_ids = {event.id for event in data.events}
    buildings = tuple(
        slot.building_id
        for neighborhood in state.neighborhoods
        for slot in neighborhood.slots
        if slot.building_id is not None
    )
    events = tuple(
        entry.source_id
        for entry in state.log
        if entry.action is LogAction.CARD_DRAWN and entry.source_id in event_ids
    )
    resolved_result = result or (
        state.outcome.value if state.outcome is not None else "in_progress"
    )
    return GameSummary(
        seed=state.seed,
        result=resolved_result,
        turns=turns if turns is not None else state.turn,
        objectives_won=len(state.won_objectives),
        objective_ids=tuple(state.won_objectives),
        final_resources=state.resources,
        buildings_built=buildings,
        events_encountered=events,
        end_reason=end_reason or state.end_reason or "Partie en cours.",
    )


def calculate_batch_metrics(
    summaries: tuple[GameSummary, ...],
    *,
    objective_ids: tuple[str, ...] = (),
    building_ids: tuple[str, ...] = (),
    event_ids: tuple[str, ...] = (),
) -> BatchMetrics:
    """Calculate lightweight balancing indicators."""
    if not summaries:
        raise ValueError("Au moins un résultat est requis.")
    games = len(summaries)
    victories = sum(summary.result == "victory" for summary in summaries)
    defeats = sum(summary.result == "defeat" for summary in summaries)
    turn_limits = sum(summary.result == "turn_limit" for summary in summaries)
    resource_averages = {
        resource: sum(
            getattr(summary.final_resources, resource) for summary in summaries
        )
        / games
        for resource in ResourceValues.model_fields
    }
    objective_counts = Counter(
        objective_id for summary in summaries for objective_id in summary.objective_ids
    )
    building_counts = Counter(
        building_id for summary in summaries for building_id in summary.buildings_built
    )
    event_counts = Counter(
        event_id for summary in summaries for event_id in summary.events_encountered
    )
    end_reason_counts = Counter(summary.end_reason for summary in summaries)
    objective_counts.update({objective_id: 0 for objective_id in objective_ids})
    building_counts.update({building_id: 0 for building_id in building_ids})
    event_counts.update({event_id: 0 for event_id in event_ids})
    sorted_objectives = dict(sorted(objective_counts.items()))
    return BatchMetrics(
        games=games,
        victories=victories,
        defeats=defeats,
        turn_limits=turn_limits,
        victory_rate=victories / games,
        average_turns=sum(summary.turns for summary in summaries) / games,
        average_objectives=(
            sum(summary.objectives_won for summary in summaries) / games
        ),
        average_buildings=(
            sum(len(summary.buildings_built) for summary in summaries) / games
        ),
        average_events=(
            sum(len(summary.events_encountered) for summary in summaries) / games
        ),
        average_final_resources=resource_averages,
        objective_completion_counts=sorted_objectives,
        objective_completion_rates={
            objective_id: count / games
            for objective_id, count in sorted_objectives.items()
        },
        building_construction_counts=dict(sorted(building_counts.items())),
        event_encounter_counts=dict(sorted(event_counts.items())),
        end_reason_counts=dict(sorted(end_reason_counts.items())),
    )


def export_summary_json(summary: GameSummary, path: str | Path) -> Path:
    """Write one result as version-independent JSON."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(
        json.dumps(
            summary.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    temporary.replace(target)
    return target


def export_batch_metrics_json(
    metrics: BatchMetrics,
    path: str | Path,
) -> Path:
    """Write a detailed, deterministic J6 balance report."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(
        metrics.model_dump_json(indent=2),
        encoding="utf-8",
    )
    temporary.replace(target)
    return target
