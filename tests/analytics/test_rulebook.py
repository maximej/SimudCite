"""Human rulebook generation from the master workbook."""

from pathlib import Path

from simucite.analytics.rulebook import generate_rulebook, write_rulebook
from simucite.data.workbook_loader import load_workbook

MASTER_WORKBOOK = Path("data/Simulation de cités - Cartes.ods")


def test_rulebook_contains_requested_sections_and_every_card() -> None:
    data = load_workbook(MASTER_WORKBOOK)

    rulebook = generate_rulebook(data)

    for section in range(1, 26):
        assert f"## {section}." in rulebook
    assert all(building.name in rulebook for building in data.buildings)
    assert all(event.name in rulebook for event in data.events)
    assert all(objective.name in rulebook for objective in data.objectives)
    assert "Centre de recyclage" in rulebook
    assert "-2 Pollution" in rulebook
    assert "Pioche vide" in rulebook
    assert "objectifs révélés" in rulebook


def test_rulebook_export_is_utf8_and_reproducible(tmp_path: Path) -> None:
    data = load_workbook(MASTER_WORKBOOK)
    target = tmp_path / "regles.md"

    assert write_rulebook(data, target) == target

    assert target.read_text(encoding="utf-8") == generate_rulebook(data)
