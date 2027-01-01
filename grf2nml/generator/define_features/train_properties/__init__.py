"""TRAIN train_properties package (full exports)."""

from __future__ import annotations

from .ai_engine_rank import AI_ENGINE_RANK_SPEC
from .ai_special_flag import AI_SPECIAL_FLAG_SPEC
from .air_drag_coefficient import AIR_DRAG_COEFFICIENT_SPEC
from .badges import BADGES_SPEC
from .bitmask_vehicle_info import BITMASK_VEHICLE_INFO_SPEC
from .callback_flags import CALLBACK_FLAGS_SPEC
from .create_effect import CREATE_EFFECT_SPEC
from .cargo_allow_refit import CARGO_ALLOW_REFIT_SPEC
from .cargo_age_period import CARGO_AGE_PERIOD_SPEC
from .cargo_capacity import CARGO_CAPACITY_SPEC
from .cargo_disallow_refit import CARGO_DISALLOW_REFIT_SPEC
from .climates_available import CLIMATES_AVAILABLE_SPEC
from .cost_factor import COST_FACTOR_SPEC
from .curve_speed_mod import CURVE_SPEED_MOD_SPEC
from .default_cargo_type import DEFAULT_CARGO_TYPE_SPEC
from .dual_headed import DUAL_HEADED_SPEC
from .engine_class import ENGINE_CLASS_SPEC
from .extra_flags import EXTRA_FLAGS_SPEC
from .extra_power_per_wagon import EXTRA_POWER_PER_WAGON_SPEC
from .extra_weight_per_wagon import EXTRA_WEIGHT_PER_WAGON_SPEC
from .introduction_date import INTRODUCTION_DATE_SPEC
from .length import LENGTH_SPEC
from .loading_speed import LOADING_SPEED_SPEC
from .misc_flags import MISC_FLAGS_SPEC
from .model_life import MODEL_LIFE_SPEC
from .non_refittable_cargo_classes import NON_REFINABLE_CARGO_CLASSES_SPEC
from .refit_cost import REFIT_COST_SPEC
from .refittable_cargo_classes import REFITTABLE_CARGO_CLASSES_SPEC
from .refittable_cargo_types import REFITTABLE_CARGO_TYPES_SPEC
from .required_cargo_classes import REQUIRED_CARGO_CLASSES_SPEC
from .power import POWER_SPEC
from .retire_early import RETIRE_EARLY_SPEC
from .reliability_decay import RELIABILITY_DECAY_SPEC
from .running_cost_base import RUNNING_COST_BASE_SPEC
from .sort_purchase_list import SORT_PURCHASE_LIST_SPEC
from .speed import SPEED_SPEC
from .sprite_id import SPRITE_ID_SPEC
from .tractive_effort_coefficient import TRACTIVE_EFFORT_COEFFICIENT_SPEC
from .track_type import TRACK_TYPE_LIST_SPEC, TRACK_TYPE_SPEC
from .vehicle_life import VEHICLE_LIFE_SPEC
from .variant_group import VARIANT_GROUP_SPEC
from .visual_effect_and_powered import (
  EFFECT_SPAWN_MODEL_AND_POWERED_SPEC,
  VISUAL_EFFECT_AND_POWERED_SPEC,
)
from .weight import WEIGHT_SPEC

__all__ = [
  "AIR_DRAG_COEFFICIENT_SPEC",
  "AI_ENGINE_RANK_SPEC",
  "AI_SPECIAL_FLAG_SPEC",
  "BADGES_SPEC",
  "BITMASK_VEHICLE_INFO_SPEC",
  "CALLBACK_FLAGS_SPEC",
  "CARGO_AGE_PERIOD_SPEC",
  "CARGO_ALLOW_REFIT_SPEC",
  "CARGO_CAPACITY_SPEC",
  "CARGO_DISALLOW_REFIT_SPEC",
  "CLIMATES_AVAILABLE_SPEC",
  "COST_FACTOR_SPEC",
  "CREATE_EFFECT_SPEC",
  "CURVE_SPEED_MOD_SPEC",
  "DEFAULT_CARGO_TYPE_SPEC",
  "DUAL_HEADED_SPEC",
  "EFFECT_SPAWN_MODEL_AND_POWERED_SPEC",
  "ENGINE_CLASS_SPEC",
  "EXTRA_FLAGS_SPEC",
  "EXTRA_POWER_PER_WAGON_SPEC",
  "EXTRA_WEIGHT_PER_WAGON_SPEC",
  "INTRODUCTION_DATE_SPEC",
  "LENGTH_SPEC",
  "LOADING_SPEED_SPEC",
  "MISC_FLAGS_SPEC",
  "MODEL_LIFE_SPEC",
  "NON_REFINABLE_CARGO_CLASSES_SPEC",
  "POWER_SPEC",
  "REFITTABLE_CARGO_CLASSES_SPEC",
  "REFITTABLE_CARGO_TYPES_SPEC",
  "REFIT_COST_SPEC",
  "RELIABILITY_DECAY_SPEC",
  "REQUIRED_CARGO_CLASSES_SPEC",
  "RETIRE_EARLY_SPEC",
  "RUNNING_COST_BASE_SPEC",
  "SORT_PURCHASE_LIST_SPEC",
  "SPEED_SPEC",
  "SPRITE_ID_SPEC",
  "TRACK_TYPE_LIST_SPEC",
  "TRACK_TYPE_SPEC",
  "TRACTIVE_EFFORT_COEFFICIENT_SPEC",
  "VARIANT_GROUP_SPEC",
  "VEHICLE_LIFE_SPEC",
  "VISUAL_EFFECT_AND_POWERED_SPEC",
  "WEIGHT_SPEC",
]
