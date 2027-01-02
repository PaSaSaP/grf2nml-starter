"""Regression tests for AST-based TEMP/PERM store extraction and formatting.

Tests exercise the public converter interface and assert exact generated NML
fragments, including store order, nested assignments, hex values, and TODO
handling for unsupported conditional assignments.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
import re
import unittest

from grf2nml.converter import convert


def _convert(source: str) -> str:
  with TemporaryDirectory() as directory:
    input_path = Path(directory) / "switches.py"
    output_path = Path(directory) / "output.nml"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path))
    return output_path.read_text(encoding="utf-8")


def _switch(code: str, name: str = "ref_1", feature: str = "FEAT_INDUSTRIES") -> str:
  return f"{name} = Switch(feature={feature}, ref_id=1, related_scope=False, code={code!r}, ranges={{0: 1}}, default=1)"


def _code_without_original_expression(output: str) -> str:
  marker = "/// TODO: Original expression"
  start = output.find(marker)
  if start < 0:
    return output
  end = output.find("\nswitch(", start)
  if end < 0:
    return output
  return output[:start] + output[end + 1 :]


def _assert_no_illegal_assignments(testcase: unittest.TestCase, output: str) -> None:
  testcase.assertNotRegex(output, r"LOAD_TEMP\([^()]*\)\s*=(?!=)")
  testcase.assertNotRegex(output, r"LOAD_PERM\([^()]*\)\s*=(?!=)")


class SwitchASTStoreIntegrationTests(unittest.TestCase):
  def test_industry_var64_rewrite_keeps_prior_store_on_ast(self) -> None:
    source = (
      "ref_1 = Switch(feature=FEAT_INDUSTRIES, ref_id=1, related_scope=False, "
      "code='TEMP[0x100] = 1\\nvar[0x64, 0, 0xFFFF, 157]', "
      "ranges={0xFFFF: 1}, default=0)"
    )
    output = _convert(source)

    self.assertIn("[STORE_TEMP(1, 0x100), industry_count(29)]", output)
    self.assertIn("0: return 1;", output)

  def test_transported_pct_rewrite_keeps_prior_store_on_ast(self) -> None:
    source = (
      "ref_1 = Switch(feature=FEAT_INDUSTRIES, ref_id=1, related_scope=False, "
      "code='TEMP[0x100] = 1\\nvar(0x9C)', "
      "ranges={(0, 0x7F): 1, (0xA0, 0xFF): 2}, default=0)"
    )
    output = _convert(source)

    self.assertIn("[STORE_TEMP(1, 0x100), transported_last_month_pct(CARGO_OUTPUT_1)]", output)
    self.assertIn("0 .. 50: return 1;", output)
    self.assertIn("63 .. 100: return 2;", output)

  def test_comparison_with_temp_reads_uses_loads(self) -> None:
    output = _convert(_switch("TEMP[0x80] == TEMP[0x81]"))
    code = _code_without_original_expression(output)

    self.assertIn("LOAD_TEMP(0x80) == LOAD_TEMP(0x81)", code)
    self.assertNotIn("TEMP[0x80]", code)
    self.assertNotIn("TEMP[0x81]", code)
    _assert_no_illegal_assignments(self, code)

  def test_multiline_store_then_comparison(self) -> None:
    output = _convert(_switch("TEMP[0x01] = 5\nTEMP[0x80] == TEMP[0x81]"))
    code = _code_without_original_expression(output)

    self.assertIn("[STORE_TEMP(5, 0x01), LOAD_TEMP(0x80) == LOAD_TEMP(0x81)]", code)
    self.assertNotIn("TEMP[0x01] =", code)

  def test_comparison_optimization_preserves_prior_store_and_source_hex(self) -> None:
    source = (
      "ref_1 = Switch(feature=FEAT_INDUSTRIES, ref_id=1, related_scope=False, "
      "code='TEMP[0x01] = 0x2A\\ncmpu(0x2A, 0x2B)', "
      "ranges={0: CB(1)}, default=CB(0))"
    )
    output = _convert(source)
    code = _code_without_original_expression(output)

    self.assertIn("[STORE_TEMP(42 /* 0x2A */, 0x01), 0x2A < 0x2B]", code)
    self.assertIn("1: return 1;", code)
    self.assertIn("return 0;", code)

  def test_plain_expression_store_and_final_expression_keep_sequence_order(self) -> None:
    output = _convert(_switch("TEMP[0x80] == 1\nTEMP[0x01] = 2\nTEMP[0x81] == 3"))
    code = _code_without_original_expression(output)

    self.assertIn(
      "[LOAD_TEMP(0x80) == 1, STORE_TEMP(2, 0x01), LOAD_TEMP(0x81) == 3]",
      code,
    )

  def test_explicit_store_call_stays_in_ast_sequence(self) -> None:
    output = _convert(_switch("STORE_TEMP(0x2A, 0x03)\nTEMP[0x80] == 4"))
    code = _code_without_original_expression(output)

    self.assertIn(
      "[STORE_TEMP(42 /* 0x2A */, 0x03), LOAD_TEMP(0x80) == 4]",
      code,
    )

  def test_chained_assignment_order(self) -> None:
    output = _convert(_switch("TEMP[0x05] = TEMP[0x02] = TEMP[0x01] = 0"))
    code = _code_without_original_expression(output)

    self.assertIn("[STORE_TEMP(0, 0x05), STORE_TEMP(0, 0x02), STORE_TEMP(0, 0x01)]", code)
    _assert_no_illegal_assignments(self, code)

  def test_nested_assignment_in_rhs_emits_store_first(self) -> None:
    output = _convert(_switch("TEMP[0x03] = TEMP[0x04] + (TEMP[0x05] = 7)"))
    code = _code_without_original_expression(output)

    self.assertIn("STORE_TEMP(7, 0x05)", code)
    self.assertIn("STORE_TEMP(LOAD_TEMP(0x04) + LOAD_TEMP(0x05), 0x03)", code)
    self.assertNotIn("_assign_temp", code)
    self.assertNotIn("TEMP[0x05] =", code)
    _assert_no_illegal_assignments(self, code)

  def test_nested_perm_assignment_emits_stores_in_order(self) -> None:
    output = _convert(_switch("max(PERM[0x00] = (TEMP[0x01] = 5), 0)"))
    code = _code_without_original_expression(output)

    self.assertIn("STORE_TEMP(5, 0x01)", code)
    self.assertIn("STORE_PERM(LOAD_TEMP(0x01), 0x00)", code)
    self.assertNotIn("_assign_perm", code)
    self.assertNotIn("TEMP[0x01] =", code)
    _assert_no_illegal_assignments(self, code)

  def test_hex_addresses_and_values(self) -> None:
    output = _convert(_switch("TEMP[0x0A] = 0x0B\nTEMP[0x0C] == 0x0D"))
    code = _code_without_original_expression(output)

    self.assertIn("STORE_TEMP(11 /* 0xB */, 0x0A)", code)
    self.assertIn("LOAD_TEMP(0x0C) == 0x0D", code)
    self.assertNotIn("TEMP[0x0A] =", code)

  def test_comments_and_semicolons_become_store_sequence(self) -> None:
    output = _convert(_switch("TEMP[0x01] = 1 # first\nTEMP[0x02] = 2; TEMP[0x03] = 3"))
    code = _code_without_original_expression(output)

    self.assertIn("[STORE_TEMP(1, 0x01), STORE_TEMP(2, 0x02), STORE_TEMP(3, 0x03)]", code)
    self.assertNotIn("TEMP[0x01] =", code)

  def test_and_keyword_in_persistent_store(self) -> None:
    code = "PSTO((var(0x7C, param=(3)) & 0xFFFF00FF) | ((var(0x7C, param=(3), shift=8, and=0xFF) + 1) << 8), 3)"
    output = _convert(_switch(code))
    generated = _code_without_original_expression(output)

    self.assertIn(
      "STORE_PERM(LOAD_PERM(0x03) & 0xFFFF00FF | getbits(LOAD_PERM(0x03), 8, 8) + 1 << 8, 0x03)",
      generated,
    )

  def test_named_and_argument_in_var_call_on_store_ast_path(self) -> None:
    output = _convert(_switch("TEMP[0x01] = var(0x7C, param=(3), shift=8, and=0xFF)\nTEMP[0x80] == 1"))
    code = _code_without_original_expression(output)

    self.assertIn(
      "[STORE_TEMP(getbits(LOAD_PERM(0x03), 8, 8), 0x01), LOAD_TEMP(0x80) == 1]",
      code,
    )

  def test_storage_var_subscript_on_store_ast_path(self) -> None:
    output = _convert(_switch("TEMP[0x01] = var[0x7C, 8, 0xFF, 3]\nTEMP[0x80] == 1"))
    code = _code_without_original_expression(output)

    self.assertIn(
      "[STORE_TEMP(getbits(LOAD_PERM(0x03), 8, 8), 0x01), LOAD_TEMP(0x80) == 1]",
      code,
    )

  def test_conditional_assignment_keeps_todo_instead_of_emitting_store(self) -> None:
    output = _convert(_switch("TEMP[0x01] = (TEMP[0x02] = 2) if TEMP[0x03] else 0"))
    code = _code_without_original_expression(output)

    self.assertIn("TODO: Nested TEMP/PERM assignments inside conditional", output)
    self.assertIn("TEMP[0x01] = (TEMP[0x02] = 2) if TEMP[0x03] else 0", code)
    self.assertNotIn("STORE_TEMP(", code)

  def test_chained_comparison_assignment_keeps_todo(self) -> None:
    output = _convert(_switch("0 < 1 < (TEMP[0x02] = 2)"))

    self.assertIn("TODO: Nested TEMP/PERM assignments inside conditional", output)
    self.assertNotIn("STORE_TEMP(", _code_without_original_expression(output))


if __name__ == "__main__":
  unittest.TestCase.main()
