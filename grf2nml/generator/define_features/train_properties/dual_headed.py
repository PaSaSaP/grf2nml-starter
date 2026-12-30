"""TRAIN dual_headed property: registration."""

from __future__ import annotations

from ...property_specs import DirectConfig, PropertySpec

DUAL_HEADED_SPEC = PropertySpec(
    "dual_headed",
    "dual_headed",
    "direct",
    DirectConfig(),
)
