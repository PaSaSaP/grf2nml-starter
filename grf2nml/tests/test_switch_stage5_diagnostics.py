"""Switch regression tests: explicit diagnostics and no silent fallbacks.

The tests cover malformed code, empty/non-string code, unsupported conditional
stores, valid multiline/hex stores, and NML pseudo-syntax normalized to AST.
They assert exact generated NML behavior, not just TODO presence.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert


def _convert_code(code: object, feature: str = "FEAT_INDUSTRIES") -> str:
  with TemporaryDirectory() as directory:
    input_path = Path(directory) / "input.py"
    output_path = Path(directory) / "output.nml"
    source = f"s = Switch(feature={feature!r}, code={code!r}, ranges={{0: 1}}, default=1)\n"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path))
    return output_path.read_text(encoding="utf-8")


class SwitchStage5DiagnosticsTests(unittest.TestCase):
  def test_malformed_code_emits_todo_with_name_line_and_zero_expression(self) -> None:
    output = _convert_code("TEMP[0x01] = =")

    self.assertIn("// Switch s (line 1):", output)
    self.assertIn("Switch code could not be formatted", output)
    self.assertIn("TEMP[0x01] = =", output)
    self.assertNotIn("STORE_TEMP(", output)
    self.assertIn("switch(FEAT_INDUSTRIES, SELF, s, 0)", output)

  def test_empty_code_emits_todo_with_zero_expression(self) -> None:
    output = _convert_code("")

    self.assertIn("// Switch s (line 1):", output)
    self.assertIn("switch code is empty", output)
    self.assertIn("<empty>", output)
    self.assertNotIn("STORE_TEMP(", output)
    self.assertIn("switch(FEAT_INDUSTRIES, SELF, s, 0)", output)

  def test_non_string_code_emits_todo_for_none_and_int(self) -> None:
    for code in (None, 42):
      with self.subTest(code=code):
        output = _convert_code(code)

        self.assertIn("// Switch s (line 1):", output)
        self.assertIn("switch code must be a string", output)
        self.assertIn("<non-string>", output)
        self.assertNotIn("STORE_TEMP(", output)
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, s, 0)", output)

  def test_unsupported_conditional_assignment_todo_has_metadata_and_zero(self) -> None:
    code = "TEMP[0x01] = (TEMP[0x02] = 2) if TEMP[0x03] else 0"
    output = _convert_code(code)

    self.assertIn("// Switch s (line 1):", output)
    self.assertIn("Nested TEMP/PERM assignments inside conditional", output)
    self.assertIn(code, output)
    self.assertNotIn("STORE_TEMP(", output)
    self.assertIn("switch(FEAT_INDUSTRIES, SELF, s, 0)", output)

  def test_valid_multiline_hex_stores_have_no_todo(self) -> None:
    output = _convert_code("TEMP[0x0A] = 0x0B\nTEMP[0x0C] == 0x0D")

    self.assertNotIn("// TODO:", output)
    self.assertIn("STORE_TEMP(11 /* 0xB */, 0x0A)", output)
    self.assertIn("LOAD_TEMP(0x0C) == 0x0D", output)
    self.assertNotIn("TEMP[0x0A] =", output)

  def test_nml_pseudo_operators_are_normalized_before_ast_serialization(self) -> None:
    comparison = _convert_code("cmpu(a, b)")

    self.assertNotIn("// TODO:", comparison)
    self.assertNotIn("STORE_TEMP(", comparison)

    negated_bit = _convert_code("nhasbit(TEMP[0], 3)")
    self.assertIn("!hasbit(LOAD_TEMP(0x00), 3)", negated_bit)

  def test_variable_comment_is_preserved_through_convert(self) -> None:
    output = _convert_code("curv_info", "FEAT_TRAINS")

    self.assertIn("based on VA2 variable curv_info", output)


if __name__ == "__main__":
  unittest.main()
