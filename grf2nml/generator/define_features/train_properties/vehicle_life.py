"""TRAIN vehicle_life property: registration."""

from __future__ import annotations

from ...property_specs import DirectConfig, PropertySpec

VEHICLE_LIFE_SPEC = PropertySpec(
    "vehicle_life",
    "vehicle_life",
    "direct",
    DirectConfig(),
)
