"""TRAIN climates_available property: formatter, adapter and registration."""

from __future__ import annotations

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
        flags=(
            (0x01, "CLIMATE_TEMPERATE"),
            (0x02, "CLIMATE_ARCTIC"),
            (0x04, "CLIMATE_TROPICAL"),
            (0x08, "CLIMATE_TOYLAND"),
        )
    ),
)
