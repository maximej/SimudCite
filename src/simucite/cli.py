"""Command-line entry points for SimuCité."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from simucite import __version__


def build_parser() -> argparse.ArgumentParser:
    """Build the root command-line parser."""
    parser = argparse.ArgumentParser(
        prog="simucite",
        description="Prototype local de test et d’équilibrage de SimuCité.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command")
    validate_parser = subparsers.add_parser(
        "validate-data",
        help="valider le classeur éditorial ODS",
    )
    validate_parser.add_argument(
        "path",
        type=Path,
        help="chemin du classeur ODS",
    )
    simulate_parser = subparsers.add_parser(
        "simulate",
        help="lancer des parties aléatoires sans interface",
    )
    simulate_parser.add_argument("--games", type=int, default=100)
    simulate_parser.add_argument("--seed", type=int, default=1000)
    simulate_parser.add_argument(
        "--output",
        type=Path,
        default=Path("exports/batch_100.csv"),
    )
    simulate_parser.add_argument("--max-turns", type=int)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command-line interface."""
    parser = build_parser()
    arguments = parser.parse_args(argv)
    if arguments.command == "validate-data":
        from simucite.data.validation import WorkbookValidationError
        from simucite.data.workbook_loader import load_workbook

        try:
            data = load_workbook(arguments.path)
        except WorkbookValidationError as exc:
            parser.exit(2, f"{exc}\n")
        print(
            "Classeur valide : "
            f"{len(data.buildings)} bâtiments, "
            f"{len(data.events)} événements, "
            f"{len(data.objectives)} objectifs et "
            f"{len(data.neighborhood_slots)} emplacements."
        )
        return 0
    if arguments.command == "simulate":
        from simucite.analytics.batch_simulation import run_batch
        from simucite.data.workbook_loader import load_workbook

        workbook = Path("data/Simulation de cités - Cartes.ods")
        data = load_workbook(workbook)
        _, metrics = run_batch(
            data,
            games=arguments.games,
            start_seed=arguments.seed,
            output=arguments.output,
            max_turns=arguments.max_turns,
        )
        print(
            f"{metrics.games} parties exportées vers {arguments.output} · "
            f"rapport={arguments.output.with_suffix('.metrics.json')} · "
            f"victoires={metrics.victories} · défaites={metrics.defeats} · "
            f"limites={metrics.turn_limits} · "
            f"tours_moyens={metrics.average_turns:.2f}"
        )
        return 0
    from simucite.ui.app import run

    run()
    return 0
