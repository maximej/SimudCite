"""Validation tests for the ODS source of truth."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from pydantic import ValidationError

from simucite.data.validation import WorkbookValidationError
from simucite.data.workbook_loader import load_workbook
from simucite.domain.enums import (
    BuildingCategory,
    BuildingLevel,
    EffectId,
    Resource,
)

MASTER_WORKBOOK = Path("data/Simulation de cités - Cartes.ods")


def _workbook_frames() -> dict[str, pd.DataFrame]:
    return pd.read_excel(
        MASTER_WORKBOOK,
        sheet_name=None,
        dtype=object,
        keep_default_na=False,
        engine="odf",
    )


def _write_workbook(path: Path, frames: dict[str, pd.DataFrame]) -> None:
    with pd.ExcelWriter(path, engine="odf") as writer:
        for sheet, frame in frames.items():
            frame.to_excel(writer, sheet_name=sheet, index=False)


def test_master_workbook_loads_as_immutable_domain_data() -> None:
    data = load_workbook(MASTER_WORKBOOK)

    assert data.settings.starting_money == 6
    assert data.settings.starting_happiness == 4
    assert data.settings.starting_population == 1
    assert data.settings.starting_employment == 1
    assert data.settings.resource_max == 20
    assert data.settings.money_crime_growth_threshold == 10
    assert data.settings.population_money_bonus_threshold == 10
    assert data.settings.employment_happiness_bonus_threshold == 10
    assert data.settings.population_happiness_bonus_threshold == 10
    assert data.settings.employment_happiness_penalty_threshold == 1
    assert data.settings.happiness_population_penalty_threshold == 1
    assert not hasattr(data.settings, "max_turns")
    assert len(data.buildings) == 33
    assert sum(building.copies for building in data.buildings) == 72
    assert all(
        building.copies == 1 for building in data.buildings if building.is_unique
    )
    assert len(data.events) == 18
    assert len(data.objectives) == 12
    assert len(data.neighborhood_slots) == 42
    assert all(
        len(slot.facing_neighborhood_ids) <= 2 for slot in data.neighborhood_slots
    )
    assert {len(slot.facing_neighborhood_ids) for slot in data.neighborhood_slots} == {
        0,
        1,
        2,
    }
    assert {slot.orientation.value for slot in data.neighborhood_slots} == {
        "up",
        "down",
    }

    with pytest.raises(ValidationError):
        data.settings.starting_money = 99


def test_master_workbook_contains_rebalanced_category_profiles() -> None:
    data = load_workbook(MASTER_WORKBOOK)
    rank = {
        BuildingLevel.LEVEL_I: 1,
        BuildingLevel.LEVEL_II: 2,
        BuildingLevel.LEVEL_III: 3,
    }
    standard = [building for building in data.buildings if not building.is_unique]

    assert {
        building.cost.money
        for building in standard
        if building.level is BuildingLevel.LEVEL_I
    } == {1, 2}
    assert {
        building.cost.money
        for building in standard
        if building.level is BuildingLevel.LEVEL_II
    } == {5, 6}
    for building in standard:
        level_rank = rank[building.level]
        if building.category is BuildingCategory.RESIDENTIAL:
            assert building.cost.population == 0
            assert building.cost.happiness >= 1
            assert building.immediate.population >= level_rank
            assert building.immediate.money >= 1
        elif building.category is BuildingCategory.COMMERCIAL:
            assert building.cost.employment >= level_rank + 1
            assert building.cost.happiness >= 1
            assert building.immediate.money >= level_rank
            assert building.immediate.employment >= 1
        else:
            assert building.category is BuildingCategory.INDUSTRIAL
            assert building.cost.employment >= level_rank + 1
            assert building.cost.happiness >= 1
            assert building.immediate.money >= level_rank
            if building.id not in {"ferme", "centre_de_recyclage"}:
                assert building.immediate.pollution >= level_rank - 1

    environmental = {
        building.id: building.immediate.pollution
        for building in standard
        if building.immediate.pollution < 0
    }
    assert environmental == {
        "pavillon": -1,
        "logements_sociaux": -1,
        "cafe": -1,
        "marche": -1,
        "ferme": -1,
        "centre_de_recyclage": -2,
    }


def test_master_workbook_contains_rebalanced_events_and_objectives() -> None:
    data = load_workbook(MASTER_WORKBOOK)
    money_payments = [
        option.amount
        for event in data.events
        for option in (event.choice_a, event.choice_b)
        if option.effect_id is EffectId.PAY_RESOURCE
        and option.resource is Resource.MONEY
    ]
    assert money_payments
    assert min(money_payments) >= 1
    assert all(
        (
            event.base_penalty.resource in {Resource.POLLUTION, Resource.CRIME}
            and event.base_penalty.amount == 1
        )
        or (
            event.base_penalty.resource is Resource.HAPPINESS
            and event.base_penalty.amount == -1
        )
        for event in data.events
    )

    objectives = {objective.id: objective for objective in data.objectives}
    assert objectives["premier_quartier"].condition.count == 6
    assert objectives["quartier_modele"].condition.count == 3
    assert objectives["quartier_modele"].condition.parameter == "2"
    assert objectives["quartier_modele"].condition.value is None
    assert objectives["urbaniste"].condition.count == 6
    assert objectives["prosperite"].condition.value == 18
    assert objectives["plein_emploi"].condition.operator.value == "gt"
    assert objectives["plein_emploi"].condition.value == 15
    assert objectives["plein_emploi"].condition.count is None
    assert (
        objectives["ville_equilibree"].condition.parameter
        == "pollution:lte:3,crime:lte:3,money:gte:12,happiness:gte:10"
    )
    assert objectives["ville_equilibree"].condition.count is None
    assert objectives["metropole"].condition.count is None
    assert objectives["prosperite"].condition.count is None
    assert objectives["ville_heureuse"].condition.count is None
    assert objectives["centre_ville"].condition.count is None
    assert objectives["quartier_modele"].condition.value is None
    assert objectives["ville_specialisee"].condition.value == 18
    assert objectives["economie_florissante"].condition.count == 20
    assert objectives["grand_projet"].condition.count == 3

    events = {event.id: event for event in data.events}
    assert events["recession"].general_effect.amount == -2
    assert events["recession"].choice_a.amount == -1
    assert events["crise_du_logement"].choice_a.amount == 2
    assert events["crise_du_logement"].choice_b.amount == 0
    assert events["embouteillages"].choice_a.amount == 1
    assert events["embouteillages"].choice_b.amount == 0

    uniques = {
        building.id: building for building in data.buildings if building.is_unique
    }
    assert all(building.cost.money <= 8 for building in uniques.values())
    assert uniques["gare_centrale"].neighbor_effects[0].amount_per_building == 3
    assert uniques["hopital_metropolitain"].choices[1].amount == -4
    assert uniques["commissariat_central"].immediate.crime == -6
    assert uniques["musee_national"].unique_effects[0].parameter == "happiness:2"
    assert uniques["centrale_nucleaire"].immediate.employment == 5
    assert uniques["hotel_de_ville"].unique_effects[0].parameter == "5"


def test_invalid_event_base_penalty_reports_exact_cell(
    tmp_path: Path,
) -> None:
    frames = _workbook_frames()
    frames["Events"].loc[0, "base_penalty_resource"] = "happiness"
    frames["Events"].loc[0, "base_penalty_amount"] = 1
    invalid_path = tmp_path / "invalid_event_penalty.ods"
    _write_workbook(invalid_path, frames)

    with pytest.raises(WorkbookValidationError) as captured:
        load_workbook(invalid_path)

    assert any(
        issue.sheet == "Events"
        and issue.row == 2
        and issue.column == "base_penalty_amount"
        and issue.value == 1
        for issue in captured.value.issues
    )


def test_invalid_value_reports_sheet_row_column_and_value(
    tmp_path: Path,
) -> None:
    frames = _workbook_frames()
    frames["Buildings"].loc[0, "cost_money"] = -1
    invalid_path = tmp_path / "invalid_cost.ods"
    _write_workbook(invalid_path, frames)

    with pytest.raises(WorkbookValidationError) as captured:
        load_workbook(invalid_path)

    matching = [
        issue
        for issue in captured.value.issues
        if issue.sheet == "Buildings"
        and issue.row == 2
        and issue.column == "cost_money"
    ]
    assert len(matching) == 1
    assert matching[0].value == -1


def test_missing_sheet_is_reported_once(tmp_path: Path) -> None:
    frames = _workbook_frames()
    del frames["Events"]
    invalid_path = tmp_path / "missing_events.ods"
    _write_workbook(invalid_path, frames)

    with pytest.raises(WorkbookValidationError) as captured:
        load_workbook(invalid_path)

    event_issues = [issue for issue in captured.value.issues if issue.sheet == "Events"]
    assert len(event_issues) == 1
    assert event_issues[0].column == "<feuille>"


def test_duplicate_card_id_reports_second_row(tmp_path: Path) -> None:
    frames = _workbook_frames()
    frames["Buildings"].loc[1, "id"] = frames["Buildings"].loc[0, "id"]
    invalid_path = tmp_path / "duplicate_building.ods"
    _write_workbook(invalid_path, frames)

    with pytest.raises(WorkbookValidationError) as captured:
        load_workbook(invalid_path)

    assert any(
        issue.sheet == "Buildings"
        and issue.row == 3
        and issue.column == "id"
        and issue.message == "identifiant dupliqué"
        for issue in captured.value.issues
    )


def test_unknown_facing_neighborhood_is_rejected(tmp_path: Path) -> None:
    frames = _workbook_frames()
    frames["Neighborhoods"].loc[0, "facing_neighborhood_ids"] = "unknown"
    invalid_path = tmp_path / "invalid_facing.ods"
    _write_workbook(invalid_path, frames)

    with pytest.raises(WorkbookValidationError) as captured:
        load_workbook(invalid_path)

    assert any(
        issue.sheet == "Neighborhoods"
        and issue.column == "facing_neighborhood_ids"
        and issue.value == "unknown"
        for issue in captured.value.issues
    )


def test_missing_neighborhood_orientation_is_rejected(tmp_path: Path) -> None:
    frames = _workbook_frames()
    rows = frames["Neighborhoods"]
    frames["Neighborhoods"] = rows[
        ~((rows["neighborhood_id"] == "west") & (rows["orientation"] == "up"))
    ]
    invalid_path = tmp_path / "invalid_orientation.ods"
    _write_workbook(invalid_path, frames)

    with pytest.raises(WorkbookValidationError) as captured:
        load_workbook(invalid_path)

    assert any(
        issue.sheet == "Neighborhoods" and issue.column == "orientation"
        for issue in captured.value.issues
    )


def test_unknown_effect_identifier_is_rejected(tmp_path: Path) -> None:
    frames = _workbook_frames()
    frames["Buildings"].loc[4, "choice_a_effect_id"] = "effet_inconnu"
    invalid_path = tmp_path / "unknown_effect.ods"
    _write_workbook(invalid_path, frames)

    with pytest.raises(WorkbookValidationError) as captured:
        load_workbook(invalid_path)

    assert any(
        issue.sheet == "Buildings"
        and issue.row == 6
        and issue.column == "choice_a_effect_id"
        and issue.value == "effet_inconnu"
        for issue in captured.value.issues
    )
