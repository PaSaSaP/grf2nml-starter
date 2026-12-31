"""Przetwarzanie wyrażeń przełączników (switch) na składnię NML.

Fasada re-eksportująca symbole z modułów expression_context,
expression_format oraz expression_stores. Zachowuje dotychczasowe
ścieżki importu (from .expressions import ...).
"""

from .expression_context import (
  action2_variable_feature,
  constant_context_for_expression,
  global_constant_name,
  variable_constant_context,
)

from .expression_format import (
  contains_assign_call,
  contains_conditional_assignment,
  contains_store_or_assignment,
  direct_store_call,
  escape_python_keywords,
  extract_nested_register_assignments_ast,
  extract_nested_stores,
  extract_var_placeholders,
  find_assignment_boundary,
  flatten_store_sequences,
  format_contextual_constant,
  format_expression_constants,
  format_ground_sprite,
  format_load_addresses,
  format_named_action2_calls,
  format_pseudo_operator,
  format_switch_expression,
  format_switch_store_condition,
  format_store_value,
  is_direct_store_condition,
  is_single_temp_perm_assignment,
  is_store_condition,
  is_store_sequence,
  map_cargo_token,
  map_cargo_tokens_in_expr,
  normalize_temp_perm_addresses,
  normalize_var_bracket_expression,
  normalize_var_bracket_expression_3,
  original_expression_todo,
  prepare_expression,
  replace_address_token,
  rewrite_temp_perm_address,
  split_and_build_stores,
  split_switch_statements,
  simplify_nml_expression,
  top_level_comma,
  transform_assignments_to_calls,
  unescape_python_keywords,
  unparse_preserving_hex,
  finalize_expression,
)

from .expression_stores import (
  _CARGO_TOKEN_RE,
  _FORMAT_EXPRESSION_CONSTANTS_CACHE,
  _GLOBAL_CONSTANT_NAMES_BY_VALUE,
  _GROUND_SPRITE_FAMILIES,
  _LOAD_ADDRESS_CALL_RE,
  _NUMBER_ADDRESS_RE,
  _PYTHON_KEYWORD_ARG_RE,
  _SLOPE_OFFSET_TO_NAME,
  _STEEP_SLOPES,
  _TEMP_PERM_CALL_RE,
  _VAR_BRACKET_INDEX_RE,
  _VARIABLE_TABLE_INDEX,
)

# Re-export names imported into the original expressions.py from other modules,
# preserving backward-compatible import paths (from .expressions import ...).
from .ast_helpers import (  # noqa: E402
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
from ..cargotable import (  # noqa: E402
  CargoTable,
  coerce_cargo_table,
  resolve_cargo_label,
)
from .constants import (  # noqa: E402
  ACTION2_FEATURE_PARENTS,
  CALLBACK_VARIABLE_CONSTANT_CONTEXTS,
  CONSTANT_CONTEXT_PREFERENCES,
  CONSTANT_CONTEXT_PREFIXES,
  INDUSTRY_VARIABLE_ALIASES,
  VARIABLE_CONSTANT_CONTEXTS,
)
from .global_variables import resolve_global_var  # noqa: E402
from .loader import (  # noqa: E402
  ACTION2_VARIABLE_TABLES,
  GLOBAL_CONSTANT_NUMBERS,
  GLOBAL_CONSTANT_NUMERIC_NAMES,
  VA2_VARIABLE_TABLES,
)
from .variables import (  # noqa: E402
  format_va2_variable_names,
  format_var_expression,
  format_var_inner,
  variable_name_map_between_features,
)
