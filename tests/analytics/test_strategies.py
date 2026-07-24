"""J7 strategy legality, reproducibility and telemetry tests."""

from pathlib import Path
from random import Random

import pytest

from simucite.analytics.strategies import StrategicBot, create_strategy
from simucite.analytics.strategy_simulation import (
    run_strategy_campaign,
    simulate_strategy_match,
)
from simucite.data.workbook_loader import load_workbook
from simucite.domain.enums import BuildingCategory, StrategyProfile, TurnPhase
from simucite.domain.models import MasterData
from simucite.engine.game import GameEngine

MASTER_WORKBOOK = Path("data/Simulation de cités - Cartes.ods")


@pytest.fixture(scope="module")
def master_data() -> MasterData:
    return load_workbook(MASTER_WORKBOOK)


@pytest.mark.parametrize("profile", tuple(StrategyProfile))
def test_each_profile_proposes_a_legal_first_action(
    master_data: MasterData,
    profile: StrategyProfile,
) -> None:
    engine = GameEngine(master_data, seed=8100)
    state = engine.new_game()
    strategy = create_strategy(profile, master_data, Random(12), 0)
    bot = StrategicBot(engine, state, strategy)

    bot.step()

    assert state.phase is TurnPhase.BUILDING
    assert sum(neighborhood.built for neighborhood in state.neighborhoods) == 1
    assert sum(bot.telemetry.neighborhood_categories.values()) == 1


def test_prudent_profile_starts_with_residential_neighborhood(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=8101)
    state = engine.new_game()
    bot = StrategicBot(
        engine,
        state,
        create_strategy(
            StrategyProfile.PRUDENT,
            master_data,
            Random(13),
            0,
        ),
    )

    bot.step()

    built = next(
        neighborhood for neighborhood in state.neighborhoods if neighborhood.built
    )
    assert built.category is BuildingCategory.RESIDENTIAL


def test_strategy_match_is_reproducible_and_accounts_for_building_draws(
    master_data: MasterData,
) -> None:
    lineup = (StrategyProfile.BALANCED, StrategyProfile.GROWTH)

    first = simulate_strategy_match(master_data, 8200, lineup)
    second = simulate_strategy_match(master_data, 8200, lineup)

    assert first == second
    for player in first.players:
        telemetry = player.telemetry
        assert sum(telemetry["building_draws"].values()) == (
            sum(telemetry["building_built"].values())
            + sum(telemetry["building_discarded_strategy"].values())
            + sum(telemetry["building_unaffordable"].values())
            + sum(telemetry["building_no_slot"].values())
        )


def test_campaign_exports_matches_buildings_events_and_report(
    master_data: MasterData,
    tmp_path: Path,
) -> None:
    profiles = (StrategyProfile.BALANCED, StrategyProfile.PRUDENT)

    summaries, report = run_strategy_campaign(
        master_data,
        games_per_lineup=1,
        start_seed=8300,
        output_directory=tmp_path,
        profiles=profiles,
    )

    assert len(summaries) == 4
    assert report.total_matches == 4
    assert len(report.matchups) == 4
    assert {metric.strategy for metric in report.profiles} == set(profiles)
    assert len(report.buildings) == len(master_data.buildings) * len(profiles)
    assert len(report.events) == len(master_data.events) * len(profiles)
    assert (tmp_path / "matches.csv").is_file()
    assert (tmp_path / "matchups.csv").is_file()
    assert (tmp_path / "buildings.csv").is_file()
    assert (tmp_path / "events.csv").is_file()
    assert (tmp_path / "report.json").is_file()
