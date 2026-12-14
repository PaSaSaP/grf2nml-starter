import ast
import unittest

from grf2nml.generator import (
    generate_define,
    generate_industry_production_callback,
)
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
        self.assertIn(
            "animation_triggers: ANIM_TRIGGER_INDTILE_CONSTRUCTION_STATE "
            "| ANIM_TRIGGER_INDTILE_DISTRIBUTES_CARGO;",
            output,
        )
        self.assertIn("Legacy callback flags are handled", output)
        self.assertNotIn("callback_flags:", output)

    def test_keeps_256_frame_animation_and_warns(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=15, props={'anim_info': 511})"
        )

        output = generate_define(node)

        self.assertIn("animation_info: [ANIMATION_LOOPING, 253];", output)
        self.assertIn(
            "WARNING: animation_info frame count clamped from 256 to 253",
            output,
        )

    def test_combines_industry_cargo_matrix_into_cargo_types(self) -> None:
        node = make_define(
            "Define(feature=INDUSTRY, id=30, props={"
            "'production_cargo': 3076, "
            "'acceptance_cargo': 4294967052, "
            "'production_multipliers': (8, 4), "
            "'input_mult1': 0x01000100})"
        )

        output = generate_define(node)

        self.assertIn("produce_cargo(CARGO_0x04, 8)", output)
        self.assertIn("produce_cargo(CARGO_0x0C, 4)", output)
        self.assertIn(
            "accept_cargo(CARGO_0x0C, "
            "produce_cargo(CARGO_0x04, 1), "
            "produce_cargo(CARGO_0x0C, 1))",
            output,
        )

    def test_maps_industry_tile_modern_list_and_flags(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=16, props={"
            "'tile_acceptance_list': (1, 8, 2, 4), "
            "'cb25_triggers': 3, "
            "'cb_flags': 0x50})"
        )

        output = generate_define(node)

        self.assertIn(
            "accepted_cargos: [[CARGO_0x01, 8], [CARGO_0x02, 4]];",
            output,
        )
        self.assertIn(
            "ANIM_TRIGGER_INDTILE_CONSTRUCTION_STATE",
            output,
        )
        self.assertIn("INDTILE_CBF_SLOPE_IS_SUITABLE", output)
        self.assertIn("INDTILE_CBF_AUTOSLOPE", output)

    def test_maps_industry_define_properties(self) -> None:
        node = make_define(
            "Define(feature=INDUSTRY, id=29, props={"
            "'substitute_type': 5, "
            "'production_flags': 2, "
            "'closure_message': 18482, "
            "'production_increase_message': 18485, "
            "'production_decrease_message': 18489, "
            "'fund_cost': 255, "
            "'production_cargo': 3076, "
            "'acceptance_cargo': 4294967052, "
            "'produciton_multipliers': 0, "
            "'acceptance_multipliers': 0, "
            "'minimal_distributed': 5, "
            "'random_sound': b'49DH', "
            "'conflicting_indtypes': (255, 255, 255), "
            "'mapgen_probability': 4, "
            "'ingame_probability': 3, "
            "'map_colour': 192, "
            "'special_flags': 32772, "
            "'text_id': 18477, "
            "'input_mult1': 0, "
            "'input_mult2': 0, "
            "'input_mult3': 0, "
            "'name': 56437, "
            "'prospecting_chance': 3221225471, "
            "'cb_flags': 252, "
            "'extra_cb_flags': 13, "
            "'station_text': 56438})"
        )

        output = generate_define(node)

        self.assertIn("item(FEAT_INDUSTRIES, industry_29, 29)", output)
        self.assertIn("life_type: IND_LIFE_TYPE_ORGANIC;", output)
        self.assertIn(
            "closure_msg: string(STR_INDUSTRY_29_0x4832);",
            output,
        )
        self.assertIn("fund_cost_multiplier: 255;", output)
        self.assertIn("cargo_types: [", output)
        self.assertIn("produce_cargo(CARGO_0x04, 0)", output)
        self.assertIn("produce_cargo(CARGO_0x0C, 0)", output)
        self.assertIn("accept_cargo(CARGO_0x0C)", output)
        self.assertIn("random_sound_effects: [0x34, 0x39, 0x44, 0x48];", output)
        self.assertIn("conflicting_ind_types: [];", output)
        self.assertIn(
            "spec_flags: IND_FLAG_BUILT_ON_WATER | "
            "IND_FLAG_RANDOM_BITS_IN_PRODUCTION_CALLBACK;",
            output,
        )
        self.assertIn("name: string(STR_INDUSTRY_29_0xDC75);", output)
        self.assertIn("prospect_chance: 0.75;", output)
        self.assertIn("nearby_station_name: string(STR_INDUSTRY_29_0xDC76);", output)
        self.assertIn("Legacy callback flags:", output)
        self.assertIn("IND_CBF_PROD_CB_256_TICKS", output)
        self.assertIn("Legacy extra callback flags:", output)
        self.assertIn("IND_CBF_EXTRA_TEXT_INDUSTRY", output)

    def test_maps_industry_layouts(self) -> None:
        node = make_define(
            "Define(feature=INDUSTRY, id=29, props={'layouts': "
            "[[IndustryLayout.OldTile(xofs=0, yofs=1, id=24), "
            "IndustryLayout.NewTile(xofs=0, yofs=0, id=175), "
            "IndustryLayout.NewTile(xofs=1, yofs=0, id=175)]]})"
        )

        output = generate_define(node)

        self.assertIn("tilelayout industry_layout_29_0 {", output)
        self.assertIn("0, 1: 24;", output)
        self.assertIn("0, 0: industry_tile_175;", output)
        self.assertIn("layouts: [industry_layout_29_0];", output)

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

        self.assertIn(
            "produce(industry_production_callback_1402, [], []);",
            output,
        )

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

        self.assertIn("produce(industry_prod_cb,", output)
        self.assertIn("CARGO_0x01: LOAD_TEMP(3);", output)
        self.assertIn("CARGO_0x02: LOAD_TEMP(4);", output)
        self.assertIn("LOAD_TEMP(5)", output)


if __name__ == "__main__":
    unittest.main()
