"""TRAIN misc_flags property: formatter, adapter and registration."""

from __future__ import annotations

from ...property_specs import (
    BitmaskConfig,
    PropertyContext,
    PropertyResult,
    PropertySpec,
)

MISC_FLAGS_SPEC = PropertySpec(
    "misc_flags",
    "misc_flags",
    "bitmask",
    BitmaskConfig(
        flags=(
            (0x01, "TRAIN_FLAG_TILT"),
            (0x02, "TRAIN_FLAG_2CC"),
            (0x04, "TRAIN_FLAG_MU"),
            (0x08, "TRAIN_FLAG_FLIP"),
            (0x10, "TRAIN_FLAG_AUTOREFIT"),
            (0x20, "TRAIN_FLAG_CAPACITY_MULTIPLIER"),
            (0x40, "TRAIN_FLAG_NO_BREAKDOWN_SMOKE"),
            (0x80, "TRAIN_FLAG_SPRITE_STACK"),
        )
    ),
)
