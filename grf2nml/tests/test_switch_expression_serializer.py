"""Regression tests for the AST serializer used when no original text is available."""

from __future__ import annotations

import ast
import unittest

from grf2nml.generator.switch_expression_serializer import serialize_switch_expression


class SwitchExpressionSerializerTests(unittest.TestCase):
  def test_serializer_preserves_hex_subscript_without_parentheses(self) -> None:
    node = ast.parse("var[0x40, 0, 0x3]", mode="eval").body

    formatted = serialize_switch_expression(node)

    self.assertEqual(formatted, "var[0x40, 0, 3]")
    self.assertNotIn("(", formatted)
    self.assertNotIn(")", formatted)

  def test_serializer_renders_python_conditional_as_nml_ternary(self) -> None:
    node = ast.parse("b if c else d", mode="eval").body

    self.assertEqual(serialize_switch_expression(node), "c ? b : d")

  def test_serializer_renders_logical_negation(self) -> None:
    node = ast.parse("not hasbit(TEMP[0x00], 3)", mode="eval").body

    self.assertEqual(serialize_switch_expression(node), "!hasbit(TEMP[0], 3)")


if __name__ == "__main__":
  unittest.main()
