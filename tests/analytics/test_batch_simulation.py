"""Tests for headless simulation and exports."""

import csv
import json
from pathlib import Path

from simucite.analytics.batch_simulation import run_batch, simulate_game
from simucite.data.workbook_loader import load_workbook

MASTER_WORKBOOK = Path("data/Simulation de cités - Cartes.ods")


def test_random_simulation_is_reproducible() -> None:
    data = load_workbook(MASTER_WORKBOOK)

    first = simulate_game(data, seed=4040, max_turns=5)
    second = simulate_game(data, seed=4040, max_turns=5)

    assert first == second
    assert first.seed == 4040
    assert first.turns <= 5


def test_default_simulation_runs_until_a_natural_result() -> None:
    data = load_workbook(MASTER_WORKBOOK)

    summary = simulate_game(data, seed=4041)

    assert summary.result in {"victory", "defeat"}
    assert "Limite de" not in summary.end_reason


def test_batch_exports_required_csv_columns(tmp_path: Path) -> None:
    data = load_workbook(MASTER_WORKBOOK)
    output = tmp_path / "batch.csv"

    summaries, metrics = run_batch(
        data,
        games=3,
        start_seed=5000,
        output=output,
        max_turns=4,
    )

    assert len(summaries) == 3
    assert metrics.games == 3
    assert metrics.victories + metrics.defeats + metrics.turn_limits == 3
    assert metrics.average_buildings >= 0
    assert metrics.average_events >= 0
    assert set(metrics.objective_completion_counts) == {
        objective.id for objective in data.objectives
    }
    assert set(metrics.building_construction_counts) == {
        building.id for building in data.buildings
    }
    assert set(metrics.event_encounter_counts) == {event.id for event in data.events}
    with output.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 3
    assert {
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
    } <= set(rows[0])
    report_path = output.with_suffix(".metrics.json")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["games"] == 3
    assert report["objective_completion_counts"] == (
        metrics.objective_completion_counts
    )
