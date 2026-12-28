"""Przetwarzanie wyrażeń przełączników (switch) na składnię NML.

Fasada re-eksportująca symbole z modułów expression_context,
expression_format oraz expression_stores. Zachowuje dotychczasowe
ścieżki importu (from .expressions import ...).
"""

from .expression_context import (
    _action2_variable_feature,
    _constant_context_for_expression,
    _global_constant_name,
    _variable_constant_context,
)

from .expression_format import (
    _contains_assign_call,
    _contains_conditional_assignment,
    _contains_store_or_assignment,
    _direct_store_call,
    _escape_python_keywords,
    _extract_nested_register_assignments_ast,
    _extract_nested_stores,
    _extract_var_placeholders,
    _find_assignment_boundary,
    _flatten_store_sequences,
    _format_contextual_constant,
    _format_expression_constants,
    _format_ground_sprite,
    _format_load_addresses,
    _format_named_action2_calls,
    _format_pseudo_operator,
    _format_switch_expression,
    _format_switch_store_condition,
    _format_store_value,
    _is_direct_store_condition,
    _is_single_temp_perm_assignment,
    _is_store_condition,
    _is_store_sequence,
    _map_cargo_token,
    _map_cargo_tokens_in_expr,
    _normalize_temp_perm_addresses,
    _normalize_var_bracket_expression,
    _normalize_var_bracket_expression_3,
    _original_expression_todo,
    _prepare_expression,
    _replace_address_token,
    _rewrite_temp_perm_address,
    _split_and_build_stores,
    _split_switch_statements,
    _simplify_nml_expression,
    _top_level_comma,
    _transform_assignments_to_calls,
    _unescape_python_keywords,
    _unparse_preserving_hex,
    _finalize_expression,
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
    _ast_integer,
    _decode_action2_parameter,
    _find_call_end,
    _format_register_address,
    _known_expression_bitmask,
    _literal_integer,
    _matching_delimiter,
    _parse_integer_literal,
    _split_expression_arguments,
    _split_top_level_operator,
)
from ..cargotable import (  # noqa: E402
    CargoTable,
    _coerce_cargo_table,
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
    _format_va2_variable_names,
    _format_var_expression,
    _format_var_inner,
    _variable_name_map_between_features,
)
