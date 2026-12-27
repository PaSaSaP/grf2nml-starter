import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.parser import Node, parse_file

from grf2nml.generator import (
    generate_switch,
    generate_node,
    _format_switch_expression,
)


def make_define(source: str) -> Node:
    call = ast.parse(source).body[0].value
    return Node("Define", None, call, 1, source)

def make_node(source: str, line: int = 1) -> Node:
    statement = ast.parse(source).body[0]
    if isinstance(statement, ast.Assign):
        name = statement.targets[0].id
        call = statement.value
    else:
        name = None
        call = statement.value
    return Node(call.func.id, name, call, line, source)

class GenerateIndustryTileDefineTests(unittest.TestCase):

    def test_maps_cmpu_and_decompiler_pseudo_operators(self) -> None:
        examples = {
            "cmpu(incoming_cargo_waiting(\"FISH\"), var[0x7C, 0, 0xFFFF, 4])":
                "(incoming_cargo_waiting(\"FISH\") < getbits(LOAD_PERM(0x04), 0, 16))",
            "minu(4, 5)": "min(4, 5)",
            "maxs(4, 5)": "max(4, 5)",
            "divu(10, 3)": "(10 / 3)",
            "modu(10, 3)": "(10 % 3)",
            "rotu(0x1234, 4)": "((0x1234 >> 4) | (0x1234 << (32 - (4))))",
            "hasbit(TEMP[0], 3)": "hasbit(LOAD_TEMP(0x00), 3)",
            "nhasbit(TEMP[0], 3)": "!hasbit(LOAD_TEMP(0x00), 3)",
        }

        for expression, expected in examples.items():
            source = (
                "Switch(feature=INDUSTRY, ref_id=112, related_scope=False, "
                f"code='{expression}', ranges={{}}, default=Ref(1))"
            )
            call = ast.parse(source).body[0].value
            node = Node("Switch", "pseudo_operator_test", call, 1, source)

            output = generate_switch(node)

            self.assertIn(expected, output)
            self.assertNotIn("cmpu(", output)
            if expression.startswith("minu") or expression.startswith("maxs"):
                self.assertNotIn("minu(", output)
                self.assertNotIn("maxs(", output)


class CargoVariableSwitchTests(unittest.TestCase):
    """CARGO_INPUT_N/CARGO_OUTPUT_N in VaVars switch code map to cargo labels."""

    ACCEPTANCE = [0x0C, 0x04]  # INPUT_1=0x0C, INPUT_2=0x04
    PRODUCTION = [0x04, 0x0C]  # OUTPUT_1=0x04, OUTPUT_2=0x0C
    LABELS = {0x04: "FISH", 0x0C: "PASS"}

    def _format(self, code, **kwargs):
        params = {
            "acceptance_cargo_ids": self.ACCEPTANCE,
            "production_cargo_ids": self.PRODUCTION,
            "cargo_labels": self.LABELS,
        }
        params.update(kwargs)
        return _format_switch_expression(code, "FEAT_INDUSTRIES", **params)

    def _switch_node(self, code, feature="FEAT_INDUSTRIES"):
        source = (
            f"Switch(feature={feature}, ref_id=112, related_scope=False, "
            f"code='{code}', ranges={{}}, default=Ref(1))"
        )
        return make_node(source)

    def test_maps_input_and_output_tokens_to_labels(self):
        code = (
            "waiting_cargo_1 + waiting_cargo_2 "
            "+ produced_this_month_1 + production_rate_2"
        )
        formatted, todo = self._format(code)
        self.assertIsNone(todo)
        self.assertEqual(
            formatted,
            "incoming_cargo_waiting(\"PASS\") + incoming_cargo_waiting(\"FISH\") "
            "+ this_month_production(\"FISH\") + production_rate(\"PASS\")",
        )

    def test_maps_transportation_pct_label_quoted(self):
        # cargo labels passed as function arguments must be quoted strings
        formatted, todo = self._format("transported_last_month_pct_1")
        self.assertIsNone(todo)
        self.assertEqual(
            formatted,
            'transported_last_month_pct("FISH")',
        )

    def test_maps_multiple_occurrences(self):
        formatted, _ = self._format(
            "waiting_cargo_1 + waiting_cargo_1 + production_rate_1"
        )
        self.assertEqual(
            formatted,
            "incoming_cargo_waiting(\"PASS\") + incoming_cargo_waiting(\"PASS\") "
            "+ production_rate(\"FISH\")",
        )

    def test_preserves_placeholders_without_ids(self):
        formatted, _ = _format_switch_expression(
            "waiting_cargo_1 + production_rate_2",
            "FEAT_INDUSTRIES",
            cargo_labels=self.LABELS,
        )
        self.assertEqual(
            formatted,
            "incoming_cargo_waiting(CARGO_INPUT_1) "
            "+ production_rate(CARGO_OUTPUT_2)",
        )

    def test_preserves_out_of_range_positions(self):
        formatted, _ = _format_switch_expression(
            "waiting_cargo_3 + production_rate_2",
            "FEAT_INDUSTRIES",
            acceptance_cargo_ids=[0x0C, 0x04],  # INPUT_3 out of range (len 2)
            production_cargo_ids=[0x04],  # OUTPUT_2 out of range (len 1)
            cargo_labels=self.LABELS,
        )
        self.assertIn("incoming_cargo_waiting(CARGO_INPUT_3)", formatted)
        self.assertIn("production_rate(CARGO_OUTPUT_2)", formatted)

    def test_preserves_unlabeled_cargo(self):
        labels = {0x0C: "PASS"}  # 0x04 has no label
        formatted, _ = _format_switch_expression(
            "waiting_cargo_2",
            "FEAT_INDUSTRIES",
            acceptance_cargo_ids=self.ACCEPTANCE,
            production_cargo_ids=self.PRODUCTION,
            cargo_labels=labels,
        )
        self.assertIn("incoming_cargo_waiting(CARGO_INPUT_2)", formatted)

    def test_preserves_other_variables(self):
        formatted, _ = self._format("LOAD_TEMP(0x0) + waiting_cargo_1")
        self.assertIn("LOAD_TEMP(0x00)", formatted)
        self.assertIn("incoming_cargo_waiting(\"PASS\")", formatted)

    def test_generate_switch_maps_single_industry_tokens(self):
        node = self._switch_node("waiting_cargo_1 + production_rate_2")
        output = generate_switch(
            node,
            cargo_labels=self.LABELS,
            acceptance_cargo_ids=self.ACCEPTANCE,
            production_cargo_ids=self.PRODUCTION,
        )
        self.assertIn("incoming_cargo_waiting(\"PASS\")", output)
        self.assertIn("production_rate(\"PASS\")", output)
        self.assertNotIn("CARGO_INPUT_1", output)

    def test_generate_switch_keeps_tokens_for_non_industry(self):
        node = self._switch_node("waiting_cargo_1", feature="FEAT_COUNTRIES")
        output = generate_switch(
            node,
            cargo_labels=self.LABELS,
            acceptance_cargo_ids=self.ACCEPTANCE,
            production_cargo_ids=self.PRODUCTION,
        )
        self.assertIn("incoming_cargo_waiting(CARGO_INPUT_1)", output)

    def test_generate_node_single_industry_maps(self):
        node = self._switch_node("waiting_cargo_1 + production_rate_2")
        industry_cargos = {
            29: {
                "acceptance_cargo_ids": self.ACCEPTANCE,
                "production_cargo_ids": self.PRODUCTION,
            }
        }
        output = generate_node(
            node,
            [node],
            cargo_labels=self.LABELS,
            industry_cargos=industry_cargos,
        )
        self.assertIn("incoming_cargo_waiting(\"PASS\")", output)
        self.assertNotIn("CARGO_INPUT_1", output)

    def test_generate_node_multi_industry_keeps_tokens(self):
        node = self._switch_node("waiting_cargo_1")
        industry_cargos = {
            29: {
                "acceptance_cargo_ids": self.ACCEPTANCE,
                "production_cargo_ids": self.PRODUCTION,
            },
            30: {
                "acceptance_cargo_ids": [0x01],
                "production_cargo_ids": [0x02],
            },
        }
        output = generate_node(
            node,
            [node],
            cargo_labels=self.LABELS,
            industry_cargos=industry_cargos,
        )
        self.assertIn("incoming_cargo_waiting(CARGO_INPUT_1)", output)
