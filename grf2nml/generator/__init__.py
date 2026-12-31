"""Pakiet generatora NML — reexportuje wszystkie nazwy z modułów wewnętrznych."""

from ..cargotable import (
  CargoTable,
  CargoTableError,
  load_cargotable,
  parse_cargotable,
  resolve_cargo_label,
)
from .action3 import (
  collect_switch_callback_contexts,
  collect_switch_callback_names,
  collect_switch_naming_diagnostics,
  collect_object_callback_names,
  build_object_new_names,
  generate_action3,
)
from .action79 import (
  build_label_sprite_map,
  build_sprite_index,
  generate_if_action,
  generate_label_action,
  sorted_sprite_numbers,
)
from .callback_results import (
  CALLBACK_RESULT_CODES,
  apply_callback_return_codes,
  callback_return_constant,
)
from .ast_helpers import (
  ast_integer,
  decode_action2_parameter,
  expression_value,
  find_call_end,
  format_register_address,
  integer_expression,
  literal_integer,
  matching_delimiter,
  parse_integer_literal,
  parse_packed_tile_offset,
  signed_byte,
  split_expression_arguments,
  split_top_level_operator,
  known_expression_bitmask,
)
from .bitmask import format_bitmask, decode_random_sounds
from .comments import (
  comment_text,
  normalize_feature_name,
  mark_generator_comments,
  generate_comment,
  generate_stub,
)
from .constants import (
  ACTION3_FEATURE_NAMES,
  BITMASK_PROPERTIES,
  CARGO_ACCEPTANCE_PROPERTIES,
  CONSTANT_CONTEXT_PREFIXES,
  CONSTANT_CONTEXT_PREFERENCES,
  DEFINE_PROPERTY_MAP,
  FEATURE_NAMES,
  GLOBAL_SPRITE_NAMES,
  INDUSTRY_CALLBACK_FLAGS,
  INDUSTRY_EXTRA_CALLBACK_FLAGS,
  INDUSTRY_PROPERTY_MAP,
  INDUSTRY_SPECIAL_FLAGS,
  INDUSTRY_TEXT_PROPERTIES,
  INDUSTRY_TILE_ANIMATION_TRIGGERS,
  INDUSTRY_TILE_CALLBACK_FLAGS,
  INDUSTRY_TILE_SPECIAL_FLAGS,
  INDUSTRY_VARIABLE_ALIASES,
  LAND_SHAPE_FLAGS,
  SOURCE_ZOOM_LEVELS,
  SPRITE_PALETTE_NAMES,
  STUB_KINDS,
  VARIABLE_CONSTANT_CONTEXTS,
  CALLBACK_VARIABLE_CONSTANT_CONTEXTS,
)
from .core import generate_node
from .defines import (
  generate_define,
  generate_set_description,
  generate_industry_production_callback,
  format_item_header,
  generate_industry_define,
  define_properties,
  decode_tile_acceptance,
  format_animation_info,
  decode_industry_cargos,
  format_industry_text_id,
  parse_layout_tile,
  parse_layouts,
  format_industry_layouts,
  cargo_nml_label,
  format_factor_256,
  industry_cargo_types,
  prior_declared_items,
)
from .error_messages import generate_error_message
from .expressions import (
  variable_constant_context,
  global_constant_name,
  format_contextual_constant,
  constant_context_for_expression,
  format_expression_constants,
  split_switch_statements,
  format_switch_expression,
  simplify_nml_expression,
  format_pseudo_operator,
  format_named_action2_calls,
)
from .loader import (
  load_global_constants,
  load_action2_variable_tables,
  load_va2_variable_tables,
  load_action3_callback_names,
  ACTION2_VARIABLE_TABLES,
  VA2_VARIABLE_TABLES,
  ACTION3_CALLBACK_NAMES,
  ACTION3_CALLBACK_CONFLICTS,
  CALLBACK_RESOLVER,
  INDUSTRY_CALLBACK_NAMES,
  GLOBAL_CONSTANT_NUMBERS,
  GLOBAL_CONSTANT_NUMERIC_NAMES,
)
from ..parser import Node, NodeArguments, get_positional, parse_file, ParseError
from .random_switches import generate_random_switch
from .sprites import (
  generate_action1,
  generate_generic_sprite_layout,
  generate_replace_old_sprites,
  generate_sprite_layout,
  FileSpriteInfo,
)
from .switches import (
  generate_switch,
  switch_return_value,
  switch_range_key,
  switch_range_bounds,
  range_key_contains,
  targets_equal,
  parse_comparison_call,
  optimize_comparison_switch,
  rewrite_industry_var_64_switch,
  is_raw_transported_pct_expression,
  scale_raw_pct_value,
  format_scaled_pct_key,
  format_range_bounds,
)
from .variables import (
  entry_range,
  entry_transform,
  range_candidates,
  preferred_range_candidate,
  variable_basis_comment,
  raw_var_expression,
  persistent_storage_read,
  register_storage_read,
  grf_parameter_read,
  va2_variable_expression,
  format_va2_variable_names,
  format_var_expression,
  format_var_inner,
  parse_var_spec,
)
from .variable_sizes import (
  SizeOverrideError,
  SizeOverrideSet,
  build_action2_tables,
  build_variable_index,
  known_variable_names,
  load_size_overrides,
  parse_size_overrides,
  resolve_size_override_set,
)
