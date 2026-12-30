"""TRAIN reliability_decay property: registration."""

from __future__ import annotations

from ...property_specs import DirectConfig, PropertySpec

RELIABILITY_DECAY_SPEC = PropertySpec(
    "reliability_decay",
    "reliability_decay",
    "direct",
    DirectConfig(),
)
