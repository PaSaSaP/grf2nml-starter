"""TRAIN climates_available property: formatter, adapter and registration."""

from __future__ import annotations

from ...constants import CLIMATE_VALUE_TO_NML
from ...property_handlers import get_handler
from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_climates_available(value: object) -> tuple[str | None, str | None]:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 0x0F:
        return None, f"// TODO: Cannot decode climates_available: {value!r}"
    if value == 0:
        return "NO_CLIMATE", None
    climates = [
        CLIMATE_VALUE_TO_NML[i]
        for i in range(4)
        if value & (1 << i)
    ]
    return f"bitmask({', '.join(climates)})", None


def _adapt_train_climates_available(value: object, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
    formatted, todo = _format_train_climates_available(value)
    return PropertyResult(value=formatted, todo=todo)


CLIMATES_AVAILABLE_SPEC = PropertySpec(
    "climates_available",
    "climates_available",
    "special",
    SpecialConfig(formatter=_adapt_train_climates_available),
)