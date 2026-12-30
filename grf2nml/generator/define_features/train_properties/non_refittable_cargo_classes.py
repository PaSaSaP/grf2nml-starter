"""TRAIN non_refittable_cargo_classes property: formatter, adapter and registration."""

from __future__ import annotations

from ...constants import CARGO_CLASS_FLAGS
from ...property_specs import (
    BitmaskConfig,
    PropertyContext,
    PropertyResult,
    PropertySpec,
)

NON_REFINABLE_CARGO_CLASSES_SPEC = PropertySpec(
    "non_refittable_cargo_classes",
    "non_refittable_cargo_classes",
    "bitmask",
    BitmaskConfig(flags=CARGO_CLASS_FLAGS),
)
