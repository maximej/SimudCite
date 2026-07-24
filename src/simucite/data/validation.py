"""Context-rich workbook validation errors."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class WorkbookValidationIssue:
    """One invalid workbook value."""

    sheet: str
    row: int
    column: str
    value: object
    message: str

    def __str__(self) -> str:
        return (
            f"feuille={self.sheet!r}, ligne={self.row}, "
            f"colonne={self.column!r}, valeur={self.value!r}: {self.message}"
        )


class WorkbookValidationError(ValueError):
    """Raised after collecting all detectable workbook issues."""

    def __init__(self, issues: list[WorkbookValidationIssue]) -> None:
        self.issues = tuple(issues)
        details = "\n".join(f"- {issue}" for issue in self.issues)
        super().__init__(
            f"Le classeur contient {len(self.issues)} erreur(s) :\n{details}"
        )
