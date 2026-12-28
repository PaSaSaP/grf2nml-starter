import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert


def convert_source(source: str) -> str:
    with TemporaryDirectory() as tmp:
        input_path = Path(tmp) / "input.py"
        output_path = Path(tmp) / "out.nml"
        input_path.write_text(source, encoding="utf-8")
        convert(str(input_path), str(output_path))
        return output_path.read_text(encoding="utf-8")


def block(output: str, start_marker: str) -> str:
    start = output.index(start_marker)
    end = output.index("\n}", start) + 2
    return output[start:end]


class RandomSwitchCallbackValueTests(unittest.TestCase):
    def test_random_switch_in_colour_callback_emits_palette_constants(self) -> None:
        source = (
            "cb_colour_rswitch_obj_ref_7_8 = RandomSwitch(\n"
            "    feature=HOUSE,\n"
            "    scope='self',\n"
            "    groups=[CB(788), CB(782), CB(775), CB(789)]\n"
            ")\n"
            "leaf = Switch(feature=HOUSE, ref_id=20, related_scope=False, "
            "code='colour', ranges={0x1: cb_colour_rswitch_obj_ref_7_8}, default=CB(0))\n"
            "disp = Switch(feature=HOUSE, ref_id=22, related_scope=False, "
            "code='current_callback', ranges={0x1E: leaf}, default=CB(0))\n"
            "Action3(feature=HOUSE, ids=[1], default=disp)\n"
        )
        output = convert_source(source)
        random_block = block(output, "random_switch(FEAT_HOUSES, SELF,")
        self.assertIn("return PALETTE_CC_BROWN;", random_block)
        self.assertIn("return PALETTE_CC_DARK_GREEN;", random_block)
        self.assertIn("return PALETTE_IDENTITY;", random_block)
        self.assertIn("return PALETTE_CC_GREY;", random_block)
        self.assertNotIn("CB(", random_block)

    def test_random_switch_standalone_keeps_plain_numbers(self) -> None:
        source = (
            "cb_colour_rswitch_obj_ref_7_8 = RandomSwitch(\n"
            "    feature=HOUSE,\n"
            "    scope='self',\n"
            "    groups=[CB(788), CB(782), CB(775), CB(789)]\n"
            ")"
        )
        output = convert_source(source)
        random_block = block(
            output,
            "random_switch(FEAT_HOUSES, SELF, cb_colour_rswitch_obj_ref_7_8) {",
        )
        self.assertEqual(
            random_block,
            "random_switch(FEAT_HOUSES, SELF, cb_colour_rswitch_obj_ref_7_8) {\n"
            "    1: return 788;\n"
            "    1: return 782;\n"
            "    1: return 775;\n"
            "    1: return 789;\n"
            "}",
        )
        self.assertNotIn("CB(", random_block)

    def test_random_switch_in_callback_context_emits_named_constants(self) -> None:
        source = (
            "rand = RandomSwitch(feature=INDUSTRY, ref_id=23, "
            "groups=[CB(0x400), CB(0x12)])\n"
            "loc = Switch(feature=INDUSTRY, ref_id=21, related_scope=False, "
            "code='build_type', ranges={1: rand}, default=CB(0))\n"
            "disp = Switch(feature=INDUSTRY, ref_id=22, related_scope=False, "
            "code='current_callback', ranges={0x28: loc}, default=CB(0))\n"
            "Action3(feature=INDUSTRY, ids=[1], default=disp)"
        )
        output = convert_source(source)
        random_block = block(
            output,
            "random_switch(FEAT_INDUSTRIES, SELF, cb_location_check_rswitch_ind_rand) {",
        )
        self.assertEqual(
            random_block,
            "random_switch(FEAT_INDUSTRIES, SELF, cb_location_check_rswitch_ind_rand) {\n"
            "    1: return CB_RESULT_LOCATION_ALLOW;\n"
            "    1: return 18;\n"
            "}",
        )

    def test_random_switch_colour_fallback_keeps_unmapped_numeric(self) -> None:
        source = (
            "r = RandomSwitch(feature=HOUSE, scope='self', groups=[CB(788), CB(1234)])\n"
            "leaf = Switch(feature=HOUSE, ref_id=20, related_scope=False, "
            "code='colour', ranges={0x1: r}, default=CB(0))\n"
            "disp = Switch(feature=HOUSE, ref_id=22, related_scope=False, "
            "code='current_callback', ranges={0x1E: leaf}, default=CB(0))\n"
            "Action3(feature=HOUSE, ids=[1], default=disp)\n"
        )
        output = convert_source(source)
        random_block = block(output, "random_switch(FEAT_HOUSES, SELF,")
        self.assertIn("return PALETTE_CC_BROWN;", random_block)
        self.assertIn("return 1234;", random_block)
        self.assertNotIn("CB(", random_block)

    def test_regular_switch_cb_groups_keep_numeric_behavior(self) -> None:
        source = (
            "plain_cb = Switch(\n"
            "    feature=HOUSE,\n"
            "    ref_id=1,\n"
            "    related_scope=False,\n"
            "    code='1',\n"
            "    ranges={1: CB(788), 2: CB(782)},\n"
            "    default=CB(775),\n"
            ")"
        )
        output = convert_source(source)
        self.assertEqual(
            block(output, "switch(FEAT_HOUSES, SELF, plain_cb, 1) {"),
            "switch(FEAT_HOUSES, SELF, plain_cb, 1) {\n"
            "    1: return 788;\n"
            "    2: return 782;\n"
            "    return 775;\n"
            "}",
        )

    def test_regular_switch_callback_context_still_formats_named_constant(self) -> None:
        source = (
            "loc_child = Switch(feature=INDUSTRY, ref_id=20, related_scope=False, "
            "code='game_mode', ranges={0x400: CB(0x400), 0x12: CB(0x12)}, default=CB(0))\n"
            "loc = Switch(feature=INDUSTRY, ref_id=21, related_scope=False, "
            "code='build_type', ranges={1: loc_child}, default=CB(0))\n"
            "disp = Switch(feature=INDUSTRY, ref_id=22, related_scope=False, "
            "code='current_callback', ranges={0x28: loc}, default=CB(0))\n"
            "Action3(feature=INDUSTRY, ids=[1], default=disp)"
        )
        output = convert_source(source)
        self.assertEqual(
            block(
                output,
                "switch(FEAT_INDUSTRIES, SELF, cb_location_check_switch_ind_loc_child, game_mode) {",
            ),
            "switch(FEAT_INDUSTRIES, SELF, cb_location_check_switch_ind_loc_child, game_mode) {\n"
            "    0x400: return CB_RESULT_LOCATION_ALLOW;\n"
            "    0x12: return 18;\n"
            "    return 0;\n"
            "}",
        )


if __name__ == "__main__":
    unittest.main()