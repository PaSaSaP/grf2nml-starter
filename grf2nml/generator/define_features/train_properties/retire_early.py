"""TRAIN retire_early property: formatter, adapter and registration.

Signed integer −128..127. Retire this many years before end of phase 2.
Negative = later.
"""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_retire_early(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode retire_early: {value!r}"
    if not 0 <= value <= 0xFF:
        return None, f"// TODO: retire_early out of range: {value!r}"
    signed = value - 256 if value > 127 else value
    return str(signed), None


def _adapt_train_retire_early(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_retire_early(value)
    return PropertyResult(value=formatted, todo=todo)


RETIRE_EARLY_SPEC = PropertySpec(
    "retire_early",
    "retire_early",
    "special",
    SpecialConfig(formatter=_adapt_train_retire_early),
)
