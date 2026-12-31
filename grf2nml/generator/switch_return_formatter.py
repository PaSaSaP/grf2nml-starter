"""Formatter wartości zwracanych przez switche.

Umożliwia transformację wszystkich końcowych wartości ``return`` w switchu
podczas generowania NML, bez modyfikowania obiektów ``Node``.
"""

import ast
from collections.abc import Callable

ReturnTransform = Callable[[ast.AST], ast.AST]

_OPERATORS: dict[str, type[ast.operator]] = {
  "+": ast.Add,
  "-": ast.Sub,
  "*": ast.Mult,
}


def make_return_transform(operator: str, operand: int) -> ReturnTransform:
  """Zwraca transformację ``value <operator> operand`` jako funkcję AST."""
  op_cls = _OPERATORS.get(operator)
  if op_cls is None:
    raise ValueError(f"Unsupported operator: {operator}")

  def _transform(value: ast.AST) -> ast.AST:
    return ast.BinOp(
      left=value,
      op=op_cls(),
      right=ast.Constant(value=operand),
    )

  return _transform


def _fold_binop(left: ast.AST, op: ast.operator, right: ast.AST) -> ast.AST:
  if isinstance(left, ast.Constant) and isinstance(right, ast.Constant):
    lv, rv = left.value, right.value
    if isinstance(lv, int) and isinstance(rv, int):
      if isinstance(op, ast.Add):
        return ast.Constant(value=lv + rv)
      if isinstance(op, ast.Sub):
        return ast.Constant(value=lv - rv)
      if isinstance(op, ast.Mult):
        return ast.Constant(value=lv * rv)
  return ast.BinOp(left=left, op=op, right=right)


def make_prefixed_return_transform(operator: str, operand: int) -> ReturnTransform:
  """Zwraca transformację ``operand <operator> value`` jako funkcję AST."""
  op_cls = _OPERATORS.get(operator)
  if op_cls is None:
    raise ValueError(f"Unsupported operator: {operator}")

  def _transform(value: ast.AST) -> ast.AST:
    return _fold_binop(ast.Constant(value=operand), op_cls(), value)

  return _transform


def format_switch_returns(switch: ast.AST, operator: str, operand: int) -> ReturnTransform:
  """Zwraca transformację ``value <operator> operand`` dla podanych argumentów.

  ``switch`` jest akceptowany dla zgodności interfejsu; transformacja jest
  stosowana do końcowych wartości ``return`` podczas generowania NML.
  """
  del switch
  return make_return_transform(operator, operand)
