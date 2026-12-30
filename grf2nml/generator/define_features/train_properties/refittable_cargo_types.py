"""TRAIN refittable_cargo_types property: formatter, adapter and registration.

Deprecated by properties 0x2C/0x2D. NML prefers cargo_allow_refit /
cargo_disallow_refit. Emitted as a deprecated stub when present.
"""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_refittable_cargo_types(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode refittable_cargo_types: {value!r}"
    return None, "// TODO: refittable_cargo_types (prop 0x1D) is deprecated; use cargo_allow_refit / cargo_disallow_refit"


def _adapt_train_refittable_cargo_types(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_refittable_cargo_types(value)
    return PropertyResult(value=formatted, todo=todo)


REFITTABLE_CARGO_TYPES_SPEC = PropertySpec(
    "refittable_cargo_types",
    "refittable_cargo_types",
    "special",
    SpecialConfig(formatter=_adapt_train_refittable_cargo_types),
)
