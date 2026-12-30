"""Facade — re-exports from split modules."""

from .define_core import (
  _define_properties,
  _format_item_header,
  _prior_declared_items,
  _prepare_define,
  _dispatch_define_feature,
  generate_define,
  generate_define_multiple,
)

from .define_utils import (
  _format_text_id_placeholder,
  _format_factor_256,
  _format_nml_text,
)

from .global_var import (
  _build_cargotable_block,
  _single_basecost_entry,
  generate_global_var,
  generate_global_var_cargo_table,
  generate_global_var_basecost_single,
  generate_global_var_basecost_multiple,
)

from .set_description import generate_set_description

from .house_define import (
  _build_house_slave_map,
  _build_house_header,
  _emit_availability_mask,
  _emit_standard_house_property,
  _emit_house_properties,
  _generate_house_define,
)

from .define_features.train_define import _generate_train_define

from .industry_define import (
  _decode_tile_acceptance,
  _format_animation_info,
  _decode_industry_cargos,
  _format_industry_text_id,
  _parse_layout_tile,
  _parse_layouts,
  _signed_byte,
  _format_industry_layouts,
  _industry_cargo_types,
  _prepare_industry_definition,
  _emit_industry_layouts,
  _emit_industry_cargo_list,
  _emit_industry_text_property,
  _emit_industry_special_flags,
  _emit_industry_random_sound,
  _emit_industry_conflicting_indtypes,
  _emit_industry_prospecting_chance,
  _emit_industry_callback_flags,
  _emit_industry_legacy_multipliers,
  _emit_industry_production_flags,
  _emit_industry_fund_cost,
  _emit_industry_default_property,
  _emit_industry_properties,
  _generate_industry_define,
)

from .cargo_define import (
  _format_cargo_id,
  _cargo_nml_label,
  _format_cargo_factor,
  _format_price_factor,
  _format_cargo_weight,
  _format_cargo_classes,
  _format_town_growth_effect,
  _format_town_production_effect,
  _find_cargo_action3,
  _prepare_cargo_sprite,
  _prepare_cargo_action3,
  _emit_cargo_sprite_property,
  _emit_cargo_label_property,
  _emit_cargo_weight,
  _emit_cargo_base_price,
  _emit_cargo_cargo_classes,
  _emit_cargo_town_effect,
  _emit_cargo_town_multiplier,
  _emit_cargo_text_property,
  _emit_cargo_numeric_property,
  _emit_cargo_default_property,
  _emit_cargo_properties,
  _build_cargo_definition,
  _generate_cargo_define,
)

from .production_callback import (
  _format_callback_amount,
  _format_callback_register_amount,
  _format_callback_register_pair,
  _format_produce_call,
  _format_callback_path,
  _format_callback_ref,
  _format_callback_linkage_todo,
  _format_callback_cargo_note,
  _format_produce_call_with_notes,
  _build_version0_pairs,
  _build_version1_pairs,
  _register_pair_v1,
  _build_version2_lines,
  generate_industry_production_callback,
)

from .defines_compute import *
