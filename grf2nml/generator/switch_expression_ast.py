"""AST normalization and contextual transformations for Switch expressions."""

from __future__ import annotations

import ast
import copy
import json
import re
from dataclasses import dataclass, field
from typing import ClassVar

from ..cargotable import CargoTable
from .ast_helpers import ast_integer, decode_action2_parameter, parse_integer_literal
from .constants import INDUSTRY_VARIABLE_ALIASES
from .expression_context import constant_context_for_expression, global_constant_name
from .expression_utils import map_cargo_token, map_cargo_tokens_in_expr
from .global_variables import resolve_global_var
from .loader import ACTION2_VARIABLE_TABLES, VA2_VARIABLE_TABLES
from .variables import va2_variable_expression, variable_name_map_between_features


@dataclass
class _TransformContext:
  source: str | None
  feature: str
  variable_feature: str
  switch_ranges: list[tuple[int, int]] | None
  default_range_exists: bool
  allow_persistent_storage: bool
  cargo_labels: CargoTable | dict[int, str] | None
  action2_tables: dict[str, dict[str, dict[str, object]]] | None
  variable_index: dict[tuple[str, int], list[tuple[str, dict[str, object]]]] | None
  callback_variable_contexts: dict[str, str] | None
  acceptance_cargo_ids: list[int] | None
  production_cargo_ids: list[int] | None
  replacements: dict[str, str] = field(default_factory=dict)
  reserved_names: set[str] = field(default_factory=set)

  def placeholder(self, node: ast.AST, value: str) -> ast.Name:
    name = f"__DECOMP_AST_REPLACEMENT_{len(self.replacements)}__"
    while name in self.reserved_names or (self.source is not None and name in self.source):
      name = f"_{name}"
    self.reserved_names.add(name)
    self.replacements[name] = value
    replacement = ast.Name(id=name, ctx=ast.Load())
    ast.copy_location(replacement, node)
    return replacement


class UnsupportedSwitchExpression(ValueError):
  """A recognized Switch expression construct cannot be normalized safely."""


class _PseudoSyntaxTransformer(ast.NodeTransformer):
  _BINARY_PSEUDO_OPERATORS: ClassVar[dict[str, type[ast.operator]]] = {
    "divu": ast.Div,
    "divs": ast.Div,
    "modu": ast.Mod,
    "mods": ast.Mod,
    "SHRU": ast.RShift,
    "SHR": ast.RShift,
    "SHL": ast.LShift,
  }

  @staticmethod
  def _parenthesized(node: ast.expr) -> ast.expr:
    node._switch_parenthesized = True
    return node

  def visit_Call(self, node: ast.Call) -> ast.AST:
    self.generic_visit(node)
    if not isinstance(node.func, ast.Name):
      return node
    name = node.func.id

    if name in {"cmpu", "cmps", "cmp", "ucmp"}:
      left, right = self._binary_arguments(node, name)
      less = ast.Compare(left=copy.deepcopy(left), ops=[ast.Lt()], comparators=[copy.deepcopy(right)])
      equal = ast.Compare(left=copy.deepcopy(left), ops=[ast.Eq()], comparators=[copy.deepcopy(right)])
      nested = ast.IfExp(
        test=equal,
        body=ast.Constant(value=1),
        orelse=ast.Constant(value=2),
      )
      result = ast.IfExp(
        test=less,
        body=ast.Constant(value=0),
        orelse=self._parenthesized(nested),
      )
      return ast.copy_location(self._parenthesized(result), node)

    if name in {"minu", "maxu", "mins", "maxs"}:
      left, right = self._binary_arguments(node, name)
      result = ast.Call(
        func=ast.Name(id="min" if name in {"minu", "mins"} else "max", ctx=ast.Load()),
        args=[left, right],
        keywords=[],
      )
      return ast.copy_location(result, node)

    if name in self._BINARY_PSEUDO_OPERATORS:
      left, right = self._binary_arguments(node, name)
      result = ast.BinOp(
        left=left,
        op=self._BINARY_PSEUDO_OPERATORS[name](),
        right=right,
      )
      return ast.copy_location(self._parenthesized(result), node)

    if name == "rotu":
      left, right = self._binary_arguments(node, name)
      left_shift = self._parenthesized(
        ast.BinOp(
          left=copy.deepcopy(left),
          op=ast.RShift(),
          right=copy.deepcopy(right),
        )
      )
      right_shift_amount = self._parenthesized(
        ast.BinOp(
          left=ast.Constant(value=32),
          op=ast.Sub(),
          right=self._parenthesized(copy.deepcopy(right)),
        )
      )
      right_shift = self._parenthesized(
        ast.BinOp(
          left=copy.deepcopy(left),
          op=ast.LShift(),
          right=right_shift_amount,
        )
      )
      result = ast.BinOp(
        left=left_shift,
        op=ast.BitOr(),
        right=right_shift,
      )
      return ast.copy_location(self._parenthesized(result), node)

    if name in {"TSTO", "PSTO"}:
      value, address = self._binary_arguments(node, name)
      result = ast.Call(
        func=ast.Name(id="_assign_temp" if name == "TSTO" else "_assign_perm", ctx=ast.Load()),
        args=[address, value],
        keywords=[],
      )
      return ast.copy_location(result, node)

    if name in {"hasbit", "nhasbit"}:
      left, right = self._binary_arguments(node, name)
      call = ast.Call(
        func=ast.Name(id="hasbit", ctx=ast.Load()),
        args=[left, right],
        keywords=[],
      )
      ast.copy_location(call, node)
      if name == "nhasbit":
        return ast.copy_location(ast.UnaryOp(op=ast.Not(), operand=call), node)
      return call

    return node

  def _binary_arguments(self, node: ast.Call, operator: str) -> tuple[ast.expr, ast.expr]:
    if len(node.args) != 2 or node.keywords:
      raise UnsupportedSwitchExpression(
        f"pseudo operator {operator} expects two positional arguments"
      )
    return node.args[0], node.args[1]


class _VarSubscriptNormalizer(ast.NodeTransformer):
  def visit_Subscript(self, node: ast.Subscript) -> ast.AST:
    self.generic_visit(node)
    if not isinstance(node.value, ast.Name) or node.value.id != "var":
      return node

    elements = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
    if len(elements) == 1:
      variable_id = ast_integer(elements[0])
      if variable_id is None or resolve_global_var(variable_id, 0, 0xFFFFFFFF, True, None) is None:
        return node
      return ast.copy_location(
        ast.Call(func=ast.Name(id="var", ctx=ast.Load()), args=[elements[0]], keywords=[]),
        node,
      )

    if len(elements) not in {3, 4} or any(ast_integer(element) is None for element in elements[:3]):
      return node

    keywords = [
      ast.keyword(arg="shift", value=elements[1]),
      ast.keyword(arg="And", value=elements[2]),
    ]
    if len(elements) == 4:
      keywords.append(ast.keyword(arg="param", value=elements[3]))
    result = ast.Call(
      func=ast.Name(id="var", ctx=ast.Load()),
      args=[elements[0]],
      keywords=keywords,
    )
    return ast.copy_location(result, node)


class _ContextualConstantTransformer(ast.NodeTransformer):
  def __init__(
    self,
    feature: str,
    variable_index: dict[tuple[str, int], list[tuple[str, dict[str, object]]]] | None,
    callback_variable_contexts: dict[str, str] | None,
  ) -> None:
    self.feature = feature
    self.variable_index = variable_index
    self.callback_variable_contexts = callback_variable_contexts

  def visit_Compare(self, node: ast.Compare) -> ast.AST:
    self.generic_visit(node)
    if len(node.ops) != 1 or len(node.comparators) != 1:
      return node
    left, right = node.left, node.comparators[0]
    right_integer = ast_integer(right)
    left_integer = ast_integer(left)
    if right_integer is not None:
      context = constant_context_for_expression(
        left,
        self.feature,
        [(right_integer, right_integer)],
        self.callback_variable_contexts,
        self.variable_index,
      )
      candidate = right
      integer = right_integer
    else:
      context = constant_context_for_expression(
        right,
        self.feature,
        [(left_integer, left_integer)] if left_integer is not None else None,
        self.callback_variable_contexts,
        self.variable_index,
      )
      candidate = left
      integer = left_integer
    if context is None or integer is None:
      return node
    constant_name = global_constant_name(integer, context)
    if constant_name is None:
      return node
    replacement = ast.Name(id=constant_name, ctx=ast.Load())
    ast.copy_location(replacement, candidate)
    if candidate is right:
      node.comparators[0] = replacement
    else:
      node.left = replacement
    return node


class _SymbolTransformer(ast.NodeTransformer):
  def __init__(self, context: _TransformContext) -> None:
    self.context = context
    self.action2_variables = context.action2_tables or ACTION2_VARIABLE_TABLES
    self.va2_variables = VA2_VARIABLE_TABLES.get(context.variable_feature, {})
    self.variable_name_map = (
      INDUSTRY_VARIABLE_ALIASES
      if context.variable_feature == context.feature
      else variable_name_map_between_features(context.feature, context.variable_feature)
    )
    table = self.action2_variables.get(context.variable_feature, {})
    self.action2_entries = dict(table)
    for entry in table.values():
      replaced_by = entry.get("replaced_by")
      if isinstance(replaced_by, str):
        self.action2_entries.setdefault(replaced_by, entry)

  def visit_Call(self, node: ast.Call) -> ast.AST:
    if not isinstance(node.func, ast.Name):
      node.func = self.visit(node.func)
    node.args = [self.visit(argument) for argument in node.args]
    for keyword in node.keywords:
      keyword.value = self.visit(keyword.value)
    if isinstance(node.func, ast.Name):
      return self._map_action2_parameter(node)
    return node

  def visit_Name(self, node: ast.Name) -> ast.AST:
    if node.id in self.variable_name_map:
      mapped = self.variable_name_map[node.id]
      if mapped != node.id:
        mapped = map_cargo_tokens_in_expr(
          mapped,
          self.context.acceptance_cargo_ids,
          self.context.production_cargo_ids,
          self.context.cargo_labels,
        )
        return self.context.placeholder(node, mapped)

    if self.context.acceptance_cargo_ids is not None or self.context.production_cargo_ids is not None:
      mapped = map_cargo_token(
        node.id,
        self.context.acceptance_cargo_ids,
        self.context.production_cargo_ids,
        self.context.cargo_labels,
      )
      if mapped != node.id:
        return self.context.placeholder(node, mapped)

    if node.id in self.va2_variables:
      mapped = va2_variable_expression(
        node.id,
        self.context.variable_feature,
        self.context.action2_tables,
      )
      if mapped != node.id:
        return self.context.placeholder(node, mapped)
    return node

  def _map_action2_parameter(self, node: ast.Call) -> ast.AST:
    entry = self.action2_entries.get(node.func.id)
    param_function = entry.get("param_function") if entry is not None else None
    if not isinstance(param_function, str) or not node.args or node.keywords:
      return node

    if param_function == "cargo_accepted_nearby":
      if not (
        isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, int)
        and not isinstance(node.args[0].value, bool)
      ):
        return node
      decoded = decode_action2_parameter(
        param_function,
        node.args[0].value,
        self.context.cargo_labels,
      )
      if decoded is not None:
        node.args[0] = self._decoded_argument(decoded[0], node.args[0])
      return node

    if len(node.args) != 1:
      return node
    parameter = node.args[0]
    if not (
      isinstance(parameter, ast.Constant)
      and isinstance(parameter.value, int)
      and not isinstance(parameter.value, bool)
    ):
      return node
    decoded = decode_action2_parameter(param_function, parameter.value, self.context.cargo_labels)
    if decoded is not None:
      node.args = [self._decoded_argument(value, parameter) for value in decoded]
    return node

  def _decoded_argument(self, value: str, location: ast.AST) -> ast.expr:
    integer = parse_integer_literal(value)
    if integer is not None:
      result: ast.expr = ast.Constant(value=integer)
    elif value.startswith(('"', "'")):
      try:
        decoded = json.loads(value)
      except json.JSONDecodeError:
        decoded = value[1:-1]
      result = ast.Constant(value=decoded)
    elif re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
      result = ast.Name(id=value, ctx=ast.Load())
    else:
      return self.context.placeholder(location, value)
    ast.copy_location(result, location)
    return result


def _ast_bitmask(node: ast.AST) -> int | None:
  if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
    return node.value & 0xFFFFFFFF if node.value >= 0 else None
  if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitAnd):
    for possible_mask in (node.right, node.left):
      if (
        isinstance(possible_mask, ast.Constant)
        and isinstance(possible_mask.value, int)
        and 0 <= possible_mask.value <= 0xFFFFFFFF
      ):
        return possible_mask.value
    return None
  if isinstance(node, ast.BinOp) and isinstance(node.op, ast.LShift):
    shift = ast_integer(node.right)
    value_mask = _ast_bitmask(node.left)
    if shift is not None and 0 <= shift < 32 and value_mask is not None:
      return (value_mask << shift) & 0xFFFFFFFF
  if (
    isinstance(node, ast.Call)
    and isinstance(node.func, ast.Name)
    and node.func.id == "getbits"
    and len(node.args) == 3
  ):
    start, size = ast_integer(node.args[1]), ast_integer(node.args[2])
    if start is not None and size is not None and 0 <= start < 32 and 0 <= size <= 32 - start:
      return (1 << size) - 1
  return None


def _additive_terms(node: ast.expr) -> list[ast.expr]:
  if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
    return [*_additive_terms(node.left), *_additive_terms(node.right)]
  return [node]


class _SimplifySwitchExpressionAST(ast.NodeTransformer):
  def visit_Call(self, node: ast.Call) -> ast.AST:
    self.generic_visit(node)
    if (
      isinstance(node.func, ast.Name)
      and node.func.id == "getbits"
      and len(node.args) == 3
      and ast_integer(node.args[1]) == 0
      and ast_integer(node.args[2]) == 32
    ):
      return ast.copy_location(node.args[0], node)
    return node

  def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
    self.generic_visit(node)
    if isinstance(node.op, ast.Add):
      terms = _additive_terms(node)
      masks = [_ast_bitmask(term) for term in terms]
      occupied = 0
      if all(mask is not None for mask in masks):
        for mask in masks:
          assert mask is not None
          if occupied & mask:
            break
          occupied |= mask
        else:
          result = terms[0]
          for term in terms[1:]:
            result = ast.BinOp(left=result, op=ast.BitOr(), right=term)
            ast.copy_location(result, node)
          return result

    if isinstance(node.op, ast.Mult):
      left_value = ast_integer(node.left)
      right_value = ast_integer(node.right)
      factor = right_value if left_value is None else left_value
      operand = node.left if left_value is None else node.right
      if factor is not None and factor > 1 and factor & (factor - 1) == 0:
        shift = factor.bit_length() - 1
        if shift < 32:
          result = ast.BinOp(
            left=operand,
            op=ast.LShift(),
            right=ast.Constant(value=shift),
          )
          result._switch_parenthesized = True
          return ast.copy_location(result, node)
    return node


def _reserved_names(module: ast.AST, source: str | None) -> set[str]:
  names = {
    node.id
    for node in ast.walk(module)
    if isinstance(node, ast.Name)
  }
  names.update(
    node.value
    for node in ast.walk(module)
    if isinstance(node, ast.Constant) and isinstance(node.value, str)
  )
  if source is not None:
    names.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", source))
  return names


def prepare_switch_expression_ast(
  module: ast.AST,
  *,
  source: str | None,
  feature: str,
  variable_feature: str,
  switch_ranges: list[tuple[int, int]] | None,
  default_range_exists: bool,
  allow_persistent_storage: bool,
  cargo_labels: CargoTable | dict[int, str] | None,
  action2_tables: dict[str, dict[str, dict[str, object]]] | None,
  variable_index: dict[tuple[str, int], list[tuple[str, dict[str, object]]]] | None,
  callback_variable_contexts: dict[str, str] | None,
  acceptance_cargo_ids: list[int] | None,
  production_cargo_ids: list[int] | None,
) -> tuple[ast.AST, dict[str, str]]:
  """Normalize supported NML syntax and contextual names without serializing."""

  working = copy.deepcopy(module)
  context = _TransformContext(
    source,
    feature,
    variable_feature,
    switch_ranges,
    default_range_exists,
    allow_persistent_storage,
    cargo_labels,
    action2_tables,
    variable_index,
    callback_variable_contexts,
    acceptance_cargo_ids,
    production_cargo_ids,
    reserved_names=_reserved_names(working, source),
  )

  working = _PseudoSyntaxTransformer().visit(working)
  working = _VarSubscriptNormalizer().visit(working)
  ast.fix_missing_locations(working)
  working = _ContextualConstantTransformer(
    variable_feature,
    variable_index,
    callback_variable_contexts,
  ).visit(working)
  working = _SymbolTransformer(context).visit(working)
  working = _SimplifySwitchExpressionAST().visit(working)
  ast.fix_missing_locations(working)
  return working, context.replacements
