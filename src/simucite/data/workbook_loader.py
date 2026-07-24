"""Load and validate normalized SimuCité workbooks."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import TypeVar

import pandas as pd
from pydantic import BaseModel, ValidationError

from simucite.data.validation import (
    WorkbookValidationError,
    WorkbookValidationIssue,
)
from simucite.data.workbook_schema import (
    BuildingRow,
    EventRow,
    NeighborhoodRow,
    ObjectiveRow,
    SettingRow,
)
from simucite.domain.effects import (
    ChoiceOption,
    ConditionSpec,
    EffectSpec,
    NeighborEffect,
    ResourceCost,
    ResourceValues,
)
from simucite.domain.enums import (
    BuildingCategory,
    BuildingLevel,
    EffectId,
    NeighborhoodOrientation,
    Resource,
)
from simucite.domain.models import (
    NEIGHBORHOOD_COUNT,
    SLOTS_PER_NEIGHBORHOOD,
    BuildingDefinition,
    EventDefinition,
    GameSettings,
    MasterData,
    NeighborhoodSlotDefinition,
    ObjectiveDefinition,
)

SHEET_SETTINGS = "Settings"
SHEET_BUILDINGS = "Buildings"
SHEET_EVENTS = "Events"
SHEET_OBJECTIVES = "Objectives"
SHEET_NEIGHBORHOODS = "Neighborhoods"
REQUIRED_SHEETS = (
    SHEET_SETTINGS,
    SHEET_BUILDINGS,
    SHEET_EVENTS,
    SHEET_OBJECTIVES,
    SHEET_NEIGHBORHOODS,
)

RowModel = TypeVar("RowModel", bound=BaseModel)


def _blank_to_none(value: object) -> object:
    if pd.isna(value) or (isinstance(value, str) and not value.strip()):
        return None
    return value.strip() if isinstance(value, str) else value


def _issue_from_pydantic(
    *,
    sheet: str,
    row: int,
    raw: dict[str, object],
    error: dict[str, object],
) -> WorkbookValidationIssue:
    location = error.get("loc", ())
    column = str(location[0]) if location else "<ligne>"
    return WorkbookValidationIssue(
        sheet=sheet,
        row=row,
        column=column,
        value=raw.get(column),
        message=str(error["msg"]),
    )


def _parse_rows(
    frame: pd.DataFrame,
    *,
    sheet: str,
    model: type[RowModel],
    issues: list[WorkbookValidationIssue],
) -> list[tuple[int, RowModel]]:
    expected_columns = set(model.model_fields)
    actual_columns = {str(column).strip() for column in frame.columns}
    for column in sorted(expected_columns - actual_columns):
        issues.append(
            WorkbookValidationIssue(
                sheet=sheet,
                row=1,
                column=column,
                value=None,
                message="colonne obligatoire absente",
            )
        )
    for column in sorted(actual_columns - expected_columns):
        issues.append(
            WorkbookValidationIssue(
                sheet=sheet,
                row=1,
                column=column,
                value=column,
                message="colonne inconnue",
            )
        )
    if actual_columns != expected_columns:
        return []

    parsed: list[tuple[int, RowModel]] = []
    for index, pandas_row in frame.iterrows():
        row_number = int(index) + 2
        raw = {
            str(column).strip(): _blank_to_none(value)
            for column, value in pandas_row.items()
        }
        if all(value is None for value in raw.values()):
            continue
        try:
            parsed.append((row_number, model.model_validate(raw)))
        except ValidationError as exc:
            issues.extend(
                _issue_from_pydantic(
                    sheet=sheet,
                    row=row_number,
                    raw=raw,
                    error=error,
                )
                for error in exc.errors()
            )
    return parsed


def _parse_setting_value(row: SettingRow) -> object:
    value = row.value
    if row.type == "str":
        return str(value)
    if row.type == "bool":
        if isinstance(value, bool):
            return value
        normalized = str(value).strip().lower()
        if normalized in {"true", "1", "yes", "oui"}:
            return True
        if normalized in {"false", "0", "no", "non"}:
            return False
        raise ValueError("booléen attendu (TRUE ou FALSE)")
    if isinstance(value, bool):
        raise ValueError("entier attendu")
    converted = int(value)
    if isinstance(value, float) and not value.is_integer():
        raise ValueError("entier attendu")
    return converted


def _load_settings(
    rows: list[tuple[int, SettingRow]],
    issues: list[WorkbookValidationIssue],
) -> GameSettings | None:
    values: dict[str, object] = {}
    source_rows: dict[str, int] = {}
    for row_number, row in rows:
        if row.key in values:
            issues.append(
                WorkbookValidationIssue(
                    sheet=SHEET_SETTINGS,
                    row=row_number,
                    column="key",
                    value=row.key,
                    message="clé de paramètre dupliquée",
                )
            )
            continue
        try:
            values[row.key] = _parse_setting_value(row)
            source_rows[row.key] = row_number
        except (TypeError, ValueError) as exc:
            issues.append(
                WorkbookValidationIssue(
                    sheet=SHEET_SETTINGS,
                    row=row_number,
                    column="value",
                    value=row.value,
                    message=str(exc),
                )
            )
    try:
        return GameSettings.model_validate(values)
    except ValidationError as exc:
        for error in exc.errors():
            location = error.get("loc", ())
            key = str(location[0]) if location else "<paramètre>"
            issues.append(
                WorkbookValidationIssue(
                    sheet=SHEET_SETTINGS,
                    row=source_rows.get(key, 1),
                    column="value" if key in source_rows else "key",
                    value=values.get(key),
                    message=f"{key}: {error['msg']}",
                )
            )
        return None


def _resource_cost(row: BuildingRow) -> ResourceCost:
    return ResourceCost(
        population=row.cost_population,
        money=row.cost_money,
        happiness=row.cost_happiness,
        pollution=row.cost_pollution,
        crime=row.cost_crime,
        employment=row.cost_employment,
    )


def _resource_values(row: BuildingRow) -> ResourceValues:
    return ResourceValues(
        population=row.immediate_population,
        money=row.immediate_money,
        happiness=row.immediate_happiness,
        pollution=row.immediate_pollution,
        crime=row.immediate_crime,
        employment=row.immediate_employment,
    )


def _choice(
    *,
    label: str | None,
    effect_id: EffectId | None,
    resource: object,
    amount: int | None,
    parameter: str | None,
) -> ChoiceOption | None:
    if label is None or effect_id is None:
        return None
    return ChoiceOption(
        label=label,
        effect_id=effect_id,
        resource=resource,
        amount=amount,
        parameter=parameter,
    )


def _building(row: BuildingRow) -> BuildingDefinition:
    neighbors = ()
    if row.neighbor_resource is not None:
        neighbors = (
            NeighborEffect(
                resource=row.neighbor_resource,
                amount_per_building=row.neighbor_amount,
                scope=row.neighbor_scope,
                category_filter=row.neighbor_filter,
            ),
        )
    choices = tuple(
        choice
        for choice in (
            _choice(
                label=row.choice_a_label,
                effect_id=row.choice_a_effect_id,
                resource=row.choice_a_resource,
                amount=row.choice_a_amount,
                parameter=row.choice_a_parameter,
            ),
            _choice(
                label=row.choice_b_label,
                effect_id=row.choice_b_effect_id,
                resource=row.choice_b_resource,
                amount=row.choice_b_amount,
                parameter=row.choice_b_parameter,
            ),
        )
        if choice is not None
    )
    district_effects = ()
    if row.district_effect_id is not None:
        district_effects = (
            EffectSpec(
                effect_id=row.district_effect_id,
                resource=row.district_resource,
                amount=row.district_amount,
                parameter=row.district_parameter,
            ),
        )
    unique_effects = ()
    if row.unique_effect_id is not None:
        unique_effects = (
            EffectSpec(
                effect_id=row.unique_effect_id,
                parameter=row.unique_effect_parameter,
            ),
        )
    return BuildingDefinition(
        id=row.id,
        name=row.name,
        category=row.category,
        level=row.level,
        copies=row.copies,
        cost=_resource_cost(row),
        immediate=_resource_values(row),
        neighbor_effects=neighbors,
        choices=choices,
        district_effects=district_effects,
        unique_effects=unique_effects,
        preferred_neighborhood=row.preferred_neighborhood,
        is_unique=row.is_unique,
        enabled=row.enabled,
        notes=row.notes or "",
    )


def _effect(
    effect_id: EffectId,
    resource: object,
    amount: int | None,
    parameter: str | None,
) -> EffectSpec:
    return EffectSpec(
        effect_id=effect_id,
        resource=resource,
        amount=amount,
        parameter=parameter,
    )


def _event(row: EventRow) -> EventDefinition:
    return EventDefinition(
        id=row.id,
        name=row.name,
        copies=row.copies,
        general_effect=_effect(
            row.general_effect_id,
            row.general_resource,
            row.general_amount,
            row.general_parameter,
        ),
        base_penalty=EffectSpec(
            effect_id=EffectId.RESOURCE_CHANGE,
            resource=row.base_penalty_resource,
            amount=row.base_penalty_amount,
        ),
        aggravation_condition=ConditionSpec(
            condition_id=row.aggravation_condition_id,
            resource=row.condition_resource,
            operator=row.condition_operator,
            value=row.condition_value,
            other_resource=row.condition_other_resource,
            parameter=row.condition_parameter,
        ),
        aggravated_effect=_effect(
            row.aggravated_effect_id,
            row.aggravated_resource,
            row.aggravated_amount,
            row.aggravated_parameter,
        ),
        choice_a=ChoiceOption(
            label=row.choice_a_label,
            effect_id=row.choice_a_effect_id,
            resource=row.choice_a_resource,
            amount=row.choice_a_amount,
            parameter=row.choice_a_parameter,
        ),
        choice_b=ChoiceOption(
            label=row.choice_b_label,
            effect_id=row.choice_b_effect_id,
            resource=row.choice_b_resource,
            amount=row.choice_b_amount,
            parameter=row.choice_b_parameter,
        ),
        enabled=row.enabled,
        notes=row.notes or "",
    )


def _objective(row: ObjectiveRow) -> ObjectiveDefinition:
    return ObjectiveDefinition(
        id=row.id,
        name=row.name,
        copies=row.copies,
        condition=ConditionSpec(
            condition_id=row.condition_id,
            resource=row.condition_resource,
            operator=row.condition_operator,
            value=row.condition_value,
            other_resource=row.condition_other_resource,
            category=row.condition_category,
            level=row.condition_level,
            count=row.condition_count,
            parameter=row.condition_parameter,
        ),
        description=row.description,
        enabled=row.enabled,
        notes=row.notes or "",
    )


def _facing_neighborhood_ids(row: NeighborhoodRow) -> tuple[str, ...]:
    if not row.facing_neighborhood_ids:
        return ()
    return tuple(
        value.strip()
        for value in row.facing_neighborhood_ids.split(",")
        if value.strip()
    )


def _neighborhood_slot(row: NeighborhoodRow) -> NeighborhoodSlotDefinition:
    return NeighborhoodSlotDefinition(
        neighborhood_id=row.neighborhood_id,
        category=row.category,
        orientation=row.orientation,
        slot_index=row.slot_index,
        facing_neighborhood_ids=_facing_neighborhood_ids(row),
        x=row.x,
        y=row.y,
    )


def _check_duplicate_ids(
    rows: list[tuple[int, BaseModel]],
    *,
    sheet: str,
    issues: list[WorkbookValidationIssue],
) -> None:
    seen: set[str] = set()
    for row_number, row in rows:
        identifier = str(row.model_dump()["id"])
        if identifier in seen:
            issues.append(
                WorkbookValidationIssue(
                    sheet=sheet,
                    row=row_number,
                    column="id",
                    value=identifier,
                    message="identifiant dupliqué",
                )
            )
        seen.add(identifier)


def _check_building_rows(
    rows: list[tuple[int, BuildingRow]],
    issues: list[WorkbookValidationIssue],
) -> None:
    for row_number, row in rows:
        unique_markers = (
            row.category is BuildingCategory.UNIQUE,
            row.level is BuildingLevel.UNIQUE,
            row.is_unique,
        )
        if len(set(unique_markers)) != 1:
            issues.append(
                WorkbookValidationIssue(
                    sheet=SHEET_BUILDINGS,
                    row=row_number,
                    column="is_unique",
                    value=row.is_unique,
                    message=(
                        "category, level et is_unique doivent identifier "
                        "un bâtiment unique de façon cohérente"
                    ),
                )
            )

        neighbor_fields = {
            "neighbor_resource": row.neighbor_resource,
            "neighbor_amount": row.neighbor_amount,
            "neighbor_scope": row.neighbor_scope,
        }
        if any(value is not None for value in neighbor_fields.values()):
            for column, value in neighbor_fields.items():
                if value is None:
                    issues.append(
                        WorkbookValidationIssue(
                            sheet=SHEET_BUILDINGS,
                            row=row_number,
                            column=column,
                            value=value,
                            message="champ de voisinage obligatoire dans ce groupe",
                        )
                    )

        choice_presence: list[bool] = []
        for prefix in ("choice_a", "choice_b"):
            label = getattr(row, f"{prefix}_label")
            effect_id = getattr(row, f"{prefix}_effect_id")
            choice_presence.append(effect_id is not None)
            if (label is None) != (effect_id is None):
                missing_column = (
                    f"{prefix}_effect_id" if effect_id is None else f"{prefix}_label"
                )
                issues.append(
                    WorkbookValidationIssue(
                        sheet=SHEET_BUILDINGS,
                        row=row_number,
                        column=missing_column,
                        value=None,
                        message="libellé et identifiant du choix sont indissociables",
                    )
                )
        if choice_presence[0] != choice_presence[1]:
            missing_choice = (
                "choice_b_effect_id" if choice_presence[0] else ("choice_a_effect_id")
            )
            issues.append(
                WorkbookValidationIssue(
                    sheet=SHEET_BUILDINGS,
                    row=row_number,
                    column=missing_choice,
                    value=None,
                    message="les choix A et B doivent être définis ensemble",
                )
            )

        if row.is_unique and row.unique_effect_id is None:
            issues.append(
                WorkbookValidationIssue(
                    sheet=SHEET_BUILDINGS,
                    row=row_number,
                    column="unique_effect_id",
                    value=None,
                    message="un bâtiment unique doit définir son effet unique",
                )
            )
        if row.is_unique and row.copies != 1:
            issues.append(
                WorkbookValidationIssue(
                    sheet=SHEET_BUILDINGS,
                    row=row_number,
                    column="copies",
                    value=row.copies,
                    message="un bâtiment unique doit avoir exactement un exemplaire",
                )
            )


def _check_event_rows(
    rows: list[tuple[int, EventRow]],
    issues: list[WorkbookValidationIssue],
) -> None:
    for row_number, row in rows:
        valid_penalty = (
            row.base_penalty_resource in {Resource.POLLUTION, Resource.CRIME}
            and row.base_penalty_amount > 0
        ) or (
            row.base_penalty_resource is Resource.HAPPINESS
            and row.base_penalty_amount < 0
        )
        if not valid_penalty:
            issues.append(
                WorkbookValidationIssue(
                    sheet=SHEET_EVENTS,
                    row=row_number,
                    column="base_penalty_amount",
                    value=row.base_penalty_amount,
                    message=(
                        "le malus doit augmenter Pollution/Criminalité "
                        "ou diminuer Bonheur"
                    ),
                )
            )


def _check_neighborhoods(
    rows: list[tuple[int, NeighborhoodRow]],
    issues: list[WorkbookValidationIssue],
) -> None:
    if not rows:
        return
    slots: dict[
        tuple[str, NeighborhoodOrientation, int],
        tuple[int, NeighborhoodRow],
    ] = {}
    groups: defaultdict[
        tuple[str, NeighborhoodOrientation],
        set[int],
    ] = defaultdict(set)
    orientations: defaultdict[str, set[NeighborhoodOrientation]] = defaultdict(set)
    for row_number, row in rows:
        key = (row.neighborhood_id, row.orientation, row.slot_index)
        if key in slots:
            issues.append(
                WorkbookValidationIssue(
                    sheet=SHEET_NEIGHBORHOODS,
                    row=row_number,
                    column="slot_index",
                    value=row.slot_index,
                    message="emplacement dupliqué dans ce quartier",
                )
            )
        slots[key] = (row_number, row)
        groups[(row.neighborhood_id, row.orientation)].add(row.slot_index)
        orientations[row.neighborhood_id].add(row.orientation)

    neighborhood_ids = set(orientations)
    if len(neighborhood_ids) != NEIGHBORHOOD_COUNT:
        issues.append(
            WorkbookValidationIssue(
                sheet=SHEET_NEIGHBORHOODS,
                row=1,
                column="neighborhood_id",
                value=len(neighborhood_ids),
                message=f"exactement {NEIGHBORHOOD_COUNT} quartiers sont requis",
            )
        )
    expected_slots = set(range(SLOTS_PER_NEIGHBORHOOD))
    for (neighborhood_id, orientation), indexes in groups.items():
        if indexes != expected_slots:
            issues.append(
                WorkbookValidationIssue(
                    sheet=SHEET_NEIGHBORHOODS,
                    row=1,
                    column="slot_index",
                    value=sorted(indexes),
                    message=(
                        f"le quartier {neighborhood_id!r} orienté "
                        f"{orientation.value!r} doit contenir "
                        f"les emplacements 0 à {SLOTS_PER_NEIGHBORHOOD - 1}"
                    ),
                )
            )
    expected_orientations = set(NeighborhoodOrientation)
    for neighborhood_id, available_orientations in orientations.items():
        if available_orientations != expected_orientations:
            issues.append(
                WorkbookValidationIssue(
                    sheet=SHEET_NEIGHBORHOODS,
                    row=1,
                    column="orientation",
                    value=sorted(value.value for value in available_orientations),
                    message=(
                        f"le quartier {neighborhood_id!r} doit définir "
                        "les orientations 'up' et 'down'"
                    ),
                )
            )

    for row_number, row in rows:
        facing_ids = _facing_neighborhood_ids(row)
        if len(facing_ids) > 2 or len(set(facing_ids)) != len(facing_ids):
            issues.append(
                WorkbookValidationIssue(
                    sheet=SHEET_NEIGHBORHOODS,
                    row=row_number,
                    column="facing_neighborhood_ids",
                    value=row.facing_neighborhood_ids,
                    message=(
                        "un emplacement doit faire face à 0, 1 ou 2 quartiers uniques"
                    ),
                )
            )
        for facing_id in facing_ids:
            if facing_id == row.neighborhood_id or facing_id not in neighborhood_ids:
                issues.append(
                    WorkbookValidationIssue(
                        sheet=SHEET_NEIGHBORHOODS,
                        row=row_number,
                        column="facing_neighborhood_ids",
                        value=facing_id,
                        message=(
                            "quartier faisant face inconnu ou identique à la source"
                        ),
                    )
                )


def load_workbook(path: str | Path) -> MasterData:
    """Load the master ODS workbook or raise all contextual validation errors."""
    source = Path(path)
    issues: list[WorkbookValidationIssue] = []
    if not source.is_file():
        raise WorkbookValidationError(
            [
                WorkbookValidationIssue(
                    sheet="<classeur>",
                    row=0,
                    column="<fichier>",
                    value=str(source),
                    message="fichier introuvable",
                )
            ]
        )

    try:
        frames = pd.read_excel(
            source,
            sheet_name=None,
            dtype=object,
            keep_default_na=False,
            engine="odf",
        )
    except Exception as exc:
        raise WorkbookValidationError(
            [
                WorkbookValidationIssue(
                    sheet="<classeur>",
                    row=0,
                    column="<fichier>",
                    value=str(source),
                    message=f"lecture ODS impossible: {exc}",
                )
            ]
        ) from exc

    for sheet in REQUIRED_SHEETS:
        if sheet not in frames:
            issues.append(
                WorkbookValidationIssue(
                    sheet=sheet,
                    row=1,
                    column="<feuille>",
                    value=None,
                    message="feuille obligatoire absente",
                )
            )

    settings_rows = (
        _parse_rows(
            frames[SHEET_SETTINGS],
            sheet=SHEET_SETTINGS,
            model=SettingRow,
            issues=issues,
        )
        if SHEET_SETTINGS in frames
        else []
    )
    building_rows = (
        _parse_rows(
            frames[SHEET_BUILDINGS],
            sheet=SHEET_BUILDINGS,
            model=BuildingRow,
            issues=issues,
        )
        if SHEET_BUILDINGS in frames
        else []
    )
    event_rows = (
        _parse_rows(
            frames[SHEET_EVENTS],
            sheet=SHEET_EVENTS,
            model=EventRow,
            issues=issues,
        )
        if SHEET_EVENTS in frames
        else []
    )
    objective_rows = (
        _parse_rows(
            frames[SHEET_OBJECTIVES],
            sheet=SHEET_OBJECTIVES,
            model=ObjectiveRow,
            issues=issues,
        )
        if SHEET_OBJECTIVES in frames
        else []
    )
    neighborhood_rows = (
        _parse_rows(
            frames[SHEET_NEIGHBORHOODS],
            sheet=SHEET_NEIGHBORHOODS,
            model=NeighborhoodRow,
            issues=issues,
        )
        if SHEET_NEIGHBORHOODS in frames
        else []
    )

    settings = (
        _load_settings(settings_rows, issues) if SHEET_SETTINGS in frames else None
    )
    _check_duplicate_ids(building_rows, sheet=SHEET_BUILDINGS, issues=issues)
    _check_duplicate_ids(event_rows, sheet=SHEET_EVENTS, issues=issues)
    _check_duplicate_ids(objective_rows, sheet=SHEET_OBJECTIVES, issues=issues)
    _check_building_rows(building_rows, issues)
    _check_event_rows(event_rows, issues)
    _check_neighborhoods(neighborhood_rows, issues)

    if issues or settings is None:
        raise WorkbookValidationError(issues)

    return MasterData(
        source=source.resolve(),
        settings=settings,
        buildings=tuple(_building(row) for _, row in building_rows),
        events=tuple(_event(row) for _, row in event_rows),
        objectives=tuple(_objective(row) for _, row in objective_rows),
        neighborhood_slots=tuple(
            _neighborhood_slot(row) for _, row in neighborhood_rows
        ),
    )
