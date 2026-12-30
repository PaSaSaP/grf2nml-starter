"""TRAIN running_cost_base property: formatter, adapter and registration.

Named constants: RUNNING_COST_STEAM (0x4C30), RUNNING_COST_DIESEL (0x4C36),
RUNNING_COST_ELECTRIC (0x4C3C), RUNNING_COST_ROADVEH (0x4C42),
RUNNING_COST_NONE (0).
"""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)

_RUNNING_COST_MAP = {
    0x4C30: "RUNNING_COST_STEAM",
    0x4C36: "RUNNING_COST_DIESEL",
    0x4C3C: "RUNNING_COST_ELECTRIC",
    0x4C42: "RUNNING_COST_ROADVEH",
    0: "RUNNING_COST_NONE",
}


def _format_train_running_cost_base(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode running_cost_base: {value!r}"
    if value in _RUNNING_COST_MAP:
        return _RUNNING_COST_MAP[value], None
    return None, f"// TODO: Unknown running_cost_base pointer: 0x{value:X}"


def _adapt_train_running_cost_base(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_running_cost_base(value)
    return PropertyResult(value=formatted, todo=todo)


RUNNING_COST_BASE_SPEC = PropertySpec(
    "running_cost_base",
    "running_cost_base",
    "special",
    SpecialConfig(formatter=_adapt_train_running_cost_base),
)
