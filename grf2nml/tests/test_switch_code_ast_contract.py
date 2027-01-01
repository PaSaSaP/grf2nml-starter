"""Contract tests for the canonical AST boundary of Switch.code."""

from __future__ import annotations

import ast
import unittest

from grf2nml.generator import generate_switch
from grf2nml.generator.switch_code import (
  SwitchCodeParseError,
  get_switch_code,
  switch_code_parts,
  switch_code_text,
)
from grf2nml.parser import Node


def make_switch_node(code: str, name: str | None = None) -> Node:
  source = f"Switch(feature=INDUSTRY, ref_id=1, related_scope=False, code={code!r}, ranges={{0: 1}}, default=1)"
  call = ast.parse(source).body[0].value
  return Node("Switch", name, call, 1, source)


def has_assign_temp_call(node: ast.AST) -> bool:
  return any(
    isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id == "_assign_temp"
    for child in ast.walk(node)
  )


class SwitchCodeASTContractTests(unittest.TestCase):
  def test_single_expression_is_one_expr_without_assignment(self) -> None:
    code = "TEMP[0x80] == 5"
    node = make_switch_node(code)

    module, text, error = switch_code_parts(node)

    self.assertIsNone(error)
    self.assertEqual(text, code)
    self.assertEqual(len(module.body), 1)
    self.assertIsInstance(module.body[0], ast.Expr)
    self.assertIsInstance(module.body[0].value, ast.Compare)
    self.assertFalse(has_assign_temp_call(module.body[0].value))

  def test_multiline_leading_store_keeps_final_expression(self) -> None:
    code = "TEMP[0x01] = 5\nTEMP[0x80] == TEMP[0x81]"
    node = make_switch_node(code)

    module, text, error = switch_code_parts(node)

    self.assertIsNone(error)
    self.assertEqual(text, code)
    self.assertEqual(len(module.body), 2)
    self.assertIsInstance(module.body[0].value, ast.Call)
    self.assertEqual(module.body[0].value.func.id, "_assign_temp")
    self.assertIsInstance(module.body[1].value, ast.Compare)
    self.assertFalse(has_assign_temp_call(module.body[1].value))

  def test_nested_assignment_uses_assign_calls(self) -> None:
    code = (
      "TEMP[0x00] = (TEMP[0x07] = max(1, 2)) + TEMP[1]\n"
      "TEMP[0x08] = TEMP[7] * 41 u/ 50 + TEMP[8]\n"
      "TEMP[0x01] = (TEMP[0x07] = max(3, 4)) + TEMP[2]"
    )
    node = make_switch_node(code)

    module, text, error = switch_code_parts(node)

    self.assertIsNone(error)
    self.assertEqual(text, code)
    self.assertEqual(len(module.body), 3)
    self.assertTrue(has_assign_temp_call(module.body[0].value))
    self.assertTrue(has_assign_temp_call(module.body[2].value))
    self.assertIsInstance(module.body[1].value, ast.Call)
    self.assertEqual(module.body[1].value.func.id, "_assign_temp")
    self.assertTrue(
      any(isinstance(child, ast.BinOp) and isinstance(child.op, ast.Div) for child in ast.walk(module.body[1].value))
    )

  def test_keyword_escapes_are_preserved_in_ast_and_original_text(self) -> None:
    for keyword, ast_name in (("and", "And"), ("or", "Or")):
      with self.subTest(keyword=keyword):
        code = f"var(0x18, shift=0, {keyword}=0xff) == 5"
        module, text, error = switch_code_parts(make_switch_node(code))

        self.assertIsNone(error)
        self.assertEqual(text, code)
        call = module.body[0].value.left
        self.assertEqual(call.func.id, "var")
        self.assertEqual(
          [kw.arg for kw in call.keywords],
          ["shift", ast_name],
        )
        self.assertEqual(call.keywords[-1].value.value, 0xFF)

  def test_hex_addresses_and_values_are_numeric_in_ast(self) -> None:
    code = "TEMP[0x80] == 0x05"
    module, text, error = switch_code_parts(make_switch_node(code))

    self.assertIsNone(error)
    self.assertEqual(text, code)
    comparison = module.body[0].value
    self.assertEqual(comparison.left.slice.value, 0x80)
    self.assertEqual(comparison.comparators[0].value, 0x05)

  def test_semicolons_and_comments_become_separate_expressions(self) -> None:
    code = "TEMP[0x01] = 1 # first\nTEMP[0x02] = 2; TEMP[0x03] = 3"
    module, text, error = switch_code_parts(make_switch_node(code))

    self.assertIsNone(error)
    self.assertEqual(text, code)
    self.assertEqual(len(module.body), 3)
    self.assertEqual([stmt.value.args[0].value for stmt in module.body], [0x01, 0x02, 0x03])

  def test_cache_returns_same_ast_and_text(self) -> None:
    node = make_switch_node("TEMP[0x01] = 1\nTEMP[0x02] == 3")

    first = switch_code_parts(node)
    second = switch_code_parts(node)

    self.assertIs(first[0], second[0])
    self.assertIs(first[1], second[1])
    self.assertIsNone(first[2])

  def test_invalid_code_reports_context_and_keeps_original_text(self) -> None:
    node = make_switch_node("foo = 1", name="ref_1")

    module, text, error = switch_code_parts(node)

    self.assertIsNone(module)
    self.assertEqual(text, "foo = 1")
    self.assertIn("unsupported non-TEMP/PERM assignment", error)
    self.assertIn("ref_1", error)
    self.assertIn("line=1", error)
    with self.assertRaises(SwitchCodeParseError):
      get_switch_code(node)
    self.assertEqual(switch_code_text(node), "foo = 1")

  def test_parse_error_includes_syntax_context(self) -> None:
    _, text, error = switch_code_parts(make_switch_node("TEMP[0x01] = ("))
    self.assertEqual(text, "TEMP[0x01] = (")
    self.assertIn("invalid switch code syntax", error)
    self.assertIn("original_code=", error)

  def test_generate_switch_output_unchanged_with_ast_built(self) -> None:
    code = "TEMP[0x100] = 1\nvar[0x64, 0, 0xFFFF, 157]"
    node = make_switch_node(code)

    module, text, error = switch_code_parts(node)

    self.assertIsNone(error)
    self.assertEqual(text, code)
    self.assertEqual(len(module.body), 2)
    output = generate_switch(node)
    self.assertIn("[STORE_TEMP(1, 0x100), industry_distance(29)]", output)


if __name__ == "__main__":
  unittest.TestCase.main()
