import ast
import tempfile
import unittest
from pathlib import Path

from grf2nml.converter import convert
from grf2nml.generator import generate_node, generate_switch
from grf2nml.parser import Node


def _make_switch(code: str, name: str = "ref_1") -> str:
    source = (
        f"{name} = Switch(feature=FEAT_INDUSTRIES, ref_id=1, related_scope=False, "
        f"code={code!r}, ranges={{0: 1}}, default=1)"
    )
    call = ast.parse(source).body[0].value
    node = Node(call.func.id, name, call, 1, source)
    return generate_switch(node)


def _make_random_switch(source: str) -> str:
    call = ast.parse(source).body[0].value
    node = Node(call.func.id, None, call, 1, source)
    return generate_node(node, [node])


def _expected(condition: str) -> str:
    return (
        "switch(FEAT_INDUSTRIES, SELF, ref_1, " + condition + ") {\n"
        "    return 1;\n"
        "}"
    )


_STORE_VALUE_CASES = (
    ("0", "0"),
    ("1", "1"),
    ("-1", "-1"),
    ("9", "9"),
    ("-9", "-9"),
    ("10", "10 /* 0xA */"),
    ("-10", "-10 /* 0xFFFFFFF6 */"),
    ("42", "42 /* 0x2A */"),
    ("-88", "-88 /* 0xFFFFFFA8 */"),
    ("0xFFF", "4095 /* 0xFFF */"),
    ("-0xFFF", "-4095 /* 0xFFFFF001 */"),
    ("0x1000", "0x1000"),
    ("-0x1000", "0xFFFFF000"),
    ("0x7FFFFFFF", "0x7FFFFFFF"),
    ("-0x7FFFFFFF", "0x80000001"),
    ("-0x80000000", "0x80000000"),
    ("0xFFFFFFFF", "0xFFFFFFFF"),
    ("-0xFFFFFFFF", "0x1"),
    ("0xFFFFF000", "0xFFFFF000"),
    ("0xfffff000", "0xFFFFF000"),
    ("0xDEADBEEF", "0xDEADBEEF"),
    ("0x12345678", "0x12345678"),
    ("-0x12345678", "0xEDCBA988"),
    ("305419896", "0x12345678"),
    ("-305419896", "0xEDCBA988"),
    ("-725560128", "0xD4C0D4C0"),
)


class StoreSwitchConditionFormattingTests(unittest.TestCase):
    def test_formats_first_argument_for_both_store_functions(self) -> None:
        for function in ("STORE_TEMP", "STORE_PERM"):
            for source_value, expected in _STORE_VALUE_CASES:
                with self.subTest(function=function, value=source_value):
                    code = f"{function}({source_value}, 0x00)"
                    self.assertEqual(
                        _make_switch(code),
                        _expected(f"{function}({expected}, 0x00)"),
                    )

    def test_formats_store_generated_from_single_assignment(self) -> None:
        for storage, function in (
            ("TEMP", "STORE_TEMP"),
            ("PERM", "STORE_PERM"),
        ):
            for source_value, expected in _STORE_VALUE_CASES:
                with self.subTest(storage=storage, value=source_value):
                    code = f"{storage}[0x100] = {source_value}"
                    self.assertEqual(
                        _make_switch(code),
                        _expected(f"{function}({expected}, 0x100)"),
                    )

    def test_reproduces_reported_switch_conditions(self) -> None:
        cases = (
            ("TEMP[0x100] = 56325", "STORE_TEMP(0xDC05, 0x100)"),
            ("TEMP[0x00] = -725101369", "STORE_TEMP(0xD4C7D4C7, 0x00)"),
            ("PERM[0x00] = 42", "STORE_PERM(42 /* 0x2A */, 0x00)"),
            ("PERM[0x100] = -88", "STORE_PERM(-88 /* 0xFFFFFFA8 */, 0x100)"),
        )
        for code, expected_condition in cases:
            with self.subTest(code=code):
                self.assertEqual(_make_switch(code), _expected(expected_condition))

    def test_reproduces_reported_cases_through_converter(self) -> None:
        source = (
            "ref_111_2 = Switch(feature=FEAT_INDUSTRIES, ref_id=111, "
            "related_scope=False, code='TEMP[0x100] = 56325', "
            "ranges={0: 1}, default=1)\n"
            "ref_125_1 = Switch(feature=FEAT_INDUSTRIES, ref_id=125, "
            "related_scope=False, code='TEMP[0x00] = -725101369', "
            "ranges={0: 1}, default=1)\n"
            "ref_111_3 = Switch(feature=FEAT_INDUSTRIES, ref_id=111, "
            "related_scope=False, "
            "code='TEMP[0x100] = 56324\\n"
            "var(0x7c, param=(0), shift=3, and=0x1f)', "
            "ranges={0: 1}, default=1)\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / "input.py"
            output_path = Path(tmp) / "output.nml"
            input_path.write_text(source, encoding="utf-8")
            convert(str(input_path), str(output_path))
            output = output_path.read_text(encoding="utf-8")
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, ref_111_2, STORE_TEMP(0xDC05, 0x100))",
            output,
        )
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, ref_125_1, STORE_TEMP(0xD4C7D4C7, 0x00))",
            output,
        )
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, ref_111_3, "
            "[STORE_TEMP(0xDC04, 0x100), "
            "getbits(LOAD_PERM(0x00), 3, 5)])",
            output,
        )

    def test_preserves_assignment_address(self) -> None:
        cases = (
            ("TEMP", "42", "0x00A", "STORE_TEMP", "42 /* 0x2A */", "0x00A"),
            ("PERM", "-88", "0", "STORE_PERM", "-88 /* 0xFFFFFFA8 */", "0x00"),
            (
                "TEMP",
                "-10",
                "0x100",
                "STORE_TEMP",
                "-10 /* 0xFFFFFFF6 */",
                "0x100",
            ),
            ("PERM", "9", "0x00", "STORE_PERM", "9", "0x00"),
        )
        for (
            storage,
            value,
            address,
            function,
            expected_value,
            expected_address,
        ) in cases:
            with self.subTest(
                storage=storage, value=value, address=address
            ):
                code = f"{storage}[{address}] = {value}"
                self.assertEqual(
                    _make_switch(code),
                    _expected(
                        f"{function}({expected_value}, {expected_address})"
                    ),
                )

    def test_preserves_remaining_arguments(self) -> None:
        cases = (
            ("STORE_TEMP", "100", "0x00A", "100 /* 0x64 */", "0x00A"),
            ("STORE_TEMP", "-88", "0", "-88 /* 0xFFFFFFA8 */", "0x00"),
            ("STORE_PERM", "10", "0x100", "10 /* 0xA */", "0x100"),
            ("STORE_PERM", "-10", "0x00", "-10 /* 0xFFFFFFF6 */", "0x00"),
        )
        for function, value, address, expected_value, expected_address in cases:
            with self.subTest(
                function=function, value=value, address=address
            ):
                code = f"{function}({value}, {address})"
                self.assertEqual(
                    _make_switch(code),
                    _expected(
                        f"{function}({expected_value}, {expected_address})"
                    ),
                )

    def test_formats_stores_in_larger_switch_expressions(self) -> None:
        cases = (
            (
                "STORE_TEMP(100, 0x00) + STORE_TEMP(200, 0x00)",
                "STORE_TEMP(100 /* 0x64 */, 0x00) + "
                "STORE_TEMP(200 /* 0xC8 */, 0x00)",
            ),
            (
                "STORE_PERM(100, 0x00) + STORE_PERM(200, 0x00)",
                "STORE_PERM(100 /* 0x64 */, 0x00) + "
                "STORE_PERM(200 /* 0xC8 */, 0x00)",
            ),
            (
                "getbits(STORE_TEMP(100, 0x00), 0, 8)",
                "getbits(STORE_TEMP(100 /* 0x64 */, 0x00), 0, 8)",
            ),
            (
                "getbits(STORE_PERM(100, 0x00), 0, 8)",
                "getbits(STORE_PERM(100 /* 0x64 */, 0x00), 0, 8)",
            ),
            (
                "STORE_PERM(-88, 0x00) + 1",
                "STORE_PERM(-88 /* 0xFFFFFFA8 */, 0x00) + 1",
            ),
            ("PSTO(42, 255)", "STORE_PERM(42, 0xFF)"),
            (
                "TEMP[0x100] = 56325\n"
                "var(0x7c, param=(0), shift=3, and=0x1f)",
                "[STORE_TEMP(0xDC05, 0x100), "
                "getbits(LOAD_PERM(0x00), 3, 5)]",
            ),
            (
                "PSTO(42, 255)\nTEMP[0x100] = 56324",
                "[STORE_PERM(42, 0xFF), STORE_TEMP(0xDC04, 0x100)]",
            ),
            (
                "TEMP[0x100] = 56324\nPSTO(42, 255)",
                "[STORE_TEMP(0xDC04, 0x100), STORE_PERM(42, 0xFF)]",
            ),
        )
        for code, expected_condition in cases:
            with self.subTest(code=code):
                self.assertEqual(_make_switch(code), _expected(expected_condition))

    def test_formats_stores_anywhere_in_lists_and_nested_calls(self) -> None:
        cases = (
            (
                "[getbits(LOAD_PERM(0x0), 3, 5), STORE_TEMP(100, 0x00)]",
                "[getbits(LOAD_PERM(0x00), 3, 5), "
                "STORE_TEMP(100 /* 0x64 */, 0x00)]",
            ),
            (
                "[STORE_TEMP(100, 0x00), STORE_PERM(200, 0x100), "
                "getbits(LOAD_PERM(0x0), 3, 5)]",
                "[STORE_TEMP(100 /* 0x64 */, 0x00), "
                "STORE_PERM(200 /* 0xC8 */, 0x100), "
                "getbits(LOAD_PERM(0x00), 3, 5)]",
            ),
            (
                "[getbits(LOAD_PERM(0x0), 3, 5), "
                "STORE_TEMP(-0x1000, 0x100)]",
                "[getbits(LOAD_PERM(0x00), 3, 5), "
                "STORE_TEMP(0xFFFFF000, 0x100)]",
            ),
            (
                "[STORE_TEMP(100, 0x00), STORE_TEMP(200, 0x100)]",
                "[STORE_TEMP(100 /* 0x64 */, 0x00), "
                "STORE_TEMP(200 /* 0xC8 */, 0x100)]",
            ),
            (
                "[STORE_TEMP(LOAD_TEMP(0x1), 0x100), "
                "STORE_TEMP(100, 0x00)]",
                "[STORE_TEMP(LOAD_TEMP(0x01), 0x100), "
                "STORE_TEMP(100 /* 0x64 */, 0x00)]",
            ),
            (
                "[getbits(STORE_TEMP(100, 0x00), 0, 8), "
                "STORE_PERM(200, 0x100)]",
                "[getbits(STORE_TEMP(100 /* 0x64 */, 0x00), 0, 8), "
                "STORE_PERM(200 /* 0xC8 */, 0x100)]",
            ),
            (
                "(STORE_TEMP(100, 0x00), STORE_PERM(200, 0x100))",
                "(STORE_TEMP(100 /* 0x64 */, 0x00), "
                "STORE_PERM(200 /* 0xC8 */, 0x100))",
            ),
            (
                "getbits([STORE_TEMP(100, 0x00), STORE_PERM(200, 0x100)], 0, 8)",
                "getbits([STORE_TEMP(100 /* 0x64 */, 0x00), "
                "STORE_PERM(200 /* 0xC8 */, 0x100)], 0, 8)",
            ),
        )
        for code, expected_condition in cases:
            with self.subTest(code=code):
                self.assertEqual(_make_switch(code), _expected(expected_condition))

    def test_formats_multiline_switch_condition_list(self) -> None:
        code = (
            "TEMP[0x100] = 56324\n"
            "var(0x7c, param=(0), shift=3, and=0x1f)"
        )
        self.assertEqual(
            _make_switch(code),
            _expected(
                "[STORE_TEMP(0xDC04, 0x100), "
                "getbits(LOAD_PERM(0x00), 3, 5)]"
            ),
        )

    def test_normalizes_load_addresses_without_stores(self) -> None:
        cases = (
            (
                "getbits(LOAD_PERM(0x0), 3, 5)",
                "getbits(LOAD_PERM(0x00), 3, 5)",
            ),
            (
                "[getbits(LOAD_PERM(0x0), 3, 5), LOAD_PERM(0x100)]",
                "[getbits(LOAD_PERM(0x00), 3, 5), LOAD_PERM(0x100)]",
            ),
        )
        for code, expected_condition in cases:
            with self.subTest(code=code):
                self.assertEqual(
                    _make_switch(code), _expected(expected_condition)
                )

    def test_does_not_format_stores_outside_switch_condition(self) -> None:
        cases = (
            ("STORE_TEMP(100, 0x00)", "STORE_TEMP(100, 0)"),
            ("STORE_PERM(-88, 0x00)", "STORE_PERM(-88, 0)"),
            (
                "getbits(STORE_TEMP(100, 0x00), 0, 8)",
                "getbits(STORE_TEMP(100, 0), 0, 8)",
            ),
        )
        for code, expected_call in cases:
            with self.subTest(code=code):
                output = _make_random_switch(
                    f"rs = RandomSwitch(feature=FEAT_INDUSTRIES, "
                    f"groups=[{code}])"
                )
                self.assertEqual(
                    output,
                    "random_switch(FEAT_INDUSTRIES, SELF, "
                    "random_switch_feat_industries_1) {\n"
                    f"    1: return {expected_call};\n"
                    "}",
                )
                self.assertNotIn("/*", output)


def _convert_source(switches: str) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        input_path = Path(tmp) / "input.py"
        output_path = Path(tmp) / "output.nml"
        input_path.write_text(switches, encoding="utf-8")
        convert(str(input_path), str(output_path))
        return output_path.read_text(encoding="utf-8")


def _convert_switch(code: str) -> str:
    source = (
        "ref_1 = Switch(feature=FEAT_INDUSTRIES, ref_id=1, "
        "related_scope=False, code={!r}, ranges={{0: 1}}, default=1)"
    ).format(code)
    return _convert_source(source)


class ConverterTempPermFormattingTests(unittest.TestCase):
    CASES = (
        ("STORE_TEMP(5, 0)", "STORE_TEMP(5, 0x00)"),
        ("STORE_TEMP(5, 15)", "STORE_TEMP(5, 0x0F)"),
        ("STORE_TEMP(5, 16)", "STORE_TEMP(5, 0x10)"),
        ("STORE_TEMP(5, 255)", "STORE_TEMP(5, 0xFF)"),
        ("STORE_TEMP(5, 256)", "STORE_TEMP(5, 0x100)"),
        ("getbits(LOAD_TEMP(1), 0, 8)", "getbits(LOAD_TEMP(0x01), 0, 8)"),
        ("getbits(LOAD_PERM(1), 0, 8)", "getbits(LOAD_PERM(0x01), 0, 8)"),
        ("var[0x7D, 0, 0xFFFFFFFF, 16]", "LOAD_TEMP(0x10)"),
        (
            "STORE_TEMP(LOAD_TEMP(1), 16)",
            "STORE_TEMP(LOAD_TEMP(0x01), 0x10)",
        ),
    )

    def test_converter_pads_all_temp_perm_indices(self) -> None:
        for code, expected in self.CASES:
            with self.subTest(code=code):
                self.assertIn(expected, _convert_switch(code))