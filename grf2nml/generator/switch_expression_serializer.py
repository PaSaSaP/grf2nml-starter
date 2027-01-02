"""AST serializer for switch expressions without TEMP/PERM store extraction."""

from __future__ import annotations

import ast
import re


def _serialize_no_source(node: ast.AST) -> str:
  if isinstance(node, ast.Constant):
    if isinstance(node.value, bool):
      return "true" if node.value else "false"
    if isinstance(node.value, int):
      if node.value < 0:
        return f"-0x{-node.value:X}" if -node.value > 9 else str(node.value)
      return f"0x{node.value:X}" if node.value > 9 else str(node.value)
    if isinstance(node.value, str):
      return repr(node.value)
    if node.value is None:
      return "None"
    return ast.unparse(node)

  if isinstance(node, ast.Name):
    return node.id

  if isinstance(node, ast.Call):
    function = _serialize_no_source(node.func)
    arguments = [_serialize_no_source(argument) for argument in node.args]
    keywords = [
      f"{keyword.arg}={_serialize_no_source(keyword.value)}"
      if keyword.arg is not None
      else f"**{_serialize_no_source(keyword.value)}"
      for keyword in node.keywords
    ]
    return f"{function}({', '.join(arguments + keywords)})"

  if isinstance(node, ast.BinOp):
    left = _serialize_no_source(node.left)
    right = _serialize_no_source(node.right)
    operators = {
      ast.Add: "+",
      ast.Sub: "-",
      ast.Mult: "*",
      ast.Div: "/",
      ast.FloorDiv: "/",
      ast.Mod: "%",
      ast.Pow: "**",
      ast.LShift: "<<",
      ast.RShift: ">>",
      ast.BitOr: "|",
      ast.BitXor: "^",
      ast.BitAnd: "&",
      ast.MatMult: "*",
    }
    return f"({left} {operators.get(type(node.op), '?')} {right})"

  if isinstance(node, ast.UnaryOp):
    operand = _serialize_no_source(node.operand)
    if isinstance(node.op, ast.Not):
      return f"!{operand}"
    if isinstance(node.op, ast.USub):
      return f"-{operand}"
    if isinstance(node.op, ast.UAdd):
      return f"+{operand}"
    if isinstance(node.op, ast.Invert):
      return f"~{operand}"
    return f"{ast.unparse(node.op)}{operand}"

  if isinstance(node, ast.BoolOp):
    operator = " and " if isinstance(node.op, ast.And) else " or "
    return f"({'(' + operator.join(_serialize_no_source(value) for value in node.values) + ')'})"

  if isinstance(node, ast.Compare):
    left = _serialize_no_source(node.left)
    parts = [left]
    for operator, comparator in zip(node.ops, node.comparators):
      symbol = {
        ast.Eq: "==",
        ast.NotEq: "!=",
        ast.Lt: "<",
        ast.LtE: "<=",
        ast.Gt: ">",
        ast.GtE: ">=",
      }.get(type(operator), ast.unparse(operator))
      parts.append(f"{symbol} {_serialize_no_source(comparator)}")
    return " ".join(parts)

  if isinstance(node, ast.IfExp):
    return (
      f"{_serialize_no_source(node.test)} ? {_serialize_no_source(node.body)} : {_serialize_no_source(node.orelse)}"
    )

  if isinstance(node, ast.Subscript):
    if isinstance(node.slice, ast.Tuple):
      inner = ", ".join(_serialize_no_source(element) for element in node.slice.elts)
      return f"{_serialize_no_source(node.value)}[{inner}]"
    return f"{_serialize_no_source(node.value)}[{_serialize_no_source(node.slice)}]"

  if isinstance(node, ast.Attribute):
    return f"{_serialize_no_source(node.value)}.{node.attr}"

  if isinstance(node, ast.Tuple):
    return (
      "("
      + ", ".join(_serialize_no_source(element) for element in node.elts)
      + ("," if len(node.elts) == 1 else "")
      + ")"
    )

  if isinstance(node, ast.List):
    return "[" + ", ".join(_serialize_no_source(element) for element in node.elts) + "]"

  if isinstance(node, ast.Module):
    return "\n".join(_serialize_no_source(statement) for statement in node.body)

  if isinstance(node, ast.Expr):
    return _serialize_no_source(node.value)

  return ast.unparse(node)


def serialize_switch_expression(
  node: ast.AST,
  source: str = "",
  *,
  name_replacements: dict[str, str] | None = None,
) -> str:
  """Serialize a switch expression AST to NML-compatible text."""

  from .expression_format import unescape_python_keywords, unparse_preserving_hex

  if not isinstance(node, ast.AST):
    return str(node)

  if source:
    text = unparse_preserving_hex(source, node)
  else:
    text = _serialize_no_source(node)

  text = unescape_python_keywords(text)
  for name, replacement in (name_replacements or {}).items():
    text = re.sub(rf"\b{re.escape(name)}\b", replacement.replace("\\", "\\\\"), text)
  return text
