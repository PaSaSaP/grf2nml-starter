"""Przetwarzanie wyrażeń przełączników (switch) na składnię NML."""

import ast
import copy
import re

from ..cargotable import CargoTable, _coerce_cargo_table, resolve_cargo_label
from .ast_helpers import (
    _ast_integer,
    _decode_action2_parameter,
    _find_call_end,
    _format_register_address,
    _literal_integer,
    _matching_delimiter,
    _parse_integer_literal,
    _split_expression_arguments,
    _split_top_level_operator,
    _known_expression_bitmask,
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
    _format_va2_variable_names,
    _format_var_expression,
    _format_var_inner,
    _variable_name_map_between_features,
)


def _variable_constant_context(
    name: str,
    callback_variable_contexts: dict[str, str] | None = None,
) -> str | None:
    if callback_variable_contexts and name in callback_variable_contexts:
        return callback_variable_contexts[name]
    return VARIABLE_CONSTANT_CONTEXTS.get(name)


def _action2_variable_feature(feature: str, scope: str) -> str:
    """Return the feature whose variables an Action2 expression reads.

    A PARENT-scope switch reads variables of its parent feature, while the
    emitted NML block keeps the original feature and scope. Features without a
    distinct parent fall back to themselves.
    """

    if scope != "PARENT":
        return feature
    return ACTION2_FEATURE_PARENTS.get(feature, feature)


def _global_constant_name(value: int, context: str | None) -> str | None:
    prefixes = CONSTANT_CONTEXT_PREFIXES.get(context or "")
    if not prefixes:
        return None

    preferred = CONSTANT_CONTEXT_PREFERENCES.get((context, value))
    if preferred in _GLOBAL_CONSTANT_NAMES_BY_VALUE.get((context, value), []):
        return preferred

    candidates = _GLOBAL_CONSTANT_NAMES_BY_VALUE.get((context, value), [])
    if len(candidates) == 1:
        return candidates[0]
    return None


# Odwrotny indeks: (context, value) -> lista nazw stałych.
# Budowany raz przy imporcie modułu, aby uniknąć wielokrotnego przeszukiwania
# GLOBAL_CONSTANT_NUMERIC_NAMES przy każdym wywołaniu _global_constant_name.
_GLOBAL_CONSTANT_NAMES_BY_VALUE: dict[tuple[str | None, int], list[str]] = {}

for _context_name, _prefixes in CONSTANT_CONTEXT_PREFIXES.items():
    for _const_name in GLOBAL_CONSTANT_NUMERIC_NAMES:
        _const_value = GLOBAL_CONSTANT_NUMBERS.get(_const_name)
        if _const_value is None:
            continue
        if not _const_name.startswith(_prefixes):
            continue
        if _context_name == "sound_effect" and _const_name.startswith("SOUND_EVENT_"):
            continue
        _GLOBAL_CONSTANT_NAMES_BY_VALUE.setdefault(
            (_context_name, _const_value), []
        ).append(_const_name)


_GROUND_SPRITE_FAMILIES = {
    3924: "GROUNDSPRITE_CLEARED",
    3943: "GROUNDSPRITE_GRASS_1_3",
    3962: "GROUNDSPRITE_GRASS_2_3",
    3981: "GROUNDSPRITE_NORMAL",
    4493: "GROUNDSPRITE_SNOW_1_4",
    4512: "GROUNDSPRITE_SNOW_2_4",
    4531: "GROUNDSPRITE_SNOW_3_4",
    4550: "GROUNDSPRITE_SNOW_4_4",
}

_SLOPE_OFFSET_TO_NAME = {
    0: None,
    1: "SLOPE_W",
    2: "SLOPE_S",
    3: "SLOPE_SW",
    4: "SLOPE_E",
    5: "SLOPE_EW",
    6: "SLOPE_SE",
    7: "SLOPE_WSE",
    8: "SLOPE_N",
    9: "SLOPE_NW",
    10: "SLOPE_NS",
    11: "SLOPE_NWS",
    12: "SLOPE_NE",
    13: "SLOPE_ENW",
    14: "SLOPE_SEN",
    15: "SLOPE_STEEP_N",
    16: "SLOPE_STEEP_S",
    17: "SLOPE_STEEP_W",
    18: "SLOPE_STEEP_E",
}

_STEEP_SLOPES = {"SLOPE_STEEP_N", "SLOPE_STEEP_S", "SLOPE_STEEP_W", "SLOPE_STEEP_E"}


def _format_ground_sprite(value: int) -> str | None:
    for base, name in _GROUND_SPRITE_FAMILIES.items():
        offset = value - base
        if 0 <= offset <= 18:
            slope_name = _SLOPE_OFFSET_TO_NAME.get(offset)
            if slope_name is None:
                return name
            return f"{name} + slope_to_sprite_offset({slope_name})"
    return None


def _format_contextual_constant(
    value: int,
    context: str | None,
    fallback: str | None = None,
) -> str:
    if context == "ground_sprite":
        formatted = _format_ground_sprite(value)
        if formatted is not None:
            return formatted
    name = _global_constant_name(value, context)
    if name is not None:
        return name
    return fallback if fallback is not None else str(value)


def _constant_context_for_expression(
    code: object,
    feature: str = "",
    value_ranges: list[tuple[int, int]] | None = None,
    callback_variable_contexts: dict[str, str] | None = None,
    variable_index: dict[
        tuple[str, int], list[tuple[str, dict[str, object]]]
    ]
    | None = None,
    allow_logical_mask: bool = True,
) -> str | None:
    if not isinstance(code, str):
        return None
    try:
        parseable_code = re.sub(r"\band(?=\s*=)", "msk", code.strip())
        expression = ast.parse(parseable_code, mode="eval").body
    except SyntaxError:
        return None

    index = (
        variable_index
        if variable_index is not None
        else _VARIABLE_TABLE_INDEX
    )

    def context_from_var_spec(
        variable_id: int,
        start: int,
        mask: int,
        param: object = None,
    ) -> str | None:
        if mask <= 0 or mask & (mask + 1):
            return None
        end = start + mask.bit_length() - 1
        for name, entry in index.get((feature, variable_id), []):
            entry_start = entry.get("start", 0)
            entry_size = entry.get("size", 8)
            if (
                isinstance(entry_start, int)
                and isinstance(entry_size, int)
                and entry_start == start
                and entry_start + entry_size - 1 == end
            ):
                return _variable_constant_context(
                    name, callback_variable_contexts
                )

        if value_ranges:
            candidates = []
            for name, entry in index.get((feature, variable_id), []):
                context = _variable_constant_context(
                    name, callback_variable_contexts
                )
                entry_start = entry.get("start", 0)
                entry_size = entry.get("size", 8)
                if (
                    context is None
                    or entry_start != start
                    or not isinstance(entry_size, int)
                    or any(
                        lower < 0 or upper >= 1 << entry_size
                        for lower, upper in value_ranges
                    )
                ):
                    continue
                candidates.append((entry_size, context))
            if candidates:
                narrowest_size = min(size for size, _ in candidates)
                contexts = {
                    context
                    for size, context in candidates
                    if size == narrowest_size
                }
                if len(contexts) == 1:
                    return next(iter(contexts))

        global_name = resolve_global_var(
            variable_id,
            start,
            mask,
            True,
            param,
            action79=None if feature == "FEAT_GLOBALVARS" else False,
            allow_logical_mask=allow_logical_mask,
        )
        if global_name is not None:
            return _variable_constant_context(
                global_name, callback_variable_contexts
            )
        return None

    def context_from_target(target: ast.AST) -> str | None:
        if isinstance(target, ast.Name):
            return _variable_constant_context(
                target.id, callback_variable_contexts
            )
        if (
            isinstance(target, ast.Call)
            and isinstance(target.func, ast.Name)
            and target.func.id not in {"var", "getbits"}
        ):
            return _variable_constant_context(
                target.func.id, callback_variable_contexts
            )
        return None

    direct_context = context_from_target(expression)
    if direct_context is not None:
        return direct_context

    if (
        isinstance(expression, ast.Call)
        and isinstance(expression.func, ast.Name)
        and expression.func.id == "getbits"
        and len(expression.args) == 3
    ):
        start = _ast_integer(expression.args[1])
        size = _ast_integer(expression.args[2])
        if start != 0 or size is None or size <= 0:
            return None
        context = context_from_target(expression.args[0])
        prefixes = CONSTANT_CONTEXT_PREFIXES.get(context or "")
        values = [
            GLOBAL_CONSTANT_NUMBERS[name]
            for name in GLOBAL_CONSTANT_NUMERIC_NAMES
            if prefixes and name.startswith(prefixes)
        ]
        if values and max(values) < 1 << size:
            return context
        return None

    if (
        isinstance(expression, ast.Subscript)
        and isinstance(expression.value, ast.Name)
        and expression.value.id == "var"
    ):
        elts = (
            expression.slice.elts
            if isinstance(expression.slice, ast.Tuple)
            else [expression.slice]
        )
        if not elts:
            return None
        variable_id = _ast_integer(elts[0])
        if variable_id is None:
            return None
        start = _ast_integer(elts[1]) if len(elts) >= 2 else 0
        mask = _ast_integer(elts[2]) if len(elts) >= 3 else 0xFFFFFFFF
        if start is None or mask is None:
            return None
        param = elts[3] if len(elts) >= 4 else None
        return context_from_var_spec(variable_id, start, mask, param)

    if not (
        isinstance(expression, ast.Call)
        and isinstance(expression.func, ast.Name)
        and expression.func.id == "var"
        and expression.args
    ):
        return None

    variable_id = _ast_integer(expression.args[0])
    if variable_id is None:
        return None
    start = 0
    mask = 0xFF
    param = None
    positional = ["shift", "mask", "param"]
    positional_index = 0
    for argument in expression.args[1:]:
        if positional_index >= len(positional):
            break
        key = positional[positional_index]
        positional_index += 1
        if key == "param":
            param = argument
            continue
        value = _ast_integer(argument)
        if value is None:
            return None
        if key == "shift":
            start = value
        else:
            mask = value
    for keyword in expression.keywords:
        if keyword.arg in {"shift", "and", "mask", "msk"}:
            value = _ast_integer(keyword.value)
            if value is None:
                return None
            if keyword.arg == "shift":
                start = value
            else:
                mask = value
        elif keyword.arg == "param":
            param = keyword.value
    return context_from_var_spec(variable_id, start, mask, param)


# Cache dla _format_expression_constants: (code, feature, cvc_key, cargo_key) -> wynik.
# cargo_key unika użycia wyniku wygenerowanego z inną tabelą cargo.
_FORMAT_EXPRESSION_CONSTANTS_CACHE: dict[
    tuple[str, str, frozenset[tuple[str, str]] | None, tuple[tuple[int, str], ...] | None],
    str,
] = {}


def _format_expression_constants(
    code: str,
    feature: str,
    callback_variable_contexts: dict[str, str] | None = None,
    cargo_labels: CargoTable | dict[int, str] | None = None,
    variable_index: dict[
        tuple[str, int], list[tuple[str, dict[str, object]]]
    ]
    | None = None,
) -> str:
    table = _coerce_cargo_table(cargo_labels)
    if table is not None:
        code = _normalize_var_bracket_expression(code)
    cargo_key = (
        None if table is None else tuple(sorted(table.labels.items()))
    )
    cvc_key = (
        frozenset(callback_variable_contexts.items())
        if callback_variable_contexts
        else None
    )
    cache_key = (
        code,
        feature,
        cvc_key,
        cargo_key,
        id(variable_index),
    )
    cached = _FORMAT_EXPRESSION_CONSTANTS_CACHE.get(cache_key)
    if cached is not None:
        return cached

    try:
        parseable_code = re.sub(r"\band(?=\s*=)", "msk", code)
        tree = ast.parse(parseable_code, mode="eval")
    except SyntaxError:
        return code

    replacements = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare) or len(node.ops) != 1:
            continue
        left, right = node.left, node.comparators[0]
        left_integer = _ast_integer(left)
        right_integer = _ast_integer(right)
        if right_integer is not None:
            context = _constant_context_for_expression(
                ast.unparse(left),
                feature,
                [(right_integer, right_integer)],
                callback_variable_contexts,
                variable_index,
            )
            integer = right_integer
            candidate = right
        else:
            context = _constant_context_for_expression(
                ast.unparse(right),
                feature,
                [(left_integer, left_integer)]
                if left_integer is not None
                else None,
                callback_variable_contexts,
                variable_index,
            )
            integer = left_integer
            candidate = left
        if context is None or integer is None:
            continue
        constant_name = _global_constant_name(integer, context)
        if constant_name is not None:
            replacements.append((candidate, constant_name))

    for node, replacement in sorted(
        replacements,
        key=lambda item: item[0].col_offset,
        reverse=True,
    ):
        start = node.col_offset
        end = node.end_col_offset
        code = code[:start] + replacement + code[end:]
    result = code
    _FORMAT_EXPRESSION_CONSTANTS_CACHE[cache_key] = result
    return result


def _split_switch_statements(code: str) -> list[str]:
    statements = []
    start = 0
    depth = 0
    quote = None
    triple_quote = False
    escaped = False
    index = 0

    while index < len(code):
        char = code[index]

        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif triple_quote and code.startswith(quote * 3, index):
                quote = None
                triple_quote = False
                index += 2
            elif not triple_quote and char == quote:
                quote = None
        elif char in {"'", '"'}:
            quote = char
            triple_quote = code.startswith(char * 3, index)
            if triple_quote:
                index += 2
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char in "\r\n" and depth == 0:
            statement = code[start:index].strip()
            if statement:
                statements.append(statement)
            if char == "\r" and index + 1 < len(code) and code[index + 1] == "\n":
                index += 1
            start = index + 1

        index += 1

    statement = code[start:].strip()
    if statement:
        statements.append(statement)
    return statements


_VAR_BRACKET_INDEX_RE = re.compile(r"^(?:0[xX][0-9A-Fa-f]+|\d+)$")


def _normalize_var_bracket_expression(expression: str) -> str:
    """Zamień zapis ``var[...]`` na ``var(...)`` dla tabeli cargo.

    Optymalizator przełączników potrafi zwrócić zapis ``var[...]``; bez
    normalizacji parametr cargo w nim nie zostałby zastąpiony etykietą.
    """
    stripped = expression.strip()
    if not (stripped.startswith("var[") and stripped.endswith("]")):
        return expression
    parts = _split_expression_arguments(stripped[4:-1].strip())
    if len(parts) != 4:
        return expression
    variable, start, mask, param = (part.strip() for part in parts)
    if _VAR_BRACKET_INDEX_RE.match(variable) is None:
        return expression
    if param.startswith("(") and param.endswith(")"):
        param_text = param
    else:
        param_text = f"({param})"
    return f"var({variable}, shift={start}, and={mask}, param={param_text})"


def _normalize_var_bracket_expression_3(expression: str) -> str:
    """Convert three-argument ``var[id, shift, mask]`` occurrences to ``var(...)``.

    The four-argument form is handled separately because its fourth argument
    is a cargo parameter. Three-argument forms must still be resolved against
    the Action2/VA2 variable tables, including when they appear in a larger
    expression.
    """

    rebuilt: list[str] = []
    cursor = 0
    while True:
        match = re.search(r"\bvar\s*\[", expression[cursor:])
        if match is None:
            rebuilt.append(expression[cursor:])
            break
        start = cursor + match.start()
        open_index = expression.find("[", start)
        depth = 1
        end = open_index + 1
        while end < len(expression) and depth:
            if expression[end] == "[":
                depth += 1
            elif expression[end] == "]":
                depth -= 1
            end += 1
        if depth:
            rebuilt.append(expression[cursor:end])
            break

        arguments = _split_expression_arguments(
            expression[open_index + 1 : end - 1]
        )
        if len(arguments) == 1 and _VAR_BRACKET_INDEX_RE.match(
            arguments[0].strip()
        ) is not None:
            variable = int(arguments[0].strip(), 0)
            if resolve_global_var(
                variable, 0, 0xFFFFFFFF, True, None
            ) is not None:
                replacement = f"var({arguments[0].strip()})"
                rebuilt.append(expression[cursor:start])
                rebuilt.append(replacement)
                cursor = end
                continue
        if len(arguments) == 4 and _VAR_BRACKET_INDEX_RE.match(
            arguments[0].strip()
        ) is not None:
            variable, shift, mask_value, param_value = (
                part.strip() for part in arguments
            )
            if (
                _VAR_BRACKET_INDEX_RE.match(shift) is not None
                and _VAR_BRACKET_INDEX_RE.match(mask_value) is not None
            ):
                param_text = (
                    param_value
                    if param_value.startswith("(")
                    and param_value.endswith(")")
                    else f"({param_value})"
                )
                replacement = (
                    f"var({variable}, shift={shift}, and={mask_value}, "
                    f"param={param_text})"
                )
                rebuilt.append(expression[cursor:start])
                rebuilt.append(replacement)
                cursor = end
                continue
            rebuilt.append(expression[cursor:end])
            cursor = end
            continue
        if len(arguments) == 3 and all(
            _VAR_BRACKET_INDEX_RE.match(argument.strip()) is not None
            for argument in arguments
        ):
            variable, shift, mask = (argument.strip() for argument in arguments)
            replacement = f"var({variable}, shift={shift}, and={mask})"
            rebuilt.append(expression[cursor:start])
            rebuilt.append(replacement)
        else:
            rebuilt.append(expression[cursor:end])
        cursor = end
    return "".join(rebuilt)


def _direct_store_call(expression: ast.AST) -> ast.Call | None:
    if (
        isinstance(expression, ast.Call)
        and isinstance(expression.func, ast.Name)
        and expression.func.id in {"STORE_TEMP", "STORE_PERM"}
        and len(expression.args) == 2
        and not expression.keywords
    ):
        return expression
    return None


def _format_store_value(value: int) -> str:
    if -0xFFF <= value <= 0xFFF:
        formatted = str(value)
        if abs(value) > 9:
            formatted += f" /* 0x{value & 0xFFFFFFFF:X} */"
    else:
        formatted = f"0x{value & 0xFFFFFFFF:X}"
    return formatted


def _unparse_preserving_hex(source: str, node: ast.AST) -> str:
    """Unparse AST while keeping hex integer literals from their original text."""
    if not isinstance(node, ast.AST):
        return ast.unparse(node)

    replacements: dict[str, str] = {}
    counter = 0

    def rewrite(current: ast.AST) -> ast.AST:
        nonlocal counter
        if (
            isinstance(current, ast.Constant)
            and isinstance(current.value, int)
            and not isinstance(current.value, bool)
        ):
            text = ast.get_source_segment(source, current)
            if text is not None and text.strip().lstrip("+-").lower().startswith("0x"):
                key = f"_nml_hex_{counter}"
                counter += 1
                replacements[key] = text.strip()
                return ast.Name(id=key, ctx=ast.Load())
        for field, value in ast.iter_fields(current):
            if isinstance(value, ast.AST):
                setattr(current, field, rewrite(value))
            elif isinstance(value, list):
                setattr(
                    current,
                    field,
                    [rewrite(item) if isinstance(item, ast.AST) else item for item in value],
                )
        return current

    rewritten = copy.deepcopy(node)
    rewrite(rewritten)
    text = ast.unparse(rewritten)
    for key, value in replacements.items():
        text = text.replace(key, value)
    return text


def _char_offset(text: str, byte_offset: int) -> int:
    if byte_offset == 0:
        return 0
    encoded = text.encode("utf-8")
    if byte_offset >= len(encoded):
        return len(text)
    cumulative = 0
    for index, character in enumerate(text):
        length = len(character.encode("utf-8"))
        if cumulative + length > byte_offset:
            return index
        cumulative += length
        if cumulative == byte_offset:
            return index + 1
    return len(text)


def _format_switch_store_condition(expression: str) -> str:
    """Format first arguments of every STORE_TEMP/STORE_PERM call."""

    stripped = expression.strip()
    if not stripped:
        return expression
    try:
        tree = ast.parse(stripped, mode="eval")
    except SyntaxError:
        return expression

    edits = []
    for node in ast.walk(tree):
        call = _direct_store_call(node)
        if call is None:
            continue
        first_argument = call.args[0]
        try:
            value = ast.literal_eval(first_argument)
        except (ValueError, SyntaxError):
            continue
        if not isinstance(value, int) or isinstance(value, bool):
            continue
        start = _char_offset(stripped, first_argument.col_offset)
        end = _char_offset(stripped, first_argument.end_col_offset)
        edits.append((start, end, _format_store_value(value)))

    if not edits:
        return expression

    edits.sort(key=lambda edit: (edit[0], edit[1]), reverse=True)
    result = stripped
    last_start = len(result)
    for start, end, replacement in edits:
        if end > last_start:
            continue
        result = result[:start] + replacement + result[end:]
        last_start = start
    return result


def _is_direct_store_condition(code: object) -> bool:
    if not isinstance(code, str):
        return False
    statements = _split_switch_statements(code.strip())
    if len(statements) != 1:
        return False
    try:
        tree = ast.parse(statements[0].strip(), mode="eval")
    except SyntaxError:
        return False
    return _direct_store_call(tree.body) is not None


def _is_single_temp_perm_assignment(code: str) -> bool:
    statements = _split_switch_statements(code.strip())
    if len(statements) != 1:
        return False

    statement = statements[0].strip()
    targets = []
    depth = 0
    index = 0
    while index < len(statement):
        char = statement[index]
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char == "=" and depth == 0:
            before = statement[index - 1] if index > 0 else ""
            after = statement[index + 1] if index + 1 < len(statement) else ""
            if before not in "=!<>" and after not in "=<>!":
                targets.append(statement[:index].strip())
        index += 1

    if len(targets) != 1:
        return False
    return re.fullmatch(r"(TEMP|PERM)\s*\[[^\]]*\]", targets[0]) is not None


def _contains_store_or_assignment(code: object) -> bool:
    if not isinstance(code, str):
        return False
    for statement in _split_switch_statements(code.strip()):
        if not statement:
            continue
        try:
            tree = ast.parse(statement.strip(), mode="eval")
        except SyntaxError:
            direct = _is_direct_store_condition(statement)
            assigned = _is_single_temp_perm_assignment(statement)
            if direct or assigned:
                return True
            continue
        if any(_direct_store_call(node) is not None for node in ast.walk(tree)):
            return True
        if _is_single_temp_perm_assignment(statement):
            return True
    return False


def _is_store_condition(code: object) -> bool:
    return _contains_store_or_assignment(code)


_CARGO_TOKEN_RE = re.compile(r"\b(CARGO_INPUT|CARGO_OUTPUT)_(\d+)\b")


def _map_cargo_token(
    token: str,
    acceptance_cargo_ids: list[int] | None,
    production_cargo_ids: list[int] | None,
    cargo_labels: CargoTable | dict[int, str] | None,
) -> str:
    """Map a CARGO_INPUT_N/CARGO_OUTPUT_N token to a cargo label.

    N is 1-based: INPUT_N uses ``acceptance_cargo_ids[N-1]`` and
    OUTPUT_N uses ``production_cargo_ids[N-1]`` (the same position
    semantics as the produce() mapping). Returns the original token when
    the cargo list is missing, the index is out of range, the cargo id is
    not an integer, or the cargotable has no label for it.
    """
    match = re.fullmatch(r"CARGO_(INPUT|OUTPUT)_(\d+)", token)
    if match is None:
        return token
    kind, index = match.group(1), int(match.group(2))
    cargo_ids = acceptance_cargo_ids if kind == "INPUT" else production_cargo_ids
    if not cargo_ids or index - 1 >= len(cargo_ids):
        return token
    cargo_id = cargo_ids[index - 1]
    if not isinstance(cargo_id, int) or isinstance(cargo_id, bool):
        return token
    text, replaced = resolve_cargo_label(
        cargo_labels, cargo_id, quoted=True, fallback=""
    )
    if not replaced:
        return token
    return text


def _map_cargo_tokens_in_expr(
    expression: str,
    acceptance_cargo_ids: list[int] | None,
    production_cargo_ids: list[int] | None,
    cargo_labels: CargoTable | dict[int, str] | None,
) -> str:
    """Replace every resolvable CARGO_INPUT_N/CARGO_OUTPUT_N token."""
    if acceptance_cargo_ids is None and production_cargo_ids is None:
        return expression
    return _CARGO_TOKEN_RE.sub(
        lambda match: _map_cargo_token(
            match.group(0),
            acceptance_cargo_ids,
            production_cargo_ids,
            cargo_labels,
        ),
        expression,
    )


def _find_assignment_boundary(expression: str, include_top_level: bool = False):
    """Znajduje najbardziej wewnętrzne przypisanie TEMP/PERM i jego granice.

    Zwraca (target_start, target_end, rhs_start, rhs_end, storage, address_str)
    lub None jesli nie znaleziono.
    """
    best = None
    i = 0
    depth = 0
    n = len(expression)

    while i < n:
        ch = expression[i]
        if ch in "([":
            depth += 1
            if ch == '[' and i >= 4:
                prefix = expression[i - 4:i]
                if prefix in ("TEMP", "PERM"):
                    j = i + 1
                    bracket_depth = 1
                    while j < n and bracket_depth > 0:
                        if expression[j] == '[':
                            bracket_depth += 1
                        elif expression[j] == ']':
                            bracket_depth -= 1
                        j += 1
                    if bracket_depth == 0:
                        depth -= 1
                        address_str = expression[i + 1:j - 1]
                        k = j
                        while k < n and expression[k] in ' \t':
                            k += 1
                        is_assignment = False
                        if k < n and expression[k] == '=':
                            if k + 1 >= n:
                                is_assignment = False
                            elif expression[k + 1] != '=' and not (
                                k > 0 and expression[k - 1] in '!<>'
                            ):
                                is_assignment = True
                        if is_assignment and (
                            depth > 0 or include_top_level
                        ):
                            rhs_start = k + 1
                            rhs_depth = depth
                            rhs_end = rhs_start
                            while rhs_end < n:
                                ch2 = expression[rhs_end]
                                if ch2 in "([":
                                    rhs_depth += 1
                                elif ch2 in ")]":
                                    rhs_depth -= 1
                                    if rhs_depth < depth:
                                        break
                                if ch2 == ',' and rhs_depth == depth:
                                    break
                                rhs_end += 1
                            candidate = (
                                depth,
                                i - 4,
                                j,
                                rhs_start,
                                rhs_end,
                                prefix,
                                address_str,
                            )
                            if best is None or depth > best[0]:
                                best = candidate
                            i = k + 1
                            continue
                        i = j
                        continue
        elif ch in ")]":
            depth -= 1
        i += 1

    if best is None:
        return None
    return best[1:]


def _transform_assignments_to_calls(
    expression: str, include_top_level: bool = False
) -> tuple[str, bool]:
    """Transformuje przypisania TEMP/PERM w wywolania _assign_temp/perm.

    Zwraca (transformowane_wyrazenie, czy_byla_transformacja).
    """
    transformed = False
    while True:
        result = _find_assignment_boundary(expression, include_top_level)
        if result is None:
            break
        target_start, target_end, rhs_start, rhs_end, storage, address_str = result
        rhs = expression[rhs_start:rhs_end]
        func_name = "_assign_temp" if storage == "TEMP" else "_assign_perm"
        replacement = f"{func_name}({address_str}, {rhs})"
        expression = expression[:target_start] + replacement + expression[rhs_end:]
        transformed = True
    return expression, transformed


def _collect_stores_from_ast(node, stores: list):
    """Rekurencyjne przejscie AST w kolejnosci ewaluacji.

    Przetwarza dzieci w kolejnosci ewaluacji, zachowuje kolejnosc
    argumentow funkcji od lewej do prawej, przetwarza operandy operatorow
    zgodnie z kolejnoscia ich ewaluacji. Dla przypisania (_assign_temp/perm)
    najpierw przetwarza prawa strone, nastepnie dodaje STORE do listy,
    zastepuje wezel odczytem LOAD.

    Zwraca zmodyfikowany wezel AST.
    """
    if isinstance(node, ast.Call):
        func_name = None
        if isinstance(node.func, ast.Name):
            func_name = node.func.id
        if func_name in ("_assign_temp", "_assign_perm"):
            rhs_node = _collect_stores_from_ast(node.args[1], stores)
            addr_node = node.args[0]
            storage = "TEMP" if func_name == "_assign_temp" else "PERM"
            stores.append((storage, rhs_node, addr_node))
            load_name = "LOAD_TEMP" if storage == "TEMP" else "LOAD_PERM"
            new_node = ast.Call(
                func=ast.Name(id=load_name, ctx=ast.Load()),
                args=[addr_node],
                keywords=[],
            )
            ast.copy_location(new_node, node)
            return new_node
        new_args = [_collect_stores_from_ast(arg, stores) for arg in node.args]
        new_keywords = []
        for kw in node.keywords:
            new_value = _collect_stores_from_ast(kw.value, stores)
            new_keywords.append(ast.keyword(arg=kw.arg, value=new_value))
        new_func = _collect_stores_from_ast(node.func, stores)
        new_node = ast.Call(func=new_func, args=new_args, keywords=new_keywords)
        ast.copy_location(new_node, node)
        return new_node
    if isinstance(node, ast.BinOp):
        new_left = _collect_stores_from_ast(node.left, stores)
        new_right = _collect_stores_from_ast(node.right, stores)
        new_node = ast.BinOp(left=new_left, op=node.op, right=new_right)
        ast.copy_location(new_node, node)
        return new_node
    if isinstance(node, ast.UnaryOp):
        new_operand = _collect_stores_from_ast(node.operand, stores)
        new_node = ast.UnaryOp(op=node.op, operand=new_operand)
        ast.copy_location(new_node, node)
        return new_node
    if isinstance(node, ast.BoolOp):
        new_values = [_collect_stores_from_ast(v, stores) for v in node.values]
        new_node = ast.BoolOp(op=node.op, values=new_values)
        ast.copy_location(new_node, node)
        return new_node
    if isinstance(node, ast.Compare):
        new_left = _collect_stores_from_ast(node.left, stores)
        new_comparators = [_collect_stores_from_ast(c, stores) for c in node.comparators]
        new_node = ast.Compare(left=new_left, ops=node.ops, comparators=new_comparators)
        ast.copy_location(new_node, node)
        return new_node
    if isinstance(node, ast.IfExp):
        new_test = _collect_stores_from_ast(node.test, stores)
        new_body = node.body
        new_orelse = node.orelse
        new_node = ast.IfExp(test=new_test, body=new_body, orelse=new_orelse)
        ast.copy_location(new_node, node)
        return new_node
    if isinstance(node, ast.Subscript):
        if (
            isinstance(node.value, ast.Name)
            and node.value.id in ("TEMP", "PERM")
            and isinstance(node.ctx, ast.Load)
        ):
            # Zastąp TEMP[...]/PERM[...] odczytem LOAD_TEMP/LOAD_PERM
            storage = node.value.id
            load_name = f"LOAD_{storage}"
            new_node = ast.Call(
                func=ast.Name(id=load_name, ctx=ast.Load()),
                args=[node.slice],
                keywords=[],
            )
            ast.copy_location(new_node, node)
            return new_node
        new_value = _collect_stores_from_ast(node.value, stores)
        new_slice = _collect_stores_from_ast(node.slice, stores)
        new_node = ast.Subscript(value=new_value, slice=new_slice, ctx=node.ctx)
        ast.copy_location(new_node, node)
        return new_node
    if isinstance(node, ast.List):
        new_elts = [_collect_stores_from_ast(e, stores) for e in node.elts]
        new_node = ast.List(elts=new_elts, ctx=node.ctx)
        ast.copy_location(new_node, node)
        return new_node
    if isinstance(node, ast.Tuple):
        new_elts = [_collect_stores_from_ast(e, stores) for e in node.elts]
        new_node = ast.Tuple(elts=new_elts, ctx=node.ctx)
        ast.copy_location(new_node, node)
        return new_node
    return node


_PYTHON_KEYWORD_ARG_RE = re.compile(r"\b(and|or)(?=\s*=)")


def _escape_python_keywords(expression: str) -> str:
    """Rename ``and=``/``or=`` keyword arguments so Python can parse the AST."""
    return _PYTHON_KEYWORD_ARG_RE.sub(
        lambda match: match.group(1).capitalize(), expression
    )


def _unescape_python_keywords(expression: str) -> str:
    """Restore ``and=``/``or=`` keyword argument names in generated output."""
    return re.sub(
        r"\b(And|Or)(?=\s*=)",
        lambda match: match.group(1).lower(),
        expression,
    )


_LOAD_ADDRESS_CALL_RE = re.compile(
    r"\bLOAD_(TEMP|PERM)\((0x[0-9A-Fa-f]+|\d+)\)"
)


def _format_load_addresses(expression: str) -> str:
    """Normalize addresses inside generated LOAD_TEMP/LOAD_PERM calls."""
    return _LOAD_ADDRESS_CALL_RE.sub(
        lambda match: (
            f"LOAD_{match.group(1)}("
            f"{_format_register_address(match.group(2))})"
        ),
        expression,
    )


_TEMP_PERM_CALL_RE = re.compile(r"\b(LOAD|STORE)_(TEMP|PERM)\(")
_NUMBER_ADDRESS_RE = re.compile(r"0[xX][0-9A-Fa-f]+|[0-9]+")


def _replace_address_token(text: str, address: str) -> str:
    leading = len(text) - len(text.lstrip())
    trailing = len(text) - len(text.rstrip())
    return (
        text[:leading]
        + _format_register_address(address)
        + text[len(text) - trailing:]
    )


def _rewrite_temp_perm_address(inner: str, is_load: bool) -> str:
    if is_load:
        stripped = inner.strip()
        if _NUMBER_ADDRESS_RE.fullmatch(stripped):
            return _replace_address_token(inner, stripped)
        return inner
    last_comma = _top_level_comma(inner)
    if last_comma == -1:
        return inner
    tail = inner[last_comma + 1:]
    stripped = tail.strip()
    if _NUMBER_ADDRESS_RE.fullmatch(stripped):
        return inner[:last_comma + 1] + _replace_address_token(tail, stripped)
    return inner


def _normalize_temp_perm_addresses(expression: str) -> str:
    """Rewrite numeric addresses of LOAD/STORE TEMP/PERM calls in place.

    Only the address token is replaced; all other characters (values,
    spacing, quoting) are preserved. Non-numeric addresses are left as-is.
    """
    out: list[str] = []
    index = 0
    length = len(expression)
    while index < length:
        match = _TEMP_PERM_CALL_RE.match(expression, index)
        if match is None:
            out.append(expression[index])
            index += 1
            continue
        keyword = match.group(1)
        storage = match.group(2)
        open_paren = match.end() - 1
        depth = 0
        quote = None
        close = None
        cursor = open_paren
        while cursor < length:
            ch = expression[cursor]
            if quote is not None:
                if ch == "\\":
                    cursor += 2
                    continue
                if ch == quote:
                    quote = None
            elif ch in {"'", '"'}:
                quote = ch
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    close = cursor
                    break
            cursor += 1
        if close is None:
            out.append(expression[index])
            index += 1
            continue
        inner = expression[open_paren + 1:close]
        if keyword == "STORE":
            value_comma = _top_level_comma(inner)
            if value_comma != -1:
                inner = (
                    _normalize_temp_perm_addresses(inner[:value_comma])
                    + inner[value_comma:]
                )
        out.append(expression[index:open_paren + 1])
        out.append(_rewrite_temp_perm_address(inner, keyword == "LOAD"))
        out.append(")")
        index = close + 1
    return "".join(out)


def _top_level_comma(text: str) -> int:
    """Return the index of the last top-level comma in a CALL argument list."""
    depth = 0
    quote = None
    last_comma = -1
    for i, ch in enumerate(text):
        if quote is not None:
            if ch == quote:
                quote = None
            continue
        if ch in {"'", '"'}:
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            last_comma = i
    return last_comma


def _original_expression_todo(original_code: str) -> str:
    """Build the TODO comment carrying the original switch expression."""
    return (
        "// TODO: Original expression (transformed below, semantics preserved):\n"
        + "\n".join("// " + line for line in original_code.split("\n"))
    )


def _is_store_sequence(part: str) -> bool:
    """Return True when a formatted statement is a store sequence list."""
    stripped = part.strip()
    if not (stripped.startswith("[") and stripped.endswith("]")):
        return False
    inner = stripped[1:-1].strip()
    if not inner:
        return False
    first = _split_expression_arguments(inner)[0].strip()
    return first.startswith("STORE_") or first.startswith("LOAD_")


def _flatten_store_sequences(parts: list[str]) -> list[str]:
    """Flatten statement-level store sequences into one bracketed list."""
    flattened: list[str] = []
    for part in parts:
        if _is_store_sequence(part):
            flattened.extend(_split_expression_arguments(part[1:-1]))
        else:
            flattened.append(part)
    return flattened


def _contains_assign_call(node: ast.AST) -> bool:
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in ("_assign_temp", "_assign_perm")
    ):
        return True
    return any(_contains_assign_call(child) for child in ast.iter_child_nodes(node))


def _contains_conditional_assignment(node: ast.AST) -> bool:
    if isinstance(node, ast.IfExp):
        if _contains_assign_call(node.body) or _contains_assign_call(node.orelse):
            return True
        return _contains_conditional_assignment(node.test)
    if isinstance(node, ast.BoolOp):
        values = node.values
        if any(_contains_assign_call(value) for value in values[1:]):
            return True
        return _contains_conditional_assignment(values[0])
    return any(_contains_conditional_assignment(child) for child in ast.iter_child_nodes(node))


def _extract_nested_register_assignments_ast(
    expression: str, var_placeholders: dict, include_top_level: bool = False
):
    """Wyodrebnia zagniezdzone przypisania TEMP/PERM uzywajac przejscia AST.

    Zwraca (zmodyfikowane_wyrazenie, lista_sklepow, czy_byla_transformacja,
    czy_wykonanie_jest_nieidzielne).
    """
    transformed_expr, was_transformed = _transform_assignments_to_calls(
        expression, include_top_level
    )
    if not was_transformed:
        if include_top_level:
            return expression, [], False, False
        if _find_assignment_boundary(expression, False) is None:
            return expression, [], False, False
        retry_expr, retry_was_transformed = _transform_assignments_to_calls(
            expression, include_top_level=True
        )
        if not retry_was_transformed:
            return expression, [], False, False
        transformed_expr, was_transformed = retry_expr, True

    try:
        tree = ast.parse(
            _escape_python_keywords(transformed_expr), mode="eval"
        )
    except SyntaxError:
        if include_top_level:
            return expression, [], False, False
        retry_expr, retry_was_transformed = _transform_assignments_to_calls(
            expression, include_top_level=True
        )
        if (
            not retry_was_transformed
            or retry_expr == transformed_expr
        ):
            return expression, [], False, False
        try:
            tree = ast.parse(
                _escape_python_keywords(retry_expr), mode="eval"
            )
        except SyntaxError:
            return expression, [], False, False
        transformed_expr = retry_expr

    if _contains_conditional_assignment(tree.body):
        return expression, [], False, True

    stores = []
    transformed_tree = _collect_stores_from_ast(tree.body, stores)

    try:
        result_expr = _format_load_addresses(
            _unescape_python_keywords(
                _unparse_preserving_hex(transformed_expr, transformed_tree)
            )
        )
    except Exception:
        return expression, [], False, False

    formatted_stores = []
    for storage, rhs_node, addr_node in stores:
        rhs_str = _format_load_addresses(
            _unescape_python_keywords(
                _unparse_preserving_hex(transformed_expr, rhs_node)
            )
        )
        for placeholder, formatted in var_placeholders.items():
            rhs_str = rhs_str.replace(placeholder, formatted)
        rhs_str = re.sub(r"\s+", " ", rhs_str).strip()
        rhs_str = _simplify_nml_expression(rhs_str)
        addr_source = ast.get_source_segment(transformed_expr, addr_node)
        addr_str = addr_source if addr_source is not None else ast.unparse(addr_node)
        addr_formatted = _format_register_address(addr_str)
        store_func = f"STORE_{storage}"
        formatted_stores.append((store_func, rhs_str, addr_formatted, addr_formatted))

    return result_expr, formatted_stores, True, False


def _format_switch_expression(
    code: object,
    feature: str = "",
    switch_ranges: list[tuple[int, int]] | None = None,
    default_range_exists: bool = False,
    allow_persistent_storage: bool = True,
    callback_variable_contexts: dict[str, str] | None = None,
    cargo_labels: CargoTable | dict[int, str] | None = None,
    variable_feature: str | None = None,
    variable_index: dict[
        tuple[str, int], list[tuple[str, dict[str, object]]]
    ]
    | None = None,
    action2_tables: dict[str, dict[str, dict[str, object]]] | None = None,
    format_store_condition: bool = False,
    acceptance_cargo_ids: list[int] | None = None,
    production_cargo_ids: list[int] | None = None,
) -> tuple[str, str | None]:
    if not isinstance(code, str):
        return str(code), "// TODO: Cannot convert non-string switch expression"

    original_code = code.strip()

    table = _coerce_cargo_table(cargo_labels)
    if table is not None:
        code = _normalize_var_bracket_expression(code)
    expression = _normalize_var_bracket_expression_3(code.strip())
    lookup_feature = variable_feature or feature
    # TOWN is the legacy singular alias and keeps the conservative raw
    # persistent-storage behavior; FEAT_TOWNS supports persistent storage.
    allow_persistent_storage = (
        allow_persistent_storage and feature != "TOWN"
    )
    statements = _split_switch_statements(expression)
    if len(statements) > 1:
        formatted_statements = []
        has_todo = False
        for index, statement in enumerate(statements):
            formatted, todo = _format_switch_expression(
                statement,
                feature,
                switch_ranges if index == len(statements) - 1 else None,
                default_range_exists if index == len(statements) - 1 else False,
                allow_persistent_storage,
                callback_variable_contexts,
                table,
                variable_feature,
                variable_index,
                action2_tables,
                format_store_condition=format_store_condition
                and _contains_store_or_assignment(statement),
                acceptance_cargo_ids=acceptance_cargo_ids,
                production_cargo_ids=production_cargo_ids,
            )
            formatted_statements.append(formatted)
            if todo is not None:
                has_todo = True
        flat_parts = _flatten_store_sequences(formatted_statements)
        result = "[" + ", ".join(flat_parts) + "]"
        todo_comment = (
            _original_expression_todo(original_code) if has_todo else None
        )
        return result, todo_comment

    expression = _format_expression_constants(
        expression,
        lookup_feature,
        callback_variable_contexts,
        table,
        variable_index,
    )
    expression = re.sub(r"\bu/\s*", " / ", expression)
    expression = re.sub(r"\bu>>\s*", " >> ", expression)
    expression = re.sub(r"\bs>>\s*", " >> ", expression)
    expression = re.sub(r"\b([us])<<\s*", " << ", expression)
    is_parent_scope = (
        variable_feature is not None and variable_feature != feature
    )
    if not is_parent_scope:
        for old_name, modern_expression in INDUSTRY_VARIABLE_ALIASES.items():
            expression = re.sub(
                rf"\b{re.escape(old_name)}\b",
                modern_expression,
                expression,
            )
    else:
        name_map = _variable_name_map_between_features(
            feature, variable_feature
        )
        for old_name, new_name in name_map.items():
            expression = re.sub(
                rf"\b{re.escape(old_name)}\b",
                new_name,
                expression,
            )
    if acceptance_cargo_ids is not None or production_cargo_ids is not None:
        expression = _map_cargo_tokens_in_expr(
            expression,
            acceptance_cargo_ids,
            production_cargo_ids,
            table,
        )
    expression = _format_va2_variable_names(
        expression, lookup_feature, action2_tables
    )
    expression = _format_pseudo_operator(expression)
    var_placeholders: dict[str, str] = {}

    var_parts = []
    cursor = 0
    while True:
        start = expression.find("var(", cursor)
        if start < 0:
            var_parts.append(expression[cursor:])
            break
        var_parts.append(expression[cursor:start])
        open_index = start + 3
        depth = 0
        end = open_index
        while end < len(expression):
            if expression[end] == "(":
                depth += 1
            elif expression[end] == ")":
                depth -= 1
                if depth == 0:
                    end += 1
                    break
            end += 1
        inner = expression[open_index + 1:end - 1]
        placeholder = f"__DECOMP_VAR_{len(var_placeholders)}__"
        var_placeholders[placeholder] = _format_var_inner(
            inner,
            lookup_feature,
            switch_ranges,
            default_range_exists,
            allow_persistent_storage,
            cargo_labels=table,
            action2_tables=action2_tables,
        )
        var_parts.append(placeholder)
        cursor = end
    expression = "".join(var_parts)

    subscript_parts = []
    cursor = 0
    while True:
        match = re.search(r"\bvar\s*\[", expression[cursor:])
        if match is None:
            subscript_parts.append(expression[cursor:])
            break
        start = cursor + match.start()
        open_index = expression.find("[", start)
        subscript_parts.append(expression[cursor:start])
        depth = 1
        end = open_index + 1
        while end < len(expression) and depth:
            if expression[end] == "[":
                depth += 1
            elif expression[end] == "]":
                depth -= 1
            end += 1
        if depth:
            subscript_parts.append(expression[start:])
            break

        arguments = _split_expression_arguments(
            expression[open_index + 1:end - 1]
        )
        variable_id = (
            _parse_integer_literal(arguments[0]) if arguments else None
        )
        if len(arguments) == 4 and variable_id in {0x7C, 0x7D, 0x7F}:
            var_arguments = (
                f"{arguments[0]}, shift={arguments[1]}, "
                f"and={arguments[2]}, param=({arguments[3]})"
            )
            placeholder = f"__DECOMP_VAR_{len(var_placeholders)}__"
            var_placeholders[placeholder] = _format_var_inner(
                var_arguments,
                lookup_feature,
                switch_ranges,
                default_range_exists,
                allow_persistent_storage,
                cargo_labels=table,
                action2_tables=action2_tables,
            )
            subscript_parts.append(placeholder)
        else:
            subscript_parts.append(expression[start:end])
        cursor = end
    expression = "".join(subscript_parts)
    expression = _format_named_action2_calls(
        expression, lookup_feature, table
    )

    # Wyodrębnij zagnieżdżone przypisania rejestrów (TEMP/PERM wewnątrz wyrażeń)
    nested_stores: list[tuple[str, str, str]] = []
    expression, nested_stores, _was_transformed, _unsupported = (
        _extract_nested_register_assignments_ast(expression, var_placeholders)
    )

    # Przygotuj komentarz TODO z oryginalnym wyrażeniem (jeśli była transformacja)
    _todo_comment = None
    if _was_transformed:
        _todo_comment = _original_expression_todo(original_code)
    elif _unsupported:
        _todo_lines = original_code.split("\n")
        _todo_comment = (
            "// TODO: Nested TEMP/PERM assignments inside conditional "
            "(if/else) or short-circuit expressions cannot be extracted "
            "safely; review the expression below:\n"
            + "\n".join("// " + line for line in _todo_lines)
        )
        return original_code, _todo_comment

    assignment_split = []

    assignment_split = []
    depth = 0
    start = 0
    index = 0
    while index < len(expression):
        char = expression[index]
        if char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
        elif char == "=" and depth == 0:
            before = expression[index - 1] if index > 0 else ""
            after = expression[index + 1] if index + 1 < len(expression) else ""
            if before not in "=!<>":
                assignment_split.append(expression[start:index].strip())
                start = index + 1
                index += 1
                continue
        index += 1
    if start > 0:
        assignment_split.append(expression[start:].strip())
    if len(assignment_split) > 1:
        value = assignment_split[-1].strip()
        targets = assignment_split[:-1]
        stores = list(nested_stores)
        for target in targets:
            target_match = re.search(
                r"(TEMP|PERM)\[([^\]]+)\]\s*$",
                target,
            )
            if not target_match:
                continue
            storage, address = target_match.groups()
            raw_address = address.strip()
            address = _format_register_address(address)
            value_expression = re.sub(
                r"\b(TEMP|PERM)\[([^\]]+)\]",
                lambda match: (
                    f"LOAD_{match.group(1)}({_format_register_address(match.group(2))})"
                ),
                value,
            )
            for placeholder, formatted in var_placeholders.items():
                value_expression = value_expression.replace(placeholder, formatted)
            value_expression = re.sub(r"\s+", " ", value_expression).strip()
            value_expression = _simplify_nml_expression(value_expression)
            function = f"STORE_{storage}"
            stores.append((function, value_expression, raw_address, address))

        if stores:
            if len(stores) == 1 and not nested_stores:
                function, value_expression, raw_address, address = stores[0]
                formatted = f"{function}({value_expression}, {address})"
            else:
                formatted = "[" + ", ".join(
                    f"{function}({value_expression}, {address})"
                    for function, value_expression, _, address in stores
                ) + "]"
            if format_store_condition:
                formatted = _format_switch_store_condition(formatted)
            return _normalize_temp_perm_addresses(formatted), _todo_comment

    expression = re.sub(
        r"\b(TEMP|PERM)\[([^\]]+)\]",
        lambda match: (
            f"LOAD_{match.group(1)}({_format_register_address(match.group(2))})"
        ),
        expression,
    )
    for placeholder, formatted in var_placeholders.items():
        expression = expression.replace(placeholder, formatted)
    expression = re.sub(r"\s+", " ", expression).strip()
    expression = _simplify_nml_expression(expression)

    # Dodaj zagnieżdżone sklepy przed wyrażeniem głównym
    if nested_stores:
        parts = [
            f"{function}({value_expression}, {address})"
            for function, value_expression, _, address in nested_stores
        ]
        parts.append(expression)
        expression = "[" + ", ".join(parts) + "]"

    if format_store_condition:
        expression = _format_switch_store_condition(expression)
    return _normalize_temp_perm_addresses(expression), _todo_comment


def _simplify_nml_expression(expression: str) -> str:
    expression = expression.strip()
    if not expression:
        return expression

    if (
        expression.startswith("(")
        and _matching_delimiter(expression, 0) == len(expression) - 1
    ):
        return f"({_simplify_nml_expression(expression[1:-1])})"

    rebuilt = []
    index = 0
    while index < len(expression):
        character = expression[index]
        if character in {"'", '"'}:
            quote = character
            end = index + 1
            escaped = False
            while end < len(expression):
                current = expression[end]
                end += 1
                if escaped:
                    escaped = False
                elif current == "\\":
                    escaped = True
                elif current == quote:
                    break
            rebuilt.append(expression[index:end])
            index = end
            continue
        if character not in "([":
            rebuilt.append(character)
            index += 1
            continue

        close_index = _matching_delimiter(expression, index)
        if close_index is None:
            rebuilt.append(expression[index:])
            break
        inner = expression[index + 1:close_index]
        if character == "(":
            name_start = index
            while name_start > 0 and (
                expression[name_start - 1].isalnum()
                or expression[name_start - 1] == "_"
            ):
                name_start -= 1
            function_name = expression[name_start:index]
            if function_name:
                arguments = [
                    _simplify_nml_expression(argument)
                    for argument in _split_expression_arguments(inner)
                ]
                if (
                    function_name == "getbits"
                    and len(arguments) == 3
                    and _literal_integer(arguments[1]) == 0
                    and _literal_integer(arguments[2]) == 32
                ):
                    value = arguments[0]
                    is_atomic = bool(
                        re.fullmatch(
                            r"(?:[A-Za-z_][A-Za-z0-9_]*|0[xX][0-9A-Fa-f]+|[0-9]+)",
                            value,
                        )
                    )
                    if not is_atomic and "(" in value:
                        call_open = value.find("(")
                        is_atomic = (
                            call_open > 0
                            and _matching_delimiter(value, call_open)
                            == len(value) - 1
                        )
                    for _ in function_name:
                        if rebuilt:
                            rebuilt.pop()
                    rebuilt.append(
                        value if is_atomic else f"({value})"
                    )
                else:
                    rebuilt.append(f"({', '.join(arguments)})")
                index = close_index + 1
                continue
        rebuilt.append(
            character
            + _simplify_nml_expression(inner)
            + expression[close_index]
        )
        index = close_index + 1

    simplified = "".join(rebuilt).strip()
    plus_parts = _split_top_level_operator(simplified, "+")
    if plus_parts is not None:
        simplified_parts = [
            _simplify_nml_expression(part) for part in plus_parts
        ]
        masks = [
            _known_expression_bitmask(part) for part in simplified_parts
        ]
        if all(mask is not None for mask in masks):
            occupied = 0
            disjoint = True
            for mask in masks:
                if occupied & mask:
                    disjoint = False
                    break
                occupied |= mask
            if disjoint:
                return " | ".join(simplified_parts)
        return " + ".join(simplified_parts)

    multiplication_parts = _split_top_level_operator(simplified, "*")
    if multiplication_parts is not None and len(multiplication_parts) == 2:
        left, right = multiplication_parts
        left_value = _literal_integer(left)
        right_value = _literal_integer(right)
        factor = right_value if left_value is None else left_value
        operand = left if left_value is None else right
        if factor is not None and factor > 1 and factor & (factor - 1) == 0:
            shift = factor.bit_length() - 1
            if shift < 32:
                return f"({operand} << {shift})"
        return f"{left} * {right}"
    return simplified


def _format_named_action2_calls(
    expression: str,
    feature: str,
    cargo_labels: CargoTable | dict[int, str] | None = None,
) -> str:
    cargo_table = _coerce_cargo_table(cargo_labels)
    table = ACTION2_VARIABLE_TABLES.get(feature, {})
    entries = dict(table)
    for entry in table.values():
        replaced_by = entry.get("replaced_by")
        if isinstance(replaced_by, str):
            entries.setdefault(replaced_by, entry)

    replacements = []
    index = 0
    while index < len(expression):
        if expression[index] in {"'", '"'}:
            quote = expression[index]
            index += 1
            escaped = False
            while index < len(expression):
                character = expression[index]
                index += 1
                if escaped:
                    escaped = False
                elif character == "\\":
                    escaped = True
                elif character == quote:
                    break
            continue
        if not (expression[index].isalpha() or expression[index] == "_"):
            index += 1
            continue

        name_start = index
        index += 1
        while index < len(expression) and (
            expression[index].isalnum() or expression[index] == "_"
        ):
            index += 1
        name = expression[name_start:index]
        open_index = index
        while open_index < len(expression) and expression[open_index].isspace():
            open_index += 1
        entry = entries.get(name)
        if entry is None or not entry.get("param_function"):
            continue
        if open_index >= len(expression) or expression[open_index] != "(":
            continue
        end = _find_call_end(expression, open_index)
        if end is None:
            continue

        arguments = _split_expression_arguments(
            expression[open_index + 1:end - 1]
        )
        param_function = str(entry["param_function"])
        if not arguments:
            continue
        if param_function == "cargo_accepted_nearby":
            param_value = _parse_integer_literal(arguments[0])
            if param_value is not None:
                decoded = _decode_action2_parameter(
                    param_function, param_value, cargo_table
                )
                if decoded is not None:
                    arguments[0] = decoded[0]
                    replacements.append(
                        (
                            name_start,
                            end,
                            f"{name}({', '.join(arguments)})",
                        )
                    )
                    index = end
            continue
        if len(arguments) != 1:
            continue
        param_value = _parse_integer_literal(arguments[0])
        if param_value is None:
            continue
        decoded = _decode_action2_parameter(
            param_function, param_value, cargo_table
        )
        if decoded is not None:
            replacements.append(
                (name_start, end, f"{name}({', '.join(decoded)})")
            )
            index = end

    for start, end, replacement in reversed(replacements):
        expression = expression[:start] + replacement + expression[end:]
    return expression


def _format_pseudo_operator(expression: str) -> str:
    names = (
        "cmpu",
        "cmps",
        "cmp",
        "ucmp",
        "minu",
        "maxu",
        "mins",
        "maxs",
        "divu",
        "modu",
        "divs",
        "mods",
        "rotu",
        "TSTO",
        "PSTO",
        "hasbit",
        "nhasbit",
        "SHRU",
        "SHR",
        "SHL",
    )

    for name in names:
        pattern = rf"\b{re.escape(name)}\("
        cursor = 0
        while True:
            match = re.search(pattern, expression[cursor:])
            if match is None:
                break
            start = cursor + match.start()
            open_index = start + len(name)
            depth = 0
            end = open_index
            while end < len(expression):
                if expression[end] == "(":
                    depth += 1
                elif expression[end] == ")":
                    depth -= 1
                    if depth == 0:
                        end += 1
                        break
                end += 1
            if end > len(expression):
                break
            inner = expression[open_index + 1:end - 1]
            arguments = _split_expression_arguments(inner)

            if name in {"cmpu", "cmps", "cmp", "ucmp"} and len(arguments) == 2:
                left = _format_pseudo_operator(arguments[0].strip())
                right = _format_pseudo_operator(arguments[1].strip())
                replacement = (
                    f"({left} < {right} ? 0 : "
                    f"({left} == {right} ? 1 : 2))"
                )
            elif name in {"mins", "maxs", "minu", "maxu"} and len(arguments) == 2:
                left = _format_pseudo_operator(arguments[0].strip())
                right = _format_pseudo_operator(arguments[1].strip())
                function = "min" if name in {"mins", "minu"} else "max"
                replacement = f"{function}({left}, {right})"
            elif name in {"divu", "modu", "divs", "mods"} and len(arguments) == 2:
                left = _format_pseudo_operator(arguments[0].strip())
                right = _format_pseudo_operator(arguments[1].strip())
                operator = "/" if name in {"divu", "divs"} else "%"
                replacement = f"({left} {operator} {right})"
            elif name == "rotu" and len(arguments) == 2:
                left = _format_pseudo_operator(arguments[0].strip())
                right = _format_pseudo_operator(arguments[1].strip())
                replacement = (
                    f"(({left} >> {right}) | "
                    f"({left} << (32 - ({right}))))"
                )
            elif name == "TSTO" and len(arguments) == 2:
                value = _format_pseudo_operator(arguments[0].strip())
                address = arguments[1].strip()
                try:
                    address_value = int(
                        address,
                        16 if address.lower().startswith("0x") else 10,
                    )
                except ValueError:
                    address_value = 0
                    address = f"UNKNOWN({address})"
                replacement = (
                    f"STORE_TEMP({value}, {_format_register_address(str(address_value))})"
                    if address_value or address.isdigit()
                    else f"STORE_TEMP({value}, {address})"
                )
            elif name == "PSTO" and len(arguments) == 2:
                value = _format_pseudo_operator(arguments[0].strip())
                address = arguments[1].strip()
                try:
                    address_value = int(
                        address,
                        16 if address.lower().startswith("0x") else 10,
                    )
                except ValueError:
                    address_value = 0
                    address = f"UNKNOWN({address})"
                replacement = (
                    f"STORE_PERM({value}, {_format_register_address(str(address_value))})"
                    if address_value or address.isdigit()
                    else f"STORE_PERM({value}, {address})"
                )
            elif name == "hasbit" and len(arguments) == 2:
                value = _format_pseudo_operator(arguments[0].strip())
                bit = _format_pseudo_operator(arguments[1].strip())
                replacement = f"hasbit({value}, {bit})"
            elif name == "nhasbit" and len(arguments) == 2:
                value = _format_pseudo_operator(arguments[0].strip())
                bit = _format_pseudo_operator(arguments[1].strip())
                replacement = f"!hasbit({value}, {bit})"
            elif name in {"SHRU", "SHR", "SHL"} and len(arguments) == 2:
                left = _format_pseudo_operator(arguments[0].strip())
                right = _format_pseudo_operator(arguments[1].strip())
                operator = "<<" if name == "SHL" else ">>"
                replacement = f"({left} {operator} {right})"
            else:
                cursor = end
                continue

            expression = expression[:start] + replacement + expression[end:]
            cursor = start + len(replacement)

    return expression


# Indeks tabel zmiennych VA2/Action2: (feature, variable_id) -> lista (name, entry).
# Budowany raz przy imporcie modułu, aby uniknąć wielokrotnego iterowania po
# całych tabelach przy każdym wywołaniu context_from_var_spec.
_VARIABLE_TABLE_INDEX: dict[tuple[str, int], list[tuple[str, dict[str, object]]]] = {}

for _vtable_feature, _vtable in VA2_VARIABLE_TABLES.items():
    for _vtable_name, _vtable_entry in _vtable.items():
        _vtable_var_id = _vtable_entry.get("var")
        if isinstance(_vtable_var_id, int):
            _VARIABLE_TABLE_INDEX.setdefault(
                (_vtable_feature, _vtable_var_id), []
            ).append((_vtable_name, _vtable_entry))

for _vtable_feature, _vtable in ACTION2_VARIABLE_TABLES.items():
    for _vtable_name, _vtable_entry in _vtable.items():
        _vtable_var_id = _vtable_entry.get("var")
        if isinstance(_vtable_var_id, int):
            _VARIABLE_TABLE_INDEX.setdefault(
                (_vtable_feature, _vtable_var_id), []
            ).append((_vtable_name, _vtable_entry))



