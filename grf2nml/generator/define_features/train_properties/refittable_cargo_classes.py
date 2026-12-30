"""TRAIN refittable_cargo_classes property: formatter, adapter and registration."""

from __future__ import annotations

from ...constants import CARGO_CLASS_FLAGS
from ...property_specs import (
    BitmaskConfig,
    PropertyContext,
    PropertyResult,
    PropertySpec,
)

REFITTABLE_CARGO_CLASSES_SPEC = PropertySpec(
    "refittable_cargo_classes",
    "refittable_cargo_classes",
    "bitmask",
    BitmaskConfig(flags=CARGO_CLASS_FLAGS),
)
