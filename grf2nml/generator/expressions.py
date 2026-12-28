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



from .expressions_internal import (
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
    _VARIABLE_TABLE_INDEX,
    _VAR_BRACKET_INDEX_RE,
    _char_offset,
    _collect_stores_from_ast,
    _contains_assign_call,
    _contains_conditional_assignment,
    _contains_store_or_assignment,
    _direct_store_call,
    _escape_python_keywords,
    _extract_nested_register_assignments_ast,
    _find_assignment_boundary,
    _flatten_store_sequences,
    _format_load_addresses,
    _format_store_value,
    _format_switch_store_condition,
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
    _replace_address_token,
    _rewrite_temp_perm_address,
    _simplify_nml_expression,
    _split_switch_statements,
    _top_level_comma,
    _transform_assignments_to_calls,
    _unescape_python_keywords,
    _unparse_preserving_hex,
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

    # Etap 1: przygotowanie wyrażenia i kontekstu.
    prepared = _prepare_expression(
        code,
        feature,
        switch_ranges,
        default_range_exists,
        allow_persistent_storage,
        callback_variable_contexts,
        cargo_labels,
        variable_feature,
        variable_index,
        action2_tables,
        format_store_condition,
        acceptance_cargo_ids,
        production_cargo_ids,
    )
    if prepared[0] == "final":
        return prepared[1], prepared[2]

    (
        _,
        expression,
        lookup_feature,
        table,
        allow_persistent_storage,
        original_code,
    ) = prepared

    # Etap 2: ekstrakcja placeholderów zmiennych (var() i var[]).
    expression, var_placeholders = _extract_var_placeholders(
        expression,
        lookup_feature,
        switch_ranges,
        default_range_exists,
        allow_persistent_storage,
        table,
        action2_tables,
    )

    # Etap 3: ekstrakcja zagnieżdżonych operacji store (TEMP/PERM).
    expression, nested_stores, todo_comment, is_unsupported = (
        _extract_nested_stores(expression, var_placeholders, original_code)
    )
    if is_unsupported:
        return expression, todo_comment

    # Etap 4: podział i budowanie instrukcji store.
    result = _split_and_build_stores(
        expression,
        nested_stores,
        var_placeholders,
        format_store_condition,
        todo_comment,
    )
    if result is not None:
        return result

    # Etap 5: finalizacja wynikowego wyrażenia.
    return _finalize_expression(
        expression,
        nested_stores,
        var_placeholders,
        format_store_condition,
        todo_comment,
    )


def _prepare_expression(
    code: object,
    feature: str,
    switch_ranges: list[tuple[int, int]] | None,
    default_range_exists: bool,
    allow_persistent_storage: bool,
    callback_variable_contexts: dict[str, str] | None,
    cargo_labels: CargoTable | dict[int, str] | None,
    variable_feature: str | None,
    variable_index: dict[
        tuple[str, int], list[tuple[str, dict[str, object]]]
    ]
    | None,
    action2_tables: dict[str, dict[str, dict[str, object]]] | None,
    format_store_condition: bool,
    acceptance_cargo_ids: list[int] | None,
    production_cargo_ids: list[int] | None,
) -> tuple:
    """Etap 1: przygotowanie wyrażenia i kontekstu.

    Zwraca ("final", wynik, komentarz_todo) dla wyrażeń wieloinstrukcyjnych
    lub ("prepared", wyrażenie, lookup_feature, tabela_cargo,
    allow_persistent_storage, oryginalny_kod) dla pojedynczej instrukcji.
    """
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
        return ("final", result, todo_comment)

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
    return (
        "prepared",
        expression,
        lookup_feature,
        table,
        allow_persistent_storage,
        original_code,
    )


def _extract_var_placeholders(
    expression: str,
    lookup_feature: str,
    switch_ranges: list[tuple[int, int]] | None,
    default_range_exists: bool,
    allow_persistent_storage: bool,
    table: CargoTable | dict[int, str] | None,
    action2_tables: dict[str, dict[str, dict[str, object]]] | None,
) -> tuple[str, dict[str, str]]:
    """Etap 2: ekstrakcja placeholderów zmiennych (var() i var[]).

    Zamienia wystąpienia var(...) i var[] na placeholdery
    __DECOMP_VAR_N__, a ich sformatowane wartości przechowuje w słowniku.
    Na końcu formatuje nazwane wywołania Action2.
    """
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
    return expression, var_placeholders


def _extract_nested_stores(
    expression: str,
    var_placeholders: dict[str, str],
    original_code: str,
) -> tuple[str, list[tuple[str, str, str]], str | None, bool]:
    """Etap 3: ekstrakcja zagnieżdżonych operacji store (TEMP/PERM).

    Zwraca (wyrażenie, lista_sklepów, komentarz_todo, czy_nieobsługiwane).
    Gdy wyrażenie jest nieobsługiwane (warunkowe/skrócone TEMP/PERM),
    zwraca oryginalny kod i flagę is_unsupported=True.
    """
    nested_stores: list[tuple[str, str, str]] = []
    expression, nested_stores, was_transformed, unsupported = (
        _extract_nested_register_assignments_ast(expression, var_placeholders)
    )

    todo_comment: str | None = None
    if was_transformed:
        todo_comment = _original_expression_todo(original_code)
    elif unsupported:
        todo_lines = original_code.split("\n")
        todo_comment = (
            "// TODO: Nested TEMP/PERM assignments inside conditional "
            "(if/else) or short-circuit expressions cannot be extracted "
            "safely; review the expression below:\n"
            + "\n".join("// " + line for line in todo_lines)
        )
        return original_code, nested_stores, todo_comment, True

    return expression, nested_stores, todo_comment, False


def _split_and_build_stores(
    expression: str,
    nested_stores: list[tuple[str, str, str]],
    var_placeholders: dict[str, str],
    format_store_condition: bool,
    todo_comment: str | None,
) -> tuple[str, str | None] | None:
    """Etap 4: podział wyrażenia na instrukcje store (STORE_TEMP/STORE_PERM).

    Dzieli na znaku "=" na najwyższym poziomie i buduje instrukcje store
    dla każdego celu TEMP/PERM. Zwraca None gdy nie ma instrukcji store do
    zbudowania (wyrażenie nie zawiera przypisań).
    """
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
    if len(assignment_split) <= 1:
        return None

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
        return _normalize_temp_perm_addresses(formatted), todo_comment

    return None


def _finalize_expression(
    expression: str,
    nested_stores: list[tuple[str, str, str]],
    var_placeholders: dict[str, str],
    format_store_condition: bool,
    todo_comment: str | None,
) -> tuple[str, str | None]:
    """Etap 5: finalizacja wynikowego wyrażenia.

    Zamienia odwołania TEMP/PERM[] na LOAD_TEMP/LOAD_PERM, podstawia
    placeholdery zmiennych, normalizuje whitespace, upraszcza wyrażenie NML,
    dodaje zagnieżdżone store przed wyrażeniem głównym, opcjonalnie formatuje
    warunek store i normalizuje adresy TEMP/PERM.
    """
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
    return _normalize_temp_perm_addresses(expression), todo_comment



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
