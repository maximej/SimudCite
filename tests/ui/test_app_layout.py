"""Stable visual conventions for the browser board."""

from pathlib import Path

from simucite.domain.enums import BuildingCategory
from simucite.ui.app import (
    BOARD_SCALE,
    CATEGORY_COLORS,
    TRACK_MAX,
    _algorithm_rules,
    _board_position,
    _track_position,
    _track_zone,
)
from simucite.ui.controller import GameController


def test_board_is_enlarged_without_changing_relative_positions() -> None:
    assert BOARD_SCALE > 1
    assert _board_position(100, 200) == (150, 300)


def test_board_category_palette() -> None:
    assert CATEGORY_COLORS == {
        BuildingCategory.RESIDENTIAL: "#16a34a",
        BuildingCategory.COMMERCIAL: "#2563eb",
        BuildingCategory.INDUSTRIAL: "#dc2626",
        BuildingCategory.UNIQUE: "#64748b",
    }


def test_resource_tracks_are_clamped_to_zero_and_twenty() -> None:
    assert TRACK_MAX == 20
    assert _track_position(-4) == 0
    assert _track_position(12) == 12
    assert _track_position(27) == 20


def test_resource_track_zones_follow_turn_pressure_thresholds() -> None:
    controller = GameController(
        Path("data/Simulation de cités - Cartes.ods"),
        seed=9001,
    )
    settings = controller.data.settings

    assert _track_zone("crime", 0, settings) == "benefit"
    assert _track_zone("crime", 6, settings) == "warning"
    assert _track_zone("crime", 11, settings) == "danger"
    assert _track_zone("pollution", 6, settings) == "warning"
    assert _track_zone("happiness", 0, settings) == "danger"
    assert _track_zone("happiness", 6, settings) == "benefit"
    assert _track_zone("employment", 6, settings) == "benefit"


def test_visible_algorithm_rules_include_new_victory_and_crime_bonus() -> None:
    controller = GameController(
        Path("data/Simulation de cités - Cartes.ods"),
        seed=9000,
    )

    rules = " ".join(_algorithm_rules(controller))

    assert "à 0, +1 Bonheur" in rules
    assert "plateau complet" in rules
    assert "42 bâtiments" in rules
