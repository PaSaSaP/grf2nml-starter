import ast
import unittest

from grf2nml.generator import generate_define
from grf2nml.parser import Node


def make_define(source: str) -> Node:
    call = ast.parse(source).body[0].value
    return Node("Define", None, call, 1, source)


class GenerateIndustryTileDefineTests(unittest.TestCase):
    def test_parses_symbolic_properties_and_keeps_todo_in_place(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=12, props={"
            "'land_shape_flags': LSF_CANNOT_LOWER_NW_EDGE | "
            "LSF_CANNOT_LOWER_NE_EDGE, 'unmapped_prop': 7, "
            "'substitute_type': 3})"
        )

        self.assertEqual(
            generate_define(node),
            "\n".join(
                [
                    "item(FEAT_INDUSTRYTILES, industry_tile_12, 12) {",
                    "    property {",
                    "        substitute: 3;",
                    "        land_shape_flags: LSF_CANNOT_LOWER_NW_EDGE | "
                    "LSF_CANNOT_LOWER_NE_EDGE;",
                    "        // TODO: Unsupported property 'unmapped_prop': 7",
                    "    }",
                    "}",
                ]
            ),
        )

    def test_converts_numeric_land_shape_flags_to_named_constants(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=13, props={"
            "'land_shape_flags': 16 | 2, 'substitute_type': 2})"
        )

        output = generate_define(node)

        self.assertIn("substitute: 2;", output)
        self.assertIn(
            "land_shape_flags: LSF_CANNOT_LOWER_NE_EDGE | "
            "LSF_ONLY_ON_FLAT_LAND;",
            output,
        )
        self.assertLess(output.index("substitute:"), output.index("land_shape_flags:"))


if __name__ == "__main__":
    unittest.main()
