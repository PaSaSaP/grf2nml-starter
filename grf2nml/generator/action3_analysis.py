"""Analiza i nazewnictwo kontekstów callbacków dla Action3."""

import ast
import re
from collections.abc import Iterator
from dataclasses import replace

from .ast_helpers import ast_integer
from .comments import normalize_feature_name
from .constants import CALLBACK_VARIABLE_CONSTANT_CONTEXTS
from .callback_resolver import CallbackResolutionContext, CallbackUsage, SwitchCallbackContext, resolve_context_names
from .loader import ACTION3_CALLBACK_CONFLICTS, ACTION3_CALLBACK_NAMES, CALLBACK_RESOLVER
from .train_change_properties import is_change_properties_subdispatcher, change_property_callback_name
from .switch_code import switch_code_expression_ast
from .references import build_reference_maps, is_referenceable_node, resolve_reference_name
from .switches import resolve_switch_call_target, switch_range_bounds
from ..project_logging import get_logger
from ..parser import Node, NodeArguments

logger = get_logger("action3")

# Per-conversion memoization for callback analysis.  Entries are keyed by the
# identity of their inputs (all_nodes and derived maps) and hold strong
# references to those inputs so the ids cannot be reused while cached.  The
# caches are cleared at the start of every conversion.
_CALLBACK_CONTEXT_CACHE: dict[tuple[int, int], dict] = {}
_CALLBACK_CONTEXT_REFS: list[tuple[object, object]] = []
_CALLBACK_NAME_CACHE: dict[tuple[int, int], dict] = {}
_CALLBACK_NAME_REFS: list[tuple[object, object]] = []
_BOUNDARY_INFO_CACHE: dict[tuple[int, int, int], tuple] = {}
_BOUNDARY_INFO_REFS: list[tuple[object, object, object]] = []
_NAMING_DIAGNOSTICS_CACHE: dict[tuple[int, int, int], dict] = {}
_NAMING_DIAGNOSTICS_REFS: list[tuple[object, object, object]] = []
_ACTION3_CALLBACK_INDEX_CACHE: dict[tuple[int, int], dict[tuple[str, int], tuple[tuple[int, int], ...]]] = {}
_ACTION3_CALLBACK_INDEX_REFS: list[tuple[list[Node], dict[str, Node]]] = []
_ACTION3_NODES_BY_NAME_CACHE: dict[int, dict[str, Node]] = {}
_ACTION3_NODES_BY_NAME_REFS: list[list[Node]] = []


def reset_action3_analysis_caches() -> None:
  """Drop all per-conversion callback analysis caches."""
  _CALLBACK_CONTEXT_CACHE.clear()
  _CALLBACK_CONTEXT_REFS.clear()
  _CALLBACK_NAME_CACHE.clear()
  _CALLBACK_NAME_REFS.clear()
  _BOUNDARY_INFO_CACHE.clear()
  _BOUNDARY_INFO_REFS.clear()
  _NAMING_DIAGNOSTICS_CACHE.clear()
  _NAMING_DIAGNOSTICS_REFS.clear()
  _ACTION3_CALLBACK_INDEX_CACHE.clear()
  _ACTION3_CALLBACK_INDEX_REFS.clear()
  _ACTION3_NODES_BY_NAME_CACHE.clear()
  _ACTION3_NODES_BY_NAME_REFS.clear()


def is_current_callback_expression(code: object) -> bool:
  if isinstance(code, ast.Constant) and isinstance(code.value, str):
    code = code.value
  if isinstance(code, ast.Module):
    if not code.body or not isinstance(code.body[-1], ast.Expr):
      return False
    expression = code.body[-1].value
  elif isinstance(code, ast.AST):
    expression = code
  elif isinstance(code, str):
    try:
      expression = ast.parse(code.strip(), mode="eval").body
    except SyntaxError:
      return False
  else:
    return False

  def is_callback_name(node: ast.AST) -> bool:
    return isinstance(node, ast.Name) and node.id in {
      "current_callback",
      "current_callback_byte",
    }

  if is_callback_name(expression):
    return True
  if (
    isinstance(expression, ast.Call)
    and isinstance(expression.func, ast.Name)
    and expression.func.id == "getbits"
    and len(expression.args) == 3
    and is_callback_name(expression.args[0])
    and ast_integer(expression.args[1]) == 0
    and ast_integer(expression.args[2]) == 8
  ):
    return True
  return bool(
    isinstance(expression, ast.Call)
    and isinstance(expression.func, ast.Name)
    and expression.func.id == "var"
    and len(expression.args) == 1
    and ast_integer(expression.args[0]) == 12
    and all(
      keyword.arg == "shift"
      and ast_integer(keyword.value) == 0
      or keyword.arg == "and"
      and ast_integer(keyword.value) in {255, 65535}
      for keyword in expression.keywords
    )
  )


def code_ast_from_node(node: Node) -> ast.AST | None:
  """Return the effective Switch/RandomSwitch code expression AST, if available."""
  return switch_code_expression_ast(node)


def action3_dispatcher(
  action3: Node,
  feat_feature: str,
  nodes_by_name: dict[str, Node],
) -> tuple[str, list[tuple[ast.AST, ast.AST]], ast.AST | None] | None:
  default_node = NodeArguments(action3).raw.get("default")
  if not isinstance(default_node, ast.Name):
    return None
  dispatcher = nodes_by_name.get(default_node.id)
  if dispatcher is None or dispatcher.kind != "Switch":
    return None
  dispatcher_args = NodeArguments(dispatcher).normalized
  if normalize_feature_name(
    dispatcher_args.get("feature", "UNKNOWN")
  ) != feat_feature or not is_current_callback_expression(switch_code_expression_ast(dispatcher)):
    return None

  ranges_node = NodeArguments(dispatcher).raw.get("ranges")
  dispatcher_default = NodeArguments(dispatcher).raw.get("default")
  if not isinstance(ranges_node, ast.Dict):
    return default_node.id, [], dispatcher_default

  ranges = []
  for key_node, value_node in zip(ranges_node.keys, ranges_node.values):
    if key_node is not None:
      ranges.append((key_node, value_node))
  return default_node.id, ranges, dispatcher_default


def reference_targets_in_ast(
  node: ast.AST,
  nodes_by_name: dict[str, Node],
  nodes_by_ref_id: dict[int, list[str]],
):
  for child in ast.walk(node):
    if isinstance(child, ast.Name):
      target = nodes_by_name.get(child.id)
      if target is not None and is_referenceable_node(target):
        yield child.id
    elif (
      isinstance(child, ast.Call)
      and isinstance(child.func, ast.Name)
      and child.func.id == "Ref"
      and len(child.args) == 1
    ):
      ref_id = ast_integer(child.args[0])
      if ref_id is None:
        continue
      matches = nodes_by_ref_id.get(ref_id, [])
      if len(matches) == 1:
        yield matches[0]


def parse_eval(text: str) -> ast.AST | None:
  try:
    return ast.parse(text.strip(), mode="eval").body
  except (SyntaxError, ValueError):
    return None


def reference_targets_in_text(
  text: str,
  nodes_by_name: dict[str, Node],
  nodes_by_ref_id: dict[int, list[str]],
):
  body = parse_eval(text)
  if body is None:
    return
  yield from reference_targets_in_ast(body, nodes_by_name, nodes_by_ref_id)


def ranges_value_nodes(
  ranges_node: ast.AST | str,
) -> list[ast.AST]:
  if isinstance(ranges_node, ast.Dict):
    return list(ranges_node.values)
  if isinstance(ranges_node, str):
    body = parse_eval(ranges_node)
    if isinstance(body, ast.Dict):
      return list(body.values)
    return [body] if body is not None else []
  return []


def iter_reference_edges(
  node: Node,
  nodes_by_name: dict[str, Node],
  nodes_by_ref_id: dict[int, list[str]],
  include_code: bool,
):
  """Yield every object referenced by *node* through ranges/default/maps/groups/code.

  ``ranges``/``maps``/``default`` may be either AST nodes or source text,
  so both forms are handled.
  """
  args = NodeArguments(node).normalized

  ranges_node = args.get("ranges")
  if ranges_node is not None:
    for value_node in ranges_value_nodes(ranges_node):
      yield from reference_targets_in_ast(value_node, nodes_by_name, nodes_by_ref_id)

  maps_node = args.get("maps")
  if maps_node is not None:
    for value_node in ranges_value_nodes(maps_node):
      yield from reference_targets_in_ast(value_node, nodes_by_name, nodes_by_ref_id)

  default_node = args.get("default")
  if default_node is not None:
    if isinstance(default_node, str):
      yield from reference_targets_in_text(default_node, nodes_by_name, nodes_by_ref_id)
    elif isinstance(default_node, ast.AST):
      yield from reference_targets_in_ast(default_node, nodes_by_name, nodes_by_ref_id)

  groups_node = args.get("groups")
  if isinstance(groups_node, ast.List):
    for element in groups_node.elts:
      yield from reference_targets_in_ast(element, nodes_by_name, nodes_by_ref_id)
  elif isinstance(groups_node, str):
    body = parse_eval(groups_node)
    if isinstance(body, ast.List):
      for element in body.elts:
        yield from reference_targets_in_ast(element, nodes_by_name, nodes_by_ref_id)
    elif body is not None:
      yield from reference_targets_in_ast(body, nodes_by_name, nodes_by_ref_id)

  if include_code:
    code_ast = code_ast_from_node(node)
    if code_ast is not None:
      yield from reference_targets_in_ast(code_ast, nodes_by_name, nodes_by_ref_id)


def iter_code_reference_edges(
  node: Node,
  nodes_by_name: dict[str, Node],
  nodes_by_ref_id: dict[int, list[str]],
):
  """Yield switches referenced by *node*'s code expression.

  Code references are switch calls.  Unlike plain dependencies, a called
  target inherits the caller's callback context even when it is a dispatcher
  boundary.  Explicit ``ref_*()`` calls inherit a weak copy of that context.
  """
  code_ast = code_ast_from_node(node)
  if code_ast is not None:
    yield from reference_targets_in_ast(code_ast, nodes_by_name, nodes_by_ref_id)


def _iter_ref_call_targets(
  expr: ast.AST | None,
  nodes_by_name: dict[str, Node],
  nodes_by_ref_id: dict[int, list[str]],
):
  """Yield targets of explicit ``ref_*()`` calls in *expr*."""
  if not isinstance(expr, ast.AST):
    return
  for child in ast.walk(expr):
    if isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id.startswith("ref_"):
      target = resolve_reference_name(child.func, nodes_by_name, nodes_by_ref_id)
      if target is not None:
        yield target


def _iter_switch_call_targets(
  expr: ast.AST | None,
  node: Node,
  all_nodes: list[Node],
  node_index: int,
):
  """Yield targets of ``call(<ref_id>)`` calls in *expr*.

  ``call(<ref_id>)`` is shorthand for the nearest preceding switch with the
  same feature and ref_id, so it must be resolved before weak-context
  collection can observe the target.
  """
  if not isinstance(expr, ast.AST):
    return
  for child in ast.walk(expr):
    if not (
      isinstance(child, ast.Call)
      and isinstance(child.func, ast.Name)
      and child.func.id == "call"
      and len(child.args) == 1
      and not child.keywords
    ):
      continue
    argument = child.args[0]
    if not (
      isinstance(argument, ast.Constant) and isinstance(argument.value, int) and not isinstance(argument.value, bool)
    ):
      continue
    target = resolve_switch_call_target(argument.value, node, all_nodes, node_index)
    if target is not None:
      yield target


def _noncode_expressions(node: Node) -> Iterator[ast.AST | None]:
  """Yield a switch's default and range value expressions."""
  args = NodeArguments(node).normalized
  yield from ranges_value_nodes(args.get("ranges"))
  default_node = args.get("default")
  if isinstance(default_node, str):
    default_node = parse_eval(default_node)
  yield default_node


def _weak_code_targets(
  node: Node,
  all_nodes: list[Node],
  node_index: int,
  nodes_by_name: dict[str, Node],
  nodes_by_ref_id: dict[int, list[str]],
) -> set[str]:
  """Yield code references whose context must be weak."""
  expression = code_ast_from_node(node)
  if not isinstance(expression, ast.AST):
    return set()
  targets = set(_iter_ref_call_targets(expression, nodes_by_name, nodes_by_ref_id))
  targets.update(_iter_switch_call_targets(expression, node, all_nodes, node_index))
  return targets


def _weak_noncode_targets(
  node: Node,
  all_nodes: list[Node],
  node_index: int,
  nodes_by_name: dict[str, Node],
  nodes_by_ref_id: dict[int, list[str]],
) -> set[str]:
  """Yield default/range references whose context must be weak."""
  targets: set[str] = set()
  for expression in _noncode_expressions(node):
    if not isinstance(expression, ast.AST):
      continue
    targets.update(_iter_ref_call_targets(expression, nodes_by_name, nodes_by_ref_id))
    targets.update(_iter_switch_call_targets(expression, node, all_nodes, node_index))
  return targets


def _code_edges_with_ref_calls(
  node: Node,
  all_nodes: list[Node],
  node_index: int,
  nodes_by_name: dict[str, Node],
  nodes_by_ref_id: dict[int, list[str]],
) -> Iterator[str]:
  """Yield code targets, including resolved ``call(<ref_id>)`` edges."""
  edges = list(iter_code_reference_edges(node, nodes_by_name, nodes_by_ref_id))
  expression = code_ast_from_node(node)
  if isinstance(expression, ast.AST):
    edges.extend(_iter_switch_call_targets(expression, node, all_nodes, node_index))
  yield from dict.fromkeys(edges)


def _noncode_edges_with_ref_calls(
  node: Node,
  all_nodes: list[Node],
  node_index: int,
  nodes_by_name: dict[str, Node],
  nodes_by_ref_id: dict[int, list[str]],
) -> Iterator[str]:
  """Yield default/range targets, including resolved ``call(<ref_id>)`` edges."""
  edges = list(iter_reference_edges(node, nodes_by_name, nodes_by_ref_id, include_code=False))
  for expression in _noncode_expressions(node):
    if isinstance(expression, ast.AST):
      edges.extend(_iter_switch_call_targets(expression, node, all_nodes, node_index))
  yield from dict.fromkeys(edges)


def iter_reference_edges_with_calls(
  node: Node,
  nodes_by_name: dict[str, Node],
  nodes_by_ref_id: dict[int, list[str]],
  all_nodes: list[Node],
  node_index: int,
) -> Iterator[str]:
  """Yield reference targets including resolved ``call(<ref_id>)`` edges.

  ``call(<ref_id>)`` is resolved to the nearest preceding switch with the
  same feature and ref_id, so split ownership sees the same target as the
  generated NML output.
  """
  edges = list(iter_reference_edges(node, nodes_by_name, nodes_by_ref_id, include_code=True))
  expressions: list[ast.AST | None] = [code_ast_from_node(node), *_noncode_expressions(node)]
  for expression in expressions:
    if not isinstance(expression, ast.AST):
      continue
    edges.extend(_iter_switch_call_targets(expression, node, all_nodes, node_index))
  yield from dict.fromkeys(edges)


def _collect_boundary_info_uncached(
  all_nodes: list[Node],
  nodes_by_name: dict[str, Node],
  nodes_by_ref_id: dict[int, list[str]],
) -> tuple[dict[str, set[str]], set[str]]:
  """Map dispatcher switches to their callback targets and collect boundaries.

  ``dispatcher_targets`` holds, for every ``current_callback`` dispatcher, the
  switches it points to.  ``boundaries`` are the switches directly referenced
  by an Action3 (its dispatcher plus that dispatcher's targets): context must
  not be carried through plain, non-callback dependencies into them.  A plain
  switch that merely shares a node with a dispatcher chain is not a boundary
  and keeps propagating normally.
  """
  dispatcher_targets: dict[str, set[str]] = {}
  for node in all_nodes:
    if node.kind not in {"Switch", "RandomSwitch"}:
      continue
    args = NodeArguments(node).normalized
    if not is_current_callback_expression(code_ast_from_node(node)):
      continue
    targets: set[str] = set()
    ranges_node = args.get("ranges")
    for value_node in ranges_value_nodes(ranges_node):
      target = resolve_reference_name(value_node, nodes_by_name, nodes_by_ref_id)
      if target is not None:
        targets.add(target)
    default_node = args.get("default")
    if default_node is not None:
      if isinstance(default_node, ast.AST):
        target = resolve_reference_name(default_node, nodes_by_name, nodes_by_ref_id)
        if target is not None:
          targets.add(target)
      elif isinstance(default_node, str):
        parsed = parse_eval(default_node)
        if isinstance(parsed, ast.AST):
          target = resolve_reference_name(parsed, nodes_by_name, nodes_by_ref_id)
          if target is not None:
            targets.add(target)
    dispatcher_targets[node.name] = targets

  boundaries: set[str] = set()
  for node in all_nodes:
    if node.kind != "Action3":
      continue
    args = NodeArguments(node).normalized
    feat_feature = normalize_feature_name(args.get("feature", "UNKNOWN"))
    dispatcher = action3_dispatcher(node, feat_feature, nodes_by_name)
    if dispatcher is None:
      continue
    dispatcher_name = dispatcher[0]
    boundaries.add(dispatcher_name)
    boundaries.update(dispatcher_targets.get(dispatcher_name, set()))
  return dispatcher_targets, boundaries


def collect_contexts_by_node(
  all_nodes: list[Node],
  plan_seeds,
  include_code: bool,
  house_slave_map: dict[int, tuple[int, str]] | None = None,
  house_entries: dict[int, list[tuple[str, str]]] | None = None,
  house_synthetic_callback_names: bool = False,
) -> dict[str, list[object]]:
  """Propagate per-Action3 callback contexts through the reference graph.

  ``plan_seeds(action3, nodes_by_name, nodes_by_ref_id)`` returns
  ``(root, context)`` pairs for one Action3.  Contexts are inherited unchanged
  along every reference edge, but an edge into a switch that is directly
  referenced by an Action3 (a context boundary) is only followed when it is a
  callback edge from that Action3's dispatcher.  This stops plain dependencies
  from extending a context beyond the Action3 boundary.
  """
  nodes_by_name, nodes_by_ref_id = build_reference_maps(all_nodes)
  index_by_id = {id(node): index for index, node in enumerate(all_nodes)}
  dispatcher_targets, boundaries = collect_boundary_info(all_nodes, nodes_by_name, nodes_by_ref_id)
  contexts_by_node: dict[str, list[object]] = {}

  def add(node_name: str, context: object) -> None:
    bucket = contexts_by_node.setdefault(node_name, [])
    if context not in bucket:
      bucket.append(context)

  def walk(root_name: str, context: object) -> None:
    stack = [(root_name, context)]
    visited: set[str] = set()
    while stack:
      current, current_context = stack.pop()
      if current in visited:
        continue
      visited.add(current)
      add(current, current_context)
      candidate = nodes_by_name.get(current)
      if candidate is None:
        continue
      node_index = index_by_id.get(id(candidate))
      if node_index is not None and include_code:
        weak_noncode_targets = _weak_noncode_targets(candidate, all_nodes, node_index, nodes_by_name, nodes_by_ref_id)
        noncode_edges = _noncode_edges_with_ref_calls(candidate, all_nodes, node_index, nodes_by_name, nodes_by_ref_id)
        weak_code_targets = _weak_code_targets(candidate, all_nodes, node_index, nodes_by_name, nodes_by_ref_id)
        code_edges = _code_edges_with_ref_calls(candidate, all_nodes, node_index, nodes_by_name, nodes_by_ref_id)
      else:
        weak_noncode_targets = set()
        noncode_edges = iter_reference_edges(candidate, nodes_by_name, nodes_by_ref_id, include_code=False)
        weak_code_targets = set()
        code_edges = iter(())

      for target in noncode_edges:
        if (
          target in boundaries and target in dispatcher_targets and target not in dispatcher_targets.get(current, set())
        ):
          # Plain (non-callback) dependency into a dispatcher
          # boundary must not carry context into it.
          continue
        target_context = current_context
        if target in weak_noncode_targets and isinstance(current_context, CallbackUsage):
          target_context = replace(current_context, weak=True)
        stack.append((target, target_context))

      if include_code:
        for target in code_edges:
          target_context = current_context
          if target in weak_code_targets and isinstance(current_context, CallbackUsage):
            target_context = replace(current_context, weak=True)
          stack.append((target, target_context))

  for node in all_nodes:
    if node.kind != "Action3":
      continue
    node_seeds = plan_seeds(node, nodes_by_name, nodes_by_ref_id)
    logger.debug("Action3 %s: seeds=%r", getattr(node, "name", None), node_seeds)
    for root_name, context in node_seeds:
      walk(root_name, context)

  # Item graphics sections (e.g. ``graphics { default: ref; }``) also
  # reference switches.  Treat each entry as a callback-context seed so
  # that a switch used only as ``graphics.default`` receives the
  # ``default`` context (and other graphic callbacks receive theirs).
  for node in all_nodes:
    if node.kind != "Define":
      continue
    source = getattr(node, "source", None)
    if not isinstance(source, str):
      continue
    for graphics_match in re.finditer(r"graphics\s*\{([^}]*)\}", source):
      block = graphics_match.group(1)
      for entry_match in re.finditer(r"(\w+)\s*:\s*(\w+)\s*;", block):
        key = entry_match.group(1)
        ref_name = entry_match.group(2)
        if ref_name not in nodes_by_name:
          continue
        if house_synthetic_callback_names:
          context = CallbackUsage(
            source="define_graphics",
            callback_id=None,
            name="default" if key == "default" else key,
          )
        else:
          context = "default" if key == "default" else key
        walk(ref_name, context)

  # Synthetic graphics_* entries from merged slave tiles also reference
  # switches.  Propagate context to those targets using an empty context
  # dict (no FEAT_HOUSE variable contexts exist) so dependent switches
  # inherit the house context through the reference graph.
  if house_slave_map and house_entries:
    for slave_id, (master_id, slot) in house_slave_map.items():
      if slot not in {"graphics_west", "graphics_east", "graphics_south"}:
        continue
      for key, target in house_entries.get(slave_id, []):
        if key == "__comment__":
          continue
        target_name = target.rstrip(";").strip()
        if target_name.startswith("// TODO:"):
          continue
        if target_name not in nodes_by_name:
          continue
        if house_synthetic_callback_names:
          context = CallbackUsage(
            source="house_graphics",
            callback_id=None,
            name="default" if key == "default" else key,
          )
        else:
          context = {}
        walk(target_name, context)

  for name, contexts in contexts_by_node.items():
    logger.debug("callback context for %s: %r", name, contexts)

  return contexts_by_node


def callback_name_for_feature(feat_feature: str, callback_id: int) -> str | None:
  """Nazwa NML callbacka dla pary (feature, callback_id).

  Przestrzeń nazw callbacków jest izolowana per feature: ten sam identyfikator
  w różnych feature to dwa różne callbacki i nie powoduje ze sobą konfliktu
  (każdy feature ma własną tabelę). W obrębie jednego feature wiele różnych
  nazw dla tego samego ID to konflikt — zwracamy None (ambiguitet), zamiast
  dowolnie wybierać jedną nazwę.
  """
  return ACTION3_CALLBACK_NAMES.get(feat_feature, {}).get(callback_id)


def callback_name_resolution_diagnostic(feat_feature: str, callback_id: int) -> str:
  """Konkretna przyczyna braku jednoznacznej nazwy dla (feature, callback_id).

  Zwraca None, gdy nazwa jest jednoznaczna lub callback nie istnieje w feature;
  inaczej opisuje rzeczywisty konflikt (lista nazw NML w konflikcie). Przestrzeń
  nazw jest per feature, więc ten sam ID w innym feature nie tworzy konfliktu.
  """
  names = ACTION3_CALLBACK_CONFLICTS.get(feat_feature, {}).get(callback_id)
  if names:
    return (
      f"callback in {feat_feature} maps to multiple NML names "
      f"({', '.join(names)}), distinguished by var10/flag_bit, so a dispatcher "
      f"range keyed only by the callback ID cannot pick one"
    )
  return f"callback is not defined for feature {feat_feature}"


def _range_contains(bounds: tuple[int, int] | None, value: int) -> bool:
  return bounds is not None and bounds[0] <= value <= bounds[1]


def _has_callback_in_ranges(
  callback_ranges: list[tuple[ast.AST, ast.AST]],
  callback_id: int,
) -> bool:
  return any(_range_contains(switch_range_bounds(key_node), callback_id) for key_node, _ in callback_ranges)


def resolve_train_visual_effect_name(
  callback_ranges: list[tuple[ast.AST, ast.AST]],
) -> str | None:
  """Resolve the TRAIN 0x10 callback name from its dispatcher ranges.

  The table declares two NML names for the same callback ID 0x10.  The
  resolver picks the spawn-model variant when the same dispatcher also
  defines create_effect (0x160), and the plain visual variant otherwise.
  """
  has_create_effect = _has_callback_in_ranges(callback_ranges, 0x160)
  return CALLBACK_RESOLVER.resolve(
    "FEAT_TRAINS",
    0x10,
    CallbackResolutionContext(has_create_effect=has_create_effect),
  )


def _build_action3_callback_index(
  all_nodes: list[Node],
  nodes_by_name: dict[str, Node],
) -> dict[tuple[str, int], tuple[tuple[int, int], ...]]:
  """Index Action3 callbacks by (feature, item id) for fast lookups.

  Each item maps to the dispatcher range bounds that contain its callback
  ids.  Building this once per node list avoids re-scanning every Action3
  node (and re-normalizing its arguments) for each item definition.
  """
  bounds_by_item: dict[tuple[str, int], list[tuple[int, int]]] = {}
  for node in all_nodes:
    if node.kind != "Action3":
      continue
    args = NodeArguments(node).normalized
    feat_feature = normalize_feature_name(args.get("feature", "UNKNOWN"))
    ids = args.get("ids", [])
    if isinstance(ids, (list, tuple)):
      item_ids = [value for value in ids if isinstance(value, int) and not isinstance(value, bool)]
    elif isinstance(ids, int) and not isinstance(ids, bool):
      item_ids = [ids]
    else:
      continue
    dispatcher = action3_dispatcher(node, feat_feature, nodes_by_name)
    if dispatcher is None:
      continue
    _, callback_ranges, _ = dispatcher
    bounds: list[tuple[int, int]] = []
    for key_node, _ in callback_ranges:
      range_bounds = switch_range_bounds(key_node)
      if range_bounds is not None:
        bounds.append(range_bounds)
    if not bounds:
      continue
    for item_id in item_ids:
      key = (feat_feature, item_id)
      existing = bounds_by_item.get(key)
      if existing is None:
        bounds_by_item[key] = bounds
      else:
        existing.extend(bounds)
  return {key: tuple(values) for key, values in bounds_by_item.items()}


def action3_has_callback_for_item(
  all_nodes: list[Node],
  feat_feature: str,
  item_id: object,
  callback_id: int,
  nodes_by_name: dict[str, Node] | None = None,
) -> bool:
  """Return whether an Action3 for *item_id* defines *callback_id*."""
  if not isinstance(item_id, int) or isinstance(item_id, bool):
    return False
  if all_nodes is None:
    return False
  if nodes_by_name is None:
    nodes_cache_key = id(all_nodes)
    nodes_by_name = _ACTION3_NODES_BY_NAME_CACHE.get(nodes_cache_key)
    if nodes_by_name is None:
      nodes_by_name, _ = build_reference_maps(all_nodes)
      _ACTION3_NODES_BY_NAME_CACHE[nodes_cache_key] = nodes_by_name
      _ACTION3_NODES_BY_NAME_REFS.append(all_nodes)
  cache_key = (id(all_nodes), id(nodes_by_name))
  index = _ACTION3_CALLBACK_INDEX_CACHE.get(cache_key)
  if index is None:
    index = _build_action3_callback_index(all_nodes, nodes_by_name)
    _ACTION3_CALLBACK_INDEX_CACHE[cache_key] = index
    _ACTION3_CALLBACK_INDEX_REFS.append((all_nodes, nodes_by_name))
  bounds = index.get((normalize_feature_name(feat_feature), item_id))
  if bounds is None:
    return False
  return any(low <= callback_id <= high for low, high in bounds)


def plan_callback_name_seeds(
  action3: Node,
  nodes_by_name: dict[str, Node],
  nodes_by_ref_id: dict[int, list[str]],
  cargo_labels: object = None,
):
  args = NodeArguments(action3).normalized
  feat_feature = normalize_feature_name(args.get("feature", "UNKNOWN"))
  dispatcher = action3_dispatcher(action3, feat_feature, nodes_by_name)
  seeds: list[tuple[str, CallbackUsage]] = []

  candidates: list[tuple[ast.AST, CallbackUsage]] = []

  if dispatcher is not None:
    _, callback_ranges, dispatcher_default = dispatcher
    if dispatcher_default is not None:
      default_target = resolve_reference_name(dispatcher_default, nodes_by_name, nodes_by_ref_id)
      if default_target is not None:
        default_name = "default"
        if feat_feature == "FEAT_INDUSTRIES":
          has_produce_256_ticks = any(ast_integer(key_node) == 0 for key_node, _ in callback_ranges)
          if not has_produce_256_ticks:
            default_name = "produce_256_ticks"
        seeds.append(
          (
            default_target,
            CallbackUsage(source="default", callback_id=None, name=default_name, feat_feature=feat_feature),
          )
        )
    for key_node, target_node in callback_ranges:
      bounds = switch_range_bounds(key_node)
      if bounds is None or bounds[1] - bounds[0] > 0xFFFF:
        candidates.append(
          (target_node, CallbackUsage(source="action3", callback_id=None, name=None, feat_feature=feat_feature))
        )
        continue
      low, high = bounds
      for callback_id in range(low, high + 1):
        if feat_feature == "FEAT_TRAINS" and callback_id == 0x36:
          master_names = set()
          for kn, _ in callback_ranges:
            other_id = ast_integer(kn)
            if other_id is None or other_id == 0x36:
              continue
            if feat_feature == "FEAT_TRAINS" and other_id == 0x10:
              master_names.add("visual_effect_and_powered")
              master_names.add("effect_spawn_model_and_powered")
              continue
            nm = callback_name_for_feature(feat_feature, other_id)
            if nm is not None:
              master_names.add(nm)
          switch_node = nodes_by_name.get(target_node.id) if isinstance(target_node, ast.Name) else None
          code_node = None
          ranges_node = None
          if switch_node is not None:
            code_node = switch_code_expression_ast(switch_node)
            ranges_node = NodeArguments(switch_node).raw.get("ranges")
          if is_change_properties_subdispatcher(code_node) and isinstance(ranges_node, ast.Dict):
            for k, v in zip(ranges_node.keys, ranges_node.values):
              prop_id = ast_integer(k)
              cb_name = change_property_callback_name(prop_id)
              if cb_name is None:
                continue
              if cb_name in master_names:
                continue
              resolved = resolve_reference_name(v, nodes_by_name, nodes_by_ref_id)
              if resolved is not None:
                candidates.append(
                  (
                    v,
                    CallbackUsage(
                      source="action3", callback_id=0x36, name=cb_name, feat_feature=feat_feature, weak=False
                    ),
                  )
                )
            continue
        if feat_feature == "FEAT_TRAINS" and callback_id == 0x10:
          has_create_effect = _has_callback_in_ranges(callback_ranges, 0x160)
          candidates.append(
            (
              target_node,
              CallbackUsage(
                source="action3",
                callback_id=0x10,
                resolution_context=CallbackResolutionContext(has_create_effect=has_create_effect),
                feat_feature=feat_feature,
              ),
            )
          )
        elif callback_id == 0 and callback_name_for_feature(feat_feature, 0) is None:
          candidates.append(
            (
              target_node,
              CallbackUsage(source="action3", callback_id=None, name="default", feat_feature=feat_feature),
            )
          )
        else:
          candidates.append(
            (
              target_node,
              CallbackUsage(
                source="action3",
                callback_id=callback_id,
                resolution_context=CallbackResolutionContext(),
                feat_feature=feat_feature,
              ),
            )
          )

  raw_maps = NodeArguments(action3).raw.get("maps")
  if isinstance(raw_maps, ast.Dict):
    from .action3 import action3_map_callback_name

    for key_node, value_node in zip(raw_maps.keys, raw_maps.values):
      cid = ast_integer(key_node) if isinstance(key_node, ast.AST) else key_node
      if not isinstance(cid, int) or isinstance(cid, bool):
        continue
      context_name = action3_map_callback_name(
        feat_feature,
        cid,
        cargo_labels,
        fallback=f"cargo_{cid:02X}",
      )
      if context_name is None:
        continue
      candidates.append(
        (
          value_node,
          CallbackUsage(source="maps", callback_id=None, name=context_name, feat_feature=feat_feature, weak=True),
        )
      )

  # Single loop: resolve the target name once and record every seed.
  for target_node, usage in candidates:
    target_name = resolve_reference_name(target_node, nodes_by_name, nodes_by_ref_id)
    if target_name is not None:
      seeds.append((target_name, usage))
  if dispatcher is None and feat_feature == "FEAT_HOUSES":
    default_node = NodeArguments(action3).raw.get("default")
    if isinstance(default_node, ast.Name):
      default_target = resolve_reference_name(default_node, nodes_by_name, nodes_by_ref_id)
      if default_target is not None:
        seeds.append(
          (
            default_target,
            CallbackUsage(source="default", callback_id=None, name="default", feat_feature=feat_feature),
          )
        )
  elif dispatcher is None:
    logger.debug(
      "Action3 %s: brak dyspozytora - brak kontekstu callbacku",
      getattr(action3, "name", None),
    )

  return seeds


def _collect_switch_callback_names_uncached(
  all_nodes: list[Node],
  cargo_labels: object = None,
) -> dict[str, SwitchCallbackContext]:
  def plan(action3, nodes_by_name, nodes_by_ref_id):
    return plan_callback_name_seeds(action3, nodes_by_name, nodes_by_ref_id, cargo_labels)

  from .action3 import build_house_graphics_data

  nodes_by_name, nodes_by_ref_id = build_reference_maps(all_nodes)
  house_slave_map, house_entries, _ = build_house_graphics_data(all_nodes, nodes_by_name, nodes_by_ref_id, None)

  contexts_by_node = collect_contexts_by_node(
    all_nodes,
    plan,
    include_code=True,
    house_slave_map=house_slave_map,
    house_entries=house_entries,
    house_synthetic_callback_names=True,
  )
  resolved: dict[str, SwitchCallbackContext] = {}
  for action2_name, usage_list in contexts_by_node.items():
    usages = {u for u in usage_list if isinstance(u, CallbackUsage)}
    if not usages:
      continue
    resolved[action2_name] = SwitchCallbackContext(usages=frozenset(usages))
  return resolved


def plan_variable_context_seeds(
  action3: Node,
  nodes_by_name: dict[str, Node],
  nodes_by_ref_id: dict[int, list[str]],
):
  args = NodeArguments(action3).normalized
  feat_feature = normalize_feature_name(args.get("feature", "UNKNOWN"))
  dispatcher = action3_dispatcher(action3, feat_feature, nodes_by_name)
  if dispatcher is None:
    return []
  _, callback_ranges, dispatcher_default = dispatcher
  seeds: list[tuple[str, dict[str, str] | None]] = []

  if dispatcher_default is not None:
    default_target = resolve_reference_name(dispatcher_default, nodes_by_name, nodes_by_ref_id)
    if default_target is not None:
      seeds.append((default_target, None))

  for key_node, target_node in callback_ranges:
    target_name = resolve_reference_name(target_node, nodes_by_name, nodes_by_ref_id)
    if target_name is None:
      continue
    bounds = switch_range_bounds(key_node)
    if bounds is None or bounds[1] - bounds[0] > 16:
      seeds.append((target_name, None))
      continue
    low, high = bounds
    contexts = [CALLBACK_VARIABLE_CONSTANT_CONTEXTS.get((feat_feature, cb_id)) for cb_id in range(low, high + 1)]
    if contexts and contexts[0] is not None and all(ctx == contexts[0] for ctx in contexts):
      seeds.append((target_name, contexts[0]))
    else:
      seeds.append((target_name, None))

  return seeds


def _collect_switch_naming_diagnostics_uncached(
  all_nodes: list[Node],
  switch_callback_contexts: dict[str, SwitchCallbackContext] | None,
  object_new_names: dict[str, str] | None,
) -> dict[str, str]:
  """Return a reason string for every Switch that did not receive a callback name."""
  if switch_callback_contexts is None:
    switch_callback_contexts = {}
  if object_new_names is None:
    object_new_names = {}

  diagnostics: dict[str, str] = {}
  for node in all_nodes:
    if node.kind != "Switch" or not node.name:
      continue
    name = node.name
    if name in object_new_names:
      continue
    ctx = switch_callback_contexts.get(name)
    usages = ctx.usages if ctx is not None else frozenset()
    resolved = resolve_context_names(usages)
    contexts = usages
    non_none = resolved
    if not contexts:
      diagnostics[name] = "no callback context"
    elif len(non_none) == 0:
      diagnostics[name] = "context lost on all paths"
    elif len(non_none) >= 2:
      diagnostics[name] = "ambiguous callback contexts: " + ", ".join(sorted(str(c) for c in non_none))
    else:
      diagnostics[name] = "context not assigned"
  return diagnostics


def _collect_switch_callback_contexts_uncached(
  all_nodes: list[Node],
  object_new_names: dict[str, str] | None = None,
) -> dict[str, dict[str, str]]:
  def plan(action3, nodes_by_name, nodes_by_ref_id):
    return plan_variable_context_seeds(action3, nodes_by_name, nodes_by_ref_id)

  # Build house graphics data locally to avoid circular import at module
  # level.  object_new_names=None is sufficient: we only need target names
  # for context propagation, not renamed names.
  from .action3 import build_house_graphics_data

  nodes_by_name, nodes_by_ref_id = build_reference_maps(all_nodes)
  house_slave_map, house_entries, _ = build_house_graphics_data(
    all_nodes, nodes_by_name, nodes_by_ref_id, object_new_names
  )

  contexts_by_node = collect_contexts_by_node(
    all_nodes,
    plan,
    include_code=False,
    house_slave_map=house_slave_map,
    house_entries=house_entries,
  )
  resolved: dict[str, dict[str, str]] = {}
  for action2_name, context_list in contexts_by_node.items():
    non_none = [ctx for ctx in context_list if ctx is not None]
    if not non_none:
      continue
    # House graphics entries use an empty dict context; resolve when all
    # non-None contexts are empty dicts (even alongside None entries).
    if all(ctx == {} for ctx in non_none):
      resolved[action2_name] = {}
    # Old behaviour: resolve only when every context (no None entries)
    # is identical and non-None.
    elif len(non_none) == len(context_list) and all(ctx == non_none[0] for ctx in non_none):
      resolved[action2_name] = non_none[0]
  return resolved


def extract_names_from_ast(node: ast.AST | None) -> set[str]:
  """Extract all ast.Name ids from an AST node."""
  names: set[str] = set()
  if node is None:
    return names
  for child in ast.walk(node):
    if isinstance(child, ast.Name):
      names.add(child.id)
  return names


def collect_spritelayout_names(all_nodes: list[Node]) -> set[str]:
  """Return the set of spritelayout node names."""
  return {
    node.name
    for node in all_nodes
    if node.name is not None and node.kind in {"BasicSpriteLayout", "ExtendedSpriteLayout", "SpriteLayout"}
  }


def collect_object_callback_names(
  all_nodes: list[Node],
  cargo_labels: object = None,
) -> dict[str, SwitchCallbackContext]:
  """Build a mapping of object name -> set of callback names.

  Extends :func:`_collect_switch_callback_names` with spritelayouts.
  A spritelayout inherits the callback name of any switch that references
  it in its code expression or range/default values.  If multiple callbacks
  reference the same spritelayout, all names are collected (ambiguity is
  resolved later by the caller).
  """
  switch_contexts = collect_switch_callback_names(all_nodes, cargo_labels)
  spritelayout_names = collect_spritelayout_names(all_nodes)

  names_by_object: dict[str, set[CallbackUsage]] = {}
  for name, ctx in switch_contexts.items():
    names_by_object.setdefault(name, set()).update(ctx.usages)

  {n.name: n for n in all_nodes if n.name is not None}

  for node in all_nodes:
    if node.kind not in {"Switch", "RandomSwitch"}:
      continue
    obj_ctx = switch_contexts.get(node.name)
    if obj_ctx is None:
      continue
    callback_usages = {u for u in obj_ctx.usages}
    if not callback_usages:
      continue

    referenced: set[str] = set()
    code_ast = code_ast_from_node(node)
    if code_ast is not None:
      referenced |= extract_names_from_ast(code_ast)
    args_node = NodeArguments(node).raw
    ranges_node = args_node.get("ranges")
    if isinstance(ranges_node, ast.Dict):
      for value_node in ranges_node.values:
        referenced |= extract_names_from_ast(value_node)
    default_node = args_node.get("default")
    if default_node is not None:
      referenced |= extract_names_from_ast(default_node)

    for ref in referenced & spritelayout_names:
      for usage in callback_usages:
        names_by_object.setdefault(ref, set()).add(usage)

  return {name: SwitchCallbackContext(usages=frozenset(usages)) for name, usages in names_by_object.items()}


def object_type_for_node(node: Node) -> str | None:
  """Return the object type name used in callback-qualified names."""
  if node.kind == "Switch":
    return "switch"
  if node.kind == "RandomSwitch":
    return "rswitch"
  if node.kind in {"BasicSpriteLayout", "ExtendedSpriteLayout", "SpriteLayout"}:
    return "tilelayout"
  return None


def feature_abbreviation(feat_feature: str) -> str:
  """Return the short feature abbreviation for a feature name."""
  from .constants import FEATURE_ABBREVIATIONS

  return FEATURE_ABBREVIATIONS.get(feat_feature, feat_feature.lower())


def build_object_new_names(
  all_nodes: list[Node],
  object_callback_contexts: dict[str, SwitchCallbackContext],
) -> dict[str, str]:
  """Build a mapping of original object name -> callback-qualified new name.

  Only objects with exactly one non-None resolved callback name are renamed.
  Objects with no callback context or ambiguous context keep their original
  name (i.e. they are not included in the mapping).
  """
  node_by_name = {n.name: n for n in all_nodes if n.name is not None}
  new_names: dict[str, str] = {}
  for name, ctx in object_callback_contexts.items():
    resolved = resolve_context_names(ctx.usages)
    if len(resolved) != 1:
      continue
    callback_name = resolved.pop()
    node = node_by_name.get(name)
    if node is None:
      continue
    obj_type = object_type_for_node(node)
    if obj_type is None:
      continue
    args = NodeArguments(node).normalized
    feat_feature = normalize_feature_name(args.get("feature", "UNKNOWN"))
    abbrev = feature_abbreviation(feat_feature)
    new_names[name] = f"cb_{callback_name}_{obj_type}_{abbrev}_{name}"
  return new_names


def collect_boundary_info(
  all_nodes: list[Node],
  nodes_by_name: dict[str, Node],
  nodes_by_ref_id: dict[int, list[str]],
) -> tuple[dict[str, set[str]], set[str]]:
  key = (id(all_nodes), id(nodes_by_name), id(nodes_by_ref_id))
  cached = _BOUNDARY_INFO_CACHE.get(key)
  if cached is not None:
    return cached
  result = _collect_boundary_info_uncached(all_nodes, nodes_by_name, nodes_by_ref_id)
  _BOUNDARY_INFO_CACHE[key] = result
  _BOUNDARY_INFO_REFS.append((all_nodes, nodes_by_name, nodes_by_ref_id))
  return result


def collect_switch_callback_names(
  all_nodes: list[Node],
  cargo_labels: object = None,
) -> dict[str, SwitchCallbackContext]:
  key = (id(all_nodes), id(cargo_labels))
  cached = _CALLBACK_NAME_CACHE.get(key)
  if cached is not None:
    return cached
  result = _collect_switch_callback_names_uncached(all_nodes, cargo_labels)
  _CALLBACK_NAME_CACHE[key] = result
  _CALLBACK_NAME_REFS.append((all_nodes, cargo_labels))
  return result


def collect_switch_naming_diagnostics(
  all_nodes: list[Node],
  switch_callback_contexts: dict[str, SwitchCallbackContext] | None,
  object_new_names: dict[str, str] | None,
) -> dict[str, str]:
  key = (id(all_nodes), id(switch_callback_contexts), id(object_new_names))
  cached = _NAMING_DIAGNOSTICS_CACHE.get(key)
  if cached is not None:
    return cached
  result = _collect_switch_naming_diagnostics_uncached(all_nodes, switch_callback_contexts, object_new_names)
  _NAMING_DIAGNOSTICS_CACHE[key] = result
  _NAMING_DIAGNOSTICS_REFS.append((all_nodes, switch_callback_contexts, object_new_names))
  return result


def collect_switch_callback_contexts(
  all_nodes: list[Node],
  object_new_names: dict[str, str] | None = None,
) -> dict[str, dict[str, str]]:
  key = (id(all_nodes), id(object_new_names))
  cached = _CALLBACK_CONTEXT_CACHE.get(key)
  if cached is not None:
    # Return a shallow copy so callers can safely attach per-node entries
    # without mutating the cached analysis result.
    return dict(cached)
  result = _collect_switch_callback_contexts_uncached(all_nodes, object_new_names)
  _CALLBACK_CONTEXT_CACHE[key] = result
  _CALLBACK_CONTEXT_REFS.append((all_nodes, object_new_names))
  return result
