"""Formatowanie i generowanie wyrażeń przełączników (switch) na składnię NML."""

from .expression_utils import (
  format_store_value,
  map_cargo_token,
  map_cargo_tokens_in_expr,
  top_level_comma,
)


def __getattr__(name: str):
  """Lazily re-export deprecated textual fallback helpers."""
  if name in {"extract_nested_stores", "split_and_build_stores"}:
    from . import switch_fallback

    return getattr(switch_fallback, name)
  raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


import ast

from .switch_expression_serializer import serialize_switch_expression

import copy

import re

from ..cargotable import CargoTable, coerce_cargo_table, resolve_cargo_label


from .ast_helpers import (
  ast_integer,
  decode_action2_parameter,
  find_call_end,
  format_register_address,
  literal_integer,
  matching_delimiter,
  parse_integer_literal,
  split_expression_arguments,
  split_top_level_operator,
  known_expression_bitmask,
)


from .constants import (
  ACTION2_FEATURE_PARENTS,
  CALLBACK_VARIABLE_CONSTANT_CONTEXTS,
  CONSTANT_CONTEXT_PREFERENCES,
  CONSTANT_CONTEXT_PREFIXES,
  INDUSTRY_VARIABLE_ALIASES,
  VARIABLE_CONSTANT_CONTEXTS,
)


from .expression_context import (
  action2_variable_feature,
  constant_context_for_expression,
  global_constant_name,
  variable_constant_context,
)


from .expression_stores import (
  _CARGO_TOKEN_RE,
  _FORMAT_EXPRESSION_CONSTANTS_CACHE,
  _GROUND_SPRITE_FAMILIES,
  _LOAD_ADDRESS_CALL_RE,
  _NUMBER_ADDRESS_RE,
  _PYTHON_KEYWORD_ARG_RE,
  _SLOPE_OFFSET_TO_NAME,
  _STEEP_SLOPES,
  _TEMP_PERM_CALL_RE,
  _VAR_BRACKET_INDEX_RE,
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


def format_ground_sprite(value: int) -> str | None:
  for base, name in _GROUND_SPRITE_FAMILIES.items():
    offset = value - base
    if 0 <= offset <= 18:
      slope_name = _SLOPE_OFFSET_TO_NAME.get(offset)
      if slope_name is None:
        return name
      return f"{name} + slope_to_sprite_offset({slope_name})"
  return None


def format_contextual_constant(
  value: int,
  context: str | None,
  fallback: str | None = None,
) -> str:
  if context == "ground_sprite":
    formatted = format_ground_sprite(value)
    if formatted is not None:
      return formatted
  name = global_constant_name(value, context)
  if name is not None:
    return name
  return fallback if fallback is not None else str(value)


def format_expression_constants(
  code: str,
  feat_feature: str,
  callback_variable_contexts: dict[str, str] | None = None,
  cargo_labels: CargoTable | dict[int, str] | None = None,
  variable_index: dict[tuple[str, int], list[tuple[str, dict[str, object]]]] | None = None,
) -> str:
  table = coerce_cargo_table(cargo_labels)
  if table is not None:
    code = normalize_var_bracket_expression(code)
  cargo_key = None if table is None else tuple(sorted(table.labels.items()))
  cvc_key = frozenset(callback_variable_contexts.items()) if callback_variable_contexts else None
  cache_key = (
    code,
    feat_feature,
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
    left_integer = ast_integer(left)
    right_integer = ast_integer(right)
    if right_integer is not None:
      context = constant_context_for_expression(
        left,
        feat_feature,
        [(right_integer, right_integer)],
        callback_variable_contexts,
        variable_index,
      )
      integer = right_integer
      candidate = right
    else:
      context = constant_context_for_expression(
        right,
        feat_feature,
        [(left_integer, left_integer)] if left_integer is not None else None,
        callback_variable_contexts,
        variable_index,
      )
      integer = left_integer
      candidate = left
    if context is None or integer is None:
      continue
    constant_name = global_constant_name(integer, context)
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


def _build_switch_expression_status(
  expression: str,
  lookup_feature: str,
  switch_ranges: list[tuple[int, int]] | None,
  default_range_exists: bool,
  allow_persistent_storage: bool,
  table: CargoTable | dict[int, str] | None,
  action2_tables: dict[str, dict[str, dict[str, object]]] | None,
  original_code: str,
  format_store_condition: bool,
) -> tuple[tuple[str, str | None] | None, str | None]:
  from .switch_stores import build_switch_expression_ast_status

  return build_switch_expression_ast_status(
    expression,
    lookup_feature,
    switch_ranges,
    default_range_exists,
    allow_persistent_storage,
    table,
    action2_tables,
    original_code,
    format_store_condition,
  )


def _switch_unsupported_todo(reason: str, original_code: str) -> str:
  detail = reason.removeprefix("invalid switch code: ")
  return (
    "// TODO: Switch code cannot be represented by the AST boundary; "
    f"reason: {detail}\n"
    "// Original expression (not emitted):\n" + "\n".join("// " + line for line in (original_code.splitlines() or [""]))
  )


def _has_temp_perm_assignment(expression: str) -> bool:
  return re.search(r"\b(?:TEMP|PERM)\s*\[[^\]]*\]\s*=(?!=)", expression) is not None


def _needs_text_pseudo_boundary(expression: str) -> bool:
  """Return True for NML pseudo syntax retained by the string compatibility API.

  ``cmpu``/``minu``/``maxs``/etc. are lowered to NML ``?:`` expressions and
  logical negation is written as ``!``. The main Switch generator normalizes
  them to AST; the string compatibility API retains this narrow text boundary.
  """

  if _has_temp_perm_assignment(expression):
    return False
  return re.search(r"\?(?::|\s)", expression) is not None or re.search(r"!(?!=)", expression) is not None


def _format_text_pipeline(
  expression: str,
  lookup_feature: str,
  switch_ranges: list[tuple[int, int]] | None,
  default_range_exists: bool,
  allow_persistent_storage: bool,
  table: CargoTable | dict[int, str] | None,
  action2_tables: dict[str, dict[str, dict[str, object]]] | None,
  original_code: str,
  format_store_condition: bool,
) -> tuple[str, str | None]:
  if _needs_text_pseudo_boundary(expression):
    expression, var_placeholders = extract_var_placeholders(
      expression,
      lookup_feature,
      switch_ranges,
      default_range_exists,
      allow_persistent_storage,
      table,
      action2_tables,
    )
    return finalize_expression(
      expression,
      [],
      var_placeholders,
      format_store_condition,
      None,
    )

  expression, var_placeholders = extract_var_placeholders(
    expression,
    lookup_feature,
    switch_ranges,
    default_range_exists,
    allow_persistent_storage,
    table,
    action2_tables,
  )

  from . import switch_stores

  built = switch_stores.build_switch_expression(
    expression,
    var_placeholders,
    original_code,
    format_store_condition,
  )
  if built is not None:
    return built

  return finalize_expression(
    expression,
    [],
    var_placeholders,
    format_store_condition,
    None,
  )


def format_switch_expression(
  code: object,
  feat_feature: str = "",
  switch_ranges: list[tuple[int, int]] | None = None,
  default_range_exists: bool = False,
  allow_persistent_storage: bool = True,
  callback_variable_contexts: dict[str, str] | None = None,
  cargo_labels: CargoTable | dict[int, str] | None = None,
  variable_feature: str | None = None,
  variable_index: dict[tuple[str, int], list[tuple[str, dict[str, object]]]] | None = None,
  action2_tables: dict[str, dict[str, dict[str, object]]] | None = None,
  format_store_condition: bool = False,
  acceptance_cargo_ids: list[int] | None = None,
  production_cargo_ids: list[int] | None = None,
) -> tuple[str, str | None]:
  if not isinstance(code, str):
    return str(code), "// TODO: Cannot convert non-string switch expression"

  # Etap 1: przygotowanie wyrażenia i kontekstu.
  prepared = prepare_expression(
    code,
    feat_feature,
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

  if (
    "/*" in expression
    and not _has_temp_perm_assignment(expression)
    and not re.search(r"\b(?:TEMP|PERM)\s*\[", expression)
  ):
    expression, var_placeholders = extract_var_placeholders(
      expression,
      lookup_feature,
      switch_ranges,
      default_range_exists,
      allow_persistent_storage,
      table,
      action2_tables,
    )
    return finalize_expression(expression, [], var_placeholders, format_store_condition, None)

  # The AST is authoritative for any expression containing TEMP/PERM or stores.
  # If it cannot represent the code, return an explicit TODO instead of falling
  # through to textual instruction splitting.
  built, reason = _build_switch_expression_status(
    expression,
    lookup_feature,
    switch_ranges,
    default_range_exists,
    allow_persistent_storage,
    table,
    action2_tables,
    original_code,
    format_store_condition,
  )
  if built is not None:
    built_expression, built_todo = built
    if _needs_text_pseudo_boundary(expression):
      return _format_text_pipeline(
        expression,
        lookup_feature,
        switch_ranges,
        default_range_exists,
        allow_persistent_storage,
        table,
        action2_tables,
        original_code,
        format_store_condition,
      )
    if built_todo is not None and built_expression == original_code and "semantics preserved" not in built_todo:
      built_expression = "0"
    return built_expression, built_todo
  if reason != "no_store":
    if reason.startswith("invalid switch code:") and _needs_text_pseudo_boundary(expression):
      built = _format_text_pipeline(
        expression,
        lookup_feature,
        switch_ranges,
        default_range_exists,
        allow_persistent_storage,
        table,
        action2_tables,
        original_code,
        format_store_condition,
      )
      if built[1] is None:
        return built
    return "0", _switch_unsupported_todo(reason, original_code)

  # Valid expressions without TEMP/PERM retain the existing text formatter so
  # constant/Action2 spelling rules stay stable. This is not a store fallback:
  # the AST classifier already proved there is no TEMP/PERM access.
  return _format_text_pipeline(
    expression,
    lookup_feature,
    switch_ranges,
    default_range_exists,
    allow_persistent_storage,
    table,
    action2_tables,
    original_code,
    format_store_condition,
  )


def format_switch_expression_ast(
  code_ast: ast.AST,
  feat_feature: str = "",
  switch_ranges: list[tuple[int, int]] | None = None,
  default_range_exists: bool = False,
  allow_persistent_storage: bool = True,
  callback_variable_contexts: dict[str, str] | None = None,
  cargo_labels: CargoTable | dict[int, str] | None = None,
  variable_feature: str | None = None,
  variable_index: dict[tuple[str, int], list[tuple[str, dict[str, object]]]] | None = None,
  action2_tables: dict[str, dict[str, dict[str, object]]] | None = None,
  format_store_condition: bool = False,
  acceptance_cargo_ids: list[int] | None = None,
  production_cargo_ids: list[int] | None = None,
  original_code: str | None = None,
  source_code_for_literals: str | None = None,
) -> tuple[str, str | None]:
  """Format a switch expression already represented as an AST.

  All expression decisions and rewrites operate on a copy of the AST. Source
  text is normalized only as a literal-spelling sidecar; it is never parsed.
  """
  if not isinstance(code_ast, ast.AST):
    return "0", "// TODO: Cannot convert non-AST switch expression"

  allow_persistent_storage = allow_persistent_storage and feat_feature != "TOWN"
  source_code = source_code_for_literals if source_code_for_literals is not None else original_code
  module = code_ast if isinstance(code_ast, ast.Module) else ast.Module(body=[ast.Expr(value=code_ast)], type_ignores=[])
  try:
    from .switch_code import prepare_switch_code_for_parse
    from .switch_expression_ast import prepare_switch_expression_ast
    from .switch_stores import (
      _extract_var_placeholders_from_ast,
      build_switch_expression_from_ast,
    )

    source = prepare_switch_code_for_parse(source_code) if source_code is not None else None
    transformed_ast, name_replacements = prepare_switch_expression_ast(
      module,
      source=source,
      feature=feat_feature,
      variable_feature=variable_feature or feat_feature,
      switch_ranges=switch_ranges,
      default_range_exists=default_range_exists,
      allow_persistent_storage=allow_persistent_storage,
      cargo_labels=cargo_labels,
      action2_tables=action2_tables,
      variable_index=variable_index,
      callback_variable_contexts=callback_variable_contexts,
      acceptance_cargo_ids=acceptance_cargo_ids,
      production_cargo_ids=production_cargo_ids,
    )
    if not isinstance(transformed_ast, ast.Module):
      transformed_ast = ast.Module(
        body=[ast.Expr(value=transformed_ast)],
        type_ignores=[],
      )
    built, reason = build_switch_expression_from_ast(
      transformed_ast,
      variable_feature or feat_feature,
      switch_ranges,
      default_range_exists,
      allow_persistent_storage,
      cargo_labels,
      action2_tables,
      original_code or source_code or "",
      source,
    )
    if built is None:
      if reason == "no_store":
        transformed_ast, var_replacements, var_error = _extract_var_placeholders_from_ast(
          transformed_ast,
          source,
          variable_feature or feat_feature,
          switch_ranges,
          default_range_exists,
          allow_persistent_storage,
          cargo_labels,
          action2_tables,
        )
        if var_error is not None:
          return "0", _switch_unsupported_todo(var_error, original_code or source_code or "")
        expression_ast = transformed_ast
      else:
        if reason == "conditional assignment":
          from .switch_stores import _conditional_todo

          return "0", _conditional_todo(original_code or source_code or "")
        return "0", _switch_unsupported_todo(
          reason or "unsupported switch expression",
          original_code or source_code or "",
        )
    else:
      expression_ast = copy.deepcopy(built.expression)
      var_replacements = built.var_replacements
      todo_comment = built.todo_comment

    name_replacements.update(var_replacements)

    if format_store_condition:
      reserved_names = {
        node.id
        for node in ast.walk(expression_ast)
        if isinstance(node, ast.Name)
      }
      reserved_names.update(
        node.value
        for node in ast.walk(expression_ast)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
      )
      for store in (node for node in ast.walk(expression_ast) if direct_store_call(node) is not None):
        call = direct_store_call(store)
        if call is None:
          continue
        try:
          value = ast.literal_eval(call.args[0])
        except (TypeError, ValueError, SyntaxError):
          continue
        if not isinstance(value, int) or isinstance(value, bool):
          continue
        name = f"__DECOMP_STORE_VALUE_{len(name_replacements)}__"
        while name in reserved_names or (source is not None and name in source):
          name = f"_{name}"
        reserved_names.add(name)
        name_replacements[name] = format_store_value(value)
        replacement = ast.Name(id=name, ctx=ast.Load())
        ast.copy_location(replacement, call.args[0])
        call.args[0] = replacement
      ast.fix_missing_locations(expression_ast)

    serialized = serialize_switch_expression(
      expression_ast,
      source or "",
      name_replacements=name_replacements,
    )
    return serialized, todo_comment if built is not None else None
  except (ValueError, TypeError) as exc:
    return "0", _switch_unsupported_todo(str(exc), original_code or source_code or "")


def prepare_expression(
  code: object,
  feat_feature: str,
  switch_ranges: list[tuple[int, int]] | None,
  default_range_exists: bool,
  allow_persistent_storage: bool,
  callback_variable_contexts: dict[str, str] | None,
  cargo_labels: CargoTable | dict[int, str] | None,
  variable_feature: str | None,
  variable_index: dict[tuple[str, int], list[tuple[str, dict[str, object]]]] | None,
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

  table = coerce_cargo_table(cargo_labels)
  if table is not None:
    code = normalize_var_bracket_expression(code)
  expression = normalize_var_bracket_expression_3(code.strip())
  lookup_feature = variable_feature or feat_feature
  # TOWN is the legacy singular alias and keeps the conservative raw
  # persistent-storage behavior; FEAT_TOWNS supports persistent storage.
  allow_persistent_storage = allow_persistent_storage and feat_feature != "TOWN"
  statements = split_switch_statements(expression)
  if len(statements) > 1:
    formatted_statements = []
    has_todo = False
    for index, statement in enumerate(statements):
      formatted, todo = format_switch_expression(
        statement,
        feat_feature,
        switch_ranges if index == len(statements) - 1 else None,
        default_range_exists if index == len(statements) - 1 else False,
        allow_persistent_storage,
        callback_variable_contexts,
        table,
        variable_feature,
        variable_index,
        action2_tables,
        format_store_condition=format_store_condition and contains_store_or_assignment(statement),
        acceptance_cargo_ids=acceptance_cargo_ids,
        production_cargo_ids=production_cargo_ids,
      )
      formatted_statements.append(formatted)
      if todo is not None:
        has_todo = True
    flat_parts = flatten_store_sequences(formatted_statements)
    result = "[" + ", ".join(flat_parts) + "]"
    todo_comment = original_expression_todo(original_code) if has_todo else None
    return ("final", result, todo_comment)

  expression = format_expression_constants(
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
  is_parent_scope = variable_feature is not None and variable_feature != feat_feature
  if not is_parent_scope:
    for old_name, modern_expression in INDUSTRY_VARIABLE_ALIASES.items():
      expression = re.sub(
        rf"\b{re.escape(old_name)}\b",
        modern_expression,
        expression,
      )
  else:
    name_map = variable_name_map_between_features(feat_feature, variable_feature)
    for old_name, new_name in name_map.items():
      expression = re.sub(
        rf"\b{re.escape(old_name)}\b",
        new_name,
        expression,
      )
  if acceptance_cargo_ids is not None or production_cargo_ids is not None:
    expression = map_cargo_tokens_in_expr(
      expression,
      acceptance_cargo_ids,
      production_cargo_ids,
      table,
    )
  expression = format_va2_variable_names(expression, lookup_feature, action2_tables)
  expression = format_pseudo_operator(expression)
  return (
    "prepared",
    expression,
    lookup_feature,
    table,
    allow_persistent_storage,
    original_code,
  )


def extract_var_placeholders(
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
    inner = expression[open_index + 1 : end - 1]
    placeholder = f"__DECOMP_VAR_{len(var_placeholders)}__"
    var_placeholders[placeholder] = format_var_inner(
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

    arguments = split_expression_arguments(expression[open_index + 1 : end - 1])
    variable_id = parse_integer_literal(arguments[0]) if arguments else None
    if len(arguments) == 4 and variable_id in {0x7C, 0x7D, 0x7F}:
      var_arguments = f"{arguments[0]}, shift={arguments[1]}, and={arguments[2]}, param=({arguments[3]})"
      placeholder = f"__DECOMP_VAR_{len(var_placeholders)}__"
      var_placeholders[placeholder] = format_var_inner(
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
  expression = format_named_action2_calls(expression, lookup_feature, table)
  return expression, var_placeholders


def finalize_expression(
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
    lambda match: f"LOAD_{match.group(1)}({format_register_address(match.group(2))})",
    expression,
  )
  for placeholder, formatted in var_placeholders.items():
    expression = expression.replace(placeholder, formatted)
  expression = re.sub(r"\s+", " ", expression).strip()
  expression = simplify_nml_expression(expression)

  # Dodaj zagnieżdżone sklepy przed wyrażeniem głównym
  if nested_stores:
    parts = [f"{function}({value_expression}, {address})" for function, value_expression, _, address in nested_stores]
    parts.append(expression)
    expression = "[" + ", ".join(parts) + "]"

  if format_store_condition:
    expression = format_switch_store_condition(expression)
  return normalize_temp_perm_addresses(expression), todo_comment


def format_named_action2_calls(
  expression: str,
  feat_feature: str,
  cargo_labels: CargoTable | dict[int, str] | None = None,
) -> str:
  cargo_table = coerce_cargo_table(cargo_labels)
  table = ACTION2_VARIABLE_TABLES.get(feat_feature, {})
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
    while index < len(expression) and (expression[index].isalnum() or expression[index] == "_"):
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
    end = find_call_end(expression, open_index)
    if end is None:
      continue

    arguments = split_expression_arguments(expression[open_index + 1 : end - 1])
    param_function = str(entry["param_function"])
    if not arguments:
      continue
    if param_function == "cargo_accepted_nearby":
      param_value = parse_integer_literal(arguments[0])
      if param_value is not None:
        decoded = decode_action2_parameter(param_function, param_value, cargo_table)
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
    param_value = parse_integer_literal(arguments[0])
    if param_value is None:
      continue
    decoded = decode_action2_parameter(param_function, param_value, cargo_table)
    if decoded is not None:
      replacements.append((name_start, end, f"{name}({', '.join(decoded)})"))
      index = end

  for start, end, replacement in reversed(replacements):
    expression = expression[:start] + replacement + expression[end:]
  return expression


def format_pseudo_operator(expression: str) -> str:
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
      inner = expression[open_index + 1 : end - 1]
      arguments = split_expression_arguments(inner)

      if name in {"cmpu", "cmps", "cmp", "ucmp"} and len(arguments) == 2:
        left = format_pseudo_operator(arguments[0].strip())
        right = format_pseudo_operator(arguments[1].strip())
        replacement = f"({left} < {right} ? 0 : ({left} == {right} ? 1 : 2))"
      elif name in {"mins", "maxs", "minu", "maxu"} and len(arguments) == 2:
        left = format_pseudo_operator(arguments[0].strip())
        right = format_pseudo_operator(arguments[1].strip())
        function = "min" if name in {"mins", "minu"} else "max"
        replacement = f"{function}({left}, {right})"
      elif name in {"divu", "modu", "divs", "mods"} and len(arguments) == 2:
        left = format_pseudo_operator(arguments[0].strip())
        right = format_pseudo_operator(arguments[1].strip())
        operator = "/" if name in {"divu", "divs"} else "%"
        replacement = f"({left} {operator} {right})"
      elif name == "rotu" and len(arguments) == 2:
        left = format_pseudo_operator(arguments[0].strip())
        right = format_pseudo_operator(arguments[1].strip())
        replacement = f"(({left} >> {right}) | ({left} << (32 - ({right}))))"
      elif name == "TSTO" and len(arguments) == 2:
        value = format_pseudo_operator(arguments[0].strip())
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
          f"STORE_TEMP({value}, {format_register_address(str(address_value))})"
          if address_value or address.isdigit()
          else f"STORE_TEMP({value}, {address})"
        )
      elif name == "PSTO" and len(arguments) == 2:
        value = format_pseudo_operator(arguments[0].strip())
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
          f"STORE_PERM({value}, {format_register_address(str(address_value))})"
          if address_value or address.isdigit()
          else f"STORE_PERM({value}, {address})"
        )
      elif name == "hasbit" and len(arguments) == 2:
        value = format_pseudo_operator(arguments[0].strip())
        bit = format_pseudo_operator(arguments[1].strip())
        replacement = f"hasbit({value}, {bit})"
      elif name == "nhasbit" and len(arguments) == 2:
        value = format_pseudo_operator(arguments[0].strip())
        bit = format_pseudo_operator(arguments[1].strip())
        replacement = f"!hasbit({value}, {bit})"
      elif name in {"SHRU", "SHR", "SHL"} and len(arguments) == 2:
        left = format_pseudo_operator(arguments[0].strip())
        right = format_pseudo_operator(arguments[1].strip())
        operator = "<<" if name == "SHL" else ">>"
        replacement = f"({left} {operator} {right})"
      else:
        cursor = end
        continue

      expression = expression[:start] + replacement + expression[end:]
      cursor = start + len(replacement)

  return expression


# --- Functions moved from expressions_internal.py ---


def split_switch_statements(code: str) -> list[str]:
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


def normalize_var_bracket_expression(expression: str) -> str:
  """Zamień zapis ``var[...]`` na ``var(...)`` dla tabeli cargo.

  Optymalizator przełączników potrafi zwrócić zapis ``var[...]``; bez
  normalizacji parametr cargo w nim nie zostałby zastąpiony etykietą.
  """
  stripped = expression.strip()
  if not (stripped.startswith("var[") and stripped.endswith("]")):
    return expression
  parts = split_expression_arguments(stripped[4:-1].strip())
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


def normalize_var_bracket_expression_3(expression: str) -> str:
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

    arguments = split_expression_arguments(expression[open_index + 1 : end - 1])
    if len(arguments) == 1 and _VAR_BRACKET_INDEX_RE.match(arguments[0].strip()) is not None:
      variable = int(arguments[0].strip(), 0)
      if resolve_global_var(variable, 0, 0xFFFFFFFF, True, None) is not None:
        replacement = f"var({arguments[0].strip()})"
        rebuilt.append(expression[cursor:start])
        rebuilt.append(replacement)
        cursor = end
        continue
    if len(arguments) == 4 and _VAR_BRACKET_INDEX_RE.match(arguments[0].strip()) is not None:
      variable, shift, mask_value, param_value = (part.strip() for part in arguments)
      if _VAR_BRACKET_INDEX_RE.match(shift) is not None and _VAR_BRACKET_INDEX_RE.match(mask_value) is not None:
        param_text = param_value if param_value.startswith("(") and param_value.endswith(")") else f"({param_value})"
        replacement = f"var({variable}, shift={shift}, and={mask_value}, param={param_text})"
        rebuilt.append(expression[cursor:start])
        rebuilt.append(replacement)
        cursor = end
        continue
      rebuilt.append(expression[cursor:end])
      cursor = end
      continue
    if len(arguments) == 3 and all(_VAR_BRACKET_INDEX_RE.match(argument.strip()) is not None for argument in arguments):
      variable, shift, mask = (argument.strip() for argument in arguments)
      replacement = f"var({variable}, shift={shift}, and={mask})"
      rebuilt.append(expression[cursor:start])
      rebuilt.append(replacement)
    else:
      rebuilt.append(expression[cursor:end])
    cursor = end
  return "".join(rebuilt)


def direct_store_call(expression: ast.AST) -> ast.Call | None:
  if (
    isinstance(expression, ast.Call)
    and isinstance(expression.func, ast.Name)
    and expression.func.id in {"STORE_TEMP", "STORE_PERM"}
    and len(expression.args) == 2
    and not expression.keywords
  ):
    return expression
  return None


def unparse_preserving_hex(source: str, node: ast.AST) -> str:
  """Unparse AST while keeping hex integer literals from their original text."""
  if not isinstance(node, ast.AST):
    return ast.unparse(node)

  replacements: dict[str, str] = {}
  counter = 0

  def rewrite(current: ast.AST) -> ast.AST:
    nonlocal counter
    if isinstance(current, ast.Constant) and isinstance(current.value, int) and not isinstance(current.value, bool):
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
  if replacements:
    pattern = re.compile(
      r"(?<![A-Za-z0-9_])(" + "|".join(re.escape(key) for key in sorted(replacements, key=len, reverse=True)) + r")(?![A-Za-z0-9_])"
    )
    text = pattern.sub(lambda match: replacements[match.group(1)], text)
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


def format_switch_store_condition(expression: str) -> str:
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
    call = direct_store_call(node)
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
    edits.append((start, end, format_store_value(value)))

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


def is_direct_store_condition(code: object) -> bool:
  if not isinstance(code, str):
    return False
  statements = split_switch_statements(code.strip())
  if len(statements) != 1:
    return False
  try:
    tree = ast.parse(statements[0].strip(), mode="eval")
  except SyntaxError:
    return False
  return direct_store_call(tree.body) is not None


def is_single_temp_perm_assignment(code: str) -> bool:
  statements = split_switch_statements(code.strip())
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


def contains_store_or_assignment(code: object) -> bool:
  if not isinstance(code, str):
    return False
  for statement in split_switch_statements(code.strip()):
    if not statement:
      continue
    try:
      tree = ast.parse(statement.strip(), mode="eval")
    except SyntaxError:
      direct = is_direct_store_condition(statement)
      assigned = is_single_temp_perm_assignment(statement)
      if direct or assigned:
        return True
      continue
    if any(direct_store_call(node) is not None for node in ast.walk(tree)):
      return True
    if is_single_temp_perm_assignment(statement):
      return True
  return False


def is_store_condition(code: object) -> bool:
  return contains_store_or_assignment(code)


def find_assignment_boundary(expression: str, include_top_level: bool = False):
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
      if ch == "[" and i >= 4:
        prefix = expression[i - 4 : i]
        if prefix in ("TEMP", "PERM"):
          j = i + 1
          bracket_depth = 1
          while j < n and bracket_depth > 0:
            if expression[j] == "[":
              bracket_depth += 1
            elif expression[j] == "]":
              bracket_depth -= 1
            j += 1
          if bracket_depth == 0:
            depth -= 1
            address_str = expression[i + 1 : j - 1]
            k = j
            while k < n and expression[k] in " \t":
              k += 1
            is_assignment = False
            if k < n and expression[k] == "=":
              if k + 1 >= n:
                is_assignment = False
              elif expression[k + 1] != "=" and not (k > 0 and expression[k - 1] in "!<>"):
                is_assignment = True
            if is_assignment and (depth > 0 or include_top_level):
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
                if ch2 == "," and rhs_depth == depth:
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


def transform_assignments_to_calls(expression: str, include_top_level: bool = False) -> tuple[str, bool]:
  """Transformuje przypisania TEMP/PERM w wywolania _assign_temp/perm.

  Zwraca (transformowane_wyrazenie, czy_byla_transformacja).
  """
  transformed = False
  while True:
    result = find_assignment_boundary(expression, include_top_level)
    if result is None:
      break
    target_start, _target_end, rhs_start, rhs_end, storage, address_str = result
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
    if isinstance(node.value, ast.Name) and node.value.id in ("TEMP", "PERM") and isinstance(node.ctx, ast.Load):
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


def escape_python_keywords(expression: str) -> str:
  """Rename ``and=``/``or=`` keyword arguments so Python can parse the AST."""
  return _PYTHON_KEYWORD_ARG_RE.sub(lambda match: match.group(1).capitalize(), expression)


def unescape_python_keywords(expression: str) -> str:
  """Restore ``and=``/``or=`` keyword argument names in generated output."""
  return re.sub(
    r"\b(And|Or)(?=\s*=)",
    lambda match: match.group(1).lower(),
    expression,
  )


def format_load_addresses(expression: str) -> str:
  """Normalize addresses inside generated LOAD_TEMP/LOAD_PERM calls."""
  return _LOAD_ADDRESS_CALL_RE.sub(
    lambda match: f"LOAD_{match.group(1)}({format_register_address(match.group(2))})",
    expression,
  )


def replace_address_token(text: str, address: str) -> str:
  leading = len(text) - len(text.lstrip())
  trailing = len(text) - len(text.rstrip())
  return text[:leading] + format_register_address(address) + text[len(text) - trailing :]


def rewrite_temp_perm_address(inner: str, is_load: bool) -> str:
  if is_load:
    stripped = inner.strip()
    if _NUMBER_ADDRESS_RE.fullmatch(stripped):
      return replace_address_token(inner, stripped)
    return inner
  last_comma = top_level_comma(inner)
  if last_comma == -1:
    return inner
  tail = inner[last_comma + 1 :]
  stripped = tail.strip()
  if _NUMBER_ADDRESS_RE.fullmatch(stripped):
    return inner[: last_comma + 1] + replace_address_token(tail, stripped)
  return inner


def normalize_temp_perm_addresses(expression: str) -> str:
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
    match.group(2)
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
    inner = expression[open_paren + 1 : close]
    if keyword == "STORE":
      value_comma = top_level_comma(inner)
      if value_comma != -1:
        inner = normalize_temp_perm_addresses(inner[:value_comma]) + inner[value_comma:]
    out.append(expression[index : open_paren + 1])
    out.append(rewrite_temp_perm_address(inner, keyword == "LOAD"))
    out.append(")")
    index = close + 1
  return "".join(out)


def original_expression_todo(original_code: str) -> str:
  """Build the TODO comment carrying the original switch expression."""
  return "// TODO: Original expression (transformed below, semantics preserved):\n" + "\n".join(
    "// " + line for line in original_code.split("\n")
  )


def is_store_sequence(part: str) -> bool:
  """Return True when a formatted statement is a store sequence list."""
  stripped = part.strip()
  if not (stripped.startswith("[") and stripped.endswith("]")):
    return False
  inner = stripped[1:-1].strip()
  if not inner:
    return False
  first = split_expression_arguments(inner)[0].strip()
  return first.startswith(("STORE_", "LOAD_"))


def flatten_store_sequences(parts: list[str]) -> list[str]:
  """Flatten statement-level store sequences into one bracketed list."""
  flattened: list[str] = []
  for part in parts:
    if is_store_sequence(part):
      flattened.extend(split_expression_arguments(part[1:-1]))
    else:
      flattened.append(part)
  return flattened


def contains_assign_call(node: ast.AST) -> bool:
  if (
    isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("_assign_temp", "_assign_perm")
  ):
    return True
  return any(contains_assign_call(child) for child in ast.iter_child_nodes(node))


def contains_conditional_assignment(node: ast.AST) -> bool:
  if isinstance(node, ast.IfExp):
    if contains_assign_call(node.body) or contains_assign_call(node.orelse):
      return True
    return contains_conditional_assignment(node.test)
  if isinstance(node, ast.BoolOp):
    values = node.values
    if any(contains_assign_call(value) for value in values[1:]):
      return True
    return contains_conditional_assignment(values[0])
  if isinstance(node, ast.Compare) and len(node.comparators) > 1:
    if any(contains_assign_call(comparator) for comparator in node.comparators[1:]):
      return True
    return contains_conditional_assignment(node.left) or contains_conditional_assignment(node.comparators[0])
  if isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
    return contains_assign_call(node)
  return any(contains_conditional_assignment(child) for child in ast.iter_child_nodes(node))


def extract_nested_register_assignments_ast(expression: str, var_placeholders: dict, include_top_level: bool = False):
  """Wyodrebnia zagniezdzone przypisania TEMP/PERM uzywajac przejscia AST.

  Zwraca (zmodyfikowane_wyrazenie, lista_sklepow, czy_byla_transformacja,
  czy_wykonanie_jest_nieidzielne).
  """
  transformed_expr, was_transformed = transform_assignments_to_calls(expression, include_top_level)
  if not was_transformed:
    if include_top_level:
      return expression, [], False, False
    if find_assignment_boundary(expression, False) is None:
      return expression, [], False, False
    retry_expr, retry_was_transformed = transform_assignments_to_calls(expression, include_top_level=True)
    if not retry_was_transformed:
      return expression, [], False, False
    transformed_expr, was_transformed = retry_expr, True

  try:
    tree = ast.parse(escape_python_keywords(transformed_expr), mode="eval")
  except SyntaxError:
    if include_top_level:
      return expression, [], False, False
    retry_expr, retry_was_transformed = transform_assignments_to_calls(expression, include_top_level=True)
    if not retry_was_transformed or retry_expr == transformed_expr:
      return expression, [], False, False
    try:
      tree = ast.parse(escape_python_keywords(retry_expr), mode="eval")
    except SyntaxError:
      return expression, [], False, False
    transformed_expr = retry_expr

  if contains_conditional_assignment(tree.body):
    return expression, [], False, True

  stores = []
  transformed_tree = _collect_stores_from_ast(tree.body, stores)

  try:
    result_expr = format_load_addresses(
      unescape_python_keywords(unparse_preserving_hex(transformed_expr, transformed_tree))
    )
  except RuntimeError:
    return expression, [], False, False

  formatted_stores = []
  for storage, rhs_node, addr_node in stores:
    rhs_str = format_load_addresses(unescape_python_keywords(unparse_preserving_hex(transformed_expr, rhs_node)))
    for placeholder, formatted in var_placeholders.items():
      rhs_str = rhs_str.replace(placeholder, formatted)
    rhs_str = re.sub(r"\s+", " ", rhs_str).strip()
    rhs_str = simplify_nml_expression(rhs_str)
    addr_source = ast.get_source_segment(transformed_expr, addr_node)
    addr_str = addr_source if addr_source is not None else ast.unparse(addr_node)
    addr_formatted = format_register_address(addr_str)
    store_func = f"STORE_{storage}"
    formatted_stores.append((store_func, rhs_str, addr_formatted, addr_formatted))

  return result_expr, formatted_stores, True, False


def simplify_nml_expression(expression: str) -> str:
  expression = expression.strip()
  if not expression:
    return expression

  if expression.startswith("(") and matching_delimiter(expression, 0) == len(expression) - 1:
    return f"({simplify_nml_expression(expression[1:-1])})"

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

    close_index = matching_delimiter(expression, index)
    if close_index is None:
      rebuilt.append(expression[index:])
      break
    inner = expression[index + 1 : close_index]
    if character == "(":
      name_start = index
      while name_start > 0 and (expression[name_start - 1].isalnum() or expression[name_start - 1] == "_"):
        name_start -= 1
      function_name = expression[name_start:index]
      if function_name:
        arguments = [simplify_nml_expression(argument) for argument in split_expression_arguments(inner)]
        if (
          function_name == "getbits"
          and len(arguments) == 3
          and literal_integer(arguments[1]) == 0
          and literal_integer(arguments[2]) == 32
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
            is_atomic = call_open > 0 and matching_delimiter(value, call_open) == len(value) - 1
          for _ in function_name:
            if rebuilt:
              rebuilt.pop()
          rebuilt.append(value if is_atomic else f"({value})")
        else:
          rebuilt.append(f"({', '.join(arguments)})")
        index = close_index + 1
        continue
    rebuilt.append(character + simplify_nml_expression(inner) + expression[close_index])
    index = close_index + 1

  simplified = "".join(rebuilt).strip()
  plus_parts = split_top_level_operator(simplified, "+")
  if plus_parts is not None:
    simplified_parts = [simplify_nml_expression(part) for part in plus_parts]
    masks = [known_expression_bitmask(part) for part in simplified_parts]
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

  multiplication_parts = split_top_level_operator(simplified, "*")
  if multiplication_parts is not None and len(multiplication_parts) == 2:
    left, right = multiplication_parts
    left_value = literal_integer(left)
    right_value = literal_integer(right)
    factor = right_value if left_value is None else left_value
    operand = left if left_value is None else right
    if factor is not None and factor > 1 and factor & (factor - 1) == 0:
      shift = factor.bit_length() - 1
      if shift < 32:
        return f"({operand} << {shift})"
    return f"{left} * {right}"
  return simplified
