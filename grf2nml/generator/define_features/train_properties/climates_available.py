"""TRAIN climates_available property: formatter, adapter and registration."""

from __future__ import annotations

from ...constants import CLIMATE_VALUE_TO_NML
from ...property_specs import (
    BitmaskConfig,
    PropertyContext,
    PropertyResult,
    PropertySpec,
)

CLIMATES_AVAILABLE_SPEC = PropertySpec(
    "climates_available",
    "climates_available",
    "bitmask",
    BitmaskConfig(
        flags=tuple(
            (1 << i, CLIMATE_VALUE_TO_NML[i]) for i in range(4)
        )
    ),
)
