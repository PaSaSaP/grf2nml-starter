import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.parser import Node, parse_file

from grf2nml.generator import (
    generate_industry_production_callback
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

    def test_maps_zero_industry_production_callback(self) -> None:
        call = ast.parse(
            "IndustryProductionCallback(version=0, inputs=[0, 0, 0], "
            "outputs=[0, 0], do_again=0)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            None,
            call,
            1402,
            "IndustryProductionCallback(...)",
        )

        output = generate_industry_production_callback(node)

        self.assertIn("CARGO_INPUT_1: 0;", output)
        self.assertIn("CARGO_INPUT_2: 0;", output)
        self.assertIn("CARGO_INPUT_3: 0;", output)
        self.assertIn("CARGO_OUTPUT_1: 0;", output)
        self.assertIn("CARGO_OUTPUT_2: 0;", output)
        self.assertIn("    0)", output)
        self.assertIn("CARGO_OUTPUT_2: 0;],", output)
        self.assertTrue(output.startswith("produce("))
        self.assertNotIn('"CARGO_INPUT_1"', output)
        self.assertNotIn("IndustryProductionCallback version", output)
        self.assertNotIn("TODO", output)

    def test_maps_version_zero_fixed_cargo_with_placeholders(self) -> None:
        call = ast.parse(
            "IndustryProductionCallback(version=0, inputs=[64, 0, 0], "
            "outputs=[0, 0], do_again=2)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            "industry_prod_cb",
            call,
            1405,
            "IndustryProductionCallback(...)",
        )

        output = generate_industry_production_callback(node)

        self.assertIn("CARGO_INPUT_1: 64;", output)
        self.assertIn("CARGO_INPUT_2: 0;", output)
        self.assertIn("CARGO_INPUT_3: 0;", output)
        self.assertIn("CARGO_OUTPUT_1: 0;", output)
        self.assertIn("CARGO_OUTPUT_2: 0;", output)
        self.assertIn("    2)", output)
        self.assertIn("CARGO_OUTPUT_2: 0;],", output)
        self.assertTrue(output.startswith("produce("))
        self.assertNotIn('"CARGO_INPUT_1"', output)
        self.assertNotIn("IndustryProductionCallback version", output)
        self.assertNotIn("TODO", output)

    def test_maps_version_two_industry_production_callback(self) -> None:
        call = ast.parse(
            "IndustryProductionCallback(version=2, "
            "inputs=[(1, 3)], outputs=[(2, 4)], do_again=5)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            "industry_prod_cb",
            call,
            1403,
            "IndustryProductionCallback(...)",
        )

        output = generate_industry_production_callback(node)

        self.assertNotIn("IndustryProductionCallback version", output)
        self.assertIn("produce(industry_prod_cb,", output)
        self.assertIn("CARGO_0x01: LOAD_TEMP(3);", output)
        self.assertIn("CARGO_0x02: LOAD_TEMP(4);", output)
        self.assertIn("LOAD_TEMP(5)", output)

    def test_maps_version_one_industry_production_callback_register_stubs(self) -> None:
        call = ast.parse(
            "IndustryProductionCallback(version=1, "
            "inputs=[0, 1, 2], outputs=[3, 4], do_again=5)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            "industry_prod_cb",
            call,
            1404,
            "IndustryProductionCallback(...)",
        )

        output = generate_industry_production_callback(node)

        self.assertIn(
            "CARGO_INPUT_1: LOAD_TEMP(0x0);",
            output,
        )
        self.assertIn(
            "CARGO_INPUT_2: LOAD_TEMP(0x1);",
            output,
        )
        self.assertIn(
            "CARGO_INPUT_3: LOAD_TEMP(0x2);",
            output,
        )
        self.assertIn(
            "CARGO_OUTPUT_1: LOAD_TEMP(0x3);",
            output,
        )
        self.assertIn(
            "CARGO_OUTPUT_2: LOAD_TEMP(0x4);",
            output,
        )
        self.assertIn("LOAD_TEMP(0x5))", output)
        self.assertIn("CARGO_OUTPUT_2: LOAD_TEMP(0x4);],", output)
        self.assertTrue(output.startswith("produce("))
        self.assertNotIn(", LOAD_TEMP", output)
        self.assertNotIn('"CARGO_INPUT_1"', output)
        self.assertNotIn("IndustryProductionCallback version", output)
        self.assertNotIn("TODO", output)

    def test_version_zero_and_one_placeholders_are_not_replaced_by_cargo_table(
        self,
    ) -> None:
        v0 = make_node(
            "IndustryProductionCallback(version=0, inputs=[64, 0, 0], "
            "outputs=[0, 0], do_again=2)"
        )
        output0 = generate_industry_production_callback(
            v0, cargo_labels={64: "COAL", 0: "UNKNOWN"}
        )
        self.assertIn("CARGO_INPUT_1: 64;", output0)
        self.assertNotIn("COAL", output0)
        self.assertNotIn("UNKNOWN", output0)

        v1 = make_node(
            "IndustryProductionCallback(version=1, inputs=[0, 1, 2], "
            "outputs=[3, 4], do_again=5)"
        )
        output1 = generate_industry_production_callback(
            v1,
            cargo_labels={
                0: "COAL",
                1: "WOOD",
                2: "IRON",
                3: "GOLD",
                4: "DIAMOND",
            },
        )
        self.assertIn("CARGO_INPUT_1: LOAD_TEMP(0x0);", output1)
        self.assertIn("CARGO_OUTPUT_2: LOAD_TEMP(0x4);", output1)
        self.assertNotIn("COAL", output1)
        self.assertNotIn("WOOD", output1)
        self.assertNotIn("IRON", output1)
        self.assertNotIn("GOLD", output1)
        self.assertNotIn("DIAMOND", output1)
