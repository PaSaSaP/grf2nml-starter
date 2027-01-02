"""Tests for the deprecated textual fallback and AST/text equivalence."""

from __future__ import annotations

import ast
import unittest
import warnings

from grf2nml.generator.expression_format import format_switch_expression_ast
from grf2nml.generator.switch_code import parse_switch_code
from grf2nml.generator.switch_fallback import (
  extract_nested_stores,
  format_text_fallback,
  get_fallback_stats,
  record_equivalence,
  reset_fallback_stats,
  split_and_build_stores,
)

FEAT = "FEAT_INDUSTRIES"


def assert_equivalent(
  testcase: unittest.TestCase,
  code: str,
  **kwargs: object,
) -> None:
  ast_result = format_switch_expression_ast(parse_switch_code(code), FEAT, original_code=code, **kwargs)
  text_result = format_text_fallback(code, FEAT, **kwargs)
  equivalent = text_result == ast_result
  if not equivalent:
    equivalent = ast.dump(
      parse_switch_code(text_result[0]),
      include_attributes=False,
    ) == ast.dump(
      parse_switch_code(ast_result[0]),
      include_attributes=False,
    )
  record_equivalence(equivalent)
  testcase.assertTrue(equivalent, msg=f"AST/text mismatch for {code!r}: {text_result!r} != {ast_result!r}")


class SwitchFallbackModuleTests(unittest.TestCase):
  def setUp(self) -> None:
    reset_fallback_stats()

  def test_deprecated_helpers_warn_and_count(self) -> None:
    with warnings.catch_warnings(record=True) as caught:
      warnings.simplefilter("always")
      extract_nested_stores("TEMP[0x01] = (TEMP[0x02] = 2)", {}, "TEMP[0x01] = (TEMP[0x02] = 2)")
      split_and_build_stores("TEMP[0x01] = (TEMP[0x02] = 2)", [], {}, False, None)
    self.assertEqual(len(caught), 2)
    self.assertTrue(all(issubclass(item.category, DeprecationWarning) for item in caught))
    stats = get_fallback_stats()
    self.assertEqual(stats["extract_nested_stores_calls"], 1)
    self.assertEqual(stats["split_and_build_stores_calls"], 1)
    self.assertEqual(stats["text_fallback_calls"], 0)

  def test_text_fallback_counts_and_equivalence_cases(self) -> None:
    cases = (
      "TEMP[0x80] == TEMP[0x81]",
      "TEMP[0x01] = 5\nTEMP[0x80] == TEMP[0x81]",
      "TEMP[0x05] = TEMP[0x02] = TEMP[0x01] = 0",
      "TEMP[0x03] = TEMP[0x04] + (TEMP[0x05] = 7)",
      "max(PERM[0x00] = (TEMP[0x01] = 5), 0)",
      "TEMP[0x0A] = 0x0B\nTEMP[0x0C] == 0x0D",
      "TEMP[0x01] = 1 # first\nTEMP[0x02] = 2; TEMP[0x03] = 3",
      "PSTO((var(0x7C, param=(3)) & 0xFFFF00FF) | ((var(0x7C, param=(3), shift=8, and=0xFF) + 1) << 8), 3)",
      "TEMP[0x03] + PERM[0x00] + 1",
      "TEMP[0x05] = 56324",
      "PERM[0x00] = 42",
      "TEMP[0x07] = 1\nTEMP[0x07] = TEMP[0x07] + 1\nTEMP[0x08] = TEMP[0x07] * 2",
      "max(TEMP[0x03] = 5, TEMP[0x04] = TEMP[0x03] + 1)",
      "max(TEMP[0x03] = 1, TEMP[0x04] = TEMP[0x03] + 2)",
      "max(min(PERM[0x00] = 100, max(PERM[0x01] = 200, 0)), 0)",
      "TEMP[0x100] = 56325\nvar(0x7c, param=(0), shift=3, and=0x1f)",
      "PSTO(42, 255)\nTEMP[0x100] = 56324",
      "TEMP[0x100] = 56324\nPSTO(42, 255)",
    )
    for code in cases:
      with self.subTest(code=code):
        assert_equivalent(self, code)

    self.assertEqual(get_fallback_stats()["equivalence_mismatches"], 0)

  def test_text_fallback_matches_big_nested_cases(self) -> None:
    from grf2nml.tests.test_nested_register_assignment import CASE1_SOURCE, CASE2_SOURCE

    import ast

    for source in (CASE1_SOURCE, CASE2_SOURCE):
      call = ast.parse(source).body[0].value
      code = next(keyword.value.value for keyword in call.keywords if keyword.arg == "code")
      with self.subTest(code_length=len(code)):
        assert_equivalent(self, code)

  def test_text_fallback_unsupported_conditional_is_reported(self) -> None:
    code = "TEMP[0x01] = (TEMP[0x02] = 2) if TEMP[0x03] else 0"
    formatted, todo = format_text_fallback(code, FEAT)
    self.assertIn("cannot be extracted", todo or "")
    self.assertIn(code, formatted)
    self.assertEqual(get_fallback_stats()["text_fallback_unsupported"], 1)

  def test_text_fallback_store_condition_flag(self) -> None:
    code = "TEMP[0x100] = 56324\nvar(0x7c, param=(0), shift=3, and=0x1f)"
    assert_equivalent(self, code, format_store_condition=True)


if __name__ == "__main__":
  unittest.main()
