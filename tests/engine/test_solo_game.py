"""Tests for the complete J3 solo turn flow."""

from pathlib import Path

import pytest

from simucite.data.workbook_loader import load_workbook
from simucite.domain.enums import (
    BuildingCategory,
    CardKind,
    ChoiceContext,
    GameOutcome,
    NeighborhoodOrientation,
    Resource,
    TurnPhase,
)
from simucite.domain.models import MasterData
from simucite.domain.state import CardRef, GameState, SlotAddress
from simucite.engine.game import GameEngine
from simucite.engine.objectives import is_completed

MASTER_WORKBOOK = Path("data/Simulation de cités - Cartes.ods")


@pytest.fixture(scope="module")
def master_data() -> MasterData:
    return load_workbook(MASTER_WORKBOOK)


def _set_draw_order(state: GameState, *cards: CardRef) -> None:
    state.draw_pile = list(reversed(cards))
    state.discard_pile = []


def _fill_slots(state: GameState, count: int) -> None:
    remaining = count
    for neighborhood_index, neighborhood in enumerate(state.neighborhoods):
        if remaining <= 0:
            break
        state.neighborhoods[neighborhood_index] = neighborhood.model_copy(
            update={
                "built": True,
                "category": BuildingCategory.RESIDENTIAL,
                "orientation": NeighborhoodOrientation.UP,
            }
        )
        for slot in state.neighborhoods[neighborhood_index].slots:
            if remaining <= 0:
                break
            slot.building_id = "maison_ouvriere"
            remaining -= 1


def test_seeded_game_has_complete_decks(master_data: MasterData) -> None:
    first = GameEngine(master_data, seed=100).new_game()
    second = GameEngine(master_data, seed=100).new_game()

    assert len(first.draw_pile) == 90
    assert len(first.visible_objectives) == 3
    assert len(first.objective_deck) == 9
    assert first.draw_pile == second.draw_pile
    assert first.visible_objectives == second.visible_objectives


def test_three_discarded_buildings_end_draw_phase(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=101)
    state = engine.new_game()
    engine.build_neighborhood(state, "west", BuildingCategory.COMMERCIAL)
    _set_draw_order(
        state,
        CardRef(kind=CardKind.BUILDING, id="boutique"),
        CardRef(kind=CardKind.BUILDING, id="cafe"),
        CardRef(kind=CardKind.BUILDING, id="marche"),
    )

    for _ in range(3):
        engine.draw_card(state)
        engine.discard_current_building(state)

    assert state.draws_this_turn == 3
    assert state.phase is TurnPhase.OBJECTIVES


def test_building_second_card_stops_further_draws(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=102)
    state = engine.new_game()
    engine.build_neighborhood(state, "west", BuildingCategory.COMMERCIAL)
    state.resources = state.resources.model_copy(update={"employment": 2})
    _set_draw_order(
        state,
        CardRef(kind=CardKind.BUILDING, id="banque"),
        CardRef(kind=CardKind.BUILDING, id="boutique"),
    )
    engine.draw_card(state)
    engine.discard_current_building(state)

    card = engine.draw_card(state)
    engine.build_current_building(
        state,
        SlotAddress(neighborhood_id="west", slot_index=0),
        free_cost_resource=Resource.MONEY,
    )

    assert card.id == "boutique"
    assert card not in state.discard_pile
    assert state.draws_this_turn == 2
    assert state.phase is TurnPhase.OBJECTIVES


def test_built_unique_card_does_not_return_to_discard(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=1002)
    state = engine.new_game()
    engine.build_neighborhood(state, "west", BuildingCategory.RESIDENTIAL)
    state.resources = state.resources.model_copy(
        update={"money": 20, "population": 20, "employment": 20}
    )
    unique_card = CardRef(kind=CardKind.BUILDING, id="gare_centrale")
    _set_draw_order(state, unique_card)

    engine.draw_card(state)
    engine.build_current_building(
        state,
        SlotAddress(neighborhood_id="west", slot_index=0),
    )

    assert unique_card not in state.discard_pile


def test_empty_draw_pile_is_refilled_from_discard(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=1003)
    state = engine.new_game()
    engine.skip_neighborhood(state)
    discarded_cards = [
        CardRef(kind=CardKind.BUILDING, id="boutique"),
        CardRef(kind=CardKind.BUILDING, id="cafe"),
    ]
    state.draw_pile = []
    state.discard_pile = list(discarded_cards)

    drawn = engine.draw_card(state)

    assert drawn in discarded_cards
    assert len(state.draw_pile) == 1
    assert state.discard_pile == []


def test_event_resolves_immediately_then_requires_choice(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=103)
    state = engine.new_game()
    engine.skip_neighborhood(state)
    _set_draw_order(
        state,
        CardRef(kind=CardKind.EVENT, id="pollution_atmospherique"),
    )

    engine.draw_card(state)

    assert state.resources.pollution == 3
    assert state.pending_choice is not None
    assert state.pending_choice.context is ChoiceContext.EVENT
    assert engine.available_choices(state) == ("A", "B")

    engine.resolve_choice(state, "A")
    assert state.resources.money == 3
    assert state.pending_choice is None
    assert state.phase is TurnPhase.BUILDING


def test_unpayable_event_choice_is_not_available(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=104)
    state = engine.new_game()
    state.resources = state.resources.model_copy(update={"money": 1})
    engine.skip_neighborhood(state)
    _set_draw_order(
        state,
        CardRef(kind=CardKind.EVENT, id="pollution_atmospherique"),
    )

    engine.draw_card(state)

    assert engine.available_choices(state) == ("B",)


def test_no_payable_event_choice_causes_immediate_defeat(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=114)
    state = engine.new_game()
    state.resources = state.resources.model_copy(
        update={"employment": 0, "money": 0, "happiness": 1},
    )
    engine.skip_neighborhood(state)
    _set_draw_order(
        state,
        CardRef(kind=CardKind.EVENT, id="greve_generale"),
    )

    engine.draw_card(state)

    assert engine.available_choices(state) == ()
    assert state.outcome is GameOutcome.DEFEAT
    assert state.phase is TurnPhase.ENDED
    assert "Aucun choix" in (state.end_reason or "")


def test_aggravated_event_applies_both_effects(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=105)
    state = engine.new_game()
    state.resources = state.resources.model_copy(update={"pollution": 8})
    engine.skip_neighborhood(state)
    _set_draw_order(
        state,
        CardRef(kind=CardKind.EVENT, id="pollution_atmospherique"),
    )

    engine.draw_card(state)

    assert state.resources.pollution == 11
    assert state.resources.happiness == 1


def test_building_choice_is_resolved_before_objectives(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=106)
    state = engine.new_game()
    engine.build_neighborhood(state, "west", BuildingCategory.RESIDENTIAL)
    _set_draw_order(
        state,
        CardRef(kind=CardKind.BUILDING, id="immeuble_collectif"),
    )
    engine.draw_card(state)
    engine.build_current_building(
        state,
        SlotAddress(neighborhood_id="west", slot_index=0),
        free_cost_resource=Resource.MONEY,
    )

    assert state.pending_choice is not None
    assert state.pending_choice.context is ChoiceContext.BUILDING
    engine.resolve_choice(state, "A")

    assert state.resources.happiness == 5
    assert state.phase is TurnPhase.OBJECTIVES


def test_completed_objective_is_taken_and_replaced(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=107)
    state = engine.new_game()
    _fill_slots(state, 18)
    state.visible_objectives = ["premier_quartier"]
    state.objective_deck = ["metropole"]
    state.phase = TurnPhase.OBJECTIVES

    engine.end_turn(state)

    assert state.won_objectives == ["premier_quartier"]
    assert state.visible_objectives == ["metropole"]
    assert state.turn == 2


def test_third_objective_wins_before_defeat(master_data: MasterData) -> None:
    engine = GameEngine(master_data, seed=108)
    state = engine.new_game()
    state.won_objectives = ["premier_quartier", "urbaniste"]
    state.visible_objectives = ["plein_emploi"]
    _fill_slots(state, 19)
    state.resources = state.resources.model_copy(
        update={
            "population": 5,
            "employment": 20,
            "pollution": 15,
            "money": 0,
        },
    )
    state.phase = TurnPhase.OBJECTIVES

    engine.end_turn(state)

    assert state.outcome is GameOutcome.VICTORY
    assert state.phase is TurnPhase.ENDED
    assert len(state.won_objectives) == 3


def test_full_employment_requires_more_than_population_and_ten(
    master_data: MasterData,
) -> None:
    objective = next(
        objective
        for objective in master_data.objectives
        if objective.id == "plein_emploi"
    )
    buildings = {building.id: building for building in master_data.buildings}
    state = GameEngine(master_data, seed=1080).new_game()

    _fill_slots(state, 19)
    state.resources = state.resources.model_copy(
        update={"population": 1, "employment": 15}
    )
    assert not is_completed(objective, state, buildings.__getitem__)

    state.resources = state.resources.model_copy(
        update={"population": 1, "employment": 16}
    )
    assert is_completed(objective, state, buildings.__getitem__)

    state.resources = state.resources.model_copy(
        update={"population": 17, "employment": 16}
    )
    assert not is_completed(objective, state, buildings.__getitem__)


def test_defeat_is_checked_after_uncompleted_objectives(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=109)
    state = engine.new_game()
    state.visible_objectives = ["metropole"]
    state.resources = state.resources.model_copy(
        update={"pollution": 15, "money": 0},
    )
    state.phase = TurnPhase.OBJECTIVES

    engine.end_turn(state)

    assert state.outcome is GameOutcome.DEFEAT
    assert state.phase is TurnPhase.ENDED


def test_hospital_ignores_listed_event(master_data: MasterData) -> None:
    engine = GameEngine(master_data, seed=110)
    state = engine.new_game()
    engine.build_neighborhood(state, "west", BuildingCategory.RESIDENTIAL)
    neighborhood = state.neighborhood("west")
    neighborhood.slots[0].building_id = "hopital_metropolitain"
    state.phase = TurnPhase.BUILDING
    _set_draw_order(
        state,
        CardRef(kind=CardKind.EVENT, id="canicule"),
    )

    engine.draw_card(state)

    assert state.resources.pollution == 0
    assert state.pending_choice is None
    assert state.current_card is None


def test_town_hall_allows_five_draws(master_data: MasterData) -> None:
    engine = GameEngine(master_data, seed=111)
    state = engine.new_game()
    state.resources = state.resources.model_copy(
        update={"money": 30, "population": 10},
    )
    engine.build_neighborhood(state, "west", BuildingCategory.COMMERCIAL)
    engine.build_building(
        state,
        "hotel_de_ville",
        SlotAddress(neighborhood_id="west", slot_index=0),
    )
    engine.resolve_choice(state, "A")
    engine.end_turn(state)
    engine.skip_neighborhood(state)
    _set_draw_order(
        state,
        CardRef(kind=CardKind.BUILDING, id="boutique"),
        CardRef(kind=CardKind.BUILDING, id="cafe"),
        CardRef(kind=CardKind.BUILDING, id="marche"),
        CardRef(kind=CardKind.BUILDING, id="banque"),
        CardRef(kind=CardKind.BUILDING, id="supermarche"),
    )

    for _ in range(4):
        engine.draw_card(state)
        engine.discard_current_building(state)
    assert state.phase is TurnPhase.BUILDING

    engine.draw_card(state)
    engine.discard_current_building(state)
    assert state.phase is TurnPhase.OBJECTIVES


def test_central_station_waives_population_cost(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=112)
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
    state.resources = state.resources.model_copy(
        update={"money": 10, "population": 0},
    )
    address = SlotAddress(neighborhood_id="west", slot_index=1)

    assert engine.can_build(state, "immeuble_collectif", address)
    engine.build_building(state, "immeuble_collectif", address)
    assert state.resources.population == 4


def test_police_station_ignores_only_first_crime_increase(
    master_data: MasterData,
) -> None:
    engine = GameEngine(master_data, seed=113)
    state = engine.new_game()
    state.resources = state.resources.model_copy(
        update={"money": 30, "employment": 10},
    )
    engine.build_neighborhood(state, "west", BuildingCategory.COMMERCIAL)
    engine.build_building(
        state,
        "commissariat_central",
        SlotAddress(neighborhood_id="west", slot_index=0),
    )
    engine.resolve_choice(state, "A")
    engine.end_turn(state)
    engine.skip_neighborhood(state)
    _set_draw_order(
        state,
        CardRef(kind=CardKind.EVENT, id="vague_de_cambriolages"),
    )
    crime_before = state.resources.crime

    engine.draw_card(state)

    assert state.resources.crime == crime_before + 1
