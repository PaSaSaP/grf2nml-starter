"""AST-based extraction and NML building for TEMP/PERM switch stores.

The Switch generator uses :func:`build_switch_expression_from_ast` with its
canonical module. The string-based :func:`build_switch_expression` remains a
compatibility entry point.
"""

from __future__ import annotations

import ast
import copy
import re
from dataclasses import dataclass

from ..cargotable import CargoTable
from .ast_helpers import matching_delimiter, parse_integer_literal, split_expression_arguments
from .expression_format import (
  contains_conditional_assignment,
  finalize_expression,
  format_register_address,
  format_switch_store_condition,
  normalize_temp_perm_addresses,
  original_expression_todo,
  simplify_nml_expression,
  unescape_python_keywords,
  unparse_preserving_hex,
)
from .variables import format_var_inner
from .switch_code import (
  SwitchCodeParseError,
  parse_switch_code,
  prepare_switch_code_for_parse,
)


_ASSIGNMENTS = {"_assign_temp": "TEMP", "_assign_perm": "PERM"}


@dataclass(frozen=True)
class SwitchExpressionBuild:
  expression: ast.expr
  source: str | None
  var_replacements: dict[str, str]
  todo_comment: str | None


def _is_assign_call(node: ast.AST) -> bool:
  return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _ASSIGNMENTS


def _is_temp_perm_read(node: ast.AST) -> bool:
  return (
    isinstance(node, ast.Subscript)
    and isinstance(node.value, ast.Name)
    and node.value.id in {"TEMP", "PERM"}
    and isinstance(node.ctx, ast.Load)
  )


def _load(storage: str, address: ast.expr) -> ast.Call:
  load = ast.Call(
    func=ast.Name(id=f"LOAD_{storage}", ctx=ast.Load()),
    args=[address],
    keywords=[],
  )
  ast.copy_location(load, address)
  return load


def _extract_expression(node: ast.expr, stores: list[tuple[str, ast.expr, ast.expr]]) -> ast.expr:
  """Extract stores in evaluation order and replace reads with LOAD calls."""

  if _is_assign_call(node):
    assert isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    rhs = _extract_expression(node.args[1], stores)
    address = _extract_expression(node.args[0], stores)
    storage = _ASSIGNMENTS[node.func.id]
    stores.append((storage, rhs, address))
    return _load(storage, copy.deepcopy(address))

  if isinstance(node, ast.Call):
    new_func = _extract_expression(node.func, stores)
    new_args = [_extract_expression(arg, stores) for arg in node.args]
    new_keywords = [
      ast.keyword(arg=keyword.arg, value=_extract_expression(keyword.value, stores)) for keyword in node.keywords
    ]
    new_node = ast.Call(func=new_func, args=new_args, keywords=new_keywords)
    ast.copy_location(new_node, node)
    return new_node

  if isinstance(node, ast.BinOp):
    new_node = ast.BinOp(
      left=_extract_expression(node.left, stores),
      op=node.op,
      right=_extract_expression(node.right, stores),
    )
    ast.copy_location(new_node, node)
    if bool(getattr(node, "_switch_parenthesized", False)):
      new_node._switch_parenthesized = True
    return new_node

  if isinstance(node, ast.UnaryOp):
    new_node = ast.UnaryOp(op=node.op, operand=_extract_expression(node.operand, stores))
    ast.copy_location(new_node, node)
    return new_node

  if isinstance(node, ast.BoolOp):
    new_node = ast.BoolOp(
      op=node.op,
      values=[_extract_expression(value, stores) for value in node.values],
    )
    ast.copy_location(new_node, node)
    return new_node

  if isinstance(node, ast.Compare):
    new_node = ast.Compare(
      left=_extract_expression(node.left, stores),
      ops=node.ops,
      comparators=[_extract_expression(comparator, stores) for comparator in node.comparators],
    )
    ast.copy_location(new_node, node)
    return new_node

  if isinstance(node, ast.IfExp):
    new_node = ast.IfExp(
      test=_extract_expression(node.test, stores),
      body=_extract_expression(node.body, stores),
      orelse=_extract_expression(node.orelse, stores),
    )
    ast.copy_location(new_node, node)
    return new_node

  if isinstance(node, ast.Subscript):
    if (
      isinstance(node.value, ast.Name)
      and node.value.id in {"TEMP", "PERM"}
      and isinstance(node.ctx, ast.Load)
    ):
      return _load(node.value.id, node.slice)
    new_node = ast.Subscript(
      value=_extract_expression(node.value, stores),
      slice=_extract_expression(node.slice, stores),
      ctx=node.ctx,
    )
    ast.copy_location(new_node, node)
    return new_node

  if isinstance(node, ast.Slice):
    new_node = ast.Slice(
      lower=_extract_expression(node.lower, stores) if node.lower is not None else None,
      upper=_extract_expression(node.upper, stores) if node.upper is not None else None,
      step=_extract_expression(node.step, stores) if node.step is not None else None,
    )
    ast.copy_location(new_node, node)
    return new_node

  if isinstance(node, ast.List):
    new_node = ast.List(
      elts=[_extract_expression(element, stores) for element in node.elts],
      ctx=node.ctx,
    )
    ast.copy_location(new_node, node)
    return new_node

  if isinstance(node, ast.Tuple):
    new_node = ast.Tuple(
      elts=[_extract_expression(element, stores) for element in node.elts],
      ctx=node.ctx,
    )
    ast.copy_location(new_node, node)
    return new_node

  if isinstance(node, ast.Set):
    new_node = ast.Set(
      elts=[_extract_expression(element, stores) for element in node.elts],
    )
    ast.copy_location(new_node, node)
    return new_node

  if isinstance(node, ast.Dict):
    new_node = ast.Dict(
      keys=[_extract_expression(key, stores) if key is not None else None for key in node.keys],
      values=[_extract_expression(value, stores) for value in node.values],
    )
    ast.copy_location(new_node, node)
    return new_node

  if isinstance(node, ast.Starred):
    new_node = ast.Starred(value=_extract_expression(node.value, stores), ctx=node.ctx)
    ast.copy_location(new_node, node)
    return new_node

  if isinstance(node, ast.NamedExpr):
    new_node = ast.NamedExpr(
      target=node.target,
      value=_extract_expression(node.value, stores),
    )
    ast.copy_location(new_node, node)
    return new_node

  if isinstance(node, ast.Attribute):
    new_node = ast.Attribute(
      value=_extract_expression(node.value, stores),
      attr=node.attr,
      ctx=node.ctx,
    )
    ast.copy_location(new_node, node)
    return new_node

  return node


def _format_node(node: ast.AST, source: str, var_placeholders: dict[str, str]) -> str:
  text = unparse_preserving_hex(source, node)
  for placeholder, formatted in var_placeholders.items():
    text = text.replace(placeholder, formatted)
  text = unescape_python_keywords(text)
  text = re.sub(r"\s+", " ", text).strip()
  return simplify_nml_expression(text)


def _is_explicit_store_call(node: ast.AST) -> bool:
  return (
    isinstance(node, ast.Call)
    and isinstance(node.func, ast.Name)
    and node.func.id in {"STORE_TEMP", "STORE_PERM"}
    and len(node.args) == 2
    and not node.keywords
  )


def _is_store_call(node: ast.AST) -> bool:
  return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"STORE_TEMP", "STORE_PERM"}


def _chain_targets(
  node: ast.AST,
) -> tuple[list[tuple[str, ast.expr]], ast.expr] | None:
  """Return targets and shared RHS for a chained TEMP/PERM assignment."""

  if not _is_assign_call(node):
    return None
  assert isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
  rhs = node.args[1]
  if _is_assign_call(rhs):
    nested = _chain_targets(rhs)
    if nested is not None:
      targets, shared_rhs = nested
      return [(_ASSIGNMENTS[node.func.id], node.args[0]), *targets], shared_rhs
  return [(_ASSIGNMENTS[node.func.id], node.args[0])], rhs


def _expand_chained_assignments(module: ast.Module) -> None:
  """Expand chained assignments into ordered statements with one RHS."""

  new_body: list[ast.stmt] = []
  changed = False
  for statement in module.body:
    if isinstance(statement, ast.Expr):
      chain = _chain_targets(statement.value)
      if chain is not None:
        targets, shared_rhs = chain
        for storage, address in targets:
          call = ast.Call(
            func=ast.Name(id=f"_assign_{storage.lower()}", ctx=ast.Load()),
            args=[address, copy.deepcopy(shared_rhs)],
            keywords=[],
          )
          ast.copy_location(call, statement.value)
          new_body.append(ast.Expr(value=call))
          ast.copy_location(new_body[-1], statement)
        changed = True
        continue
    new_body.append(statement)
  if changed:
    module.body = new_body


def _contains_temp_perm_access(module: ast.Module) -> bool:
  return any(_is_assign_call(node) or _is_temp_perm_read(node) for node in ast.walk(module))


def _contains_switch_store_access(module: ast.Module) -> bool:
  return any(
    _is_assign_call(node) or _is_temp_perm_read(node) or _is_store_call(node) for node in ast.walk(module)
  )


def _is_load_call(node: ast.AST) -> bool:
  return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"LOAD_TEMP", "LOAD_PERM"}


def _contains_transformed_store(node: ast.AST) -> bool:
  return any(_is_assign_call(child) or _is_load_call(child) for child in ast.walk(node))


def _has_source(node: ast.expr | ast.stmt) -> bool:
  return hasattr(node, "lineno") and hasattr(node, "end_lineno")


def _format_store(
  storage: str,
  rhs: ast.expr,
  address: ast.expr,
  source: str,
  var_placeholders: dict[str, str],
) -> str:
  if _contains_transformed_store(rhs) or not _has_source(rhs):
    value = _format_node(rhs, source, var_placeholders)
  else:
    rhs_source = _source_with_parens(source, rhs)
    value = _format_source_text(rhs_source, var_placeholders, False)
  if _contains_transformed_store(address) or not _has_source(address):
    address_source = ast.unparse(address)
  else:
    address_source = _source_with_parens(source, address)
  address_text = format_register_address(address_source)
  return f"STORE_{storage}({value}, {address_text})"


def _absolute_offset(source: str, lineno: int, col_offset: int) -> int:
  offset = 0
  for line in source.splitlines(keepends=True)[: lineno - 1]:
    offset += len(line)
  return offset + col_offset


def _source_with_parens(source: str, node: ast.expr | ast.stmt) -> str:
  assert node.end_lineno is not None and node.end_col_offset is not None
  start = _absolute_offset(source, node.lineno, node.col_offset)
  end = _absolute_offset(source, node.end_lineno, node.end_col_offset)
  if start > 0 and source[start - 1] == "(":
    close = matching_delimiter(source, start - 1)
    if close is not None and close == end - 1:
      start -= 1
      end = close + 1
  return source[start:end]


def _format_source_text(
  source: str,
  var_placeholders: dict[str, str],
  format_store_condition: bool,
) -> str:
  text = finalize_expression(source, [], var_placeholders, False, None)[0]
  text = unescape_python_keywords(text)
  if format_store_condition:
    text = format_switch_store_condition(text)
  return normalize_temp_perm_addresses(text)


def _conditional_todo(original_code: str) -> str:
  lines = original_code.split("\n")
  return (
    "// TODO: Nested TEMP/PERM assignments inside conditional "
    "(if/else) or short-circuit expressions cannot be extracted "
    "safely; review the expression below:\n" + "\n".join("// " + line for line in lines)
  )


def _sequence_todo(original_code: str) -> str:
  lines = original_code.split("\n")
  return (
    "// TODO: Multiple non-store statements require an explicit sequence "
    "semantics; review the expression below:\n" + "\n".join("// " + line for line in lines)
  )


def _call_inner_text(source: str, node: ast.Call) -> str:
  segment = ast.get_source_segment(source, node)
  if segment is None:
    return ast.unparse(node)[len("var") : -1]
  start = segment.index("(")
  end = segment.rindex(")")
  return segment[start + 1 : end]


def _subscript_inner_text(source: str, node: ast.Subscript) -> str:
  segment = ast.get_source_segment(source, node)
  if segment is None:
    return ast.unparse(node)[len("var") : -1]
  start = segment.index("[")
  end = segment.rindex("]")
  return segment[start + 1 : end]


class _VarPlaceholderTransformer(ast.NodeTransformer):
  def __init__(
    self,
    source: str,
    lookup_feature: str,
    switch_ranges: list[tuple[int, int]] | None,
    default_range_exists: bool,
    allow_persistent_storage: bool,
    table: CargoTable | dict[int, str] | None,
    action2_tables: dict[str, dict[str, dict[str, object]]] | None,
  ) -> None:
    self.source = source
    self.lookup_feature = lookup_feature
    self.switch_ranges = switch_ranges
    self.default_range_exists = default_range_exists
    self.allow_persistent_storage = allow_persistent_storage
    self.table = table
    self.action2_tables = action2_tables
    self.placeholders: dict[str, str] = {}

  def _placeholder(self, node: ast.AST, inner: str) -> ast.Name:
    placeholder = f"__DECOMP_VAR_{len(self.placeholders)}__"
    formatted = format_var_inner(
      unescape_python_keywords(inner),
      self.lookup_feature,
      self.switch_ranges,
      self.default_range_exists,
      self.allow_persistent_storage,
      cargo_labels=self.table,
      action2_tables=self.action2_tables,
    )
    self.placeholders[placeholder] = formatted
    replacement = ast.Name(id=placeholder, ctx=ast.Load())
    ast.copy_location(replacement, node)
    return replacement

  def visit_Call(self, node: ast.Call) -> ast.AST:
    if isinstance(node.func, ast.Name) and node.func.id == "var":
      return self._placeholder(node, _call_inner_text(self.source, node))
    return self.generic_visit(node)

  def visit_Subscript(self, node: ast.Subscript) -> ast.AST:
    if isinstance(node.value, ast.Name) and node.value.id == "var" and isinstance(node.slice, (ast.Tuple, ast.List)):
      inner = _subscript_inner_text(self.source, node)
      parts = split_expression_arguments(inner)
      if len(parts) == 4:
        first = parse_integer_literal(parts[0].strip())
        if first in {0x7C, 0x7D, 0x7F}:
          inner = f"{parts[0]}, shift={parts[1]}, and={parts[2]}, param=({parts[3]})"
          return self._placeholder(node, inner)
    return self.generic_visit(node)


def extract_var_placeholders_ast(
  module: ast.Module,
  source: str,
  lookup_feature: str,
  switch_ranges: list[tuple[int, int]] | None,
  default_range_exists: bool,
  allow_persistent_storage: bool,
  table: CargoTable | dict[int, str] | None,
  action2_tables: dict[str, dict[str, dict[str, object]]] | None,
) -> tuple[str | None, dict[str, str]]:
  """Replace var leaves in an AST with placeholders and serialize it."""

  transformer = _VarPlaceholderTransformer(
    source,
    lookup_feature,
    switch_ranges,
    default_range_exists,
    allow_persistent_storage,
    table,
    action2_tables,
  )
  modified = transformer.visit(module)
  ast.fix_missing_locations(modified)
  if not transformer.placeholders:
    return None, {}
  text = unparse_preserving_hex(source, modified)
  return unescape_python_keywords(text), transformer.placeholders


def _source_segment(source: str | None, node: ast.AST) -> str | None:
  if source is not None:
    segment = ast.get_source_segment(source, node)
    if segment is not None:
      return segment
  return None


def _serialize_source_argument(source: str | None, node: ast.AST) -> str | None:
  segment = _source_segment(source, node)
  if segment is not None:
    return segment
  try:
    from .switch_expression_serializer import serialize_switch_expression

    return serialize_switch_expression(node, source or "")
  except ValueError:
    return None


class _AstVarPlaceholderTransformer(ast.NodeTransformer):
  def __init__(
    self,
    source: str | None,
    lookup_feature: str,
    switch_ranges: list[tuple[int, int]] | None,
    default_range_exists: bool,
    allow_persistent_storage: bool,
    table: CargoTable | dict[int, str] | None,
    action2_tables: dict[str, dict[str, dict[str, object]]] | None,
    reserved_names: set[str],
  ) -> None:
    self.source = source
    self.lookup_feature = lookup_feature
    self.switch_ranges = switch_ranges
    self.default_range_exists = default_range_exists
    self.allow_persistent_storage = allow_persistent_storage
    self.table = table
    self.action2_tables = action2_tables
    self.reserved_names = reserved_names
    self.replacements: dict[str, str] = {}
    self.unsupported_reason: str | None = None

  def _placeholder(self, node: ast.AST, inner: str) -> ast.Name:
    placeholder = f"__DECOMP_VAR_{len(self.replacements)}__"
    while placeholder in self.reserved_names or (self.source is not None and placeholder in self.source):
      placeholder = f"_{placeholder}"
    self.reserved_names.add(placeholder)
    formatted = format_var_inner(
      unescape_python_keywords(inner),
      self.lookup_feature,
      self.switch_ranges,
      self.default_range_exists,
      self.allow_persistent_storage,
      cargo_labels=self.table,
      action2_tables=self.action2_tables,
    )
    self.replacements[placeholder] = formatted
    replacement = ast.Name(id=placeholder, ctx=ast.Load())
    ast.copy_location(replacement, node)
    return replacement

  def visit_Call(self, node: ast.Call) -> ast.AST:
    if isinstance(node.func, ast.Name) and node.func.id == "var":
      if any(isinstance(argument, ast.Starred) for argument in node.args) or any(
        keyword.arg is None for keyword in node.keywords
      ):
        self.unsupported_reason = "var() argument unpacking"
        return node
      argument_segments = [_serialize_source_argument(self.source, argument) for argument in node.args]
      if any(argument is None for argument in argument_segments):
        self.unsupported_reason = "var() argument has no supported AST-to-NML mapping"
        return node
      arguments = [argument for argument in argument_segments if argument is not None]
      for keyword in node.keywords:
        name = keyword.arg
        if name == "And":
          name = "and"
        elif name == "Or":
          name = "or"
        value = _serialize_source_argument(self.source, keyword.value)
        if value is None:
          self.unsupported_reason = "var() argument has no supported AST-to-NML mapping"
          return node
        arguments.append(f"{name}={value}")
      return self._placeholder(node, ", ".join(arguments))
    return self.generic_visit(node)

  def visit_Subscript(self, node: ast.Subscript) -> ast.AST:
    if isinstance(node.value, ast.Name) and node.value.id == "var" and isinstance(node.slice, (ast.Tuple, ast.List)):
      parts = [_serialize_source_argument(self.source, element) for element in node.slice.elts]
      part_text = [part for part in parts if part is not None]
      if len(part_text) != len(parts):
        self.unsupported_reason = "var[] element has no supported AST-to-NML mapping"
        return node
      variable_id = parse_integer_literal(part_text[0]) if part_text else None
      if len(part_text) == 4 and variable_id in {0x7C, 0x7D, 0x7F}:
        inner = f"{part_text[0]}, shift={part_text[1]}, and={part_text[2]}, param=({part_text[3]})"
        return self._placeholder(node, inner)
    return self.generic_visit(node)


def _extract_var_placeholders_from_ast(
  module: ast.Module,
  source: str | None,
  lookup_feature: str,
  switch_ranges: list[tuple[int, int]] | None,
  default_range_exists: bool,
  allow_persistent_storage: bool,
  table: CargoTable | dict[int, str] | None,
  action2_tables: dict[str, dict[str, dict[str, object]]] | None,
) -> tuple[ast.Module, dict[str, str], str | None]:
  reserved_names = {
    node.id
    for node in ast.walk(module)
    if isinstance(node, ast.Name)
  }
  reserved_names.update(
    node.value
    for node in ast.walk(module)
    if isinstance(node, ast.Constant) and isinstance(node.value, str)
  )
  transformer = _AstVarPlaceholderTransformer(
    source,
    lookup_feature,
    switch_ranges,
    default_range_exists,
    allow_persistent_storage,
    table,
    action2_tables,
    reserved_names,
  )
  modified = transformer.visit(module)
  ast.fix_missing_locations(modified)
  return modified, transformer.replacements, transformer.unsupported_reason


def _store_expression(storage: str, rhs: ast.expr, address: ast.expr, location: ast.AST) -> ast.Call:
  store = ast.Call(
    func=ast.Name(id=f"STORE_{storage}", ctx=ast.Load()),
    args=[rhs, address],
    keywords=[],
  )
  ast.copy_location(store, location)
  return store


def build_switch_expression_from_ast(
  module: ast.Module,
  lookup_feature: str,
  switch_ranges: list[tuple[int, int]] | None,
  default_range_exists: bool,
  allow_persistent_storage: bool,
  table: CargoTable | dict[int, str] | None,
  action2_tables: dict[str, dict[str, dict[str, object]]] | None,
  original_code: str,
  source_code: str | None,
) -> tuple[SwitchExpressionBuild | None, str | None]:
  """Extract a Switch store sequence from its canonical AST without reparsing it."""
  if not _contains_switch_store_access(module):
    return None, "no_store"

  for node in ast.walk(module):
    if (
      isinstance(node, ast.Call)
      and isinstance(node.func, ast.Name)
      and node.func.id in _ASSIGNMENTS
      and (len(node.args) != 2 or node.keywords)
    ):
      return None, "unsupported TEMP/PERM assignment call"
    if _is_store_call(node) and not _is_explicit_store_call(node):
      return None, "unsupported STORE_TEMP/STORE_PERM call"

  source = prepare_switch_code_for_parse(source_code) if source_code is not None else None
  working = copy.deepcopy(module)
  for statement in working.body:
    if not isinstance(statement, ast.Expr):
      return None, f"unsupported statement {type(statement).__name__}"
    if contains_conditional_assignment(statement.value):
      return None, "conditional assignment"

  _expand_chained_assignments(working)
  working, var_replacements, var_error = _extract_var_placeholders_from_ast(
    working,
    source,
    lookup_feature,
    switch_ranges,
    default_range_exists,
    allow_persistent_storage,
    table,
    action2_tables,
  )
  if var_error is not None:
    return None, var_error

  sequence: list[ast.expr] = []
  store_count = 0
  top_level_store_count = 0
  for statement in working.body:
    if not isinstance(statement, ast.Expr):
      return None, f"unsupported statement {type(statement).__name__}"

    value = statement.value
    stores: list[tuple[str, ast.expr, ast.expr]] = []
    transformed = _extract_expression(value, stores)
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in _ASSIGNMENTS:
      sequence.extend(_store_expression(storage, rhs, address, value) for storage, rhs, address in stores)
      store_count += len(stores)
      top_level_store_count += 1
      if len(stores) > 1:
        sequence.append(transformed)
    elif _is_explicit_store_call(value):
      sequence.extend(_store_expression(storage, rhs, address, value) for storage, rhs, address in stores)
      sequence.append(transformed)
      store_count += len(stores) + 1
      top_level_store_count += 1
    else:
      sequence.extend(_store_expression(storage, rhs, address, value) for storage, rhs, address in stores)
      sequence.append(transformed)
      store_count += len(stores)

  expression: ast.expr
  if len(sequence) == 1:
    expression = sequence[0]
  else:
    expression = ast.List(elts=sequence, ctx=ast.Load())
    if working.body:
      ast.copy_location(expression, working.body[0])
  ast.fix_missing_locations(expression)

  if any(_is_assign_call(node) or _is_temp_perm_read(node) for node in ast.walk(expression)):
    return None, "unsupported TEMP/PERM expression node"

  todo_comment = original_expression_todo(original_code.strip()) if store_count != top_level_store_count else None
  return SwitchExpressionBuild(expression, source, var_replacements, todo_comment), None


def build_switch_expression_ast_status(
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
  """Build an AST-backed expression and report why it cannot be built.

  Returns ``(built, None)`` for a supported expression, ``(None, "no_store")``
  for a valid expression without TEMP/PERM (the caller may use the explicit
  text formatter), and ``(None, reason)`` for parse/validation failures or
  constructs the AST builder rejects.
  """

  try:
    parse_source = prepare_switch_code_for_parse(expression)
    module = parse_switch_code(expression)
  except SwitchCodeParseError as exc:
    return None, f"invalid switch code: {exc.reason}"
  if not _contains_temp_perm_access(module):
    return None, "no_store"
  ast_expression, placeholders = extract_var_placeholders_ast(
    module,
    parse_source,
    lookup_feature,
    switch_ranges,
    default_range_exists,
    allow_persistent_storage,
    table,
    action2_tables,
  )
  if ast_expression is None:
    ast_expression = expression
  built = build_switch_expression(ast_expression, placeholders, original_code, format_store_condition)
  if built is None:
    return None, "unsupported switch construct"
  return built, None


def build_switch_expression_ast(
  expression: str,
  lookup_feature: str,
  switch_ranges: list[tuple[int, int]] | None,
  default_range_exists: bool,
  allow_persistent_storage: bool,
  table: CargoTable | dict[int, str] | None,
  action2_tables: dict[str, dict[str, dict[str, object]]] | None,
  original_code: str,
  format_store_condition: bool,
) -> tuple[str, str | None] | None:
  """Build NML using AST var extraction before the store builder."""

  built, _reason = build_switch_expression_ast_status(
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
  return built


def build_switch_expression(
  expression: str,
  var_placeholders: dict[str, str],
  original_code: str,
  format_store_condition: bool,
) -> tuple[str, str | None] | None:
  """Build NML output from a switch expression using AST store extraction.

  Returns ``None`` when the expression cannot be parsed by the AST boundary,
  allowing the caller to use the explicit text fallback.
  """

  try:
    parse_source = prepare_switch_code_for_parse(expression)
    module = parse_switch_code(expression)
  except SwitchCodeParseError:
    return None

  statements = module.body
  for statement in statements:
    if not isinstance(statement, ast.Expr):
      return original_code, _conditional_todo(original_code)
    if contains_conditional_assignment(statement.value):
      return original_code, _conditional_todo(original_code)

  _expand_chained_assignments(module)
  statements = module.body

  parts: list[str] = []
  store_count = 0
  top_level_store_count = 0
  for index, statement in enumerate(statements):
    if not isinstance(statement, ast.Expr):
      return original_code, _conditional_todo(original_code)
    value = statement.value
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in _ASSIGNMENTS:
      expression_stores: list[tuple[str, ast.expr, ast.expr]] = []
      transformed_value = _extract_expression(value, expression_stores)
      if len(expression_stores) == 1:
        storage, _rhs, _address = expression_stores[0]
        rhs_source = _source_with_parens(parse_source, value.args[1])
        address_source = _source_with_parens(parse_source, value.args[0])
        rhs_text = _format_source_text(rhs_source, var_placeholders, False)
        parts.append(f"STORE_{storage}({rhs_text}, {format_register_address(address_source)})")
        store_count += 1
        top_level_store_count += 1
        continue
      parts.extend(_format_store(*store, parse_source, var_placeholders) for store in expression_stores)
      store_count += len(expression_stores)
      top_level_store_count += 1
      if len(expression_stores) > 1 and index == len(statements) - 1:
        parts.append(_format_node(transformed_value, parse_source, var_placeholders))
    elif _is_explicit_store_call(value):
      statement_source = _source_with_parens(parse_source, statement)
      parts.append(_format_source_text(statement_source, var_placeholders, False))
      store_count += 1
      top_level_store_count += 1
    else:
      if index != len(statements) - 1:
        return original_code, _sequence_todo(original_code)
      expression_stores: list[tuple[str, ast.expr, ast.expr]] = []
      transformed_value = _extract_expression(value, expression_stores)
      if len(expression_stores) == 0:
        statement_source = _source_with_parens(parse_source, statement)
        parts.append(_format_source_text(statement_source, var_placeholders, False))
        continue
      parts.extend(_format_store(*store, parse_source, var_placeholders) for store in expression_stores)
      parts.append(_format_node(transformed_value, parse_source, var_placeholders))
      store_count += len(expression_stores)

  if not parts:
    return original_code, _sequence_todo(original_code)

  bare_single = len(statements) == 1 and len(parts) == 1
  output = parts[0] if bare_single else "[" + ", ".join(parts) + "]"
  todo_comment = original_expression_todo(original_code) if store_count != top_level_store_count else None

  if format_store_condition:
    output = format_switch_store_condition(output)
  return normalize_temp_perm_addresses(output), todo_comment
