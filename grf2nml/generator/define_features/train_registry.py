"""Shared DefineRegistry reference for TRAIN feature definitions."""

from __future__ import annotations

from ..define_registry import REGISTRY
from ..property_specs import FeatureDefinition
from . import train_properties as _tp

try:

    REGISTRY.register(
        "FEAT_TRAINS",
        FeatureDefinition(
            feature="FEAT_TRAINS",
            properties={
                # Direct integer properties.
                "reliability_decay": _tp.RELIABILITY_DECAY_SPEC,
                "vehicle_life": _tp.VEHICLE_LIFE_SPEC,
                "loading_speed": _tp.LOADING_SPEED_SPEC,
                "cost_factor": _tp.COST_FACTOR_SPEC,
                "ai_engine_rank": _tp.AI_ENGINE_RANK_SPEC,
                "cargo_capacity": _tp.CARGO_CAPACITY_SPEC,
                "refit_cost": _tp.REFIT_COST_SPEC,
                "cargo_age_period": _tp.CARGO_AGE_PERIOD_SPEC,
                "variant_group": _tp.VARIANT_GROUP_SPEC,
                "bitmask_vehicle_info": _tp.BITMASK_VEHICLE_INFO_SPEC,
                "dual_headed": _tp.DUAL_HEADED_SPEC,
                # Special formatted properties.
                "model_life": _tp.MODEL_LIFE_SPEC,
                "sprite_id": _tp.SPRITE_ID_SPEC,
                "ai_special_flag": _tp.AI_SPECIAL_FLAG_SPEC,
                "engine_class": _tp.ENGINE_CLASS_SPEC,
                "introduction_date": _tp.INTRODUCTION_DATE_SPEC,
                "speed": _tp.SPEED_SPEC,
                "power": _tp.POWER_SPEC,
                "running_cost_base": _tp.RUNNING_COST_BASE_SPEC,
                "default_cargo_type": _tp.DEFAULT_CARGO_TYPE_SPEC,
                "weight": _tp.WEIGHT_SPEC,
                "track_type": _tp.TRACK_TYPE_SPEC,
                "callback_flags": _tp.CALLBACK_FLAGS_SPEC,
                "tractive_effort_coefficient": _tp.TRACTIVE_EFFORT_COEFFICIENT_SPEC,
                "air_drag_coefficient": _tp.AIR_DRAG_COEFFICIENT_SPEC,
                "length": _tp.LENGTH_SPEC,
                "visual_effect_and_powered": _tp.VISUAL_EFFECT_AND_POWERED_SPEC,
                "extra_weight_per_wagon": _tp.EXTRA_WEIGHT_PER_WAGON_SPEC,
                "retire_early": _tp.RETIRE_EARLY_SPEC,
                "cargo_allow_refit": _tp.CARGO_ALLOW_REFIT_SPEC,
                "cargo_disallow_refit": _tp.CARGO_DISALLOW_REFIT_SPEC,
                "curve_speed_mod": _tp.CURVE_SPEED_MOD_SPEC,
                "badges": _tp.BADGES_SPEC,
                "refittable_cargo_types": _tp.REFITTABLE_CARGO_TYPES_SPEC,
                "required_cargo_classes": _tp.REQUIRED_CARGO_CLASSES_SPEC,
                "sort_purchase_list": _tp.SORT_PURCHASE_LIST_SPEC,
                # Bitmask properties.
                "climates_available": _tp.CLIMATES_AVAILABLE_SPEC,
                "misc_flags": _tp.MISC_FLAGS_SPEC,
                "extra_flags": _tp.EXTRA_FLAGS_SPEC,
                "refittable_cargo_classes": _tp.REFITTABLE_CARGO_CLASSES_SPEC,
                "non_refittable_cargo_classes": _tp.NON_REFINABLE_CARGO_CLASSES_SPEC,
                # Multi-source properties handled by the group builder.
                "track_type_list": _tp.TRACK_TYPE_LIST_SPEC,
            },
        ),
    )
    TRAIN_REGISTRY = REGISTRY.get("FEAT_TRAINS")
except Exception:  # pragma: no cover
    pass

__all__ = ["TRAIN_REGISTRY"]
