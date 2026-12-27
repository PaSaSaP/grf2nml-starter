import ast
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from grf2nml.cargotable import (
    CargoTable,
    CargoTableError,
    load_cargotable,
    parse_cargotable,
)
from grf2nml.converter import convert
from grf2nml.generator import (
    generate_define,
    generate_industry_production_callback,
)
from grf2nml.generator.expressions import _format_switch_expression
from grf2nml.main import main
from grf2nml.parser import Node

SAMPLES = Path(__file__).parent / "samples"


def make_call(name: str, source: str) -> Node:
    return Node(name, None, ast.parse(source).body[0].value, 1, source)


def make_define(source: str) -> Node:
    return make_call("Define", source)


def make_callback(source: str) -> Node:
    return make_call("IndustryProductionCallback", source)


TABLE_SOURCE = '''
cargotable {
    "0000",
    "CERE",
    "FOOD",
    "PASS",
    "TREE",
    "FOREST",
    "METAL",
    "STONE",
    "PAPER",
    "LIQUIDS",
    "WATERRES",
    "OVENFOOD",
    "MOTIVIES",
}
'''

TABLE = parse_cargotable(TABLE_SOURCE)


class CargotableParsingTests(unittest.TestCase):
    def test_parses_example_mapping(self) -> None:
        table = parse_cargotable(
            'cargotable {\n'
            '    "0000",\n'
            '    "CERE",\n'
            '    "FOOD",\n'
            '    "PASS"\n'
            '}\n'
        )
        self.assertEqual(
            table.labels,
            {0: "0000", 1: "CERE", 2: "FOOD", 3: "PASS"},
        )

    def test_handles_whitespace_comments_and_trailing_comma(self) -> None:
        source = '''
// leading comment
cargotable /* block comment */ {
    "A", // trailing comma
    "B",

    "C",
}
'''
        self.assertEqual(parse_cargotable(source).labels, {0: "A", 1: "B", 2: "C"})

    def test_supports_arbitrary_number_of_entries(self) -> None:
        labels = [f"C{index:04d}" for index in range(100)]
        source = "cargotable {\n" + ",\n".join(
            f'"{label}"' for label in labels
        ) + "\n}"
        self.assertEqual(parse_cargotable(source).labels, dict(enumerate(labels)))

    def test_loads_file_with_bom_and_crlf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "table.txt"
            path.write_text(
                "\ufeffcargotable {\r\n    \"A\",\r\n    \"B\"\r\n}\r\n",
                encoding="utf-8",
            )
            self.assertEqual(load_cargotable(path).labels, {0: "A", 1: "B"})

    def test_missing_closing_brace(self) -> None:
        with self.assertRaises(CargoTableError) as context:
            parse_cargotable('cargotable {\n    "A",\n    "B"\n')
        self.assertIn("missing closing", str(context.exception))

    def test_invalid_unquoted_entry(self) -> None:
        with self.assertRaises(CargoTableError):
            parse_cargotable('cargotable { A, "B" }')

    def test_invalid_missing_comma(self) -> None:
        with self.assertRaises(CargoTableError):
            parse_cargotable('cargotable { "A" "B" }')

    def test_invalid_escape_sequence(self) -> None:
        with self.assertRaises(CargoTableError):
            parse_cargotable('cargotable { "\\q" }')

    def test_unexpected_content_after_definition(self) -> None:
        with self.assertRaises(CargoTableError):
            parse_cargotable('cargotable { "A" } extra')

    def test_missing_keyword(self) -> None:
        with self.assertRaises(CargoTableError):
            parse_cargotable('{ "A" }')

    def test_empty_table_is_allowed(self) -> None:
        self.assertEqual(parse_cargotable("cargotable { }").labels, {})


class AcceptedCargoReplacementTests(unittest.TestCase):
    def test_replaces_cargo_index_in_accepted_cargos_property(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=15, props={"
            "'accepted_cargos': [[2, 8]], "
            "'cb25_triggers': 0x11, 'cb_flags': 1})"
        )

        output = generate_define(node, cargo_labels=TABLE)

        self.assertIn("accepted_cargos: [[FOOD, 8]];", output)

    def test_does_not_replace_amount_values(self) -> None:
        # Pierwszy element pary to identyfikator cargo, drugi to liczba
        # pozycji akceptacji. Wartość 2 bywa też indeksem cargo, ale nie
        # może zostać podmieniona.
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=15, props={"
            "'accepted_cargos': [[1, 2]], "
            "'cb25_triggers': 0x11, 'cb_flags': 1})"
        )

        output = generate_define(node, cargo_labels=TABLE)

        self.assertIn("accepted_cargos: [[CERE, 2]];", output)

    def test_replaces_cargo_index_in_tile_acceptance_packed(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=14, props={"
            "'tile_acceptance_1': 0x0801, "
            "'tile_acceptance_2': 0x0402, "
            "'tile_acceptance_3': 0, "
            "'cb25_triggers': 0x11, 'cb_flags': 1})"
        )

        output = generate_define(node, cargo_labels=TABLE)

        self.assertIn("accepted_cargos: [[CERE, 8], [FOOD, 4]];", output)

    def test_replaces_cargo_indices_in_tile_acceptance_list(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=16, props={"
            "'tile_acceptance_list': (1, 8, 2, 4), "
            "'cb25_triggers': 3, 'cb_flags': 0x50})"
        )

        output = generate_define(node, cargo_labels=TABLE)

        self.assertIn("accepted_cargos: [[CERE, 8], [FOOD, 4]];", output)

    def test_keeps_existing_string_labels(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=15, props={"
            "'accepted_cargos': [['FOOD', 8]], "
            "'cb25_triggers': 0x11, 'cb_flags': 1})"
        )

        output = generate_define(node, cargo_labels=TABLE)

        self.assertIn("accepted_cargos: [[FOOD, 8]];", output)

    def test_accepts_hexadecimal_cargo_indices(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=15, props={"
            "'accepted_cargos': [[0x06, 8]], "
            "'cb25_triggers': 0x11, 'cb_flags': 1})"
        )

        output = generate_define(node, cargo_labels=TABLE)

        self.assertIn("accepted_cargos: [[METAL, 8]];", output)

        list_node = make_define(
            "Define(feature='INDUSTRY_TILE', id=16, props={"
            "'tile_acceptance_list': (0x01, 8, 0x02, 4), "
            "'cb25_triggers': 3, 'cb_flags': 0x50})"
        )
        list_output = generate_define(list_node, cargo_labels=TABLE)
        self.assertIn("accepted_cargos: [[CERE, 8], [FOOD, 4]];", list_output)

    def test_missing_index_keeps_placeholder_and_warns(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=17, props={"
            "'accepted_cargos': [[99, 8]], "
            "'cb25_triggers': 0x11, 'cb_flags': 1})"
        )

        output = generate_define(node, cargo_labels=TABLE)

        self.assertIn("accepted_cargos: [[CARGO_0x63, 8]];", output)
        self.assertIn("WARNING: cargo index/indices 0x63", output)

    def test_missing_index_in_packed_tile_acceptance_keeps_number(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=17, props={"
            "'tile_acceptance_1': 0x0863, "
            "'tile_acceptance_2': 0, "
            "'tile_acceptance_3': 0, "
            "'cb25_triggers': 0x11, 'cb_flags': 1})"
        )

        output = generate_define(node, cargo_labels=TABLE)

        self.assertIn("accepted_cargos: [[99, 8]];", output)
        self.assertIn("WARNING: cargo index/indices 0x63", output)
        self.assertIn("kept numeric value(s)", output)


class IndustryCargoTypesTests(unittest.TestCase):
    def test_replaces_produce_and_accept_cargo_with_quoted_labels(self) -> None:
        node = make_define(
            "Define(feature=INDUSTRY, id=30, props={"
            "'production_cargo': 3076, "
            "'acceptance_cargo': 4294967052, "
            "'production_multipliers': (8, 4), "
            "'input_mult1': 0x01000100})"
        )

        output = generate_define(node, cargo_labels=TABLE)

        self.assertIn('produce_cargo("TREE", 8)', output)
        self.assertIn('produce_cargo("MOTIVIES", 4)', output)
        self.assertIn(
            'accept_cargo("MOTIVIES", '
            'produce_cargo("TREE", 1), '
            'produce_cargo("MOTIVIES", 1))',
            output,
        )

    def test_replaces_input_only_accept_cargo(self) -> None:
        node = make_define(
            "Define(feature=INDUSTRY, id=31, props={"
            "'production_cargo': 0x0004000C, "
            "'acceptance_cargo': 0x0004000C, "
            "'production_multipliers': (0, 0), "
            "'input_mult1': 0})"
        )

        output = generate_define(node, cargo_labels=TABLE)

        self.assertIn('accept_cargo("TREE")', output)
        self.assertIn('accept_cargo("MOTIVIES")', output)

    def test_missing_index_keeps_placeholder_and_warns(self) -> None:
        node = make_define(
            "Define(feature=INDUSTRY, id=32, props={"
            "'production_cargo': 0x6304, "
            "'acceptance_cargo': 0xFFFF6304, "
            "'production_multipliers': (0, 0), "
            "'input_mult1': 0})"
        )

        output = generate_define(node, cargo_labels=TABLE)

        self.assertIn('produce_cargo("TREE", 0)', output)
        self.assertIn("produce_cargo(CARGO_0x63, 0)", output)
        self.assertIn("WARNING: cargo index/indices 0x63", output)


class ProductionCallbackTests(unittest.TestCase):
    def test_version_two_replaces_cargo_ids_with_unquoted_labels(self) -> None:
        node = make_callback(
            "IndustryProductionCallback("
            "version=2, inputs=[(3, 0), (4, 1)], "
            "outputs=[(6, 2)], do_again=5)"
        )

        output = generate_industry_production_callback(node, cargo_labels=TABLE)

        self.assertIn("PASS: LOAD_TEMP(0x00);", output)
        self.assertIn("TREE: LOAD_TEMP(0x01);", output)
        self.assertIn("METAL: LOAD_TEMP(0x02);", output)
        self.assertNotIn("CARGO_0x", output)

    def test_version_two_missing_index_keeps_placeholder_and_warns(self) -> None:
        node = make_callback(
            "IndustryProductionCallback("
            "version=2, inputs=[(99, 0)], outputs=[(6, 1)], do_again=0)"
        )

        output = generate_industry_production_callback(node, cargo_labels=TABLE)

        self.assertIn("CARGO_0x63: LOAD_TEMP(0x00);", output)
        self.assertIn("METAL: LOAD_TEMP(0x01);", output)
        self.assertIn("WARNING: cargo index/indices 0x63", output)


class ExpressionCargoTests(unittest.TestCase):
    def test_replaces_industry_cargotype_with_quoted_label(self) -> None:
        formatted, todo = _format_switch_expression(
            "production_rate(1)",
            "FEAT_INDUSTRIES",
            cargo_labels=TABLE,
        )

        self.assertEqual(formatted, 'production_rate("CERE")')
        self.assertIsNone(todo)

    def test_replaces_cargo_accepted_nearby_with_quoted_label(self) -> None:
        formatted, todo = _format_switch_expression(
            "cargo_accepted_nearby_ever(1, -1, 2)",
            "FEAT_HOUSES",
            cargo_labels=TABLE,
        )

        self.assertEqual(formatted, 'cargo_accepted_nearby_ever("CERE", -1, 2)')
        self.assertIsNone(todo)

    def test_replaces_var_parameter_with_quoted_label(self) -> None:
        formatted, todo = _format_switch_expression(
            "var(0x71, param=(1))",
            "FEAT_INDUSTRIES",
            cargo_labels=TABLE,
        )

        self.assertEqual(formatted, 'transported_last_month_pct("CERE")')
        self.assertIsNone(todo)

    def test_quotes_non_identifier_labels(self) -> None:
        formatted, _ = _format_switch_expression(
            "production_rate(0)",
            "FEAT_INDUSTRIES",
            cargo_labels=TABLE,
        )

        self.assertEqual(formatted, 'production_rate("0000")')

    def test_missing_expression_index_keeps_placeholder(self) -> None:
        formatted, todo = _format_switch_expression(
            "production_rate(99)",
            "FEAT_INDUSTRIES",
            cargo_labels=TABLE,
        )

        self.assertEqual(formatted, "production_rate(CARGO_0x63)")
        self.assertIsNone(todo)

    def test_without_table_keeps_placeholder(self) -> None:
        formatted, todo = _format_switch_expression(
            "production_rate(1)",
            "FEAT_INDUSTRIES",
        )

        self.assertEqual(formatted, "production_rate(CARGO_0x01)")
        self.assertIsNone(todo)

    def test_switch_with_ranges_resolves_var_0x71_without_table(self) -> None:
        formatted, todo = _format_switch_expression(
            "var(0x71, param=(1))",
            "FEAT_INDUSTRIES",
            switch_ranges=[(0, 0), (1, 1)],
            default_range_exists=True,
        )

        self.assertEqual(formatted, "transported_last_month_pct(CARGO_0x01)")
        self.assertIsNone(todo)

    def test_switch_with_ranges_replaces_var_0x71_with_label(self) -> None:
        formatted, todo = _format_switch_expression(
            "var(0x71, param=(1))",
            "FEAT_INDUSTRIES",
            switch_ranges=[(0, 0), (1, 1)],
            default_range_exists=True,
            cargo_labels=TABLE,
        )

        self.assertEqual(formatted, 'transported_last_month_pct("CERE")')
        self.assertIsNone(todo)

    def test_normalizes_bracket_var_with_table(self) -> None:
        formatted, todo = _format_switch_expression(
            "var[0x71, 0, 0xFFFFFFFF, 1]",
            "FEAT_INDUSTRIES",
            switch_ranges=[(0, 0), (1, 1)],
            default_range_exists=True,
            cargo_labels=TABLE,
        )

        self.assertEqual(formatted, 'transported_last_month_pct("CERE")')
        self.assertIsNone(todo)


class CompatibilityAndCliTests(unittest.TestCase):
    def test_without_cargotable_matches_baseline_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out.nml"
            convert(str(SAMPLES / "minimal_input.py"), str(output))
            expected = (
                SAMPLES / "minimal_no_cargotable_expected.nml"
            ).read_text(encoding="utf-8")
            self.assertEqual(output.read_text(encoding="utf-8"), expected)

    def test_with_cargotable_replaces_cargo_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out.nml"
            convert(
                str(SAMPLES / "minimal_input.py"),
                str(output),
                cargotable=str(SAMPLES / "cargotable_table.txt"),
            )
            text = output.read_text(encoding="utf-8")
            self.assertIn("accepted_cargos: [[METAL, 2]];", text)
            self.assertNotIn("CARGO_0x06", text)

    def test_convert_accepts_cargo_table_alias(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out.nml"
            convert(
                str(SAMPLES / "minimal_input.py"),
                str(output),
                cargo_table=str(SAMPLES / "cargotable_table.txt"),
            )
            text = output.read_text(encoding="utf-8")
            self.assertIn("accepted_cargos: [[METAL, 2]];", text)
            self.assertNotIn("CARGO_0x06", text)

    def test_cli_with_cargotable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out.nml"
            argv = [
                "grf2nml",
                str(SAMPLES / "cargotable_input.py"),
                "-o",
                str(output),
                "--cargotable",
                str(SAMPLES / "cargotable_table.txt"),
            ]
            with mock.patch.object(sys, "argv", argv):
                main()
            text = output.read_text(encoding="utf-8")
            self.assertIn("accepted_cargos: [[CERE, 8], [FOOD, 4]];", text)
            self.assertIn('produce_cargo("TREE", 8)', text)
            self.assertIn("PASS: LOAD_TEMP(0x00);", text)
            self.assertIn("METAL: LOAD_TEMP(0x01);", text)

    def test_cli_without_cargotable_matches_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out.nml"
            argv = [
                "grf2nml",
                str(SAMPLES / "minimal_input.py"),
                "-o",
                str(output),
            ]
            with mock.patch.object(sys, "argv", argv):
                main()
            expected = (
                SAMPLES / "minimal_no_cargotable_expected.nml"
            ).read_text(encoding="utf-8")
            self.assertEqual(output.read_text(encoding="utf-8"), expected)

    def test_cli_invalid_cargotable_exits_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out.nml"
            argv = [
                "grf2nml",
                str(SAMPLES / "minimal_input.py"),
                "-o",
                str(output),
                "--cargotable",
                str(SAMPLES / "bad_cargotable.txt"),
            ]
            with mock.patch.object(sys, "argv", argv):
                with self.assertRaises(SystemExit) as context:
                    main()
            self.assertNotEqual(context.exception.code, 0)
            self.assertFalse(output.exists())

    def test_cli_missing_cargotable_exits_nonzero_without_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out.nml"
            argv = [
                "grf2nml",
                str(SAMPLES / "minimal_input.py"),
                "-o",
                str(output),
                "--cargotable",
                str(Path(tmp) / "missing.txt"),
            ]
            with mock.patch.object(sys, "argv", argv):
                with self.assertRaises(SystemExit) as context:
                    main()
            self.assertNotEqual(context.exception.code, 0)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()