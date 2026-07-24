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
    multiplayer_parser = subparsers.add_parser(
        "simulate-multiplayer",
        help="lancer des parties locales à plusieurs automates",
    )
    multiplayer_parser.add_argument("--games", type=int, default=100)
    multiplayer_parser.add_argument("--seed", type=int, default=1000)
    multiplayer_parser.add_argument("--players", type=int, default=2)
    multiplayer_parser.add_argument(
        "--output",
        type=Path,
        default=Path("exports/multiplayer_100.csv"),
    )
    strategies_parser = subparsers.add_parser(
        "simulate-strategies",
        help="comparer les profils IA J7 et exporter la télémétrie des cartes",
    )
    strategies_parser.add_argument("--games-per-lineup", type=int, default=50)
    strategies_parser.add_argument("--seed", type=int, default=1000)
    strategies_parser.add_argument(
        "--profiles",
        nargs="+",
        choices=("random", "balanced", "prudent", "growth", "specialist"),
        default=("random", "balanced", "prudent", "growth", "specialist"),
    )
    strategies_parser.add_argument(
        "--output-directory",
        type=Path,
        default=Path("exports/strategy_campaign"),
    )
    rules_parser = subparsers.add_parser(
        "generate-rules",
        help="générer le livret de règles et ses tableaux depuis l’ODS",
    )
    rules_parser.add_argument(
        "--output",
        type=Path,
        default=Path("regles.md"),
    )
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
            f"{len(data.neighborhood_slots)} lignes de géométrie "
            "(21 emplacements actifs)."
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
    if arguments.command == "simulate-multiplayer":
        from simucite.analytics.multiplayer_simulation import (
            run_multiplayer_batch,
        )
        from simucite.data.workbook_loader import load_workbook

        workbook = Path("data/Simulation de cités - Cartes.ods")
        data = load_workbook(workbook)
        _, metrics = run_multiplayer_batch(
            data,
            games=arguments.games,
            start_seed=arguments.seed,
            output=arguments.output,
            player_count=arguments.players,
        )
        print(
            f"{metrics.games} parties multijoueurs exportées vers "
            f"{arguments.output} · rondes_moyennes={metrics.average_rounds:.2f} "
            f"· bâtiments_joueur={metrics.average_buildings_per_player:.2f} "
            f"· fréquence_construction={metrics.construction_frequency:.3f}"
        )
        return 0
    if arguments.command == "simulate-strategies":
        from simucite.analytics.strategy_simulation import run_strategy_campaign
        from simucite.data.workbook_loader import load_workbook
        from simucite.domain.enums import StrategyProfile

        workbook = Path("data/Simulation de cités - Cartes.ods")
        data = load_workbook(workbook)
        profiles = tuple(StrategyProfile(profile) for profile in arguments.profiles)
        _, report = run_strategy_campaign(
            data,
            games_per_lineup=arguments.games_per_lineup,
            start_seed=arguments.seed,
            output_directory=arguments.output_directory,
            profiles=profiles,
        )
        profile_summary = " · ".join(
            f"{metric.strategy.value}:"
            f"{metric.win_rate:.1%}/"
            f"{metric.average_buildings:.1f} bâtiments"
            for metric in report.profiles
        )
        print(
            f"{report.total_matches} parties stratégiques exportées vers "
            f"{arguments.output_directory} · {profile_summary}"
        )
        return 0
    if arguments.command == "generate-rules":
        from simucite.analytics.rulebook import write_rulebook
        from simucite.data.workbook_loader import load_workbook

        workbook = Path("data/Simulation de cités - Cartes.ods")
        data = load_workbook(workbook)
        write_rulebook(data, arguments.output)
        print(
            f"Livret généré dans {arguments.output} depuis "
            f"{len(data.buildings)} bâtiments, {len(data.events)} événements "
            f"et {len(data.objectives)} objectifs."
        )
        return 0
    from simucite.ui.app import run

    run()
    return 0
