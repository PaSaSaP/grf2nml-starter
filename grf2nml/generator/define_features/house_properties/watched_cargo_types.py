"""HOUSE watched_cargo_types property: formatter, adapter and registration."""

from __future__ import annotations

from typing import Mapping

from ...cargo_define import _format_cargo_id
from ....cargotable import CargoTable
from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_house_watched_cargo_types(
    value: object,
    table: CargoTable | Mapping[int, str] | None,
    missing: list[int],
) -> tuple[str | None, str | None]:
    if isinstance(value, bytes):
        if not value:
            ids: list[object] = []
        else:
            length = value[0]
            ids = list(value[1:1 + length])
            if len(ids) != length or len(value) != 1 + length:
                return None, "// TODO: watched_cargo_types length mismatch"
    elif isinstance(value, (list, tuple)):
        ids = list(value)
    else:
        return None, f"// TODO: Cannot decode watched_cargo_types: {value!r}"
    labels = []
    for cargo_id in ids:
        if isinstance(cargo_id, bool) or not isinstance(cargo_id, (int, str)):
            return None, f"// TODO: Cannot decode watched_cargo_types entry: {cargo_id!r}"
        if isinstance(cargo_id, int) and not 0 <= cargo_id <= 0xFF:
            return None, f"// TODO: watched_cargo_types cargo out of range: 0x{cargo_id:04X}"
        fallback = (
            f"CARGO_0x{cargo_id:02X}"
            if isinstance(cargo_id, int)
            else "CARGO_0x00"
        )
        labels.append(
            _format_cargo_id(
                cargo_id,
                table,
                quoted=False,
                fallback=fallback,
                missing=missing,
            )
        )
    return "[" + ", ".join(labels) + "]", None


def _adapt_house_watched_cargo_types(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    if value is None:
        return PropertyResult(value=None, todo=None)
    formatted, todo = _format_house_watched_cargo_types(
        value, context.cargo_table, context.missing
    )
    return PropertyResult(value=formatted, todo=todo)


WATCHED_CARGO_TYPES_SPEC = PropertySpec(
    "watched_cargo_types",
    "watched_cargo_types",
    "special",
    SpecialConfig(formatter=_adapt_house_watched_cargo_types),
)
