"""TRAIN cargo_disallow_refit property: formatter, adapter and registration.

Array of cargo labels from the cargo translation table.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)

if TYPE_CHECKING:
    from ....cargotable import CargoTable


def _format_train_cargo_disallow_refit(
    value: object, cargo_table: "CargoTable | None"
) -> tuple[str | None, str | None]:
    if not isinstance(value, (list, tuple)):
        return None, f"// TODO: cargo_disallow_refit must be a list: {value!r}"
    labels: list[str] = []
    for entry in value:
        if isinstance(entry, int) and not isinstance(entry, bool):
            if cargo_table is not None:
                label = cargo_table.lookup(entry)
                labels.append(label if label is not None else str(entry))
            else:
                labels.append(str(entry))
        elif isinstance(entry, str):
            labels.append(entry)
        else:
            return None, f"// TODO: Invalid cargo_disallow_refit entry: {entry!r}"
    return f"[{', '.join(labels)}]", None


def _adapt_train_cargo_disallow_refit(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_cargo_disallow_refit(value, context.cargo_table)
    return PropertyResult(value=formatted, todo=todo)


CARGO_DISALLOW_REFIT_SPEC = PropertySpec(
    "cargo_disallow_refit",
    "cargo_disallow_refit",
    "special",
    SpecialConfig(formatter=_adapt_train_cargo_disallow_refit),
)
