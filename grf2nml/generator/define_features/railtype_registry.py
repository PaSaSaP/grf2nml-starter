"""Shared DefineRegistry reference for RAILTYPE feature definitions."""

from __future__ import annotations

from ..define_registry import REGISTRY
from ..property_specs import FeatureDefinition
from . import railtype_properties as _rp

REGISTRY.register(
  "FEAT_RAILTYPES",
  FeatureDefinition(
    feat_feature="FEAT_RAILTYPES",
    properties={
      "label": _rp.LABEL_SPEC,
      "toolbar_caption": _rp.TOOLBAR_CAPTION_SPEC,
      "menu_text": _rp.MENU_TEXT_SPEC,
      "build_window_caption": _rp.BUILD_WINDOW_CAPTION_SPEC,
      "autoreplace_text": _rp.AUTOREPLACE_TEXT_SPEC,
      "new_engine_text": _rp.NEW_ENGINE_TEXT_SPEC,
      "compatible_railtype_list": _rp.COMPATIBLE_RAILTYPE_LIST_SPEC,
      "powered_railtype_list": _rp.POWERED_RAILTYPE_LIST_SPEC,
      "railtype_flags": _rp.RAILTYPE_FLAGS_SPEC,
      "curve_speed_multiplier": _rp.CURVE_SPEED_MULTIPLIER_SPEC,
      "station_graphics": _rp.STATION_GRAPHICS_SPEC,
      "construction_cost": _rp.CONSTRUCTION_COST_SPEC,
      "speed_limit": _rp.SPEED_LIMIT_SPEC,
      "acceleration_model": _rp.ACCELERATION_MODEL_SPEC,
      "map_colour": _rp.MAP_COLOUR_SPEC,
      "introduction_date": _rp.INTRODUCTION_DATE_SPEC,
      "requires_railtype_list": _rp.REQUIRES_RAILTYPE_LIST_SPEC,
      "introduces_railtype_list": _rp.INTRODUCES_RAILTYPE_LIST_SPEC,
      "sort_order": _rp.SORT_ORDER_SPEC,
      "name": _rp.NAME_SPEC,
      "maintenance_cost": _rp.MAINTENANCE_COST_SPEC,
      "alternative_railtype_list": _rp.ALTERNATIVE_RAILTYPE_LIST_SPEC,
      "badges": _rp.BADGES_SPEC,
    },
  ),
)

RAILTYPE_REGISTRY = REGISTRY.get("FEAT_RAILTYPES")

__all__ = ["RAILTYPE_REGISTRY"]
