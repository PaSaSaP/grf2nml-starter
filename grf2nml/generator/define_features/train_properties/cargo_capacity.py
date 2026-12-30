"""TRAIN cargo_capacity property: registration."""

from __future__ import annotations

from ...property_specs import DirectConfig, PropertySpec

CARGO_CAPACITY_SPEC = PropertySpec(
    "cargo_capacity",
    "cargo_capacity",
    "direct",
    DirectConfig(),
)
