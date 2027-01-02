"""Facade for shared expression context and AST formatting helpers."""

from .expression_context import (
  action2_variable_feature,
  constant_context_for_expression,
  global_constant_name,
  variable_constant_context,
)

from .expression_format import (
  contains_assign_call,
  contains_conditional_assignment,
  direct_store_call,
  format_contextual_constant,
  format_ground_sprite,
  format_switch_expression_ast,
  original_expression_todo,
)
from .expression_utils import (
  format_store_value,
  map_cargo_token,
  map_cargo_tokens_in_expr,
  top_level_comma,
)

# Re-export shared AST and variable helpers.
from .ast_helpers import (
  ast_integer,
  decode_action2_parameter,
  find_call_end,
  format_register_address,
  known_expression_bitmask,
  literal_integer,
  matching_delimiter,
  parse_integer_literal,
  split_expression_arguments,
  split_top_level_operator,
)
from ..cargotable import (
  CargoTable,
  coerce_cargo_table,
  resolve_cargo_label,
)
from .constants import (
  ACTION2_FEATURE_PARENTS,
  CALLBACK_VARIABLE_CONSTANT_CONTEXTS,
  CONSTANT_CONTEXT_PREFERENCES,
  CONSTANT_CONTEXT_PREFIXES,
  INDUSTRY_VARIABLE_ALIASES,
  VARIABLE_CONSTANT_CONTEXTS,
)
from .global_variables import resolve_global_var
from .loader import (
  ACTION2_VARIABLE_TABLES,
  GLOBAL_CONSTANT_NUMBERS,
  GLOBAL_CONSTANT_NUMERIC_NAMES,
  VA2_VARIABLE_TABLES,
)
from .variables import (
  format_va2_variable_names,
  format_var_expression,
  format_var_inner,
  variable_name_map_between_features,
)
