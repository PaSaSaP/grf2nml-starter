"""Generowanie blokÄ‚Ĺ‚w switch dla NML."""

import ast
import copy
import re
from collections.abc import Mapping
from contextvars import ContextVar
from dataclasses import dataclass

_ACTIVE_RETURN_TRANSFORM: ContextVar[object] = ContextVar("_ACTIVE_RETURN_TRANSFORM", default=None)


def _apply_active_return_transform(value: ast.AST) -> ast.AST:
  transform = _ACTIVE_RETURN_TRANSFORM.get()
  if transform is None:
    return value
  return transform(value)


from ..label_tables import ConversionTables, LabelTable, RailtypeTable, format_label
from .ast_helpers import ast_integer
from .comments import normalize_feature_name, mark_generator_comments
from .constants import CARGO_ID_CALLBACK_EXTRACTIONS
from .expressions import (
  action2_variable_feature,
  constant_context_for_expression,
  format_pseudo_operator,
  format_switch_expression_ast,
  global_constant_name,
  split_expression_arguments,
)
from .switch_modify_sprites import (
  SWITCH_CODE_OFFSET,
  apply_code_modifications_ast,
  apply_switch_result_modifications,
)
from .callback_results import apply_callback_return_codes
from .references import resolve_action2_name
from .switch_code import SwitchCodeParseError, parse_switch_code, switch_code_has_store_ast, switch_code_parts
from .switch_expression_serializer import serialize_switch_expression
from .variable_sizes import resolve_size_override_set
from ..cargotable import coerce_cargo_table, resolve_cargo_label
from ..project_logging import get_logger
from ..parser import Node, NodeArguments
from .node_args import SwitchArgs
from .variables import parse_var_spec

logger = get_logger("switches")


def switch_return_value(
  value: object,
  nodes_by_name: dict[str, Node] | None = None,
  action2_by_ref_id: dict[int, list[str]] | None = None,
  object_new_names: dict[str, str] | None = None,
) -> str:
  if value is None:
    return "return;"
  if (
    isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "Ref" and len(value.args) == 1
  ):
    target_name = resolve_action2_name(value, nodes_by_name, action2_by_ref_id)
    if target_name is not None:
      if object_new_names and target_name in object_new_names:
        target_name = object_new_names[target_name]
      return f"{target_name};"
    try:
      result = ast.literal_eval(value.args[0])
    except (ValueError, TypeError):
      result = ast.unparse(value.args[0])
    if isinstance(result, int) and not isinstance(result, bool) and 0 <= result <= 0xFF:
      reference = f"ref_{result}_XX"
      if object_new_names and reference in object_new_names:
        reference = object_new_names[reference]
      return f"{reference}; // TODO: Manually find the matching switch with ref_id={result} and replace {reference}."
    return f"// TODO: Cannot decode Ref target {result!r}"

  if isinstance(value, ast.Name):
    name = value.id
    if object_new_names and name in object_new_names:
      name = object_new_names[name]
    return f"{name};"
  if isinstance(value, ast.Constant):
    if value.value is None:
      return "return;"
    if isinstance(value.value, int):
      transformed = _apply_active_return_transform(value)
      return f"return {transformed.value if isinstance(transformed, ast.Constant) else ast.unparse(transformed)};"
    if isinstance(value.value, str):
      return f'return "{value.value}";'
  if isinstance(value, ast.Call):
    if isinstance(value.func, ast.Name) and value.func.id == "CB" and len(value.args) == 1:
      transformed = _apply_active_return_transform(value.args[0])
      return f"return {ast.unparse(transformed)};"
    call = ast.unparse(value)
    if call.startswith("Ref("):
      return f"// TODO: Cannot decode Ref value: {call}"
    return f"return {call};"
  return f"// TODO: Cannot decode switch return: {ast.unparse(value)}"


def _is_cargo_id_extraction_expression(code: object, spec: tuple[int, int, int, str] | None = None) -> bool:
  if spec is None:
    return False
  variable_id, start, mask, name = spec
  if isinstance(code, ast.AST):
    expression = code
  elif isinstance(code, str):
    try:
      expression = ast.parse(code, mode="eval").body
    except SyntaxError:
      expression = None
  else:
    return False
  if (
    expression is not None
    and isinstance(expression, ast.Call)
    and isinstance(expression.func, ast.Name)
    and expression.func.id == "getbits"
    and len(expression.args) == 3
  ):
    first_arg, offset_arg, width_arg = expression.args
    if (
      isinstance(first_arg, ast.Name)
      and first_arg.id == name
      and ast_integer(offset_arg) == start
      and ast_integer(width_arg) == mask.bit_length()
    ):
      return True
  parsed = parse_var_spec(expression, default_mask=mask)
  if parsed is not None:
    parsed_id, parsed_start, parsed_mask, _param, mask_explicit = parsed
    if parsed_id == variable_id and parsed_start == start and parsed_mask == mask and mask_explicit:
      return True
  return False


def _cargo_id_extraction_for_callback(callback_name: str | None, feat_feature: str) -> tuple[int, int, int, str] | None:
  if not callback_name:
    return None
  entry = CARGO_ID_CALLBACK_EXTRACTIONS.get(callback_name)
  if entry is None:
    return None
  features, variable_id, start, mask, name = entry
  if feat_feature not in features:
    return None
  return variable_id, start, mask, name


def _cargo_id_extraction_for_callbacks(
  callback_names: frozenset[str] | None, feat_feature: str
) -> tuple[int, int, int, str] | None:
  if not callback_names:
    return None
  for name in callback_names:
    spec = _cargo_id_extraction_for_callback(name, feat_feature)
    if spec is not None:
      return spec
  return None


def switch_range_key(value: ast.AST, context: str | None = None) -> str:
  if isinstance(value, ast.Constant) and isinstance(value.value, int):
    number = value.value
    constant_name = global_constant_name(number, context)
    if constant_name is not None:
      return constant_name
    if 0 <= number <= 9:
      return str(number)
    return f"0x{number:X}"
  if isinstance(value, ast.Tuple) and len(value.elts) == 2:
    start = switch_range_key(value.elts[0], context)
    end = switch_range_key(value.elts[1], context)
    return f"{start} .. {end}"
  return ast.unparse(value)


def switch_range_bounds(value: ast.AST) -> tuple[int, int] | None:
  integer = ast_integer(value)
  if integer is not None:
    return integer, integer
  if isinstance(value, ast.Tuple) and len(value.elts) == 2:
    start = ast_integer(value.elts[0])
    end = ast_integer(value.elts[1])
    if start is not None and end is not None:
      return start, end
  return None


def range_key_contains(key_node: ast.AST, result: int) -> bool:
  integer = ast_integer(key_node)
  if integer is not None:
    return integer == result
  if isinstance(key_node, ast.Tuple) and len(key_node.elts) == 2:
    start = ast_integer(key_node.elts[0])
    end = ast_integer(key_node.elts[1])
    if start is not None and end is not None:
      return start <= result <= end
  return False


def targets_equal(targets: set[str | None]) -> bool:
  return len(targets) == 1


def parse_comparison_call(code: str) -> tuple[str, str, str] | None:
  expression = code.strip()
  match = re.fullmatch(r"(cmpu|cmps|cmp|ucmp)\s*\((.*)\)", expression, re.DOTALL)
  if not match:
    return None
  operator = match.group(1).lower()
  arguments = split_expression_arguments(match.group(2))
  if len(arguments) != 2:
    return None
  left = format_pseudo_operator(arguments[0].strip())
  right = format_pseudo_operator(arguments[1].strip())
  return operator, left, right


def _parse_comparison_call_ast(code: ast.AST) -> tuple[ast.Call, ast.expr, ast.expr] | None:
  if not (
    isinstance(code, ast.Call)
    and isinstance(code.func, ast.Name)
    and code.func.id.lower() in {"cmpu", "cmps", "cmp", "ucmp"}
    and len(code.args) == 2
    and not code.keywords
  ):
    return None
  return code, code.args[0], code.args[1]


def _optimize_comparison_switch_ast(
  code: ast.AST,
  range_entries: list[tuple[ast.AST, str]],
  default_node: ast.AST | None,
  nodes_by_name: dict[str, Node] | None = None,
  action2_by_ref_id: dict[int, list[str]] | None = None,
  object_new_names: dict[str, str] | None = None,
) -> tuple[ast.expr, list[tuple[str, str]], str | None] | None:
  parsed = _parse_comparison_call_ast(code)
  if parsed is None:
    return None
  if isinstance(default_node, ast.Constant) and default_node.value is None:
    return None

  comparison_call, left, right = parsed
  default_target = (
    switch_return_value(
      default_node,
      nodes_by_name,
      action2_by_ref_id,
      object_new_names,
    )
    if default_node is not None
    else None
  )
  if default_target is not None and default_target.startswith("//"):
    return None

  result_targets: dict[int, str | None] = {}
  explicit_results = set()
  for result in (0, 1, 2):
    target = default_target
    for key_node, return_value in range_entries:
      if range_key_contains(key_node, result):
        explicit_results.add(result)
        if not return_value.startswith("//"):
          target = return_value
        else:
          target = None
        break
    result_targets[result] = target

  if explicit_results in ({0, 2}, {0, 1, 2}):
    return None

  candidates_by_used = {
    frozenset({0}): ((ast.Lt, {0}, {1, 2}),),
    frozenset({1}): ((ast.Eq, {1}, {0, 2}),),
    frozenset({2}): ((ast.Gt, {2}, {0, 1}),),
    frozenset({0, 1}): ((ast.LtE, {0, 1}, {2}),),
    frozenset({1, 2}): ((ast.GtE, {1, 2}, {0}),),
  }
  candidates = candidates_by_used.get(frozenset(explicit_results))
  if candidates is None:
    candidates = (
      (ast.Lt, {0}, {1, 2}),
      (ast.Eq, {1}, {0, 2}),
      (ast.LtE, {0, 1}, {2}),
      (ast.GtE, {1, 2}, {0}),
      (ast.Gt, {2}, {0, 1}),
    )

  for operator_type, true_results, false_results in candidates:
    true_targets = {result_targets[result] for result in true_results}
    false_targets = {result_targets[result] for result in false_results}
    if not targets_equal(true_targets) or not targets_equal(false_targets):
      continue

    true_target = next(iter(true_targets))
    false_target = next(iter(false_targets))
    optimized_ranges = []
    optimized_default = false_target

    if true_target is not None and true_target != false_target:
      optimized_ranges.append(("1", true_target))
    elif true_target is not None and true_target == false_target:
      optimized_default = true_target

    if true_target is None:
      optimized_ranges = []
      optimized_default = false_target

    if true_target is None and false_target is not None:
      continue

    expression = ast.Compare(
      left=copy.deepcopy(left),
      ops=[operator_type()],
      comparators=[copy.deepcopy(right)],
    )
    ast.copy_location(expression, comparison_call)
    ast.copy_location(expression.ops[0], comparison_call)
    expression._switch_parenthesized = True
    ast.fix_missing_locations(expression)
    return expression, optimized_ranges, optimized_default

  return None


def optimize_comparison_switch(
  code: str | ast.AST,
  range_entries: list[tuple[ast.AST, str]],
  default_node: ast.AST | None,
  nodes_by_name: dict[str, Node] | None = None,
  action2_by_ref_id: dict[int, list[str]] | None = None,
  object_new_names: dict[str, str] | None = None,
  source_code: str | None = None,
) -> tuple[str, list[tuple[str, str]], str | None] | None:
  """Compatibility adapter returning the former formatted expression string."""

  if isinstance(code, str):
    parsed_text = parse_comparison_call(code)
    if parsed_text is None:
      return None
    try:
      code_ast = _effective_expression_ast(parse_switch_code(code))
    except SwitchCodeParseError:
      return None
    if code_ast is None:
      return None
    _, left_text, right_text = parsed_text
    code = code_ast
  else:
    parsed_ast = _parse_comparison_call_ast(code)
    if parsed_ast is None:
      return None
    _comparison_call, left, right = parsed_ast
    left_text = format_pseudo_operator(
      ast.get_source_segment(source_code, left)
      or serialize_switch_expression(left, source_code or "")
    )
    right_text = format_pseudo_operator(
      ast.get_source_segment(source_code, right)
      or serialize_switch_expression(right, source_code or "")
    )

  optimized = _optimize_comparison_switch_ast(
    code,
    range_entries,
    default_node,
    nodes_by_name,
    action2_by_ref_id,
    object_new_names,
  )
  if optimized is None:
    return None
  expression, optimized_ranges, optimized_default = optimized
  operator_symbols = {
    ast.Lt: "<",
    ast.Eq: "==",
    ast.Gt: ">",
    ast.LtE: "<=",
    ast.GtE: ">=",
  }
  operator = operator_symbols[type(expression.ops[0])]
  return f"({left_text} {operator} {right_text})", optimized_ranges, optimized_default


def rewrite_industry_var_64_switch(
  feat_feature: str,
  effective_code: object,
  ranges_node: ast.AST | None,
) -> tuple[ast.expr, list[tuple[int, int]], str | None] | None:
  if feat_feature != "FEAT_INDUSTRIES" or not isinstance(ranges_node, ast.Dict):
    return None
  spec = parse_var_spec(effective_code, default_mask=0xFFFFFFFF)
  if spec is None:
    return None
  variable_id, start, mask, param, _mask_explicit = spec
  if (
    variable_id != 0x64
    or start != 0
    or mask not in {0xFFFF, 0xFFFFFFFF}
    or not isinstance(param, int)
    or not 0 <= param <= 0xFF
  ):
    return None
  if not ranges_node.keys:
    return None

  parsed_ranges: list[tuple[int, int]] = []
  for key_node in ranges_node.keys:
    if key_node is None:
      return None
    bounds = switch_range_bounds(key_node)
    if bounds is None:
      return None
    parsed_ranges.append(bounds)

  arg_text = str(param & 0x7F) if param & 0x80 else f"{param}, 0"
  arguments = [ast.Constant(param & 0x7F)] if param & 0x80 else [ast.Constant(param), ast.Constant(0)]

  def make_call(name: str) -> ast.Call:
    call = ast.Call(func=ast.Name(id=name, ctx=ast.Load()), args=arguments, keywords=[])
    if isinstance(effective_code, ast.AST):
      for child in ast.walk(call):
        ast.copy_location(child, effective_code)
    return call

  if len(parsed_ranges) == 1 and parsed_ranges[0] == (mask, mask):
    note = (
      f"// TODO: Converted var[0x64] == 0x{mask:X} (no instance found) "
      f"to industry_count({arg_text}) == 0; var 0x64 ignores the "
      f"current industry instance if already built."
    )
    return make_call("industry_count"), [(0, 0)], note

  remapped_ranges = [
    (
      0xFFFF if low == 0xFFFFFFFF else low,
      0xFFFF if high == 0xFFFFFFFF else high,
    )
    for low, high in parsed_ranges
  ]
  return make_call("industry_distance"), remapped_ranges, None


def is_raw_transported_pct_expression(
  feat_feature: str,
  effective_code: object,
  ranges_node: ast.AST | None,
) -> bool:
  if feat_feature != "FEAT_INDUSTRIES":
    return False
  if isinstance(effective_code, ast.Name) and effective_code.id in {
    "transported_last_month_pct_1",
    "transported_last_month_pct_2",
  }:
    return True
  spec = parse_var_spec(effective_code, default_mask=0xFF)
  if spec is not None:
    variable_id, start, mask, _param, _mask_explicit = spec
    if variable_id in {0x9C, 0x9D, 0x71} and start == 0 and mask in {0xFF, 0xFFFF, 0xFFFFFFFF}:
      return True
  if (
    isinstance(effective_code, ast.Call)
    and isinstance(effective_code.func, ast.Name)
    and effective_code.func.id == "transported_last_month_pct"
    and len(effective_code.args) == 1
    and isinstance(effective_code.args[0], ast.Name)
    and effective_code.args[0].id in {"CARGO_OUTPUT_1", "CARGO_OUTPUT_2"}
    and isinstance(ranges_node, ast.Dict)
  ):
    for key_node in ranges_node.keys:
      if key_node is None:
        continue
      bounds = switch_range_bounds(key_node)
      if bounds is not None and bounds[1] > 100:
        return True
  return False


def scale_raw_pct_value(value: int) -> int:
  clamped = max(0, min(255, value))
  return (clamped * 101) // 256


def format_scaled_pct_key(bounds: tuple[int, int]) -> tuple[str, tuple[int, int]]:
  low = scale_raw_pct_value(bounds[0])
  high = scale_raw_pct_value(bounds[1])
  if low == high:
    return str(low), (low, high)
  return f"{low} .. {high}", (low, high)


def format_range_bounds(bounds: tuple[int, int]) -> str:
  def format_one(number: int) -> str:
    if 0 <= number <= 9:
      return str(number)
    return f"0x{number:X}"

  low, high = bounds
  if low == high:
    return format_one(low)
  return f"{format_one(low)} .. {format_one(high)}"


@dataclass
class _SwitchContext:
  """Kontekst generowania switcha Ă˘â‚¬â€ť dane wspÄ‚Ĺ‚lne dla wszystkich etapÄ‚Ĺ‚w.

  Grupuje argumenty, ktÄ‚Ĺ‚re wielokrotnie przekazywane sĂ„â€¦ miĂ„â„˘dzy helperami,
  aby generate_switch() mogÄąâ€ša koordynowaĂ„â€ˇ przepÄąâ€šyw bez dÄąâ€šugich list parametrÄ‚Ĺ‚w.
  """

  feat_feature: str
  scope: str
  switch_name: str
  original_switch_name: str
  line: int
  code: ast.Module | None
  original_code: str
  code_error: str | None
  store_condition: bool
  ranges_node: ast.AST | None
  default_node: ast.AST | None
  cargo_extraction_spec: tuple[int, int, int, str] | None
  is_cargo_callback: bool
  variable_feature: str
  expr_acceptance_cargo_ids: list[int] | None
  expr_production_cargo_ids: list[int] | None
  action2_tables: object | None
  variable_index: object | None
  callback_variable_contexts: dict[str, str] | None
  cargo_labels: object | None
  callback_names: frozenset[str] | None
  railtyable_table: RailtypeTable | None
  action2_nodes_by_name: dict[str, Node] | None
  action2_by_ref_id: dict[int, list[str]] | None
  object_new_names: dict[str, str] | None
  naming_diagnostics: dict[str, str] | None


def _switch_output_name(node: Node, object_new_names: dict[str, str] | None) -> str:
  """Return the NML name generated for a switch node."""
  original = node.name or (
    f"switch_{normalize_feature_name(NodeArguments(node).normalized.get('feature', 'UNKNOWN')).lower()}_{node.line}"
  )
  if object_new_names is not None:
    return object_new_names.get(original, original)
  return original


def _resolve_switch_call_target(
  ref_id: int,
  node: Node,
  all_nodes: list[Node],
  node_index: int,
  object_new_names: dict[str, str] | None,
) -> str | None:
  """Find the nearest preceding switch with the same feature and ref_id."""
  current_feature = normalize_feature_name(NodeArguments(node).normalized.get("feature", "UNKNOWN"))
  for candidate in reversed(all_nodes[:node_index]):
    if candidate.kind != "Switch":
      continue
    candidate_feature = normalize_feature_name(NodeArguments(candidate).normalized.get("feature", "UNKNOWN"))
    if candidate_feature != current_feature:
      continue
    candidate_ref_id = NodeArguments(candidate).normalized.get("ref_id")
    if isinstance(candidate_ref_id, bool) or not isinstance(candidate_ref_id, int):
      raw_ref_id = NodeArguments(candidate).raw.get("ref_id")
      candidate_ref_id = ast_integer(raw_ref_id) if raw_ref_id is not None else None
    if candidate_ref_id != ref_id:
      continue
    return _switch_output_name(candidate, object_new_names)
  return None


def _resolve_switch_call_references(
  module: ast.Module | None,
  node: Node,
  all_nodes: list[Node],
  node_index: int,
  object_new_names: dict[str, str] | None,
) -> tuple[ast.Module | None, bool]:
  """Replace ``call(<ref_id>)`` nodes with resolved switch calls."""
  if module is None:
    return None, False

  class _CallReferenceTransformer(ast.NodeTransformer):
    def __init__(self) -> None:
      self.changed = False

    def visit_Call(self, call_node: ast.Call) -> ast.AST:
      transformed = self.generic_visit(call_node)
      if not isinstance(transformed, ast.Call):
        return transformed
      call_node = transformed
      if not (
        isinstance(call_node.func, ast.Name)
        and call_node.func.id == "call"
        and len(call_node.args) == 1
        and not call_node.keywords
      ):
        return call_node
      argument = call_node.args[0]
      if not (
        isinstance(argument, ast.Constant) and isinstance(argument.value, int) and not isinstance(argument.value, bool)
      ):
        return call_node
      target = _resolve_switch_call_target(
        argument.value,
        node,
        all_nodes,
        node_index,
        object_new_names,
      )
      if target is None:
        return call_node
      replacement = ast.Call(
        func=ast.Name(id=target, ctx=ast.Load()),
        args=[],
        keywords=[],
      )
      ast.copy_location(replacement, call_node)
      self.changed = True
      return replacement

  transformer = _CallReferenceTransformer()
  updated = transformer.visit(copy.deepcopy(module))
  if not isinstance(updated, ast.Module):
    raise TypeError("Switch AST call-reference transformation changed the module type")
  ast.fix_missing_locations(updated)
  return updated, transformer.changed


_RAILTYPE_SWITCH_VARIABLES = frozenset(
  {
    "current_railtype",
    "tile_supports_railtype",
    "tile_powers_railtype",
    "tile_is_railtype",
    "tile_has_railtype_badge",
  }
)

_CARGO_SWITCH_VARIABLES = frozenset({"cargo_type_in_veh"})


def _is_railtyable_switch_code(code: object) -> bool:
  """Return whether a switch expression indexes a railtype table by ID."""
  if isinstance(code, ast.Name):
    return code.id in _RAILTYPE_SWITCH_VARIABLES
  return (
    isinstance(code, ast.Call)
    and isinstance(code.func, ast.Name)
    and code.func.id in _RAILTYPE_SWITCH_VARIABLES
  )


def _is_cargo_switch_code(code: object) -> bool:
  """Return whether a switch expression indexes a cargo table by ID."""
  return isinstance(code, ast.Name) and code.id in _CARGO_SWITCH_VARIABLES


def _coerce_label_table(labels: object) -> LabelTable | None:
  if isinstance(labels, LabelTable):
    return labels
  if isinstance(labels, Mapping):
    return coerce_cargo_table(labels)
  return None


def _map_label_range_key(
  table: LabelTable,
  key_node: ast.AST,
  context: str | None,
) -> str | None:
  bounds = switch_range_bounds(key_node)
  if bounds is None:
    return None
  low, high = bounds
  low_text = format_label(
    table,
    low,
    quoted=False,
    fallback=switch_range_key(ast.Constant(low), context),
  )
  if low == high:
    return low_text
  high_text = format_label(
    table,
    high,
    quoted=False,
    fallback=switch_range_key(ast.Constant(high), context),
  )
  return f"{low_text} .. {high_text}"


def _effective_expression_ast(code_ast: ast.Module | None) -> ast.AST | None:
  if code_ast is None:
    return None
  if code_ast.body:
    last = code_ast.body[-1]
    if isinstance(last, ast.Expr):
      return last.value
  return code_ast


def _build_switch_context(
  node: Node,
  callback_variable_contexts: dict[str, str] | None,
  cargo_labels: object | None,
  railtyable_table: RailtypeTable | None,
  action2_nodes_by_name: dict[str, Node] | None,
  action2_by_ref_id: dict[int, list[str]] | None,
  size_config: object | None,
  callback_names: frozenset[str] | None,
  object_new_names: dict[str, str] | None,
  naming_diagnostics: dict[str, str] | None,
  acceptance_cargo_ids: list[int] | None,
  production_cargo_ids: list[int] | None,
) -> _SwitchContext:
  size_overrides = resolve_size_override_set(size_config)
  action2_tables = size_overrides.action2_tables if size_overrides is not None else None
  variable_index = size_overrides.variable_index if size_overrides is not None else None

  node_arguments = NodeArguments(node)
  args_node = node_arguments.raw
  args = node_arguments.normalized

  code_ast, original_code, code_error = switch_code_parts(node)
  if code_error is not None and code_error.startswith("switch code must be a string,"):
    original_code = ""
  current_code = copy.deepcopy(code_ast)
  _switch_args: SwitchArgs = {
    "feature": normalize_feature_name(args.get("feature", "UNKNOWN")),
    "related_scope": args.get("related_scope") is True,
    "code": current_code,
    "original_code": original_code,
    "code_error": code_error,
  }
  feat_feature = _switch_args.get("feature", "UNKNOWN")
  scope = "PARENT" if _switch_args.get("related_scope", False) else "SELF"
  cargo_extraction_spec = _cargo_id_extraction_for_callbacks(callback_names, feat_feature)
  is_cargo_callback = cargo_extraction_spec is not None
  variable_feature = action2_variable_feature(feat_feature, scope)
  expr_acceptance_cargo_ids = acceptance_cargo_ids if feat_feature == "FEAT_INDUSTRIES" else None
  expr_production_cargo_ids = production_cargo_ids if feat_feature == "FEAT_INDUSTRIES" else None
  original_switch_name = node.name or f"switch_{feat_feature.lower()}_{node.line}"
  switch_name = (
    object_new_names.get(original_switch_name, original_switch_name) if object_new_names else original_switch_name
  )
  store_condition = switch_code_has_store_ast(current_code)

  return _SwitchContext(
    feat_feature=feat_feature,
    scope=scope,
    switch_name=switch_name,
    original_switch_name=original_switch_name,
    line=node.line,
    code=current_code,
    original_code=original_code,
    code_error=code_error,
    store_condition=store_condition,
    ranges_node=args_node.get("ranges"),
    default_node=args_node.get("default"),
    cargo_extraction_spec=cargo_extraction_spec,
    is_cargo_callback=is_cargo_callback,
    variable_feature=variable_feature,
    expr_acceptance_cargo_ids=expr_acceptance_cargo_ids,
    expr_production_cargo_ids=expr_production_cargo_ids,
    action2_tables=action2_tables,
    variable_index=variable_index,
    callback_variable_contexts=callback_variable_contexts,
    cargo_labels=cargo_labels,
    railtyable_table=railtyable_table,
    callback_names=callback_names,
    action2_nodes_by_name=action2_nodes_by_name,
    action2_by_ref_id=action2_by_ref_id,
    object_new_names=object_new_names,
    naming_diagnostics=naming_diagnostics,
  )


def _replace_last_expression(module: ast.Module, expression: ast.expr) -> ast.Module:
  replacement = ast.Expr(value=expression)
  body = list(module.body)
  if body and isinstance(body[-1], ast.Expr):
    ast.copy_location(replacement, body[-1])
    body[-1] = replacement
  else:
    body.append(replacement)

  result = ast.Module(body=body, type_ignores=list(module.type_ignores))
  ast.fix_missing_locations(result)
  return result


def _process_ranges(
  ctx: _SwitchContext,
  code_source: str,
) -> tuple[
  list[tuple[str, str]],
  list[tuple[int, int]] | None,
  list[str],
  list[tuple[ast.AST, str | None]],
  ast.Module,
  str | None,
]:
  range_entries: list[tuple[str, str]] = []
  switch_notes: list[str] = []
  switch_ranges: list[tuple[int, int]] | None = None
  effective_ast = ctx.code
  if effective_ast is None:
    raise ValueError("switch code AST is unavailable")
  effective_expression = _effective_expression_ast(effective_ast)
  if effective_expression is None:
    raise ValueError("switch code has no effective AST expression")
  effective_source_text: str | None = code_source

  range_values: dict[ast.AST, str] = {}
  var64_rewrite = rewrite_industry_var_64_switch(
    ctx.variable_feature,
    effective_expression,
    ctx.ranges_node,
  )
  if var64_rewrite is not None:
    replacement_expr, remapped_bounds, var64_note = var64_rewrite
    effective_ast = _replace_last_expression(effective_ast, replacement_expr)
    effective_expression = replacement_expr
    effective_source_text = None
    if var64_note:
      switch_notes.append(var64_note)
    if isinstance(ctx.ranges_node, ast.Dict):
      for bounds, value_node in zip(remapped_bounds, ctx.ranges_node.values):
        range_entries.append(
          (
            format_range_bounds(bounds),
            switch_return_value(
              value_node,
              ctx.action2_nodes_by_name,
              ctx.action2_by_ref_id,
              ctx.object_new_names,
            ),
          )
        )
  else:
    if (
      parse_var_spec(effective_expression) is not None
      and ctx.default_node is not None
      and isinstance(ctx.ranges_node, ast.Dict)
      and ctx.ranges_node.keys
    ):
      parsed_ranges = [switch_range_bounds(key_node) for key_node in ctx.ranges_node.keys if key_node is not None]
      if len(parsed_ranges) == len(ctx.ranges_node.keys) and all(bounds is not None for bounds in parsed_ranges):
        switch_ranges = [bounds for bounds in parsed_ranges if bounds is not None]

    code_constant_context = constant_context_for_expression(
      effective_expression,
      ctx.variable_feature,
      switch_ranges,
      ctx.callback_variable_contexts,
      ctx.variable_index,
    )
    scale_pct = is_raw_transported_pct_expression(
      ctx.variable_feature,
      effective_expression,
      ctx.ranges_node,
    )
    if scale_pct:
      pct_spec = parse_var_spec(effective_expression, default_mask=0xFF)
      if pct_spec is not None and pct_spec[0] in {0x9C, 0x9D}:
        output_cargo = "CARGO_OUTPUT_1" if pct_spec[0] == 0x9C else "CARGO_OUTPUT_2"
        replacement_expr = ast.Call(
          func=ast.Name(id="transported_last_month_pct", ctx=ast.Load()),
          args=[ast.Name(id=output_cargo, ctx=ast.Load())],
          keywords=[],
        )
        for child in ast.walk(replacement_expr):
          ast.copy_location(child, effective_expression)
        effective_ast = _replace_last_expression(effective_ast, replacement_expr)
        effective_expression = replacement_expr
        effective_source_text = None

    scaled_bounds_seen: list[tuple[int, int]] = []
    if isinstance(ctx.ranges_node, ast.Dict):
      total_ranges = len(ctx.ranges_node.keys)
      logger.debug("Switch %s: processing %d range entries", ctx.switch_name, total_ranges)
      for key_node, value_node in zip(ctx.ranges_node.keys, ctx.ranges_node.values):
        if key_node is None:
          continue
        bounds = switch_range_bounds(key_node) if scale_pct else None
        if scale_pct and bounds is not None:
          key_text, scaled_bounds = format_scaled_pct_key(bounds)
          if any(not (scaled_bounds[1] < prev[0] or scaled_bounds[0] > prev[1]) for prev in scaled_bounds_seen):
            overlap_note = (
              "// TODO: Overlapping percentage ranges after 0..255 -> 0..100% conversion (adjust boundary manually)."
            )
            if overlap_note not in switch_notes:
              switch_notes.append(overlap_note)
          scaled_bounds_seen.append(scaled_bounds)
        else:
          key_text = switch_range_key(key_node, code_constant_context)
          if (
            ctx.is_cargo_callback
            and ctx.cargo_labels is not None
            and _is_cargo_id_extraction_expression(
              effective_expression,
              ctx.cargo_extraction_spec,
            )
          ):
            integer = ast_integer(key_node)
            if integer is not None:
              key_text, _replaced = resolve_cargo_label(
                ctx.cargo_labels,
                integer,
                quoted=False,
                fallback=key_text,
              )
        if _is_railtyable_switch_code(effective_expression) and ctx.railtyable_table is not None:
          mapped_key = _map_label_range_key(ctx.railtyable_table, key_node, code_constant_context)
          if mapped_key is not None:
            key_text = mapped_key
        if _is_cargo_switch_code(effective_expression):
          cargo_table = _coerce_label_table(ctx.cargo_labels)
          if cargo_table is not None:
            mapped_key = _map_label_range_key(cargo_table, key_node, code_constant_context)
            if mapped_key is not None:
              key_text = mapped_key
        return_value = switch_return_value(
          value_node,
          ctx.action2_nodes_by_name,
          ctx.action2_by_ref_id,
          ctx.object_new_names,
        )
        range_values[value_node] = return_value
        range_entries.append((key_text, return_value))
    elif isinstance(ctx.ranges_node, ast.Constant) and isinstance(ctx.ranges_node.value, dict):
      for key, value in ctx.ranges_node.value.items():
        range_entries.append((str(key), str(value)))

  ast_range_entries: list[tuple[ast.AST, str | None]] = []
  if isinstance(ctx.ranges_node, ast.Dict):
    ast_range_entries = [
      (key_node, range_values.get(value_node))
      for key_node, value_node in zip(ctx.ranges_node.keys, ctx.ranges_node.values)
      if key_node is not None
    ]

  return range_entries, switch_ranges, switch_notes, ast_range_entries, effective_ast, effective_source_text


def _apply_callback_codes_to_entries(
  ctx: _SwitchContext, range_entries: list[tuple[str, str]]
) -> list[tuple[str, str]]:
  return [
    (key, apply_callback_return_codes(value, ctx.callback_names, ctx.cargo_labels)) for key, value in range_entries
  ]


def _apply_callback_code_to_default(ctx: _SwitchContext, optimized_default: str | None) -> str | None:
  if optimized_default is None:
    return None
  return apply_callback_return_codes(optimized_default, ctx.callback_names, ctx.cargo_labels)


def _compute_default_return_value(
  ctx: _SwitchContext,
  default_node: ast.AST | None,
  optimized: object | None,
  optimized_default: str | None,
) -> str | None:
  if optimized is not None:
    return optimized_default
  if default_node is None:
    return None
  dv = switch_return_value(
    default_node,
    ctx.action2_nodes_by_name,
    ctx.action2_by_ref_id,
    ctx.object_new_names,
  )
  return apply_callback_return_codes(dv, ctx.callback_names, ctx.cargo_labels)


def _deduplicate_switch_cases(
  range_entries: list[tuple[str, str]],
  default_return_value: str | None,
) -> list[tuple[str, str]]:
  if default_return_value is None:
    return range_entries
  if all(rv == default_return_value for _, rv in range_entries):
    return []
  return range_entries


def _substitute_object_names(ctx: _SwitchContext, expression: str) -> str:
  if not ctx.object_new_names:
    return expression
  for old_name, new_name in ctx.object_new_names.items():
    if old_name in expression:
      expression = re.sub(r"\b" + re.escape(old_name) + r"\b", new_name, expression)
  return expression


def _switch_location_header(ctx: _SwitchContext) -> str:
  return f"// Switch {ctx.original_switch_name} (line {ctx.line}):"


def _invalid_switch_output(ctx: _SwitchContext, node: Node) -> str:
  is_non_string = ctx.code_error is not None and ctx.code_error.startswith("switch code must be a string,")
  original = "<non-string>" if is_non_string else (ctx.original_code or "")
  lines = [
    _switch_location_header(ctx),
    f"// TODO: Switch code could not be formatted: {ctx.code_error or 'unknown error'}",
    "// Original expression (not emitted):",
  ]
  if original:
    lines.extend("// " + line for line in original.splitlines())
  else:
    lines.append("// <empty>")
  return _build_switch_output(
    ctx,
    "0",
    "\n".join(lines),
    [],
    None,
    None,
    ctx.default_node,
    [],
  )


def _build_switch_output(
  ctx: _SwitchContext,
  expression: str,
  expression_todo: str | None,
  range_entries: list[tuple[str, str]],
  optimized: object | None,
  optimized_default: str | None,
  default_node: ast.AST | None,
  switch_notes: list[str],
  default_override: str | None = None,
) -> str:
  lines: list[str] = []
  if expression_todo:
    header = _switch_location_header(ctx)
    if header not in expression_todo:
      lines.append(header)
    first_todo_line = expression_todo.splitlines()[0] if expression_todo.splitlines() else ""
    logger.warning("Switch %s (line %d): %s", ctx.original_switch_name, ctx.line, first_todo_line)
    lines.extend(expression_todo.split("\n"))
    lines.append("")
  if ctx.naming_diagnostics is not None:
    diagnostic = ctx.naming_diagnostics.get(ctx.original_switch_name)
    if diagnostic:
      lines.append(f"// Switch {ctx.original_switch_name}: no callback name - {diagnostic}")
  lines.append(f"switch({ctx.feat_feature}, {ctx.scope}, {ctx.switch_name}, {expression}) {{")
  for note in switch_notes:
    lines.append(f"    {note}")
  for range_key, return_value in range_entries:
    if return_value.startswith("//"):
      lines.append(f"    {range_key}: {return_value}")
    else:
      lines.append(f"    {range_key}: {return_value}")
  if optimized is not None:
    if optimized_default is not None:
      if optimized_default.startswith("//"):
        lines.append(f"    {optimized_default}")
      else:
        lines.append(f"    {optimized_default}")
  else:
    if default_override is not None:
      return_value = default_override
    elif default_node is not None:
      return_value = switch_return_value(
        default_node,
        ctx.action2_nodes_by_name,
        ctx.action2_by_ref_id,
        ctx.object_new_names,
      )
      return_value = apply_callback_return_codes(return_value, ctx.callback_names, ctx.cargo_labels)
    else:
      return_value = None
    if return_value is not None:
      if return_value.startswith("//"):
        lines.append(f"    {return_value}")
      else:
        lines.append(f"    {return_value}")
    else:
      lines.append("    // TODO: Switch has no default value")
  lines.append("}")
  return mark_generator_comments("\n".join(lines))


def generate_switch_impl(inputs) -> str:
  node = inputs.node
  resolution = inputs.resolution
  cargo_labels = inputs.cargo_labels
  conversion_tables = inputs.conversion_tables
  railtyable_table = conversion_tables.effective_railtyable_table if conversion_tables is not None else None
  size_config = inputs.size_config
  acceptance_cargo_ids = inputs.acceptance_cargo_ids
  production_cargo_ids = inputs.production_cargo_ids
  callback_variable_contexts = inputs.callback_variable_contexts

  action2_nodes_by_name = resolution.action2_nodes_by_name if resolution is not None else None
  action2_by_ref_id = resolution.action2_by_ref_id if resolution is not None else None
  callback_names = inputs.callback_names
  object_new_names = resolution.object_new_names if resolution is not None else None
  naming_diagnostics = resolution.switch_naming_diagnostics if resolution is not None else None
  modify_sprites = inputs.modify_sprites

  ctx = _build_switch_context(
    node,
    callback_variable_contexts,
    cargo_labels,
    railtyable_table,
    action2_nodes_by_name,
    action2_by_ref_id,
    size_config,
    callback_names,
    object_new_names,
    naming_diagnostics,
    acceptance_cargo_ids,
    production_cargo_ids,
  )

  code_notes: list[str] = []
  code_source = ctx.original_code
  code_was_modified = False
  if modify_sprites:
    code_modifications = [
      modification for modification in modify_sprites if modification.get("offset") == SWITCH_CODE_OFFSET
    ]
    is_non_string = ctx.code_error is not None and ctx.code_error.startswith("switch code must be a string,")
    if code_modifications and not is_non_string:
      ctx.code, code_notes, code_was_modified, code_source = apply_code_modifications_ast(
        ctx.code,
        code_modifications,
        code_source,
      )
      if code_was_modified:
        ctx.code_error = None
      ctx.store_condition = switch_code_has_store_ast(ctx.code)

  if inputs.all_nodes is not None and inputs.node_index is not None:
    ctx.code, references_changed = _resolve_switch_call_references(
      ctx.code,
      node,
      inputs.all_nodes,
      inputs.node_index,
      ctx.object_new_names,
    )
    if references_changed and ctx.code is not None:
      code_source = serialize_switch_expression(ctx.code, code_source)

  if ctx.code_error:
    return _invalid_switch_output(ctx, node)

  # Etap 1: przetwarzanie zakresów (ranges) switcha.
  range_entries, switch_ranges, switch_notes, ast_range_entries, final_ast, effective_source_text = _process_ranges(
    ctx,
    code_source,
  )

  # ModifySprites wymaga zachowania wszystkich gałęzi i oryginalnej kolejności;
  # optymalizacja porównawcza mogaby usunąć/poluzować pola wskazane przez offsety.
  optimized = (
    None
    if modify_sprites
    else _optimize_comparison_switch_ast(
      _effective_expression_ast(final_ast) or final_ast,
      ast_range_entries,
      ctx.default_node,
      ctx.action2_nodes_by_name,
      ctx.action2_by_ref_id,
      ctx.object_new_names,
    )
  )

  # Etap 3: sformatowanie wyraÄąÄ˝enia switcha.
  optimized_range_entries: list[tuple[str, str]] | None = None
  optimized_default: str | None = None
  if optimized is not None:
    optimized_expression, optimized_range_entries, optimized_default = optimized
    optimized_module = _replace_last_expression(final_ast, optimized_expression)
    expression, expression_todo = format_switch_expression_ast(
      optimized_module,
      ctx.feat_feature,
      callback_variable_contexts=ctx.callback_variable_contexts,
      cargo_labels=ctx.cargo_labels,
      variable_feature=ctx.variable_feature,
      variable_index=ctx.variable_index,
      action2_tables=ctx.action2_tables,
      format_store_condition=ctx.store_condition,
      acceptance_cargo_ids=ctx.expr_acceptance_cargo_ids,
      production_cargo_ids=ctx.expr_production_cargo_ids,
      original_code=effective_source_text or ctx.original_code,
      source_code_for_literals=code_source if effective_source_text is None else None,
    )
    range_entries = optimized_range_entries or []
  else:
    if final_ast is not None:
      expression, expression_todo = format_switch_expression_ast(
        final_ast,
        ctx.feat_feature,
        switch_ranges,
        ctx.default_node is not None,
        callback_variable_contexts=ctx.callback_variable_contexts,
        cargo_labels=ctx.cargo_labels,
        variable_feature=ctx.variable_feature,
        variable_index=ctx.variable_index,
        action2_tables=ctx.action2_tables,
        format_store_condition=ctx.store_condition,
        acceptance_cargo_ids=ctx.expr_acceptance_cargo_ids,
        production_cargo_ids=ctx.expr_production_cargo_ids,
        original_code=effective_source_text,
        source_code_for_literals=code_source if effective_source_text is None else None,
      )
    else:
      raise AssertionError("switch AST was expected after _process_ranges")

  # Etap 4: zastosowanie kodÄ‚Ĺ‚w zwrotnych callbackÄ‚Ĺ‚w.
  range_entries = _apply_callback_codes_to_entries(ctx, range_entries)
  if optimized is not None and optimized_default is not None:
    optimized_default = _apply_callback_code_to_default(ctx, optimized_default)

  # ModifySprites: preserve every branch and apply entries by their real offsets.
  if modify_sprites:
    default_override = _compute_default_return_value(ctx, ctx.default_node, None, None)
    range_entries, default_override, result_notes = apply_switch_result_modifications(
      range_entries,
      modify_sprites,
      default_override,
    )
    return _build_switch_output(
      ctx,
      expression,
      expression_todo,
      range_entries,
      None,
      None,
      ctx.default_node,
      switch_notes + code_notes + result_notes,
      default_override=default_override,
    )

  # Etap 5: deduplikacja przypadkÄ‚Ĺ‚w gdy wszystkie gaÄąâ€šĂ„â„˘zie zwracajĂ„â€¦ to samo.
  if ctx.default_node is not None and range_entries:
    default_return_value = _compute_default_return_value(ctx, ctx.default_node, optimized, optimized_default)
    range_entries = _deduplicate_switch_cases(range_entries, default_return_value)

  # Etap 6: podstawienie nowych nazw obiektÄ‚Ĺ‚w w wyraÄąÄ˝eniu.
  expression = _substitute_object_names(ctx, expression)

  # Etap 7: zbudowanie wynikowych linii wyjÄąâ€şcia.
  return _build_switch_output(
    ctx,
    expression,
    expression_todo,
    range_entries,
    optimized,
    optimized_default,
    ctx.default_node,
    switch_notes,
  )


def generate_switch(
  node: Node,
  callback_variable_contexts: dict[str, str] | None = None,
  cargo_labels=None,
  action2_nodes_by_name: dict[str, Node] | None = None,
  action2_by_ref_id: dict[int, list[str]] | None = None,
  size_config=None,
  callback_names: frozenset[str] | None = None,
  object_new_names: dict[str, str] | None = None,
  naming_diagnostics: dict[str, str] | None = None,
  acceptance_cargo_ids: list[int] | None = None,
  production_cargo_ids: list[int] | None = None,
  modify_sprites: list[dict[str, int]] | None = None,
  all_nodes: list[Node] | None = None,
  node_index: int | None = None,
  conversion_tables: ConversionTables | None = None,
) -> str:
  """Publiczny wrapper zachowujĂ„â€¦cy dotychczasowĂ„â€¦ sygnaturĂ„â„˘."""
  from .inputs import SwitchInputs
  from .node_context import ResolutionContext

  resolution = ResolutionContext(
    switch_callback_contexts=callback_variable_contexts,
    action2_nodes_by_name=action2_nodes_by_name,
    action2_by_ref_id=action2_by_ref_id,
    switch_callback_names=callback_names,
    object_new_names=object_new_names,
    switch_naming_diagnostics=naming_diagnostics,
  )
  inputs = SwitchInputs(
    node=node,
    cargo_labels=cargo_labels,
    resolution=resolution,
    size_config=size_config,
    callback_variable_contexts=callback_variable_contexts,
    callback_names=callback_names,
    acceptance_cargo_ids=acceptance_cargo_ids,
    production_cargo_ids=production_cargo_ids,
    modify_sprites=modify_sprites,
    all_nodes=all_nodes,
    node_index=node_index,
    conversion_tables=conversion_tables,
  )
  return generate_switch_impl(inputs)
