"""Explicit AST-to-NML serialization for Switch expressions."""

from __future__ import annotations

import ast
import json
from dataclasses import dataclass
from typing import TypeAlias

from .ast_helpers import matching_delimiter

OperatorMap: TypeAlias = dict[type[ast.operator], tuple[str, int]]
ComparisonMap: TypeAlias = dict[type[ast.cmpop], str]

_BINARY_OPERATORS: OperatorMap = {
  ast.Add: ("+", 10),
  ast.Sub: ("-", 10),
  ast.Mult: ("*", 11),
  ast.Div: ("/", 11),
  ast.FloorDiv: ("/", 11),
  ast.Mod: ("%", 11),
  ast.Pow: ("**", 13),
  ast.LShift: ("<<", 9),
  ast.RShift: (">>", 9),
  ast.BitOr: ("|", 6),
  ast.BitXor: ("^", 7),
  ast.BitAnd: ("&", 8),
}
_COMPARISON_OPERATORS: ComparisonMap = {
  ast.Eq: "==",
  ast.NotEq: "!=",
  ast.Lt: "<",
  ast.LtE: "<=",
  ast.Gt: ">",
  ast.GtE: ">=",
}


@dataclass(frozen=True)
class SwitchExpressionSerializationError(ValueError):
  node_type: str
  detail: str
  line: int | None = None
  column: int | None = None

  def __str__(self) -> str:
    location = ""
    if self.line is not None:
      location = f" at line {self.line}"
      if self.column is not None:
        location += f", column {self.column + 1}"
    return f"unsupported {self.node_type}{location}: {self.detail}"


class _SwitchExpressionSerializer:
  def __init__(self, source: str, name_replacements: dict[str, str]) -> None:
    self.source = source
    self.name_replacements = name_replacements

  def _error(self, node: ast.AST, detail: str) -> SwitchExpressionSerializationError:
    return SwitchExpressionSerializationError(
      type(node).__name__,
      detail,
      getattr(node, "lineno", None),
      getattr(node, "col_offset", None),
    )

  def _source_literal(self, node: ast.Constant) -> str | None:
    if not self.source:
      return None
    segment = ast.get_source_segment(self.source, node)
    if segment is None:
      return None
    try:
      value = ast.literal_eval(segment)
    except (SyntaxError, ValueError, TypeError):
      return None
    if type(value) is type(node.value) and value == node.value:
      return segment
    return None

  def _constant(self, node: ast.Constant) -> str:
    original = self._source_literal(node)
    if original is not None:
      return original
    value = node.value
    if isinstance(value, bool):
      return "true" if value else "false"
    if isinstance(value, int):
      if self.source:
        return str(value)
      return f"0x{value:X}" if value > 9 else str(value)
    if isinstance(value, str):
      return json.dumps(value, ensure_ascii=True)
    if value is None:
      return "None"
    raise self._error(node, f"literal value {type(value).__name__} has no NML mapping")

  def _precedence(self, node: ast.AST) -> int:
    if isinstance(node, ast.IfExp):
      return 1
    if isinstance(node, ast.BoolOp):
      if isinstance(node.op, ast.Or):
        return 2
      if isinstance(node.op, ast.And):
        return 3
      raise self._error(node, f"boolean operator {type(node.op).__name__} has no NML mapping")
    if isinstance(node, ast.Compare):
      return 5
    if isinstance(node, ast.BinOp):
      operator = _BINARY_OPERATORS.get(type(node.op))
      if operator is None:
        raise self._error(node, f"binary operator {type(node.op).__name__} has no NML mapping")
      return operator[1]
    if isinstance(node, ast.UnaryOp):
      if isinstance(node.op, (ast.Not, ast.USub, ast.UAdd, ast.Invert)):
        return 12
      raise self._error(node, f"unary operator {type(node.op).__name__} has no NML mapping")
    if isinstance(node, (ast.Call, ast.Subscript, ast.Attribute, ast.Name, ast.Constant, ast.Tuple, ast.List)):
      return 14
    return 0

  def _child(
    self,
    node: ast.expr,
    parent: ast.AST,
    side: str,
    parent_operator: type[ast.operator] | None = None,
  ) -> str:
    text = self._render(node)
    child_precedence = self._precedence(node)
    parent_precedence = self._precedence(parent)
    needs_parentheses = (
      child_precedence < parent_precedence
      or bool(getattr(node, "_switch_parenthesized", False))
    )

    if child_precedence == parent_precedence:
      if isinstance(parent, ast.BinOp):
        if parent_operator is ast.Pow:
          needs_parentheses = needs_parentheses or side == "left"
        else:
          needs_parentheses = needs_parentheses or side == "right"
      elif isinstance(parent, ast.Compare):
        needs_parentheses = needs_parentheses or isinstance(node, ast.Compare)
    if needs_parentheses:
      return f"({text})"
    return text

  def _call_argument(self, node: ast.expr) -> str:
    text = self._render(node)
    if bool(getattr(node, "_switch_parenthesized", False)):
      return f"({text})"
    return text

  def _absolute_offset(self, line: int, byte_column: int) -> int | None:
    lines = self.source.splitlines(keepends=True)
    if line < 1 or line > len(lines):
      return None
    byte_offset = sum(len(part.encode("utf-8")) for part in lines[: line - 1]) + byte_column
    try:
      return len(self.source.encode("utf-8")[:byte_offset].decode("utf-8"))
    except UnicodeDecodeError:
      return None

  def _source_parenthesized(self, node: ast.AST) -> bool:
    if not self.source:
      return False
    start_line = getattr(node, "lineno", None)
    start_column = getattr(node, "col_offset", None)
    end_line = getattr(node, "end_lineno", None)
    end_column = getattr(node, "end_col_offset", None)
    if None in {start_line, start_column, end_line, end_column}:
      return False
    start = self._absolute_offset(start_line, start_column)
    end = self._absolute_offset(end_line, end_column)
    if start is None or end is None or start == 0 or self.source[start - 1] != "(":
      return False
    return matching_delimiter(self.source, start - 1) == end

  def _render(self, node: ast.AST) -> str:
    if isinstance(node, ast.Constant):
      return self._constant(node)

    if isinstance(node, ast.Name):
      return self.name_replacements.get(node.id, node.id)

    if isinstance(node, ast.Call):
      function = self._render(node.func)
      arguments = [self._call_argument(argument) for argument in node.args]
      keywords: list[str] = []
      for keyword in node.keywords:
        if keyword.arg is None:
          raise self._error(node, "keyword unpacking is not supported")
        name = {"And": "and", "Or": "or"}.get(keyword.arg, keyword.arg)
        keywords.append(f"{name}={self._call_argument(keyword.value)}")
      rendered_arguments = ", ".join(arguments + keywords)
      if function in {"LOAD_TEMP", "LOAD_PERM"} and len(node.args) == 1 and not node.keywords:
        from .ast_helpers import format_register_address

        rendered_arguments = format_register_address(self._render(node.args[0]))
      elif function in {"STORE_TEMP", "STORE_PERM"} and len(node.args) == 2 and not node.keywords:
        from .ast_helpers import format_register_address

        rendered_arguments = (
          f"{self._call_argument(node.args[0])}, "
          f"{format_register_address(self._render(node.args[1]))}"
        )
      return f"{function}({rendered_arguments})"

    if isinstance(node, ast.BinOp):
      symbol, _ = _BINARY_OPERATORS.get(type(node.op), ("", 0))
      if not symbol:
        raise self._error(node, f"binary operator {type(node.op).__name__} has no NML mapping")
      left = self._child(node.left, node, "left", type(node.op))
      right = self._child(node.right, node, "right", type(node.op))
      return f"{left} {symbol} {right}"

    if isinstance(node, ast.UnaryOp):
      if isinstance(node.op, ast.Not):
        symbol = "!"
      elif isinstance(node.op, ast.USub):
        symbol = "-"
      elif isinstance(node.op, ast.UAdd):
        symbol = "+"
      elif isinstance(node.op, ast.Invert):
        symbol = "~"
      else:
        raise self._error(node, f"unary operator {type(node.op).__name__} has no NML mapping")
      operand = self._child(node.operand, node, "operand")
      if operand.startswith(symbol) and symbol in {"-", "+", "~", "!"}:
        operand = f"({operand})"
      return f"{symbol}{operand}"

    if isinstance(node, ast.BoolOp):
      if isinstance(node.op, ast.And):
        operator = "and"
      elif isinstance(node.op, ast.Or):
        operator = "or"
      else:
        raise self._error(node, f"boolean operator {type(node.op).__name__} has no NML mapping")
      return f" {operator} ".join(self._child(value, node, "value") for value in node.values)

    if isinstance(node, ast.Compare):
      if len(node.ops) != len(node.comparators) or not node.ops:
        raise self._error(node, "comparison operator and operand counts do not match")
      parts = [self._render(node.left)]
      for operator, comparator in zip(node.ops, node.comparators):
        symbol = _COMPARISON_OPERATORS.get(type(operator))
        if symbol is None:
          raise self._error(node, f"comparison operator {type(operator).__name__} has no NML mapping")
        parts.extend((symbol, self._render(comparator)))
      return " ".join(parts)

    if isinstance(node, ast.IfExp):
      test = self._child(node.test, node, "test")
      body = self._child(node.body, node, "body")
      orelse = self._child(node.orelse, node, "orelse")
      return f"{test} ? {body} : {orelse}"

    if isinstance(node, ast.Subscript):
      value = self._render(node.value)
      if isinstance(node.slice, ast.Tuple):
        inner = ", ".join(self._render(element) for element in node.slice.elts)
      else:
        inner = self._render(node.slice)
        if (
          isinstance(node.value, ast.Name)
          and node.value.id == "param"
          and isinstance(node.slice, ast.Constant)
          and isinstance(node.slice.value, int)
          and not isinstance(node.slice.value, bool)
          and self._source_literal(node.slice) is None
        ):
          from .ast_helpers import format_register_address

          inner = format_register_address(inner)
      return f"{value}[{inner}]"

    if isinstance(node, ast.Attribute):
      return f"{self._child(node.value, node, 'value')}.{node.attr}"

    if isinstance(node, ast.Tuple):
      values = ", ".join(self._render(element) for element in node.elts)
      if len(node.elts) == 1:
        values += ","
      return f"({values})"

    if isinstance(node, ast.List):
      return "[" + ", ".join(self._render(element) for element in node.elts) + "]"

    if isinstance(node, ast.Expr):
      return self._render(node.value)

    if isinstance(node, ast.Module):
      expressions: list[ast.expr] = []
      for statement in node.body:
        if not isinstance(statement, ast.Expr):
          raise self._error(statement, "only expression statements are supported")
        expressions.append(statement.value)
      if len(expressions) == 1:
        return self._render(expressions[0])
      return "[" + ", ".join(self._render(expression) for expression in expressions) + "]"

    raise self._error(node, "AST node has no explicit NML mapping")


def serialize_switch_expression(
  node: ast.AST,
  source: str = "",
  *,
  name_replacements: dict[str, str] | None = None,
) -> str:
  """Serialize supported Switch AST nodes, preserving matching source lexemes.

  Unsupported nodes and operators raise ``SwitchExpressionSerializationError``;
  this function never falls back to Python's ``ast.unparse``.
  """

  if not isinstance(node, ast.AST):
    raise TypeError(f"expected ast.AST, got {type(node).__name__}")
  serializer = _SwitchExpressionSerializer(source, name_replacements or {})
  expression = node
  if isinstance(expression, ast.Module) and len(expression.body) == 1 and isinstance(expression.body[0], ast.Expr):
    expression = expression.body[0].value
  elif isinstance(expression, ast.Expr):
    expression = expression.value
  text = serializer._render(expression)
  if serializer._source_parenthesized(expression) or bool(getattr(expression, "_switch_parenthesized", False)):
    return f"({text})"
  return text
