"""Shared DefineRegistry reference for HOUSE feature definitions."""

from ..define_registry import REGISTRY
from ..property_specs import DirectConfig, FeatureDefinition, PropertySpec, SpecialConfig
from ..define_features.house_adapters import (
    _adapt_house_extra_flags,
)
from .house_properties.availability_mask import AVAILABILITY_MASK_SPEC
from .house_properties.random_colours import RANDOM_COLOURS_SPEC
from .house_properties.animation_frames import ANIMATION_FRAMES_SPEC
from .house_properties.probability import PROBABILITY_SPEC
from .house_properties.text_id import TEXT_ID_SPEC
from .house_properties.watched_cargo_types import WATCHED_CARGO_TYPES_SPEC
from .house_properties.years import YEARS_AVAILABLE_SPEC
from .house_properties.accepted_cargos import ACCEPTED_CARGO_SPEC
from .house_properties.callback_flags import CALLBACK_FLAGS_SPEC
from .house_properties.building_flags import BUILDING_FLAGS_SPEC

try:

    REGISTRY.register(
        "FEAT_HOUSES",
        FeatureDefinition(
            feature="FEAT_HOUSES",
            properties={
                "accepted_cargos": ACCEPTED_CARGO_SPEC,
                "random_colours": RANDOM_COLOURS_SPEC,
                "animation_info": ANIMATION_FRAMES_SPEC,
                "probability": PROBABILITY_SPEC,
                "name": TEXT_ID_SPEC,
                "availability_mask": AVAILABILITY_MASK_SPEC,
                "extra_flags": PropertySpec(
                    "extra_flags", "extra_flags", "special",
                    SpecialConfig(formatter=_adapt_house_extra_flags),
                ),
                "building_flags": BUILDING_FLAGS_SPEC,
                "callback_flags": CALLBACK_FLAGS_SPEC,
                "years_available": YEARS_AVAILABLE_SPEC,
                "watched_cargo_types": WATCHED_CARGO_TYPES_SPEC,
                "substitute": PropertySpec("substitute", "substitute", "direct", DirectConfig()),
                "population": PropertySpec("population", "population", "direct", DirectConfig()),
                "mail_multiplier": PropertySpec("mail_mult", "mail_multiplier", "direct", DirectConfig()),
                "local_authority_impact": PropertySpec("authority_impact", "local_authority_impact", "direct", DirectConfig()),
                "removal_cost_multiplier": PropertySpec("removal_cost_mult", "removal_cost_multiplier", "direct", DirectConfig()),
                "direct": PropertySpec("override", "override", "direct", DirectConfig()),
                "refresh_multiplier": PropertySpec("refresh_multiplier", "refresh_multiplier", "direct", DirectConfig()),
                "animation_speed": PropertySpec("animation_speed", "animation_speed", "direct", DirectConfig()),
                "building_class": PropertySpec("building_class", "building_class", "direct", DirectConfig()),
                "minimum_lifetime": PropertySpec("min_life", "minimum_lifetime", "direct", DirectConfig()),
            },
        ),
    )
    HOUSE_REGISTRY = REGISTRY.get("FEAT_HOUSES")
except Exception:  # pragma: no cover
    pass

__all__ = ["HOUSE_REGISTRY"]
