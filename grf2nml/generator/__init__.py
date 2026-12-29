"""Pakiet generatora NML — reexportuje wszystkie nazwy z modułów wewnętrznych."""

from ..cargotable import (
    CargoTable,
    CargoTableError,
    load_cargotable,
    parse_cargotable,
    resolve_cargo_label,
)
from .action3 import (
    _collect_switch_callback_contexts,
    _collect_switch_callback_names,
    _collect_switch_naming_diagnostics,
    _collect_object_callback_names,
    _build_object_new_names,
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
    _ast_integer,
    _decode_action2_parameter,
    _expression_value,
    _find_call_end,
    _format_register_address,
    _integer_expression,
    _literal_integer,
    _matching_delimiter,
    _parse_integer_literal,
    _parse_packed_tile_offset,
    _signed_byte,
    _split_expression_arguments,
    _split_top_level_operator,
    _known_expression_bitmask,
)
from .bitmask import _format_bitmask, _decode_random_sounds
from .comments import (
    _comment_text,
    _feature,
    _mark_generator_comments,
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
    _format_item_header,
    _generate_industry_define,
    _define_properties,
    _decode_tile_acceptance,
    _format_animation_info,
    _decode_industry_cargos,
    _format_industry_text_id,
    _parse_layout_tile,
    _parse_layouts,
    _format_industry_layouts,
    _cargo_nml_label,
    _format_factor_256,
    _industry_cargo_types,
    _prior_declared_items,
)
from .error_messages import generate_error_message
from .expressions import (
    _variable_constant_context,
    _global_constant_name,
    _format_contextual_constant,
    _constant_context_for_expression,
    _format_expression_constants,
    _split_switch_statements,
    _format_switch_expression,
    _simplify_nml_expression,
    _format_pseudo_operator,
    _format_named_action2_calls,
)
from .loader import (
    _load_global_constants,
    _load_action2_variable_tables,
    _load_va2_variable_tables,
    _load_action3_callback_names,
    ACTION2_VARIABLE_TABLES,
    VA2_VARIABLE_TABLES,
    ACTION3_CALLBACK_NAMES,
    INDUSTRY_CALLBACK_NAMES,
    GLOBAL_CONSTANT_NUMBERS,
    GLOBAL_CONSTANT_NUMERIC_NAMES,
)
from ..parser import Node, NodeArguments, get_positional, parse_file, ParseError
from .random_switches import generate_random_switch
from .sprites import (
    generate_action1,
    generate_replace_old_sprites,
    generate_sprite_layout,
    FileSpriteInfo,
)
from .switches import (
    generate_switch,
    _switch_return_value,
    _switch_range_key,
    _switch_range_bounds,
    _range_key_contains,
    _targets_equal,
    _parse_comparison_call,
    _optimize_comparison_switch,
    _rewrite_industry_var_64_switch,
    _is_raw_transported_pct_expression,
    _scale_raw_pct_value,
    _format_scaled_pct_key,
    _format_range_bounds,
)
from .variables import (
    _entry_range,
    _entry_transform,
    _range_candidates,
    _preferred_range_candidate,
    _variable_basis_comment,
    _raw_var_expression,
    _persistent_storage_read,
    _register_storage_read,
    _grf_parameter_read,
    _va2_variable_expression,
    _format_va2_variable_names,
    _format_var_expression,
    _format_var_inner,
    _parse_var_spec,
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
