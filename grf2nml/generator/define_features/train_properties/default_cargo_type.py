"""TRAIN default_cargo_type property: formatter, adapter and registration.

Cargo label from the cargo translation table, or DEFAULT_CARGO_FIRST_REFITTABLE.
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


def _format_train_default_cargo_type(
    value: object, cargo_table: "CargoTable | None"
) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode default_cargo_type: {value!r}"
    if value == 0xFF:
        return "DEFAULT_CARGO_FIRST_REFITTABLE", None
    if cargo_table is not None:
        label = cargo_table.lookup(value)
        if label is not None:
            return label, None
    return str(value), f"// TODO: default_cargo_type cargo index {value} not in cargotable"


def _adapt_train_default_cargo_type(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_default_cargo_type(value, context.cargo_table)
    return PropertyResult(value=formatted, todo=todo)


DEFAULT_CARGO_TYPE_SPEC = PropertySpec(
    "default_cargo_type",
    "default_cargo_type",
    "special",
    SpecialConfig(formatter=_adapt_train_default_cargo_type),
)
