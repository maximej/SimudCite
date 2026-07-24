"""Tests for the initial command-line entry point."""

from pathlib import Path

import pytest

from simucite import __version__
from simucite.cli import build_parser, main


def test_parser_uses_project_name() -> None:
    parser = build_parser()

    assert parser.prog == "simucite"


def test_empty_command_launches_ui(monkeypatch: pytest.MonkeyPatch) -> None:
    launched: list[bool] = []
    monkeypatch.setattr(
        "simucite.ui.app.run",
        lambda: launched.append(True),
    )

    exit_code = main([])

    assert exit_code == 0
    assert launched == [True]
    assert __version__ != ""


def test_validate_data_command(capsys: pytest.CaptureFixture[str]) -> None:
    workbook = Path("data/Simulation de cités - Cartes.ods")

    exit_code = main(["validate-data", str(workbook)])

    assert exit_code == 0
    assert "Classeur valide" in capsys.readouterr().out


def test_simulate_command_writes_csv_and_j6_report(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "batch.csv"

    exit_code = main(
        [
            "simulate",
            "--games",
            "2",
            "--seed",
            "8000",
            "--max-turns",
            "2",
            "--output",
            str(output),
        ]
    )

    assert exit_code == 0
    assert output.is_file()
    assert output.with_suffix(".metrics.json").is_file()
    assert "rapport=" in capsys.readouterr().out
