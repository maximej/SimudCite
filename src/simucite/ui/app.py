"""NiceGUI browser interface for the solo prototype."""

from __future__ import annotations

import json
from collections.abc import Callable

from nicegui import app, ui

from simucite.domain.enums import (
    BuildingCategory,
    GameOutcome,
    NeighborhoodOrientation,
    Resource,
    StrategyProfile,
    TurnPhase,
)
from simucite.domain.models import GameSettings
from simucite.domain.state import SlotAddress
from simucite.ui.controller import PROJECT_ROOT, GameController

SVG_URL = app.add_static_file(
    local_file=PROJECT_ROOT / "ArrondissementHexa_v2.svg",
    url_path="/assets/arrondissement-v2.svg",
)

RESOURCE_LABELS = {
    "population": "Population",
    "money": "Argent",
    "happiness": "Bonheur",
    "pollution": "Pollution",
    "crime": "Criminalité",
    "employment": "Emploi",
}
RESOURCE_ICONS = {
    "population": "groups",
    "money": "payments",
    "happiness": "sentiment_satisfied",
    "pollution": "factory",
    "crime": "warning",
    "employment": "work",
}
CATEGORY_LABELS = {
    BuildingCategory.RESIDENTIAL: "Résidentiel",
    BuildingCategory.COMMERCIAL: "Commercial",
    BuildingCategory.INDUSTRIAL: "Industriel",
    BuildingCategory.UNIQUE: "Unique",
}
CATEGORY_COLORS = {
    BuildingCategory.RESIDENTIAL: "#16a34a",
    BuildingCategory.COMMERCIAL: "#2563eb",
    BuildingCategory.INDUSTRIAL: "#dc2626",
    BuildingCategory.UNIQUE: "#64748b",
}

BOARD_SCALE = 2.0
BOARD_OFFSET_X = -171.8
BOARD_OFFSET_Y = -246.2
TRACK_MAX = 20


def _board_position(x: float, y: float) -> tuple[float, float]:
    return (
        x * BOARD_SCALE + BOARD_OFFSET_X,
        y * BOARD_SCALE + BOARD_OFFSET_Y,
    )


def _track_position(value: int) -> int:
    return min(TRACK_MAX, max(0, value))


def _track_zone(resource: str, score: int, settings: GameSettings) -> str:
    """Return the rule zone displayed behind one resource-track cell."""
    if resource == "money":
        if score == 0:
            return "danger"
        if score > settings.money_crime_growth_threshold:
            return "warning"
        return "neutral"
    if resource == "population":
        if score == 0:
            return "danger"
        if score >= settings.population_happiness_bonus_threshold:
            return "benefit"
        return "neutral"
    if resource == "crime":
        if score == 0:
            return "benefit"
        if score > settings.crime_money_penalty_threshold:
            return "danger"
        if score > settings.crime_happiness_penalty_threshold:
            return "warning"
        return "neutral"
    if resource == "pollution":
        if score > settings.pollution_population_penalty_threshold:
            return "danger"
        if score > settings.pollution_happiness_penalty_threshold:
            return "warning"
        return "neutral"
    if resource == "happiness":
        if score <= settings.happiness_population_penalty_threshold:
            return "danger"
        if score > settings.population_growth_happiness_threshold:
            return "benefit"
        return "neutral"
    if resource == "employment":
        if score <= settings.employment_happiness_penalty_threshold:
            return "warning"
        if score > settings.population_growth_employment_threshold:
            return "benefit"
        return "neutral"
    raise ValueError(f"Ressource de piste inconnue : {resource!r}.")


def _algorithm_rules(controller: GameController) -> tuple[str, ...]:
    settings = controller.data.settings
    return (
        (
            "1. Construire gratuitement au maximum un quartier en choisissant "
            "sa catégorie et son orientation Haut/Bas."
        ),
        (
            "2. Tirer jusqu’à "
            f"{settings.max_draws_per_turn} cartes : événement immédiat, "
            "ou bâtiment construit/défaussé."
        ),
        (
            "Événement : effet général, malus de base, aggravation éventuelle, "
            "puis choix A/B payable."
        ),
        (
            "Pioche : les événements résolus et bâtiments défaussés rejoignent "
            "la défausse, remélangée quand la pioche est vide. Tout bâtiment "
            "construit est retiré de la circulation et conservé par le joueur."
        ),
        (
            "Construction assortie : si la catégorie du bâtiment correspond "
            "à celle du quartier, choisissez une variable de coût ; son coût "
            "complet devient gratuit."
        ),
        (
            "3. Revenu : 1 Argent par paire complète de bâtiments et quartiers "
            "construits, puis 1 Argent par point de Population au-dessus de "
            f"{settings.population_money_bonus_threshold}."
        ),
        (
            "4. Argent et Criminalité : chaque point d’Argent au-dessus de "
            f"{settings.money_crime_growth_threshold} ajoute 1 Criminalité ; "
            "Criminalité à 0, +1 Bonheur ; au-dessus de "
            f"{settings.crime_happiness_penalty_threshold}, −1 Bonheur ; "
            f"au-dessus de {settings.crime_money_penalty_threshold}, perte "
            "d’Argent égale au dépassement."
        ),
        (
            "5. Pollution : au-dessus de "
            f"{settings.pollution_happiness_penalty_threshold}, −1 Bonheur ; "
            f"au-dessus de {settings.pollution_population_penalty_threshold}, "
            "−1 Population."
        ),
        (
            "6. Emploi et Population : Emploi inférieur ou égal à "
            f"{settings.employment_happiness_penalty_threshold}, −1 Bonheur ; "
            "au-dessus de "
            f"{settings.employment_happiness_bonus_threshold}, +1 Bonheur."
            f" Population à partir de "
            f"{settings.population_happiness_bonus_threshold}, +1 Bonheur."
        ),
        (
            "7. Après ces variations : Bonheur inférieur ou égal à "
            f"{settings.happiness_population_penalty_threshold}, −1 Population ; "
            "Emploi "
            f"> {settings.population_growth_employment_threshold} donne "
            "+1 Population et Bonheur "
            f"> {settings.population_growth_happiness_threshold} donne aussi "
            "+1 Population. Ces deux bonus sont cumulables."
        ),
        (
            "8. Victoire : troisième objectif remporté ou plateau complet "
            "(21 bâtiments), sans limite artificielle de tours."
        ),
        (
            "Multijoueur local : 2 à 4 joueurs alternent leurs tours, partagent "
            "la pioche, la défausse et les 3 objectifs révélés, mais possèdent "
            "chacun un arrondissement et des ressources distincts. Un objectif "
            "remporté est remplacé pour tous. Une victoire personnelle termine "
            "la partie ; un joueur vaincu est éliminé."
        ),
        (
            "IA J7 : les adversaires peuvent utiliser un profil Aléatoire, "
            "Équilibré, Prudent, Croissance ou Spécialiste. Chaque décision "
            "automatique est choisie parmi les seules actions légales."
        ),
        (
            "9. Défaite : (Pollution ou Criminalité au maximum) et "
            "(Argent ou Population à 0), ou événement sans choix payable."
        ),
        (
            "Voisinage V2 : 2 autres bâtiments locaux + jusqu’à 3 bâtiments "
            "dans chacun des 2 quartiers faisant face + les 3 tuiles de base, "
            "soit 11 maximum."
        ),
        "Ressources : chaque piste est bornée de 0 à 20.",
    )


def _json(value: object) -> str:
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")  # type: ignore[union-attr]
    return json.dumps(value, ensure_ascii=False, indent=2)


def _resource_summary(values: object, *, cost: bool = False) -> str:
    parts = []
    for resource, label in RESOURCE_LABELS.items():
        amount = getattr(values, resource)
        if amount:
            displayed = str(amount) if cost else f"{amount:+d}"
            parts.append(f"{displayed} {label}")
    return ", ".join(parts) if parts else "aucun"


@ui.page("/")
def game_page() -> None:
    """Create one isolated controller per browser session."""
    controller = GameController()

    ui.add_head_html(
        """
        <style>
          body { background: #f4f1e8; color: #172033; }
          .simucite-shell { width: 100%; max-width: 1800px; margin: 0 auto; }
          .game-header {
            position: sticky; top: 0; z-index: 20; width: 100%;
            padding: 8px 12px; background: rgba(244, 241, 232, .97);
            border-bottom: 1px solid #cbd5e1;
            backdrop-filter: blur(8px);
          }
          .compact-game-button {
            min-height: 28px !important; padding: 2px 8px !important;
            font-size: 11px !important;
          }
          .primary-game-area { order: 10; }
          .secondary-content { order: 20; }
          .debug-content { order: 30; }
          .resource-track-card {
            width: 100%; border-left: 5px solid #315b49; padding: 10px 14px;
          }
          .resource-track {
            display: grid; grid-template-columns: repeat(21, minmax(25px, 1fr));
            gap: 3px; width: 100%;
          }
          .track-cell {
            min-width: 25px; height: 28px; display: flex;
            align-items: center; justify-content: center;
            border: 1px solid #94a3b8; border-radius: 4px;
            background: #fff; color: #475569; font-size: 10px;
          }
          .track-cell-filled { background: #d1fae5; color: #065f46; }
          .track-zone-neutral { background: #f8fafc; }
          .track-zone-benefit { background: #bbf7d0; color: #14532d; }
          .track-zone-warning { background: #fde68a; color: #78350f; }
          .track-zone-danger { background: #fecaca; color: #7f1d1d; }
          .track-cell-filled { box-shadow: inset 0 -4px 0 rgba(15, 118, 110, .5); }
          .track-cell-active {
            border-color: #0f172a; font-weight: 800;
            outline: 3px solid rgba(15, 23, 42, .55); outline-offset: 1px;
          }
          .objective-card { min-width: 250px; max-width: 360px; min-height: 150px; }
          .board-scroll { width: 100%; overflow-x: auto; padding: 8px; }
          .board-canvas {
            position: relative; width: 610px; height: 700px; flex: 0 0 auto;
            overflow: hidden;
            background: white; border: 2px solid #334155; border-radius: 16px;
            box-shadow: 0 8px 24px rgba(15, 23, 42, .14);
          }
          .board-image {
            position: absolute; left: -171.8px; top: -246.2px;
            width: 1683.8px !important; height: 1190.6px !important;
            max-width: none !important;
            opacity: 1; pointer-events: none;
          }
          .slot-button {
            position: absolute !important; width: 34px; height: 34px;
            min-width: 34px !important; border-radius: 50% !important;
            padding: 0 !important; font-size: 10px !important;
            border: 2px solid #1e293b; z-index: 3;
          }
          .slot-mask {
            position: absolute; width: 46px; height: 46px;
            border-radius: 50%; background: #000; z-index: 2;
          }
          .slot-valid { box-shadow: 0 0 0 5px rgba(34,197,94,.38); }
          .neighborhood-control {
            position: absolute !important; transform: translate(-50%, -50%);
            z-index: 5;
          }
          .log-entry { border-left: 4px solid #0f766e; }
          .debug-panel { background: #0f172a; color: #d1fae5; }
          .sticky-actions { position: sticky; top: 112px; }
        </style>
        """
    )

    def perform(action: Callable[[], object], success_message: str) -> None:
        try:
            action()
        except Exception as exc:
            ui.notify(str(exc), type="negative", multi_line=True)
        else:
            ui.notify(success_message, type="positive")
        render.refresh()

    def disable_when(button: object, condition: bool) -> None:
        if condition:
            button.props("disable")  # type: ignore[union-attr]

    @ui.refreshable
    def render() -> None:
        state = controller.state
        free_cost_select = None

        def selected_free_cost(address: SlotAddress) -> Resource | None:
            options = controller.free_cost_options_at(address)
            if not options or free_cost_select is None:
                return None
            selected = Resource(free_cost_select.value)
            return selected if selected in options else None

        with ui.column().classes("simucite-shell gap-4 p-4"):
            with ui.element("header").classes("game-header"):
                with ui.row().classes(
                    "w-full items-center justify-between gap-2 flex-wrap"
                ):
                    with ui.column().classes("gap-0"):
                        ui.label("SimuCité").classes("text-xl font-bold")
                        ui.label(
                            f"{controller.multiplayer_label()} · "
                            f"Tour {state.turn} · phase {state.phase.value} · "
                            f"graine {state.seed}"
                        ).classes("text-xs text-slate-600")
                    with ui.row().classes("items-center gap-1 flex-wrap"):
                        seed_input = (
                            ui.number(
                                label="Graine",
                                value=state.seed,
                                precision=0,
                            )
                            .props("dense outlined")
                            .classes("w-28")
                        )
                        current_player_count = (
                            len(controller.multiplayer.state.players)
                            if controller.multiplayer is not None
                            else 1
                        )
                        player_count_select = (
                            ui.select(
                                {
                                    1: "Solo",
                                    2: "2 joueurs",
                                    3: "3 joueurs",
                                    4: "4 joueurs",
                                },
                                label="Mode",
                                value=current_player_count,
                            )
                            .props("dense outlined options-dense")
                            .classes("w-28")
                        )
                        opponent_strategy_select = (
                            ui.select(
                                {
                                    "": "Adversaires humains",
                                    StrategyProfile.RANDOM.value: "IA aléatoire",
                                    StrategyProfile.BALANCED.value: "IA équilibrée",
                                    StrategyProfile.PRUDENT.value: "IA prudente",
                                    StrategyProfile.GROWTH.value: "IA croissance",
                                    StrategyProfile.SPECIALIST.value: (
                                        "IA spécialiste"
                                    ),
                                },
                                label="Adversaires",
                                value=(
                                    controller.opponent_strategy.value
                                    if controller.opponent_strategy is not None
                                    else ""
                                ),
                            )
                            .props("dense outlined options-dense")
                            .classes("w-40")
                        )
                        ui.button(
                            "Nouvelle",
                            icon="restart_alt",
                            on_click=lambda: perform(
                                lambda: controller.new_game(
                                    int(seed_input.value or 0),
                                    player_count=int(player_count_select.value),
                                    opponent_strategy=(
                                        StrategyProfile(opponent_strategy_select.value)
                                        if opponent_strategy_select.value
                                        else None
                                    ),
                                ),
                                "Nouvelle partie créée.",
                            ),
                        ).props("dense size=sm").classes("compact-game-button")
                        ui.button(
                            "Recharger",
                            icon="sync",
                            on_click=lambda: perform(
                                controller.reload_workbook,
                                "Classeur rechargé et partie réinitialisée.",
                            ),
                        ).props("dense size=sm outline").classes("compact-game-button")
                        ui.button(
                            "Sauver",
                            icon="save",
                            on_click=lambda: perform(
                                controller.save_current_game,
                                "Partie sauvegardée.",
                            ),
                        ).props("dense size=sm outline").classes("compact-game-button")
                        ui.button(
                            "Charger",
                            icon="folder_open",
                            on_click=lambda: perform(
                                controller.load_saved_game,
                                "Sauvegarde chargée.",
                            ),
                        ).props("dense size=sm outline").classes("compact-game-button")
                        ui.button(
                            "Exporter",
                            icon="download",
                            on_click=lambda: perform(
                                controller.export_current_summary,
                                "Résumé exporté.",
                            ),
                        ).props("dense size=sm outline").classes("compact-game-button")
                        debug_switch = ui.switch(
                            "Debug",
                            value=controller.debug_verbose,
                        ).props("dense")

                        def set_debug() -> None:
                            controller.debug_verbose = bool(debug_switch.value)
                            render.refresh()

                        debug_switch.on_value_change(set_debug)

                with ui.row().classes("w-full items-center gap-1 pt-1 flex-wrap"):
                    category_select = (
                        ui.select(
                            {
                                BuildingCategory.RESIDENTIAL.value: "Résidentiel",
                                BuildingCategory.COMMERCIAL.value: "Commercial",
                                BuildingCategory.INDUSTRIAL.value: "Industriel",
                            },
                            label="Prochain quartier",
                            value=BuildingCategory.RESIDENTIAL.value,
                        )
                        .props("dense outlined options-dense")
                        .classes("w-40")
                    )
                    orientation_select = (
                        ui.select(
                            {
                                NeighborhoodOrientation.UP.value: "Haut",
                                NeighborhoodOrientation.DOWN.value: "Bas",
                            },
                            label="Sens du quartier",
                            value=NeighborhoodOrientation.UP.value,
                        )
                        .props("dense outlined options-dense")
                        .classes("w-36")
                    )
                    skip_neighborhood = (
                        ui.button(
                            "Passer quartier",
                            icon="skip_next",
                            on_click=lambda: perform(
                                controller.skip_neighborhood,
                                "Construction de quartier passée.",
                            ),
                        )
                        .props("dense size=sm")
                        .classes("compact-game-button")
                    )
                    disable_when(
                        skip_neighborhood,
                        state.phase is not TurnPhase.NEIGHBORHOOD,
                    )

                    draw_button = (
                        ui.button(
                            "Piocher",
                            icon="style",
                            on_click=lambda: perform(
                                controller.draw_card,
                                "Carte tirée.",
                            ),
                        )
                        .props("dense size=sm")
                        .classes("compact-game-button")
                    )
                    disable_when(
                        draw_button,
                        state.phase is not TurnPhase.BUILDING
                        or state.current_card is not None
                        or state.pending_choice is not None
                        or state.draws_this_turn >= controller.engine.max_draws(state),
                    )

                    discard_button = (
                        ui.button(
                            "Défausser",
                            icon="delete_outline",
                            on_click=lambda: perform(
                                controller.discard_current_building,
                                "Bâtiment défaussé.",
                            ),
                        )
                        .props("dense size=sm")
                        .classes("compact-game-button")
                    )
                    disable_when(
                        discard_button,
                        controller.current_building() is None,
                    )

                    skip_building = (
                        ui.button(
                            "Fin bâtiment",
                            icon="not_interested",
                            on_click=lambda: perform(
                                controller.skip_building,
                                "Phase de construction terminée.",
                            ),
                        )
                        .props("dense size=sm")
                        .classes("compact-game-button")
                    )
                    disable_when(
                        skip_building,
                        state.phase is not TurnPhase.BUILDING
                        or state.current_card is not None
                        or state.pending_choice is not None,
                    )

                    end_turn = (
                        ui.button(
                            "Fin du tour",
                            icon="done_all",
                            on_click=lambda: perform(
                                controller.end_turn,
                                "Fin de tour résolue.",
                            ),
                        )
                        .props("dense size=sm")
                        .classes("compact-game-button")
                    )
                    disable_when(
                        end_turn,
                        state.phase is not TurnPhase.OBJECTIVES,
                    )

                    ui.label(
                        f"Tirages {state.draws_this_turn}/"
                        f"{controller.engine.max_draws(state)}"
                    ).classes("ml-2 text-xs font-mono")
                    ui.label(
                        f"Pioche {len(state.draw_pile)} · "
                        f"Défausse {len(state.discard_pile)}"
                    ).classes("text-xs text-slate-600")

            if controller.multiplayer is not None:
                match = controller.multiplayer.state
                with ui.row().classes("secondary-content w-full gap-2 flex-wrap"):
                    for player in match.players:
                        buildings = sum(
                            slot.building_id is not None
                            for neighborhood in player.game.neighborhoods
                            for slot in neighborhood.slots
                        )
                        status = (
                            "Éliminé"
                            if player.eliminated
                            else (
                                "Actif"
                                if player.id == match.active_player.id
                                else "En attente"
                            )
                        )
                        player_label = ui.label(
                            f"{player.name} · {status} · "
                            f"{controller.player_strategy_label(player.id)} · "
                            f"{buildings} bâtiments · "
                            f"{len(player.game.won_objectives)}/3 objectifs"
                        ).classes(
                            "rounded-lg border border-slate-300 bg-white px-3 py-2"
                        )
                        if player.id == match.active_player.id:
                            player_label.classes("font-bold ring-2 ring-emerald-600")

            if (
                controller.multiplayer is not None
                and controller.multiplayer.state.ended
            ):
                match = controller.multiplayer.state
                winner = next(
                    player
                    for player in match.players
                    if player.id == match.winner_player_id
                )
                ui.label(
                    f"VICTOIRE DE {winner.name.upper()} — {match.end_reason}"
                ).classes(
                    "w-full rounded-xl bg-slate-900 p-4 text-xl font-bold text-white"
                )
            elif state.outcome is not None:
                outcome_label = (
                    "VICTOIRE" if state.outcome is GameOutcome.VICTORY else "DÉFAITE"
                )
                ui.label(f"{outcome_label} — {state.end_reason}").classes(
                    "w-full rounded-xl bg-slate-900 p-4 text-xl font-bold text-white"
                )

            ui.label("Pistes des variables (0–20)").classes(
                "secondary-content text-xl font-semibold"
            )
            with ui.column().classes("secondary-content w-full gap-2"):
                for resource, label in RESOURCE_LABELS.items():
                    value = getattr(state.resources, resource)
                    position = _track_position(value)
                    with ui.card().classes("resource-track-card"):
                        with ui.row().classes("items-center gap-2"):
                            ui.icon(RESOURCE_ICONS[resource]).classes(
                                "text-xl text-emerald-800"
                            )
                            ui.label(label).classes(
                                "font-bold uppercase text-slate-700"
                            )
                        with ui.element("div").classes("resource-track"):
                            for score in range(TRACK_MAX + 1):
                                zone = _track_zone(
                                    resource,
                                    score,
                                    controller.data.settings,
                                )
                                cell = ui.label(str(score)).classes(
                                    f"track-cell track-zone-{zone}"
                                )
                                if score < position:
                                    cell.classes("track-cell-filled")
                                if score == position:
                                    cell.classes("track-cell-active")
                                    cell.tooltip(f"{label} : valeur réelle {value}")

            with ui.expansion(
                "Règles de l’algorithme",
                icon="rule",
                value=True,
            ).classes("secondary-content w-full bg-white rounded-xl"):
                for rule in _algorithm_rules(controller):
                    ui.label(rule).classes("text-sm leading-relaxed")

            ui.label(
                "Objectifs communs"
                if controller.multiplayer is not None
                else "Objectifs visibles"
            ).classes("secondary-content text-xl font-semibold")
            with ui.row().classes(
                "secondary-content w-full flex-nowrap gap-3 overflow-x-auto"
            ):
                for objective in controller.visible_objective_definitions():
                    with ui.card().classes("objective-card p-4"):
                        ui.label(objective.name).classes("text-lg font-bold")
                        ui.label(objective.description).classes("text-sm")
                        if controller.debug_verbose:
                            ui.separator()
                            ui.label(f"id: {objective.id}").classes("text-xs font-mono")
                            ui.label(
                                f"condition: {objective.condition.condition_id.value}"
                            ).classes("text-xs font-mono")
                with ui.card().classes("objective-card p-4 bg-emerald-50"):
                    ui.label("Objectifs remportés").classes("font-bold")
                    ui.label(
                        f"{len(state.won_objectives)} / "
                        f"{controller.engine.objectives_to_win}"
                    ).classes("text-3xl")
                    for objective_id in state.won_objectives:
                        ui.label(f"✓ {controller.objectives[objective_id].name}")

            with ui.row().classes(
                "primary-game-area w-full items-start gap-4 flex-nowrap"
            ):
                with ui.column().classes("min-w-0 flex-1"):
                    ui.label("Arrondissement").classes("text-xl font-semibold")
                    with (
                        ui.element("div").classes("board-scroll"),
                        ui.element("div").classes("board-canvas"),
                    ):
                        ui.html(
                            f'<img class="board-image" src="{SVG_URL}" '
                            'alt="Plan de l’arrondissement">'
                        )
                        for neighborhood in state.neighborhoods:
                            variant_slots = [
                                slot
                                for slot in controller.data.neighborhood_slots
                                if slot.neighborhood_id == neighborhood.id
                            ]
                            masked_positions: set[tuple[int, int]] = set()
                            for definition in variant_slots:
                                position = (definition.x, definition.y)
                                if position in masked_positions:
                                    continue
                                masked_positions.add(position)
                                mask_x, mask_y = _board_position(*position)
                                ui.element("div").classes("slot-mask").style(
                                    f"left:{mask_x - 23}px; top:{mask_y - 23}px"
                                )
                            center_x = sum(slot.x for slot in neighborhood.slots) / len(
                                neighborhood.slots
                            )
                            center_y = sum(slot.y for slot in neighborhood.slots) / len(
                                neighborhood.slots
                            )
                            board_center_x, board_center_y = _board_position(
                                center_x,
                                center_y,
                            )
                            if neighborhood.built:
                                category = neighborhood.category
                                orientation = neighborhood.orientation
                                assert category is not None
                                assert orientation is not None
                                orientation_arrow = (
                                    "↑"
                                    if orientation is NeighborhoodOrientation.UP
                                    else "↓"
                                )
                                ui.badge(
                                    f"{CATEGORY_LABELS[category]} {orientation_arrow}",
                                    color=CATEGORY_COLORS[category],
                                ).classes("neighborhood-control").style(
                                    f"left:{board_center_x}px; top:{board_center_y}px"
                                )
                            else:
                                build_button = ui.button(
                                    "+ Quartier",
                                    on_click=(
                                        lambda neighborhood_id=(neighborhood.id): (
                                            perform(
                                                lambda: controller.build_neighborhood(
                                                    neighborhood_id,
                                                    BuildingCategory(
                                                        category_select.value
                                                    ),
                                                    NeighborhoodOrientation(
                                                        orientation_select.value
                                                    ),
                                                ),
                                                "Quartier construit.",
                                            )
                                        )
                                    ),
                                ).classes("neighborhood-control")
                                build_button.style(
                                    f"left:{board_center_x}px; top:{board_center_y}px"
                                )
                                disable_when(
                                    build_button,
                                    state.phase is not TurnPhase.NEIGHBORHOOD,
                                )

                            for slot in neighborhood.slots:
                                building = (
                                    controller.buildings[slot.building_id]
                                    if slot.building_id is not None
                                    else None
                                )
                                if building is None:
                                    label = str(slot.index + 1)
                                    color = "#ffffff"
                                else:
                                    label = (
                                        "U"
                                        if building.is_unique
                                        else (
                                            building.category.value[0].upper()
                                            + building.level.value
                                        )
                                    )
                                    color = CATEGORY_COLORS[building.category]
                                address = SlotAddress(
                                    neighborhood_id=neighborhood.id,
                                    slot_index=slot.index,
                                )
                                slot_button = ui.button(
                                    label,
                                    on_click=lambda selected=address: perform(
                                        lambda: controller.build_current_building(
                                            selected,
                                            selected_free_cost(selected),
                                        ),
                                        "Bâtiment construit.",
                                    ),
                                    color=color,
                                ).classes("slot-button")
                                if controller.can_build_at(address):
                                    slot_button.classes("slot-valid")
                                board_x, board_y = _board_position(slot.x, slot.y)
                                slot_button.style(
                                    f"left:{board_x - 17}px; top:{board_y - 17}px"
                                )
                                disable_when(
                                    slot_button,
                                    not controller.can_build_at(address),
                                )

                with ui.column().classes("w-96 shrink-0 gap-3"):
                    with ui.card().classes("w-full p-4 sticky-actions"):
                        ui.label("Carte et résolution").classes("text-xl font-bold")
                        current_building = controller.current_building()
                        current_event = controller.current_event()
                        if current_building is not None:
                            ui.label(current_building.name).classes(
                                "text-lg font-semibold"
                            )
                            ui.label(
                                f"{CATEGORY_LABELS[current_building.category]} · "
                                f"niveau {current_building.level.value}"
                            )
                            ui.label(
                                "Coût : "
                                + _resource_summary(
                                    current_building.cost,
                                    cost=True,
                                )
                            ).classes("text-sm font-semibold")
                            free_cost_options = controller.current_free_cost_options()
                            if free_cost_options:
                                ui.label(
                                    "Quartier assorti : choisissez une variable "
                                    "dont le coût complet sera annulé."
                                ).classes("text-xs text-emerald-800")
                                free_cost_select = (
                                    ui.select(
                                        {
                                            resource.value: RESOURCE_LABELS[
                                                resource.value
                                            ]
                                            for resource in free_cost_options
                                        },
                                        label="Coût gratuit",
                                        value=free_cost_options[0].value,
                                    )
                                    .props("dense outlined options-dense")
                                    .classes("w-full")
                                )
                            ui.label(
                                "Effet immédiat : "
                                + _resource_summary(current_building.immediate)
                            ).classes("text-sm")
                            for neighbor_effect in current_building.neighbor_effects:
                                category_filter = (
                                    neighbor_effect.category_filter.value
                                    if neighbor_effect.category_filter
                                    else "toutes catégories"
                                )
                                resource_label = RESOURCE_LABELS[
                                    neighbor_effect.resource.value
                                ]
                                ui.label(
                                    "Voisinage : "
                                    f"{neighbor_effect.amount_per_building:+d} "
                                    f"{resource_label} "
                                    f"par voisin ({category_filter})"
                                ).classes("text-xs")
                            if current_building.choices:
                                ui.label(
                                    "Choix après construction : "
                                    + " / ".join(
                                        option.label
                                        for option in current_building.choices
                                    )
                                ).classes("text-xs text-amber-900")
                            ui.label(
                                "Cliquez un emplacement vert pour construire."
                            ).classes("text-sm text-emerald-800")
                            if controller.debug_verbose:
                                ui.code(_json(current_building), language="json")
                        elif current_event is not None:
                            ui.label(current_event.name).classes(
                                "text-lg font-semibold"
                            )
                            ui.label("Événement résolu immédiatement.")
                            penalty = current_event.base_penalty
                            if (
                                penalty.resource is not None
                                and penalty.amount is not None
                            ):
                                ui.label(
                                    "Malus de base : "
                                    f"{penalty.amount:+d} "
                                    f"{RESOURCE_LABELS[penalty.resource.value]}"
                                ).classes("text-sm text-red-800")
                            if controller.debug_verbose:
                                ui.code(_json(current_event), language="json")
                        else:
                            ui.label("Aucune carte en attente.").classes(
                                "text-slate-500"
                            )

                        if state.pending_choice is not None:
                            ui.separator()
                            ui.label("Choix obligatoire").classes(
                                "font-bold text-amber-800"
                            )
                            available = controller.engine.available_choices(state)
                            for option_label, option in zip(
                                ("A", "B"),
                                state.pending_choice.options,
                                strict=True,
                            ):
                                choice_button = ui.button(
                                    f"{option_label} — {option.label}",
                                    on_click=lambda label=option_label: perform(
                                        lambda: controller.resolve_choice(label),
                                        f"Choix {label} résolu.",
                                    ),
                                ).classes("w-full")
                                disable_when(
                                    choice_button,
                                    option_label not in available,
                                )

                    with ui.card().classes("w-full p-3"):
                        ui.label("Journal de résolution").classes("text-xl font-bold")
                        with ui.scroll_area().classes("w-full h-96"):
                            for entry in reversed(state.log):
                                with ui.card().classes("log-entry w-full p-2 mb-2"):
                                    ui.label(
                                        f"#{entry.sequence} · T{entry.turn} · "
                                        f"{entry.action.value}"
                                    ).classes("text-xs font-mono text-slate-500")
                                    ui.label(entry.message).classes("text-sm")
                                    if controller.debug_verbose:
                                        details = " · ".join(
                                            value
                                            for value in (
                                                (
                                                    f"source={entry.source_id}"
                                                    if entry.source_id
                                                    else ""
                                                ),
                                                (
                                                    f"ressource={entry.resource.value}"
                                                    if entry.resource
                                                    else ""
                                                ),
                                                (
                                                    f"avant={entry.before}"
                                                    if entry.before is not None
                                                    else ""
                                                ),
                                                (
                                                    f"delta={entry.delta:+d}"
                                                    if entry.delta is not None
                                                    else ""
                                                ),
                                                (
                                                    f"après={entry.after}"
                                                    if entry.after is not None
                                                    else ""
                                                ),
                                            )
                                            if value
                                        )
                                        if details:
                                            ui.label(details).classes(
                                                "text-xs font-mono"
                                            )

            if controller.debug_verbose:
                ui.separator().classes("debug-content")
                ui.label("Mode debug abondant").classes(
                    "debug-content text-2xl font-bold text-emerald-900"
                )
                with ui.expansion(
                    "Diagnostic des actions et prochaines étapes",
                    icon="troubleshoot",
                    value=True,
                ).classes("debug-content w-full"):
                    for diagnostic in controller.action_diagnostics():
                        ui.label(f"• {diagnostic}").classes("font-mono text-sm")
                with ui.expansion(
                    "Aperçu de la pioche",
                    icon="visibility",
                ).classes("debug-content w-full"):
                    for index, card in enumerate(
                        controller.deck_preview(),
                        start=1,
                    ):
                        ui.label(f"{index:02d}. {card}").classes("font-mono text-sm")
                with ui.expansion(
                    "Commandes du contrôleur",
                    icon="history",
                ).classes("debug-content w-full"):
                    if not controller.command_history:
                        ui.label("Aucune commande utilisateur.")
                    for record in reversed(controller.command_history):
                        ui.code(_json(record), language="json")
                with ui.expansion(
                    "Graphe de voisinage explicite",
                    icon="hub",
                ).classes("debug-content w-full"):
                    for neighborhood in state.neighborhoods:
                        ui.label(neighborhood.id).classes("font-bold")
                        for slot in neighborhood.slots:
                            facing = ", ".join(slot.facing_neighborhood_ids)
                            if not facing:
                                facing = "décor extérieur"
                            ui.label(
                                f"slot {slot.index} → {facing} "
                                f"· bâtiment={slot.building_id or '-'} "
                                f"· désactivé_jusqu’à={slot.disabled_until_turn}"
                            ).classes("font-mono text-xs")
                with ui.expansion(
                    "État intégral JSON",
                    icon="data_object",
                ).classes("debug-content debug-panel w-full"):
                    ui.code(
                        controller.debug_snapshot_json(),
                        language="json",
                    ).classes("w-full")

    render()


def run(*, show: bool = True, port: int = 8080) -> None:
    """Run the local browser application."""
    ui.run(
        title="SimuCité — Prototype",
        language="fr",
        host="127.0.0.1",
        port=port,
        show=show,
        reload=False,
    )
