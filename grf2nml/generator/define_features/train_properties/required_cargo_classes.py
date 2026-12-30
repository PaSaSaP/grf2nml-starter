"""TRAIN required_cargo_classes property: formatter, adapter and registration.

No direct NML equivalent. Filter: cargo must match all bits in this mask
to be refittable. Emitted as a TODO stub.
"""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_required_cargo_classes(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode required_cargo_classes: {value!r}"
    return None, "// TODO: required_cargo_classes (prop 0x32) has no direct NML equivalent"


def _adapt_train_required_cargo_classes(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_required_cargo_classes(value)
    return PropertyResult(value=formatted, todo=todo)


REQUIRED_CARGO_CLASSES_SPEC = PropertySpec(
    "required_cargo_classes",
    "required_cargo_classes",
    "special",
    SpecialConfig(formatter=_adapt_train_required_cargo_classes),
)
