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
            "'land_shape_flags': 16 | 2 | 0x40, 'substitute_type': 2})"
        )

        output = generate_define(node)

        self.assertIn("substitute: 2;", output)
        self.assertIn(
            "land_shape_flags: LSF_CANNOT_LOWER_NE_EDGE | "
            "LSF_ONLY_ON_FLAT_LAND | 0x40;",
            output,
        )
        self.assertIn("TODO: Unmapped land_shape_flags bits: 0x40", output)
        self.assertLess(output.index("substitute:"), output.index("land_shape_flags:"))

    def test_maps_cargos_animation_and_modern_flags(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=14, props={"
            "'tile_acceptance_1': 0x0801, "
            "'tile_acceptance_2': 0x0402, "
            "'tile_acceptance_3': UNKNOWN_CARGO, "
            "'anim_info': 0x0102, "
            "'flags': 3, "
            "'cb25_triggers': 0x11, "
            "'cb_flags': 1})"
        )

        output = generate_define(node)

        self.assertIn("accepted_cargos: [[1, 8], [2, 4]];", output)
        self.assertIn(
            "TODO: Cannot decode tile_acceptance_3 as cargo acceptance",
            output,
        )
        self.assertIn(
            "animation_info: [ANIMATION_LOOPING, 3];",
            output,
        )
        self.assertIn(
            "special_flags: INDTILE_FLAG_RANDOM_ANIMATION | "
            "INDTILE_FLAG_ACCEPT_ALL;",
            output,
        )
        self.assertIn("animation_triggers: 0x11;", output)
        self.assertIn("TODO: Unmapped cb25_triggers bits: 0x11", output)
        self.assertIn("TODO: Legacy callback flags", output)
        self.assertNotIn("callback_flags:", output)

    def test_keeps_256_frame_animation_and_warns(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=15, props={'anim_info': 511})"
        )

        output = generate_define(node)

        self.assertIn("animation_info: [ANIMATION_LOOPING, 256];", output)
        self.assertIn(
            "WARNING: 256 animation frames may cause problems",
            output,
        )


if __name__ == "__main__":
    unittest.main()
