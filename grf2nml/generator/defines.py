"""Facade — re-exports from split modules."""

from .define_core import (
  define_properties,
  format_item_header,
  prior_declared_items,
  prepare_define,
  dispatch_define_feature,
  generate_define,
  generate_define_multiple,
)

from .define_utils import (
  format_text_id_placeholder,
  format_factor_256,
  format_nml_text,
)

from .global_var import (
  build_cargotable_block,
  single_basecost_entry,
  generate_global_var,
  generate_global_var_cargo_table,
  generate_global_var_basecost_single,
  generate_global_var_basecost_multiple,
)

from .set_description import generate_set_description

from .house_define import (
  build_house_slave_map,
  build_house_header,
  emit_availability_mask,
  emit_standard_house_property,
  emit_house_properties,
  generate_house_define,
)

from .define_features.train_define import generate_train_define

from .industry_define import (
  decode_tile_acceptance,
  format_animation_info,
  decode_industry_cargos,
  format_industry_text_id,
  parse_layout_tile,
  parse_layouts,
  signed_byte,
  format_industry_layouts,
  industry_cargo_types,
  prepare_industry_definition,
  emit_industry_layouts,
  emit_industry_cargo_list,
  emit_industry_text_property,
  emit_industry_special_flags,
  emit_industry_random_sound,
  emit_industry_conflicting_indtypes,
  emit_industry_prospecting_chance,
  emit_industry_callback_flags,
  emit_industry_legacy_multipliers,
  emit_industry_production_flags,
  emit_industry_fund_cost,
  emit_industry_default_property,
  emit_industry_properties,
  generate_industry_define,
)

from .cargo_define import (
  format_cargo_id,
  cargo_nml_label,
  format_cargo_factor,
  format_price_factor,
  format_cargo_weight,
  format_cargo_classes,
  format_town_growth_effect,
  format_town_production_effect,
  find_cargo_action3,
  prepare_cargo_sprite,
  prepare_cargo_action3,
  emit_cargo_sprite_property,
  emit_cargo_label_property,
  emit_cargo_weight,
  emit_cargo_base_price,
  emit_cargo_cargo_classes,
  emit_cargo_town_effect,
  emit_cargo_town_multiplier,
  emit_cargo_text_property,
  emit_cargo_numeric_property,
  emit_cargo_default_property,
  emit_cargo_properties,
  build_cargo_definition,
  generate_cargo_define,
)

from .production_callback import (
  format_callback_amount,
  format_callback_register_amount,
  format_callback_register_pair,
  format_produce_call,
  format_callback_path,
  format_callback_ref,
  format_callback_linkage_todo,
  format_callback_cargo_note,
  format_produce_call_with_notes,
  build_version0_pairs,
  build_version1_pairs,
  register_pair_v1,
  build_version2_lines,
  generate_industry_production_callback,
)

from .defines_compute import *
