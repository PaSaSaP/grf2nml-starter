"""Testy regresyjne dla wyodrębniania zagnieżdżonych przypisań TEMP/PERM.

Testy przechodzą przez publiczny interfejs konwertera (convert) i
sprawdzają wygenerowaną składnię NML.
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
    return (
        f"{name} = Switch(feature={feature}, ref_id=1, "
        f"related_scope=False, code={code!r}, ranges={{0: 1}}, default=1)"
    )


def _without_original_expression(output: str) -> str:
    """Drop the TODO comment that reproduces the original expression."""
    marker = "/// TODO: Original expression"
    start = output.find(marker)
    if start < 0:
        return output
    end = output.find("\nswitch(", start)
    if end < 0:
        return output
    return output[:start] + output[end + 1 :]


def _store_targets(output: str) -> list[str]:
    return re.findall(
        r"STORE_(?:TEMP|PERM)\(.*?, (0x[0-9A-Fa-f]+)\)", output
    )


def _assert_no_illegal_assignments(
    testcase: unittest.TestCase, output: str
) -> None:
    testcase.assertNotRegex(output, r"LOAD_TEMP\([^()]*\)\s*=")
    testcase.assertNotRegex(output, r"LOAD_PERM\([^()]*\)\s*=")


CASE1_SOURCE = """
ref_23_16 = Switch(
    feature=INDUSTRY,
    ref_id=23,
    related_scope=False,
    code='TEMP[0x03] = max(min((max(((PERM[0x00] = var(0x7c, param=(0), shift=0, and=0x7fffffff) * 556 u/ 553) - 52815), 0) + var(0x7d, param=(3), shift=0, and=0x7fffffff)), 4096), 0)',
    ranges={0: CB(10)},
    default=CB(20),
)
"""

CASE2_SOURCE = """
ref_112_17 = Switch(
    feature=INDUSTRY,
    ref_id=112,
    related_scope=False,
    code='''
        TEMP[0x00] = (TEMP[0x07] = max((waiting_cargo_1 - var(0x7c, param=(4), shift=0, and=0xffff)), 0)) + TEMP[0]
        TEMP[0x08] = TEMP[7] * 41 u/ 50 + TEMP[8]
        TEMP[0x01] = (TEMP[0x07] = max((waiting_cargo_2 - var(0x7c, param=(4), shift=16, and=0xffff)), 0)) + TEMP[1]
        TEMP[0x08] = TEMP[7] * 40 u/ 43 + TEMP[8]
        TEMP[0x02] = (TEMP[0x07] = max((waiting_cargo_3 - var(0x7c, param=(5), shift=0, and=0xffff)), 0)) + TEMP[2]
        TEMP[0x08] = TEMP[7] * 40 u/ 43 + TEMP[8]''',
    ranges={0: CB(30)},
    default=CB(40),
)
"""


class NestedPermAssignmentTests(unittest.TestCase):
    """Zagnieżdżone przypisania PERM wewnątrz wyrażeń."""

    def test_single_nested_perm_in_arithmetic(self) -> None:
        """Pojedyncze przypisanie PERM zagnieżdżone w wyrażeniu arytmetycznym."""
        source = _switch(
            "max(PERM[0x00] = 42, 0)"
        )
        output = _convert(source)
        code = _without_original_expression(output)
        self.assertIn("STORE_PERM(42, 0x00)", code)
        self.assertIn("LOAD_PERM(0x00)", code)
        self.assertNotIn("PERM[0x00] =", code)

    def test_nested_perm_in_multiple_function_levels(self) -> None:
        """Przypisanie PERM zagnieżdżone w max(min(...))."""
        source = _switch(
            "max(min(PERM[0x00] = 10, 100), 0)"
        )
        output = _convert(source)
        code = _without_original_expression(output)
        self.assertIn("STORE_PERM(10, 0x00)", code)
        self.assertIn("LOAD_PERM(0x00)", code)
        self.assertNotIn("PERM[0x00] =", code)

    def test_multiple_perm_assignments(self) -> None:
        """Kilka przypisań PERM w jednym wyrażeniu."""
        source = _switch(
            "max(PERM[0x00] = 10, PERM[0x01] = 20)"
        )
        output = _convert(source)
        code = _without_original_expression(output)
        self.assertIn("STORE_PERM(10, 0x00)", code)
        self.assertIn("STORE_PERM(20, 0x01)", code)
        self.assertIn("LOAD_PERM(0x00)", code)
        self.assertIn("LOAD_PERM(0x01)", code)
        self.assertNotIn("PERM[", code)

    def test_perm_assignment_rhs_contains_assignment(self) -> None:
        """Przypisanie, którego prawa strona zawiera inne przypisanie."""
        source = _switch(
            "max(PERM[0x00] = (TEMP[0x01] = 5), 0)"
        )
        output = _convert(source)
        code = _without_original_expression(output)
        self.assertIn("STORE_TEMP(5, 0x01)", code)
        self.assertIn("STORE_PERM(LOAD_TEMP(0x01), 0x00)", code)
        self.assertNotIn("PERM[0x00] =", code)
        self.assertNotIn("TEMP[0x01] =", code)

    def test_deeply_nested_perm_assignment(self) -> None:
        """Głęboko zagnieżdżone przypisanie PERM."""
        source = _switch(
            "max(min((max(((PERM[0x00] = 7 * 3) - 52815), 0)), 4096), 0)"
        )
        output = _convert(source)
        code = _without_original_expression(output)
        self.assertIn("STORE_PERM(7 * 3, 0x00)", code)
        self.assertIn("LOAD_PERM(0x00)", code)
        self.assertNotIn("PERM[0x00] =", code)


class NestedTempAssignmentTests(unittest.TestCase):
    """Zagnieżdżone przypisania TEMP wewnątrz wyrażeń."""

    def test_single_nested_temp_in_arithmetic(self) -> None:
        """Pojedyncze przypisanie TEMP zagnieżdżone w wyrażeniu."""
        source = _switch(
            "max(TEMP[0x03] = 42, 0)"
        )
        output = _convert(source)
        code = _without_original_expression(output)
        self.assertIn("STORE_TEMP(42, 0x03)", code)
        self.assertIn("LOAD_TEMP(0x03)", code)
        self.assertNotIn("TEMP[0x03] =", code)

    def test_temp_assignment_with_load_in_rhs(self) -> None:
        """Przypisanie TEMP cuya prawa strona zawiera odczyt TEMP."""
        source = _switch(
            "max(TEMP[0x03] = TEMP[0x01] + 1, 0)"
        )
        output = _convert(source)
        code = _without_original_expression(output)
        self.assertIn("STORE_TEMP(LOAD_TEMP(0x01) + 1, 0x03)", code)
        self.assertNotIn("TEMP[", code)


class PlainReadTests(unittest.TestCase):
    """Zwykłe odczyty PERM i TEMP bez przypisania."""

    def test_plain_perm_read(self) -> None:
        """Zwykły odczyt PERM bez przypisania pozostaje jako LOAD_PERM."""
        source = _switch(
            "getbits(LOAD_PERM(0x0), 0, 8)"
        )
        output = _convert(source)
        self.assertIn("getbits(LOAD_PERM(0x00), 0, 8)", output)
        self.assertNotIn("STORE_PERM", output)
        self.assertNotIn("TODO: Original expression", output)
        self.assertNotIn("cannot be extracted", output)

    def test_plain_temp_read(self) -> None:
        """Zwykły odczyt TEMP bez przypisania pozostaje jako LOAD_TEMP."""
        source = _switch(
            "getbits(LOAD_TEMP(0x1), 0, 8)"
        )
        output = _convert(source)
        self.assertIn("getbits(LOAD_TEMP(0x01), 0, 8)", output)
        self.assertNotIn("STORE_TEMP", output)
        self.assertNotIn("TODO: Original expression", output)
        self.assertNotIn("cannot be extracted", output)


class TopLevelAssignmentTests(unittest.TestCase):
    """Dotychczasowe przypisania na najwyższym poziomie."""

    def test_top_level_temp_assignment(self) -> None:
        """Przypisanie TEMP na najwyższym poziomie."""
        source = _switch(
            "TEMP[0x05] = 56324"
        )
        output = _convert(source)
        self.assertIn("STORE_TEMP(0xDC04, 0x05)", output)

    def test_top_level_perm_assignment(self) -> None:
        """Przypisanie PERM na najwyższym poziomie."""
        source = _switch(
            "PERM[0x00] = 42"
        )
        output = _convert(source)
        self.assertIn("STORE_PERM(42 /* 0x2A */, 0x00)", output)

    def test_chained_top_level_assignment(self) -> None:
        """Łańcuch przypisań na najwyższym poziomie."""
        source = _switch(
            "TEMP[0x05] = TEMP[0x02] = TEMP[0x01] = 0"
        )
        output = _convert(source)
        self.assertIn("STORE_TEMP(0, 0x05)", output)
        self.assertIn("STORE_TEMP(0, 0x02)", output)
        self.assertIn("STORE_TEMP(0, 0x01)", output)


class ConditionalEvaluationTests(unittest.TestCase):
    """Przypadki, w których wyodrębnienie może zmienić semantykę."""

    def test_assignment_in_ternary_like_expression(self) -> None:
        """Przypisanie w wyrażeniu z funkcjami warunkowymi (min/max)."""
        source = _switch(
            "min(PERM[0x00] = 100, max(PERM[0x01] = 200, 0))"
        )
        output = _convert(source)
        code = _without_original_expression(output)
        self.assertIn("STORE_PERM(100, 0x00)", code)
        self.assertIn("STORE_PERM(200, 0x01)", code)
        self.assertIn("LOAD_PERM(0x00)", code)
        self.assertIn("LOAD_PERM(0x01)", code)
        self.assertNotIn("PERM[", code)

    def test_unsupported_conditional_assignment(self) -> None:
        """Przypisanie w warunku if/else nie jest automatycznie rozdzielane."""
        source = _switch(
            "max(PERM[0x00] = 10 if PERM[0x01] == 1 else PERM[0x02] = 20, 0)"
        )
        output = _convert(source)
        self.assertIn("TODO", output)
        self.assertNotIn("_assign_temp", output)
        self.assertIn("review the expression below", output)

    def test_no_assignment_operators_in_output(self) -> None:
        """Brak operatorów przypisania wewnątrz wygenerowanego wyrażenia."""
        source = _switch(
            "max(min(PERM[0x00] = 42, 100), TEMP[0x03] = TEMP[0x01] + 1)"
        )
        output = _convert(source)
        code = _without_original_expression(output)
        self.assertNotIn("PERM[0x00] =", code)
        self.assertNotIn("TEMP[0x03] =", code)
        self.assertIn("STORE_PERM(42, 0x00)", code)
        self.assertIn("STORE_TEMP(LOAD_TEMP(0x01) + 1, 0x03)", code)


class ExactCase1RegressionTests(unittest.TestCase):
    """Regresja dla zagnieżdżonego PERM wewnątrz przypisania TEMP."""

    def test_case1_exact_input(self) -> None:
        output = _convert(CASE1_SOURCE)
        _assert_no_illegal_assignments(self, output)

        self.assertIn(
            "STORE_PERM(getbits(LOAD_PERM(0x00), 0, 31) * 556 / 553, 0x00)",
            output,
        )
        self.assertIn(
            "STORE_TEMP(max(min(max(LOAD_PERM(0x00) - 52815, 0) "
            "+ getbits(LOAD_TEMP(0x03), 0, 31), 4096), 0), 0x03)",
            output,
        )
        self.assertIn("LOAD_TEMP(0x03)", output)

        code = _without_original_expression(output)
        self.assertLess(code.index("STORE_PERM("), code.index("STORE_TEMP("))
        self.assertLess(
            code.index("STORE_TEMP("), code.rindex("LOAD_TEMP(0x03)")
        )
        self.assertIn("TODO: Original expression", output)
        self.assertIn("PERM[0x00] = var(0x7c", output)


class ExactCase2RegressionTests(unittest.TestCase):
    """Regresja dla wieloliniowych zagnieżdżonych przypisań TEMP."""

    def test_case2_exact_input(self) -> None:
        output = _convert(CASE2_SOURCE)
        _assert_no_illegal_assignments(self, output)

        code = _without_original_expression(output)
        self.assertNotIn("[[", code)
        self.assertEqual(
            _store_targets(code),
            [
                "0x07",
                "0x00",
                "0x08",
                "0x07",
                "0x01",
                "0x08",
                "0x07",
                "0x02",
                "0x08",
            ],
        )
        self.assertIn(
            "STORE_TEMP(LOAD_TEMP(0x07) + LOAD_TEMP(0x00), 0x00)", code
        )
        self.assertIn(
            "STORE_TEMP(LOAD_TEMP(0x07) * 41 / 50 + LOAD_TEMP(0x08), 0x08)",
            code,
        )
        self.assertIn(
            "STORE_TEMP(LOAD_TEMP(0x07) * 40 / 43 + LOAD_TEMP(0x08), 0x08)])",
            code,
        )
        self.assertLess(
            code.index("CARGO_INPUT_1"),
            code.index("CARGO_INPUT_2"),
        )
        self.assertLess(
            code.index("CARGO_INPUT_2"),
            code.index("CARGO_INPUT_3"),
        )
        self.assertIn("TODO: Original expression", output)
        self.assertIn("waiting_cargo_1", output)
        self.assertIn("waiting_cargo_3", output)


class ConsecutiveInstructionTests(unittest.TestCase):
    """Kolejne instrukcje i zależności między zapisami."""

    def test_consecutive_instructions_same_register_preserve_order(self) -> None:
        source = _switch(
            "TEMP[0x07] = 1\n"
            "TEMP[0x07] = TEMP[0x07] + 1\n"
            "TEMP[0x08] = TEMP[0x07] * 2"
        )
        output = _convert(source)
        _assert_no_illegal_assignments(self, output)
        code = _without_original_expression(output)

        self.assertEqual(_store_targets(code), ["0x07", "0x07", "0x08"])
        self.assertIn("STORE_TEMP(1, 0x07)", code)
        self.assertIn("STORE_TEMP(LOAD_TEMP(0x07) + 1, 0x07)", code)
        self.assertIn("STORE_TEMP((LOAD_TEMP(0x07) << 1), 0x08)", code)

    def test_later_read_depends_on_earlier_write(self) -> None:
        source = _switch(
            "max(TEMP[0x03] = 5, TEMP[0x04] = TEMP[0x03] + 1)"
        )
        output = _convert(source)
        _assert_no_illegal_assignments(self, output)
        code = _without_original_expression(output)

        self.assertIn("STORE_TEMP(5, 0x03)", code)
        self.assertIn("STORE_TEMP(LOAD_TEMP(0x03) + 1, 0x04)", code)
        self.assertLess(
            code.index("STORE_TEMP(5, 0x03)"),
            code.index("STORE_TEMP(LOAD_TEMP(0x03) + 1, 0x04)"),
        )
        self.assertNotIn("TEMP[", code)

    def test_evaluation_order_with_nested_rhs(self) -> None:
        source = _switch(
            "TEMP[0x03] = TEMP[0x04] + (TEMP[0x05] = 7)"
        )
        output = _convert(source)
        _assert_no_illegal_assignments(self, output)
        code = _without_original_expression(output)

        self.assertIn("STORE_TEMP(7, 0x05)", code)
        self.assertIn(
            "STORE_TEMP(LOAD_TEMP(0x04) + LOAD_TEMP(0x05), 0x03)", code
        )
        self.assertLess(
            code.index("STORE_TEMP(7, 0x05)"),
            code.index(
                "STORE_TEMP(LOAD_TEMP(0x04) + LOAD_TEMP(0x05), 0x03)"
            ),
        )


class MultipleNestedAssignmentTests(unittest.TestCase):
    """Kilka przypisań zagnieżdżonych w jednym wyrażeniu."""

    def test_multiple_nested_temp_assignments(self) -> None:
        source = _switch(
            "max(TEMP[0x03] = 1, TEMP[0x04] = TEMP[0x03] + 2)"
        )
        output = _convert(source)
        _assert_no_illegal_assignments(self, output)
        code = _without_original_expression(output)

        self.assertEqual(_store_targets(code), ["0x03", "0x04"])
        self.assertIn("STORE_TEMP(1, 0x03)", code)
        self.assertIn("STORE_TEMP(LOAD_TEMP(0x03) + 2, 0x04)", code)
        self.assertNotIn("TEMP[", code)


class PlainReadAndCommentTests(unittest.TestCase):
    """Zwykłe odczyty i komentarz z oryginalnym kodem."""

    def test_plain_temp_and_perm_reads(self) -> None:
        source = _switch("TEMP[0x03] + PERM[0x00] + 1")
        output = _convert(source)

        self.assertIn("LOAD_TEMP(0x03) + LOAD_PERM(0x00) + 1", output)
        self.assertNotIn("STORE_TEMP", output)
        self.assertNotIn("STORE_PERM", output)
        self.assertNotIn("TODO: Original expression", output)
        _assert_no_illegal_assignments(self, output)

    def test_original_code_comment_present_after_transformation(self) -> None:
        output = _convert(_switch("max(TEMP[0x03] = TEMP[0x01] + 1, 0)"))

        self.assertIn("TODO: Original expression", output)
        self.assertIn("TEMP[0x03] = TEMP[0x01] + 1", output)
        self.assertIn(
            "STORE_TEMP(LOAD_TEMP(0x01) + 1, 0x03)",
            _without_original_expression(output),
        )

    def test_no_original_code_comment_for_unnested_assignment(self) -> None:
        output = _convert(_switch("TEMP[0x05] = 56324"))

        self.assertNotIn("TODO: Original expression", output)
        self.assertIn("STORE_TEMP(0xDC04, 0x05)", output)


class ConditionalAssignmentTests(unittest.TestCase):
    """Przypisanie w konstrukcji warunkowej nie może być przeniesione."""

    def test_conditional_assignment_with_temp_is_not_moved(self) -> None:
        source = _switch(
            "max(TEMP[0x03] = 10 if PERM[0x01] == 1 else TEMP[0x04] = 20, 0)"
        )
        output = _convert(source)

        self.assertIn("cannot be extracted", output)
        self.assertNotIn("_assign_temp", output)
        self.assertNotIn("_assign_perm", output)
        _assert_no_illegal_assignments(self, output)


if __name__ == "__main__":
    unittest.main()
