"""Tests for minimal board construction and turn orchestration."""

from pathlib import Path

import pytest

from simucite.data.workbook_loader import load_workbook
from simucite.domain.enums import (
    BuildingCategory,
    GameOutcome,
    LogAction,
    NeighborhoodOrientation,
    Resource,
    TurnPhase,
)
from simucite.domain.models import MasterData
from simucite.domain.state import SlotAddress
from simucite.engine.actions import GameRuleError
from simucite.engine.game import GameEngine

MASTER_WORKBOOK = Path("data/Simulation de cités - Cartes.ods")


@pytest.fixture(scope="module")
def master_data() -> MasterData:
    return load_workbook(MASTER_WORKBOOK)


def test_new_game_has_expected_board_and_resources(
    master_data: MasterData,
) -> None:
    state = GameEngine(master_data, seed=1234).new_game()

    assert state.seed == 1234
    assert state.turn == 1
    assert state.phase is TurnPhase.NEIGHBORHOOD
    assert state.resources.money == 6
    assert state.resources.happiness == 4
    assert state.resources.population == 1
    assert state.resources.employment == 1
    assert len(state.neighborhoods) == 7
    assert all(len(neighborhood.slots) == 3 for neighborhood in state.neighborhoods)
    assert all(neighborhood.orientation is None for neighborhood in state.neighborhoods)
    assert all(not neighborhood.built for neighborhood in state.neighborhoods)
    assert state.log[0].action is LogAction.GAME_STARTED


def test_only_one_free_neighborhood_can_be_built_per_turn(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=1)
    state = engine.new_game()

    resolution = engine.build_neighborhood(
        state,
        "west",
        BuildingCategory.RESIDENTIAL,
        NeighborhoodOrientation.DOWN,
    )

    assert state.resources.money == 6
    assert state.neighborhood("west").built
    assert state.neighborhood("west").orientation is NeighborhoodOrientation.DOWN
    assert [(slot.x, slot.y) for slot in state.neighborhood("west").slots] == [
        (170, 286),
        (130, 286),
        (150, 321),
    ]
    assert state.phase is TurnPhase.BUILDING
    assert resolution[0].action is LogAction.NEIGHBORHOOD_BUILT
    with pytest.raises(GameRuleError, match="phase"):
        engine.build_neighborhood(state, "center", BuildingCategory.COMMERCIAL)

    engine.skip_building(state)
    engine.end_turn(state)
    assert state.turn == 2
    assert state.phase is TurnPhase.NEIGHBORHOOD


def test_neighborhood_orientation_changes_geometry(
    master_data: MasterData,
) -> None:
    up_engine = GameEngine(master_data, seed=10)
    up_state = up_engine.new_game()
    up_engine.build_neighborhood(
        up_state,
        "center",
        BuildingCategory.COMMERCIAL,
        NeighborhoodOrientation.UP,
    )

    down_engine = GameEngine(master_data, seed=10)
    down_state = down_engine.new_game()
    down_engine.build_neighborhood(
        down_state,
        "center",
        BuildingCategory.COMMERCIAL,
        NeighborhoodOrientation.DOWN,
    )

    up_slots = up_state.neighborhood("center").slots
    down_slots = down_state.neighborhood("center").slots
    assert [(slot.x, slot.y) for slot in up_slots] != [
        (slot.x, slot.y) for slot in down_slots
    ]
    assert [slot.facing_neighborhood_ids for slot in up_slots] != [
        slot.facing_neighborhood_ids for slot in down_slots
    ]


def test_unaffordable_building_leaves_state_unchanged(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=2)
    state = engine.new_game()
    engine.build_neighborhood(state, "west", BuildingCategory.RESIDENTIAL)
    address = SlotAddress(neighborhood_id="west", slot_index=0)
    resources_before = state.resources

    assert not engine.can_build(state, "gare_centrale", address)
    with pytest.raises(GameRuleError, match="intégralement"):
        engine.build_building(state, "gare_centrale", address)

    assert state.resources == resources_before
    assert state.neighborhood("west").slots[0].building_id is None


def test_residential_building_never_costs_population(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=3)
    state = engine.new_game()
    engine.build_neighborhood(state, "west", BuildingCategory.RESIDENTIAL)

    engine.build_building(
        state,
        "immeuble_collectif",
        SlotAddress(neighborhood_id="west", slot_index=0),
        free_cost_resource=Resource.MONEY,
    )

    assert state.resources.population == 6
    assert state.resources.employment == 6
    cost_logs = [
        entry
        for entry in state.log
        if entry.action is LogAction.COST_PAID and entry.resource is not None
    ]
    assert {entry.resource.value for entry in cost_logs} == {"happiness"}


def test_linked_neighborhood_counts_all_buildings_and_bases(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=4)
    state = engine.new_game()
    state.resources = state.resources.model_copy(update={"employment": 10})
    engine.build_neighborhood(state, "west", BuildingCategory.COMMERCIAL)
    engine.build_building(
        state,
        "boutique",
        SlotAddress(neighborhood_id="west", slot_index=1),
        free_cost_resource=Resource.MONEY,
    )
    engine.end_turn(state)
    engine.build_neighborhood(state, "center", BuildingCategory.COMMERCIAL)

    engine.build_building(
        state,
        "boutique",
        SlotAddress(neighborhood_id="center", slot_index=1),
        free_cost_resource=Resource.MONEY,
    )

    neighbor_logs = [
        entry for entry in state.log if entry.action is LogAction.NEIGHBOR_EFFECT
    ]
    assert len(neighbor_logs) == 2
    assert neighbor_logs[-1].delta == 3


def test_matching_neighborhood_waives_one_chosen_cost(
    master_data: MasterData,
) -> None:
    matching_engine = GameEngine(master_data, seed=40)
    matching = matching_engine.new_game()
    matching_engine.build_neighborhood(
        matching,
        "west",
        BuildingCategory.COMMERCIAL,
    )
    matching.resources = matching.resources.model_copy(update={"employment": 10})
    matching_engine.build_building(
        matching,
        "boutique",
        SlotAddress(neighborhood_id="west", slot_index=0),
        free_cost_resource=Resource.EMPLOYMENT,
    )

    other_engine = GameEngine(master_data, seed=41)
    other = other_engine.new_game()
    other_engine.build_neighborhood(
        other,
        "west",
        BuildingCategory.RESIDENTIAL,
    )
    other.resources = other.resources.model_copy(update={"employment": 10})
    other_engine.build_building(
        other,
        "boutique",
        SlotAddress(neighborhood_id="west", slot_index=0),
    )

    matching_employment_costs = [
        entry
        for entry in matching.log
        if entry.action is LogAction.COST_PAID
        and entry.resource is not None
        and entry.resource is Resource.EMPLOYMENT
    ]
    other_money_costs = [
        entry
        for entry in other.log
        if entry.action is LogAction.COST_PAID
        and entry.resource is not None
        and entry.resource.value == "money"
    ]
    assert matching_employment_costs == []
    assert other_money_costs[-1].delta == -1
    assert any(
        entry.action is LogAction.COST_WAIVED and entry.resource is Resource.EMPLOYMENT
        for entry in matching.log
    )


def test_matching_neighborhood_requires_a_valid_free_cost_choice(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=401)
    state = engine.new_game()
    engine.build_neighborhood(state, "west", BuildingCategory.COMMERCIAL)
    state.resources = state.resources.model_copy(update={"employment": 10})
    address = SlotAddress(neighborhood_id="west", slot_index=0)

    assert engine.free_cost_options(state, "boutique", "west") == (
        Resource.MONEY,
        Resource.HAPPINESS,
        Resource.EMPLOYMENT,
    )
    with pytest.raises(GameRuleError, match="Choisissez"):
        engine.build_building(state, "boutique", address)
    with pytest.raises(GameRuleError, match="ne peut pas"):
        engine.build_building(
            state,
            "boutique",
            address,
            free_cost_resource=Resource.POPULATION,
        )


def test_matching_exemption_can_make_a_building_affordable(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=402)
    state = engine.new_game()
    engine.build_neighborhood(state, "west", BuildingCategory.COMMERCIAL)
    state.resources = state.resources.model_copy(update={"money": 0, "employment": 2})
    address = SlotAddress(neighborhood_id="west", slot_index=0)

    assert engine.can_build(state, "boutique", address)
    assert engine.can_build(
        state,
        "boutique",
        address,
        Resource.MONEY,
    )
    assert not engine.can_build(
        state,
        "boutique",
        address,
        Resource.EMPLOYMENT,
    )

    engine.build_building(
        state,
        "boutique",
        address,
        free_cost_resource=Resource.MONEY,
    )

    assert state.neighborhood("west").slots[0].building_id == "boutique"
    assert state.resources.money == 3


@pytest.mark.parametrize(
    ("building_count", "expected_income"),
    ((0, 0), (1, 0), (2, 1), (3, 1), (5, 2)),
)
def test_end_of_turn_income_equals_complete_building_pairs(
    master_data: MasterData,
    building_count: int,
    expected_income: int,
) -> None:
    engine = GameEngine(master_data, seed=42)
    state = engine.new_game()
    state.visible_objectives = []
    state.phase = TurnPhase.OBJECTIVES
    state.resources = state.resources.model_copy(update={"money": 10})
    slots = [
        slot for neighborhood in state.neighborhoods for slot in neighborhood.slots
    ]
    for slot in slots[:building_count]:
        slot.building_id = "maison_ouvriere"
    money_before_income = state.resources.money

    engine.end_turn(state)

    assert state.resources.money == money_before_income + expected_income
    income_log = next(
        entry for entry in state.log if entry.action is LogAction.TURN_INCOME
    )
    assert income_log.delta == (expected_income or None)


def test_income_counts_neighborhoods_and_population_above_ten(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=420)
    state = engine.new_game()
    state.visible_objectives = []
    for index, neighborhood in enumerate(state.neighborhoods[:3]):
        state.neighborhoods[index] = neighborhood.model_copy(
            update={
                "built": True,
                "category": BuildingCategory.RESIDENTIAL,
                "orientation": NeighborhoodOrientation.UP,
            }
        )
    state.resources = state.resources.model_copy(
        update={
            "population": 12,
            "employment": 1,
            "crime": 1,
        }
    )
    state.phase = TurnPhase.OBJECTIVES

    engine.end_turn(state)

    assert state.resources.money == 9
    income_logs = {
        entry.source_id: entry.delta
        for entry in state.log
        if entry.action is LogAction.TURN_INCOME
    }
    assert income_logs["pair_income"] == 1
    assert income_logs["population_income"] == 2


def test_crime_reduces_money_and_happiness_at_end_of_turn(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=44)
    state = engine.new_game()
    state.visible_objectives = []
    state.resources = state.resources.model_copy(
        update={
            "crime": 13,
            "money": 8,
            "happiness": 6,
        }
    )
    state.phase = TurnPhase.OBJECTIVES

    engine.end_turn(state)

    assert state.resources.money == 5
    assert state.resources.happiness == 4
    assert state.resources.population == 1
    pressure_sources = {
        entry.source_id
        for entry in state.log
        if entry.action is LogAction.TURN_PRESSURE
    }
    assert {
        "crime_money_pressure",
        "crime_happiness_pressure",
        "low_employment_pressure",
    } <= pressure_sources


def test_zero_crime_adds_one_happiness(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=47)
    state = engine.new_game()
    state.visible_objectives = []
    state.phase = TurnPhase.OBJECTIVES

    engine.end_turn(state)

    assert state.resources.happiness == 4
    assert any(
        entry.action is LogAction.TURN_PRESSURE
        and entry.source_id == "zero_crime_happiness_bonus"
        and entry.delta == 1
        for entry in state.log
    )


def test_pollution_and_low_happiness_reduce_population(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=45)
    state = engine.new_game()
    state.visible_objectives = []
    state.resources = state.resources.model_copy(
        update={
            "population": 3,
            "pollution": 11,
            "happiness": 0,
        }
    )
    state.phase = TurnPhase.OBJECTIVES

    engine.end_turn(state)

    assert state.resources.population == 1
    assert state.resources.happiness == 0
    pressure_sources = [
        entry.source_id
        for entry in state.log
        if entry.action is LogAction.TURN_PRESSURE
    ]
    assert "pollution_population_pressure" in pressure_sources
    assert "pollution_happiness_pressure" in pressure_sources
    assert "low_happiness_pressure" in pressure_sources


def test_population_growth_bonuses_are_cumulative(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=46)
    state = engine.new_game()
    state.visible_objectives = []
    state.resources = state.resources.model_copy(
        update={"employment": 6, "happiness": 6},
    )
    state.phase = TurnPhase.OBJECTIVES

    engine.end_turn(state)

    assert state.resources.population == 3
    growth_logs = [
        entry
        for entry in state.log
        if entry.source_id
        in {
            "employment_population_growth",
            "happiness_population_growth",
        }
        and entry.resource is not None
        and entry.resource.value == "population"
    ]
    assert len(growth_logs) == 2
    assert all(entry.delta == 1 for entry in growth_logs)


def test_money_above_ten_adds_crime(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=460)
    state = engine.new_game()
    state.visible_objectives = []
    state.resources = state.resources.model_copy(
        update={"money": 13, "crime": 0, "employment": 1},
    )
    state.phase = TurnPhase.OBJECTIVES

    engine.end_turn(state)

    assert state.resources.crime == 3
    assert any(
        entry.source_id == "money_crime_pressure" and entry.delta == 3
        for entry in state.log
    )


def test_employment_extremes_change_happiness_and_growth(
    master_data: MasterData,
) -> None:
    high_engine = GameEngine(master_data, seed=461)
    high_state = high_engine.new_game()
    high_state.visible_objectives = []
    high_state.resources = high_state.resources.model_copy(
        update={"crime": 1, "employment": 11, "happiness": 5},
    )
    high_state.phase = TurnPhase.OBJECTIVES

    high_engine.end_turn(high_state)

    assert high_state.resources.happiness == 6
    assert high_state.resources.population == 3

    zero_engine = GameEngine(master_data, seed=462)
    zero_state = zero_engine.new_game()
    zero_state.visible_objectives = []
    zero_state.resources = zero_state.resources.model_copy(
        update={"crime": 1, "employment": 0, "happiness": 4},
    )
    zero_state.phase = TurnPhase.OBJECTIVES

    zero_engine.end_turn(zero_state)

    assert zero_state.resources.happiness == 3
    assert any(
        entry.source_id == "low_employment_pressure" and entry.delta == -1
        for entry in zero_state.log
    )


def test_population_at_ten_adds_happiness(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=463)
    state = engine.new_game()
    state.visible_objectives = []
    state.resources = state.resources.model_copy(
        update={
            "population": 10,
            "employment": 2,
            "happiness": 4,
            "crime": 1,
        }
    )
    state.phase = TurnPhase.OBJECTIVES

    engine.end_turn(state)

    assert state.resources.happiness == 5
    assert any(
        entry.source_id == "population_happiness_bonus" and entry.delta == 1
        for entry in state.log
    )


def test_unique_building_cannot_be_built_twice(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=5)
    state = engine.new_game()
    state.resources = state.resources.model_copy(
        update={"money": 30, "population": 10},
    )
    engine.build_neighborhood(state, "west", BuildingCategory.COMMERCIAL)
    engine.build_building(
        state,
        "gare_centrale",
        SlotAddress(neighborhood_id="west", slot_index=0),
    )
    engine.resolve_choice(state, "A")
    engine.end_turn(state)
    engine.skip_neighborhood(state)

    assert engine.valid_building_slots(state, "gare_centrale") == ()
    with pytest.raises(GameRuleError, match="unique"):
        engine.build_building(
            state,
            "gare_centrale",
            SlotAddress(neighborhood_id="west", slot_index=1),
        )


def test_district_effect_counts_structured_building_categories(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=6)
    state = engine.new_game()
    state.resources = state.resources.model_copy(
        update={"money": 20, "population": 5, "employment": 10},
    )
    engine.build_neighborhood(state, "west", BuildingCategory.RESIDENTIAL)
    engine.build_building(
        state,
        "maison_ouvriere",
        SlotAddress(neighborhood_id="west", slot_index=0),
        free_cost_resource=Resource.MONEY,
    )
    engine.end_turn(state)
    engine.skip_neighborhood(state)

    engine.build_building(
        state,
        "tour_residentielle",
        SlotAddress(neighborhood_id="west", slot_index=1),
        free_cost_resource=Resource.MONEY,
    )

    assert state.resources.population == 20
    assert state.resources.employment == 20
    district_log = next(
        entry for entry in state.log if entry.action is LogAction.DISTRICT_EFFECT
    )
    assert district_log.delta == 2


def test_neighbor_count_reaches_eleven_with_three_full_tiles(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=43)
    state = engine.new_game()
    target = state.neighborhood("center").slots[0]
    assert target.facing_neighborhood_ids == ("north_west", "north_east")
    participating_ids = ("center", *target.facing_neighborhood_ids)
    for neighborhood_id in participating_ids:
        index = next(
            position
            for position, neighborhood in enumerate(state.neighborhoods)
            if neighborhood.id == neighborhood_id
        )
        state.neighborhoods[index] = state.neighborhoods[index].model_copy(
            update={
                "built": True,
                "category": BuildingCategory.RESIDENTIAL,
                "orientation": NeighborhoodOrientation.UP,
            }
        )
    center = state.neighborhood("center")
    for slot in center.slots:
        if slot.index != target.index:
            slot.building_id = "maison_ouvriere"
    for neighborhood_id in target.facing_neighborhood_ids:
        for slot in state.neighborhood(neighborhood_id).slots:
            slot.building_id = "maison_ouvriere"
    state.phase = TurnPhase.BUILDING
    state.resources = state.resources.model_copy(update={"money": 20})

    engine.build_building(
        state,
        "maison_ouvriere",
        SlotAddress(neighborhood_id="center", slot_index=0),
        free_cost_resource=Resource.MONEY,
    )

    neighbor_log = next(
        entry
        for entry in reversed(state.log)
        if entry.action is LogAction.NEIGHBOR_EFFECT
    )
    assert neighbor_log.delta == 11


def test_full_board_is_an_alternative_victory_condition(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=48)
    state = engine.new_game()
    state.visible_objectives = []
    for neighborhood in state.neighborhoods:
        for slot in neighborhood.slots:
            slot.building_id = "maison_ouvriere"
    state.phase = TurnPhase.OBJECTIVES

    engine.end_turn(state)

    assert state.outcome is GameOutcome.VICTORY
    assert state.phase is TurnPhase.ENDED
    assert state.end_reason == "Plateau complété avec 21 bâtiments."
    assert any(
        entry.action is LogAction.GAME_WON and entry.source_id == "full_board"
        for entry in state.log
    )


def test_same_seed_produces_identical_initial_state(
    master_data: MasterData,
) -> None:
    first_engine = GameEngine(master_data, seed=9876)
    second_engine = GameEngine(master_data, seed=9876)

    assert first_engine.new_game() == second_engine.new_game()
    assert first_engine.random.random() == second_engine.random.random()
