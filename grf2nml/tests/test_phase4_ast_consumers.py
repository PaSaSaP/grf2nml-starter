"""Regression tests for Phase 4 AST-aware consumer boundaries."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.callback_graph import build_callback_graph
from grf2nml.generator.action3_analysis import (
  code_ast_from_node,
  is_current_callback_expression,
  iter_code_reference_edges,
)
from grf2nml.generator.train_change_properties import is_change_properties_subdispatcher
from grf2nml.generator.expression_format import format_switch_expression_ast
from grf2nml.converter import convert
from grf2nml.generator.random_switches import generate_random_switch
from grf2nml.generator.switch_code import parse_switch_code
from grf2nml.generator.switches import (
  _is_cargo_id_extraction_expression,
  _is_cargo_switch_code,
  _is_railtyable_switch_code,
  is_raw_transported_pct_expression,
  rewrite_industry_var_64_switch,
)
from grf2nml.parser import Node


def convert_source(source: str) -> str:
  with TemporaryDirectory() as directory:
    input_path = Path(directory) / "input.py"
    output_path = Path(directory) / "output.nml"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path))
    return output_path.read_text(encoding="utf-8")


def make_node(source: str, line: int = 1) -> Node:
  statement = ast.parse(source).body[0]
  if isinstance(statement, ast.Assign):
    name = statement.targets[0].id
    call = statement.value
  else:
    name = None
    call = statement.value
  return Node(call.func.id, name, call, line, source)


class Phase4ASTConsumerTests(unittest.TestCase):
  def test_is_current_callback_expression_accepts_ast_and_constant(self) -> None:
    expression = ast.parse("getbits(current_callback, 0, 8)", mode="eval").body

    self.assertTrue(is_current_callback_expression(expression))
    self.assertTrue(is_current_callback_expression(ast.parse("current_callback")))
    self.assertTrue(is_current_callback_expression(ast.Constant(value="getbits(current_callback, 0, 8)")))
    self.assertFalse(is_current_callback_expression("helper()"))

  def test_code_ast_and_reference_edges_unwrap_constant_string(self) -> None:
    source = (
      "helper = Switch(feature=TRAIN, code='CB(1)', ranges={}, default=CB(0))\n"
      "caller = Switch(feature=TRAIN, code='helper()', ranges={}, default=CB(0))"
    )
    helper = make_node(source.splitlines()[0], line=1)
    caller = make_node(source.splitlines()[1], line=2)

    code_ast = code_ast_from_node(caller)
    self.assertIsInstance(code_ast, ast.Call)
    self.assertEqual(ast.unparse(code_ast), "helper()")

    targets = list(iter_code_reference_edges(caller, {"helper": helper}, {}))
    self.assertIn("helper", targets)

  def test_code_ast_from_node_returns_effective_expression(self) -> None:
    source = (
      "helper = Switch(feature=TRAIN, code='CB(1)', ranges={}, default=CB(0))\n"
      "caller = Switch(feature=TRAIN, code='TEMP[0x100] = 1\\nhelper()', "
      "ranges={}, default=CB(0))"
    )
    caller = make_node(source.splitlines()[1], line=2)

    code_ast = code_ast_from_node(caller)
    self.assertIsInstance(code_ast, ast.Call)
    self.assertEqual(ast.unparse(code_ast), "helper()")

  def test_change_properties_predicate_accepts_module_and_byte_alias(self) -> None:
    module = parse_switch_code("TEMP[0x100] = 1\nextra_callback_info1_byte")
    self.assertTrue(is_change_properties_subdispatcher(module))
    self.assertTrue(is_change_properties_subdispatcher(ast.parse("extra_callback_info1_byte", mode="eval").body))

  def test_callback_graph_detects_dispatcher_from_constant_code(self) -> None:
    helper = make_node(
      "helper = Switch(feature='TRAIN', code='getbits(current_callback, 0, 8)', ranges={0: Ref(0)}, default=Ref(1))"
    )
    edges, dispatchers, missing = build_callback_graph(
      {"helper": helper},
      {0: ["CB0"], 1: ["CB1"]},
    )

    self.assertIn("helper", dispatchers)
    self.assertEqual(edges["helper"], ["CB0"])
    self.assertEqual(missing, set())

  def test_switch_predicates_accept_ast(self) -> None:
    ranges = ast.parse("{0xFFFF: CB(0)}", mode="eval").body

    var64 = ast.parse("var[0x64, 0, 0xFFFF, 157]", mode="eval").body
    rewrite = rewrite_industry_var_64_switch("FEAT_INDUSTRIES", var64, ranges)
    self.assertIsNotNone(rewrite)
    self.assertIsInstance(rewrite[0], ast.Call)
    self.assertEqual(rewrite[0].func.id, "industry_count")

    pct = ast.parse("var[0x9C, 0, 0xFF]", mode="eval").body
    self.assertTrue(is_raw_transported_pct_expression("FEAT_INDUSTRIES", pct, ranges))

    cargo_key = ast.parse("var(0x18, shift=0, And=0xFF)", mode="eval").body
    self.assertTrue(_is_cargo_id_extraction_expression(cargo_key, (0x18, 0, 0xFF, "length")))

    railty = ast.parse("tile_is_railtype", mode="eval").body
    self.assertTrue(_is_railtyable_switch_code(railty))

    cargo = ast.parse("cargo_type_in_veh", mode="eval").body
    self.assertTrue(_is_cargo_switch_code(cargo))

  def test_format_switch_expression_ast_preserves_source_hex(self) -> None:
    code = "TEMP[0x100] = 56324\nvar(0x7c, param=(0), shift=3, and=0x1f)"
    module = parse_switch_code(code)

    formatted, todo = format_switch_expression_ast(
      module,
      "FEAT_INDUSTRIES",
      original_code=code,
      format_store_condition=True,
    )

    self.assertIsNone(todo)
    self.assertIn("STORE_TEMP(0xDC04, 0x100)", formatted)
    self.assertIn("getbits(LOAD_PERM(0x00), 3, 5)", formatted)

  def test_random_switch_formats_var_via_ast(self) -> None:
    node = make_node("rs = RandomSwitch(feature='TRAIN', groups=[var(0x7C, param=(0), shift=8, And=0xFF)])")
    output = generate_random_switch(node)

    self.assertIn("return getbits(LOAD_PERM(0x00), 8, 8);", output)
    self.assertNotIn("var(0x7C", output)

  def test_purchase_expander_accepts_ast_code(self) -> None:
    source = (
      "ref_300 = Switch(feature=TRAIN, ref_id=300, related_scope=False, code='current_callback', "
      "ranges={0: ref_301, 0x36: ref_304}, default=ref_305)\n"
      "ref_301 = Switch(feature=TRAIN, ref_id=301, related_scope=False, code='1', ranges={}, default=CB(4))\n"
      "ref_304 = Switch(feature=TRAIN, ref_id=304, related_scope=False, "
      "code='getbits(extra_callback_info1,0,8)', ranges={0x0D: ref_306}, default=ref_301)\n"
      "ref_305 = Switch(feature=TRAIN, ref_id=305, related_scope=False, code='1', ranges={}, default=CB(7))\n"
      "ref_306 = Switch(feature=TRAIN, ref_id=306, related_scope=False, code='1', ranges={}, default=CB(8))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={0xFF: ref_300}, default=ref_305)\n"
    )
    output = convert_source(source)
    self.assertIn("purchase: cb_", output)
    self.assertIn("purchase_running_cost_factor: cb_", output)


if __name__ == "__main__":
  unittest.main()
