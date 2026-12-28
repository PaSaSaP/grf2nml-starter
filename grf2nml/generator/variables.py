"""Mapowanie zmiennych VA2/Action2 na nazwy NML i formatowanie wywołań var()."""

from ..cargotable import CargoTable, _coerce_cargo_table
from .ast_helpers import (
    _decode_action2_parameter,
    _format_register_address,
    _literal_integer,
    _matching_delimiter,
    _parse_integer_literal,
    _split_expression_arguments,
    _split_top_level_operator,
    _known_expression_bitmask,
)
from .constants import INDUSTRY_VARIABLE_ALIASES
from .global_variables import resolve_global_var, resolve_global_var_expression
from .loader import ACTION2_VARIABLE_TABLES, VA2_VARIABLE_TABLES


def _entry_range(entry: dict[str, object]) -> tuple[int, int]:
    start = int(entry.get("start", 0))
    return start, start + int(entry.get("size", 32))


def _entry_transform(entry: dict[str, object]) -> tuple[object, object, object, object]:
    return (
        entry.get("value_function"),
        entry.get("value_function_args"),
        entry.get("param_function"),
        entry.get("param_function_args"),
    )


def _table_has_covering_entry(
    variable_id: int,
    start: int,
    mask: int,
    table: dict[str, dict[str, object]] | None,
) -> bool:
    if not table:
        return False
    width = max(mask.bit_length(), 1)
    for entry in table.values():
        if entry.get("var") != variable_id:
            continue
        entry_start = int(entry.get("start", 0))
        entry_end = entry_start + int(entry.get("size", 0))
        if entry_start <= start and start + width <= entry_end:
            return True
    return False


def _range_candidates(
    table: dict[str, dict[str, object]],
    variable_id: int,
    start: int,
    end: int,
) -> list[tuple[str, dict[str, object]]]:
    candidates = []
    for name, entry in table.items():
        if entry.get("var") != variable_id:
            continue
        entry_start, entry_end = _entry_range(entry)
        if entry_start <= start and end <= entry_end:
            candidates.append((name, entry))
    return candidates


def _preferred_range_candidate(
    candidates: list[tuple[str, dict[str, object]]],
    start: int,
) -> tuple[str, dict[str, object]] | None:
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda candidate: (
            _entry_range(candidate[1])[1] - _entry_range(candidate[1])[0],
            candidate[1].get("start", 0) != start,
            candidate[0],
        ),
    )


def _variable_basis_comment(
    feature: str,
    variable_id: int,
    start: int,
    end: int,
    action2_tables: dict[str, dict[str, dict[str, object]]] | None = None,
) -> str:
    table = action2_tables if action2_tables is not None else ACTION2_VARIABLE_TABLES
    names = []
    for name, entry in VA2_VARIABLE_TABLES.get(feature, {}).items():
        if entry.get("var") != variable_id:
            continue
        entry_start, entry_end = _entry_range(entry)
        if entry_start < end and start < entry_end:
            names.append(
                (
                    entry_start <= start and end <= entry_end,
                    entry_start == start,
                    entry_end - entry_start,
                    name,
                )
            )
    if names:
        names.sort(
            key=lambda candidate: (
                not candidate[0],
                not candidate[1],
                candidate[2],
                candidate[3],
            )
        )
        source_name = names[0][3]
        action2_candidates = _range_candidates(
            table.get(feature, {}),
            variable_id,
            start,
            end,
        )
        action2_candidate = _preferred_range_candidate(
            action2_candidates, start
        )
        if action2_candidate is not None:
            target_name = str(
                action2_candidate[1].get("replaced_by") or action2_candidate[0]
            )
            if target_name != source_name:
                return (
                    f" /* based on VA2 variable {source_name}; "
                    f"NML variable {target_name} */"
                )
        return f" /* based on VA2 variable {source_name} */"

    action2_candidates = _range_candidates(
        table.get(feature, {}),
        variable_id,
        start,
        end,
    )
    action2_candidate = _preferred_range_candidate(
        action2_candidates, start
    )
    if action2_candidate is not None:
        target_name = str(
            action2_candidate[1].get("replaced_by") or action2_candidate[0]
        )
        return f" /* based on NML variable {target_name} */"
    return ""


def _raw_var_expression(
    variable: str,
    shift_text: str,
    mask_text: str | None,
    param_text: str | None,
    has_options: bool,
    comment: str = "",
) -> str:
    if has_options:
        parts = [variable, shift_text, mask_text or "0xFFFFFFFF"]
        if param_text is not None:
            parts.append(param_text)
        return f"var[{', '.join(parts)}]{comment}"
    return f"var[{variable}]{comment}"


def _persistent_storage_read(
    register: int,
    shift: int,
    mask: int,
) -> str | None:
    return _register_storage_read("LOAD_PERM", register, shift, mask, 0xFF)


def _register_storage_read(
    loader: str,
    register: int,
    shift: int,
    mask: int,
    max_register: int,
) -> str | None:
    if not 0 <= register <= max_register or not 0 <= shift <= 31:
        return None
    if not 0 <= mask <= 0xFFFFFFFF:
        return None
    if mask == 0:
        return "0"

    load = f"{loader}({_format_register_address(str(register))})"
    if shift == 0 and mask == 0xFFFFFFFF:
        return load

    bit_count = min(mask.bit_length(), 32 - shift)
    extracted = f"getbits({load}, {shift}, {bit_count})"
    extracted_mask = mask & ((1 << bit_count) - 1)
    if extracted_mask != (1 << bit_count) - 1:
        return f"({extracted} & 0x{mask:X})"
    return extracted


def _grf_parameter_read(
    parameter: int,
    shift: int,
    mask: int,
) -> str | None:
    if not 0 <= parameter <= 0xFF or not 0 <= shift <= 31:
        return None
    if not 0 <= mask <= 0xFFFFFFFF:
        return None
    if mask == 0:
        return "0"

    value = f"param[0x{parameter:02X}]"
    if shift == 0 and mask == 0xFFFFFFFF:
        return value

    bit_count = min(mask.bit_length(), 32 - shift)
    extracted = f"getbits({value}, {shift}, {bit_count})"
    extracted_mask = mask & ((1 << bit_count) - 1)
    if extracted_mask != (1 << bit_count) - 1:
        return f"({extracted} & 0x{mask:X})"
    return extracted


def _va2_variable_expression(
    name: str,
    feature: str,
    action2_tables: dict[str, dict[str, dict[str, object]]] | None = None,
) -> str:
    source = VA2_VARIABLE_TABLES.get(feature, {}).get(name)
    if source is None:
        return name
    start, end = _entry_range(source)
    table = action2_tables if action2_tables is not None else ACTION2_VARIABLE_TABLES
    candidates = _range_candidates(
        table.get(feature, {}),
        int(source["var"]),
        start,
        end,
    )
    candidate = _preferred_range_candidate(candidates, start)
    if candidate is None:
        var_text = f"0x{int(source['var']):X}"
        mask = (1 << int(source["size"])) - 1
        raw = _raw_var_expression(
            var_text,
            str(start),
            f"0x{mask:X}",
            None,
            True,
            f" /* based on VA2 variable {name} */",
        )
        return raw

    target_name, target = candidate
    target_start, target_end = _entry_range(target)
    exact_range = (target_start, target_end) == (start, end)
    if target.get("param_function") or target.get("replaced_by"):
        return _raw_var_expression(
            f"0x{int(source['var']):X}",
            str(start),
            f"0x{((1 << int(source['size'])) - 1):X}",
            None,
            True,
            f" /* based on VA2 variable {name} */",
        )

    source_transform = _entry_transform(source)
    target_transform = _entry_transform(target)
    if exact_range and source_transform == target_transform:
        return target_name
    if (
        source_transform == (None, None, None, None)
        and target_transform == (None, None, None, None)
    ):
        return f"getbits({target_name}, {start - target_start}, {end - start})"

    return _raw_var_expression(
        f"0x{int(source['var']):X}",
        str(start),
        f"0x{((1 << int(source['size'])) - 1):X}",
        None,
        True,
        f" /* based on VA2 variable {name} */",
    )


def _format_va2_variable_names(
    expression: str,
    feature: str,
    action2_tables: dict[str, dict[str, dict[str, object]]] | None = None,
) -> str:
    variables = VA2_VARIABLE_TABLES.get(feature, {})
    if not variables:
        return expression

    replacements = []
    index = 0
    while index < len(expression):
        if expression.startswith("/*", index):
            comment_end = expression.find("*/", index + 2)
            index = len(expression) if comment_end < 0 else comment_end + 2
            continue
        if expression.startswith("//", index):
            newline = expression.find("\n", index + 2)
            index = len(expression) if newline < 0 else newline + 1
            continue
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
        if name not in variables:
            continue
        open_index = index
        while open_index < len(expression) and expression[open_index].isspace():
            open_index += 1
        if open_index < len(expression) and expression[open_index] == "(":
            continue
        replacements.append(
            (
                name_start,
                index,
                _va2_variable_expression(name, feature, action2_tables),
            )
        )

    for start, end, replacement in reversed(replacements):
        expression = expression[:start] + replacement + expression[end:]
    return expression


def _parse_value(value: str) -> int | str | None:
    value = value.strip()
    if value.startswith("(") and value.endswith(")"):
        inner = value[1:-1].strip()
        int_value = _parse_integer_literal(inner)
        if int_value is not None:
            return int_value
        return inner  # non-literal parenthesized value
    return _parse_integer_literal(value)


def _parse_var_spec(
    expression: object, default_mask: int = 0xFF
) -> tuple[int, int, int, int | str | None, bool] | None:
    if not isinstance(expression, str):
        return None
    stripped = expression.strip()

    if stripped.startswith("var(") and stripped.endswith(")"):
        inner = stripped[4:-1].strip()
    elif stripped.startswith("var[") and stripped.endswith("]"):
        inner = stripped[4:-1].strip()
    else:
        inner = stripped

    if not inner:
        return None

    arguments = _split_expression_arguments(inner)
    if not arguments:
        return None

    variable_id = _parse_value(arguments[0])
    if not isinstance(variable_id, int):
        return None

    start = 0
    mask = default_mask
    param: int | str | None = None
    mask_explicit = False

    positional = ["shift", "mask", "param"]
    positional_index = 0

    for arg in arguments[1:]:
        if "=" not in arg:
            if positional_index < len(positional):
                key = positional[positional_index]
                value = arg.strip()
                positional_index += 1
            else:
                continue
        else:
            key, _, value = arg.partition("=")
            key = key.strip()
            value = value.strip()
        parsed = _parse_value(value)
        if isinstance(parsed, int):
            if key == "shift":
                start = parsed
            elif key in ("mask", "and", "msk"):
                mask = parsed
                mask_explicit = True
            elif key == "param":
                param = parsed
        elif key == "param":
            param = parsed
        elif key == "shift" and isinstance(parsed, str):
            pass

    return variable_id, start, mask, param, mask_explicit


def _param_function_call(
    name: str,
    entry: dict[str, object],
    param: int | str | None,
    cargo_labels: CargoTable | dict[int, str] | None,
) -> str | None:
    if not isinstance(param, int):
        return None
    param_function = str(entry["param_function"])
    decoded = _decode_action2_parameter(param_function, param, cargo_labels)
    if decoded is None:
        return None
    return f"{name}({', '.join(decoded)})"


def _resolve_storage_or_global(
    variable_id: int,
    start: int,
    mask: int,
    mask_explicit: bool,
    param: int | str | None,
    feature: str,
    variable_table: dict[str, dict[str, object]],
    allow_persistent_storage: bool,
) -> tuple[str | None, str | None]:
    """Rozwiązuje zmienne storage (0x7C/0x7D/0x7F) i globalne.

    Zwraca (wyrażenie_lub_None, storage_error_lub_None).
    Kolejność: persistent storage (0x7C), temp storage (0x7D), GRF parameter
    (0x7F), wyrażenie globalne, zmienna globalna.
    """
    storage_table_entry = _table_has_covering_entry(
        variable_id, start, mask, variable_table
    ) or _table_has_covering_entry(
        variable_id, start, mask, VA2_VARIABLE_TABLES.get(feature, {})
    )

    storage_error: str | None = None

    # Special var: persistent storage (0x7C)
    if variable_id == 0x7C and not storage_table_entry:
        if not allow_persistent_storage:
            storage_error = (
                "Persistent Storage access may use a GRFID from TEMP[0x100]"
            )
        elif not isinstance(param, int):
            storage_error = (
                "Persistent Storage access requires a constant register number"
            )
        else:
            result = _persistent_storage_read(param, start, mask)
            if result is not None:
                return result, None
            storage_error = (
                "Persistent Storage access requires register 0..255, "
                "shift 0..31, and a 32-bit mask"
            )

    # Special var: temp storage (0x7D)
    if variable_id == 0x7D and not storage_table_entry and storage_error is None:
        if not isinstance(param, int):
            storage_error = (
                "Temporary Storage access requires a constant register number"
            )
        else:
            result = _register_storage_read(
                "LOAD_TEMP", param, start, mask, 0x7F
            )
            if result is not None:
                return result, None
            storage_error = (
                "Temporary Storage access requires register 0..127, "
                "shift 0..31, and a 32-bit mask"
            )

    # Special var: GRF parameter (0x7F)
    if variable_id == 0x7F and storage_error is None:
        if not isinstance(param, int):
            storage_error = (
                "GRF parameter access requires a constant parameter number"
            )
        else:
            result = _grf_parameter_read(param, start, mask)
            if result is not None:
                return result, None
            storage_error = (
                "GRF parameter access requires parameter 0..255, "
                "shift 0..31, and a 32-bit mask"
            )

    global_expr = resolve_global_var_expression(
        variable_id,
        start,
        mask,
        mask_explicit,
        param,
        action79=None if feature == "FEAT_GLOBALVARS" else False,
    )
    if global_expr is not None:
        return global_expr, None

    global_result = resolve_global_var(
        variable_id,
        start,
        mask,
        mask_explicit,
        param,
        action79=None if feature == "FEAT_GLOBALVARS" else False,
    )
    if global_result is not None:
        return global_result, None

    return None, storage_error


def _resolve_bare_variable(
    variable_id: int,
    feature: str,
    variable_table: dict[str, dict[str, object]],
) -> str | None:
    """Bare variable bez opcji: używa największego pasującego wpisu."""
    bare_candidates = [
        (name, entry)
        for name, entry in variable_table.get(feature, {}).items()
        if entry.get("var") == variable_id
        and entry.get("start", 0) == 0
        and not entry.get("param_function")
        and not entry.get("replaced_by")
    ]
    if not bare_candidates:
        return None
    largest_size = max(
        int(entry.get("size", 0)) for _, entry in bare_candidates
    )
    largest_candidates = [
        (name, entry)
        for name, entry in bare_candidates
        if int(entry.get("size", 0)) == largest_size
    ]
    if len(largest_candidates) == 1:
        return largest_candidates[0][0]
    return None


def _derive_mask_from_param(
    variable_id: int,
    start: int,
    feature: str,
    variable_table: dict[str, dict[str, object]],
) -> int | None:
    """Wyprowadza maskę z wpisów parametrów, jeśli nie ma jawnej maski."""
    parameter_entries = [
        entry
        for entry in variable_table.get(feature, {}).values()
        if entry.get("var") == variable_id
        and entry.get("start", 0) == start
        and entry.get("param_function")
    ]
    if not parameter_entries:
        return None
    return (1 << int(parameter_entries[0].get("size", 32))) - 1


def _narrow_named_variable(
    variable_id: int,
    feature: str,
    start: int,
    mask: int,
    width: int,
    query_end: int,
    switch_ranges: list[tuple[int, int]],
    default_range_exists: bool,
) -> str | None:
    """Zwęża nazwane zmienne gdy switch ranges mieszczą się w mniejszym wpisie."""
    if (
        not switch_ranges
        or not default_range_exists
        or mask != (1 << width) - 1
        or not all(0 <= low <= high for low, high in switch_ranges)
    ):
        return None

    narrow_candidates = [
        (name, entry)
        for name, entry in ACTION2_VARIABLE_TABLES.get(
            feature, {}
        ).items()
        if entry.get("var") == variable_id
        and entry.get("start", 0) == start
        and start < query_end
        and _entry_range(entry)[1] <= query_end
        and int(entry.get("size", 32)) <= width
        and not entry.get("param_function")
        and not entry.get("replaced_by")
        and not entry.get("value_function")
    ]
    valid_candidates = [
        candidate
        for candidate in narrow_candidates
        if all(
            high < (1 << int(candidate[1].get("size", 32)))
            for _, high in switch_ranges
        )
    ]
    if not valid_candidates:
        return None
    # Prefer the largest entry that still fits the switch domain:
    # for overlapping fields such as HOUSE 0x7D, a 16-bit
    # relative_pos must not be narrowed to its 8-bit prefix.
    largest_size = max(
        int(entry.get("size", 32)) for _, entry in valid_candidates
    )
    largest_candidates = [
        candidate
        for candidate in valid_candidates
        if int(candidate[1].get("size", 32)) == largest_size
    ]
    largest_candidates.sort(key=lambda candidate: candidate[0])
    return largest_candidates[0][0]


def _resolve_action2_candidate(
    variable_id: int,
    start: int,
    mask: int,
    mask_explicit: bool,
    param: int | str | None,
    width: int,
    query_end: int,
    feature: str,
    variable_table: dict[str, dict[str, object]],
    table: CargoTable | dict[int, str] | None,
) -> tuple[str | None, bool]:
    """Rozwiązuje kandydata z tabeli Action2.

    Zwraca (wyrażenie_lub_None, skip_va2_lookup).
    """
    candidates = _range_candidates(
        variable_table.get(feature, {}),
        variable_id,
        start,
        query_end,
    )
    candidate = _preferred_range_candidate(candidates, start)
    if candidate is None:
        return None, False

    name, entry = candidate
    entry_start, entry_end = _entry_range(entry)
    exact_range = (entry_start, entry_end) == (start, query_end)
    full_mask = mask == (1 << width) - 1

    if entry.get("param_function"):
        if entry.get("replaced_by"):
            return None, True
        base = _param_function_call(name, entry, param, table)
        if base is None:
            return None, True
        if exact_range and full_mask:
            return base, False
        if width > 0:
            relative_start = start - entry_start
            extracted = f"getbits({base}, {relative_start}, {width})"
            if mask != (1 << width) - 1:
                extracted = f"({extracted} & 0x{mask:X})"
            return extracted, False
        return None, True

    if param is not None and (
        "param" not in entry or not isinstance(param, int)
    ):
        # Plain fixed `param` entries (HOUSE 0x7D coordinates) are
        # direct variables; any integer parameter selects them.
        return None, True

    if not entry.get("param_function") and not entry.get("replaced_by"):
        if exact_range and full_mask:
            return name, False
        if not entry.get("value_function"):
            relative_start = start - entry_start
            extracted = f"getbits({name}, {relative_start}, {width})"
            if mask != (1 << width) - 1:
                extracted = f"({extracted} & 0x{mask:X})"
            return extracted, False
        return None, True

    return None, True


def _resolve_va2_variable(
    variable_id: int,
    start: int,
    mask: int,
    switch_ranges: list[tuple[int, int]] | None,
    feature: str,
) -> str | None:
    """Lookup w tabeli VA2."""
    table = VA2_VARIABLE_TABLES.get(feature, {})
    for name, entry in table.items():
        if entry.get("var") != variable_id:
            continue
        entry_start, entry_end = _entry_range(entry)
        if entry_start <= start and start + max(mask.bit_length(), 1) <= entry_end:
            if switch_ranges:
                fits = all(
                    entry_start <= low and high <= entry_end
                    for low, high in switch_ranges
                )
                if not fits:
                    continue
            entry_width = entry_end - entry_start
            accessed_width = max(mask.bit_length(), 1)
            full_mask = mask == (1 << entry_width) - 1
            if start == entry_start and accessed_width == entry_width and full_mask:
                return name
            return f"getbits({name}, {start - entry_start}, {accessed_width})"
    return None


def _emit_raw_variable(
    variable_id: int,
    start: int,
    mask: int,
    param: int | str | None,
    mask_valid: bool,
    storage_error: str | None,
    feature: str,
    action2_tables: dict[str, dict[str, dict[str, object]]] | None,
) -> str:
    """Buduje surowe wyrażenie zmiennej z komentarzem podstawy."""
    if isinstance(param, str):
        param_text = str(param)
    elif isinstance(param, int):
        param_text = str(param)
    else:
        param_text = None

    end_for_comment = (
        start + mask.bit_length()
        if mask_valid and start >= 0
        else start + 1
    )
    comment = _variable_basis_comment(
        feature,
        variable_id,
        start,
        max(end_for_comment, start + 1),
        action2_tables,
    )
    if storage_error:
        comment = f" /* TODO: {storage_error} */" + comment
    var_text = f"0x{variable_id:X}"
    mask_text = f"0x{mask:X}"
    return _raw_var_expression(
        var_text, str(start), mask_text, param_text, True, comment
    )


def _format_var_inner(
    inner: str,
    feature: str,
    switch_ranges: list[tuple[int, int]] | None = None,
    default_range_exists: bool = False,
    allow_persistent_storage: bool = True,
    cargo_labels: CargoTable | dict[int, str] | None = None,
    action2_tables: dict[str, dict[str, dict[str, object]]] | None = None,
) -> str:
    table = _coerce_cargo_table(cargo_labels)
    variable_table = (
        action2_tables if action2_tables is not None else ACTION2_VARIABLE_TABLES
    )
    spec = _parse_var_spec(inner, default_mask=0xFFFFFFFF)
    if spec is None:
        return inner

    variable_id, start, mask, param, mask_explicit = spec

    # Tier 1: storage (0x7C/0x7D/0x7F) i zmienne globalne.
    result, storage_error = _resolve_storage_or_global(
        variable_id,
        start,
        mask,
        mask_explicit,
        param,
        feature,
        variable_table,
        allow_persistent_storage,
    )
    if result is not None:
        return result

    # Tier 2: bare variable bez opcji.
    if storage_error is None and not mask_explicit and param is None:
        bare_result = _resolve_bare_variable(variable_id, feature, variable_table)
        if bare_result is not None:
            return bare_result

    # Tier 3: wywód maski z parametrów.
    if storage_error is None and not mask_explicit and param is not None:
        derived_mask = _derive_mask_from_param(
            variable_id, start, feature, variable_table
        )
        if derived_mask is not None:
            mask = derived_mask

    mask_valid = 0 <= mask <= 0xFFFFFFFF
    skip_va2_lookup = False

    # Tier 4: wąskie nazwane zmienne, kandydaci Action2, lookup VA2.
    if storage_error is None and mask_valid and start >= 0:
        width = mask.bit_length()
        query_end = start + width

        # Tier 4a: zwężenie nazwanej zmiennej dla switch ranges.
        narrow_result = _narrow_named_variable(
            variable_id,
            feature,
            start,
            mask,
            width,
            query_end,
            switch_ranges or [],
            default_range_exists,
        )
        if narrow_result is not None:
            return narrow_result

        # Tier 4b: kandydaci Action2.
        action2_result, skip_va2 = _resolve_action2_candidate(
            variable_id,
            start,
            mask,
            mask_explicit,
            param,
            width,
            query_end,
            feature,
            variable_table,
            table,
        )
        if action2_result is not None:
            return action2_result
        skip_va2_lookup = skip_va2_lookup or skip_va2

    # Tier 5: lookup w tabeli VA2.
    if storage_error is None and not skip_va2_lookup:
        va2_result = _resolve_va2_variable(
            variable_id, start, mask, switch_ranges, feature
        )
        if va2_result is not None:
            return va2_result

    # Tier 6: surowe wyrażenie zmiennej z komentarzem podstawy.
    return _emit_raw_variable(
        variable_id,
        start,
        mask,
        param,
        mask_valid,
        storage_error,
        feature,
        action2_tables,
    )


def _format_var_expression(
    variable_id: int,
    feature: str,
    shift: int = 0,
    mask: int = 0xFFFFFFFF,
    cargo_labels: CargoTable | dict[int, str] | None = None,
    action2_tables: dict[str, dict[str, dict[str, object]]] | None = None,
) -> str:
    table = _coerce_cargo_table(cargo_labels)
    spec = (variable_id, shift, mask, None)
    inner = f"0x{variable_id:X}, shift={shift}, and=0x{mask:X}"
    return _format_var_inner(
        inner,
        feature,
        cargo_labels=table,
        action2_tables=action2_tables,
    )


def _variable_name_map_between_features(source_feature, target_feature, tables=None):
    if tables is None:
        from .loader import ACTION2_VARIABLE_TABLES
        tables = ACTION2_VARIABLE_TABLES
    table_source = tables.get(source_feature, {})
    table_target = tables.get(target_feature, {})
    target_by_var = {}
    for name, entry in table_target.items():
        var_id = entry.get('var')
        if isinstance(var_id, int):
            target_by_var.setdefault(var_id, name)
    result = {}
    for name, entry in table_source.items():
        var_id = entry.get('var')
        if isinstance(var_id, int) and var_id in target_by_var:
            result[name] = target_by_var[var_id]
    return result
