"""TRAIN extra_flags property: formatter, adapter and registration."""

from __future__ import annotations

from ...property_specs import (
    BitmaskConfig,
    PropertyContext,
    PropertyResult,
    PropertySpec,
)

EXTRA_FLAGS_SPEC = PropertySpec(
    "extra_flags",
    "extra_flags",
    "bitmask",
    BitmaskConfig(
        flags=(
            (0x01, "VEHICLE_FLAG_DISABLE_NEW_VEHICLE_MESSAGE"),
            (0x02, "VEHICLE_FLAG_DISABLE_EXCLUSIVE_PREVIEW"),
            (0x04, "VEHICLE_FLAG_SYNC_VARIANT_EXCLUSIVE_PREVIEW"),
            (0x08, "VEHICLE_FLAG_SYNC_VARIANT_RELIABILITY"),
            (0x10, "VEHICLE_FLAG_TRAIN_HAS_CAB"),
        )
    ),
)
