import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.parser import Node, parse_file

from grf2nml.generator import (
    generate_node,
    generate_switch,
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

class Action2VariableContextTests(unittest.TestCase):

    def test_industry_tile_self_keeps_variable_in_self_scope(self) -> None:
        node = make_node(
            "ref_58_14 = Switch(feature=FEAT_INDUSTRYTILES, ref_id=58, "
            "related_scope=False, "
            "code='current_date - var[0x46, 0, 0xFFFFFFFF]', "
            "ranges={0: CB(0)}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn("switch(FEAT_INDUSTRYTILES, SELF, ref_58_14,", output)
        self.assertIn("current_date - var[0x46, 0, 0xFFFFFFFF]", output)
        self.assertNotIn("build_date", output)

    def test_industry_tile_parent_uses_industry_variable_context(self) -> None:
        node = make_node(
            "ref_58_14 = Switch(feature=FEAT_INDUSTRYTILES, ref_id=58, "
            "related_scope=True, "
            "code='current_date - var[0x46, 0, 0xFFFFFFFF]', "
            "ranges={0: CB(0)}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn(
            "switch(FEAT_INDUSTRYTILES, PARENT, ref_58_14, "
            "current_date - build_date)",
            output,
        )
        self.assertNotIn("var[0x46", output)

    def test_industry_parent_uses_town_context_not_industry_variables(self) -> None:
        node = make_node(
            "ref_1 = Switch(feature=FEAT_INDUSTRIES, ref_id=1, "
            "related_scope=True, "
            "code='var[0x46, 0, 0xFFFFFFFF]', "
            "ranges={0: CB(0)}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn("switch(FEAT_INDUSTRIES, PARENT, ref_1,", output)
        self.assertIn("var[0x46, 0, 0xFFFFFFFF]", output)
        self.assertNotIn("build_date", output)

    def test_other_parent_child_relations_use_parent_variable_context(
        self,
    ) -> None:
        cases = (
            ("FEAT_STATIONS", "var[0x82, 0, 0xFFFF]", "population"),
            ("FEAT_HOUSES", "var[0x82, 0, 0xFFFF]", "population"),
            ("FEAT_INDUSTRIES", "var[0x82, 0, 0xFFFF]", "population"),
            ("FEAT_AIRPORTS", "var[0x82, 0, 0xFFFF]", "population"),
            ("FEAT_OBJECTS", "var[0x82, 0, 0xFFFF]", "population"),
            ("FEAT_ROADSTOPS", "var[0x82, 0, 0xFFFF]", "population"),
            ("FEAT_AIRPORTTILES", "var[0xF0, 0, 0xFF]", "facilities"),
        )
        for feature, code, expected in cases:
            with self.subTest(feature=feature):
                node = make_node(
                    f"ref_1 = Switch(feature={feature}, ref_id=1, "
                    "related_scope=True, "
                    f"code='{code}', ranges={{0: CB(0)}}, default=CB(0))"
                )

                output = generate_switch(node)

                self.assertIn(f"switch({feature}, PARENT, ref_1,", output)
                self.assertIn(expected, output)
                self.assertNotIn("var[0x", output)

    def test_other_parent_child_self_scope_keeps_self_variables(self) -> None:
        cases = (
            ("FEAT_INDUSTRYTILES", "var[0x46, 0, 0xFFFFFFFF]"),
            ("FEAT_STATIONS", "var[0x82, 0, 0xFFFF]"),
            ("FEAT_AIRPORTTILES", "var[0xF0, 0, 0xFF]"),
        )
        for feature, code in cases:
            with self.subTest(feature=feature):
                node = make_node(
                    f"ref_1 = Switch(feature={feature}, ref_id=1, "
                    f"related_scope=False, code='{code}', "
                    "ranges={0: CB(0)}, default=CB(0))"
                )

                output = generate_switch(node)

                self.assertIn(f"switch({feature}, SELF, ref_1,", output)
                self.assertIn(code, output)

    def test_stations_self_resolves_own_variables(self) -> None:
        node = make_node(
            "ref_2 = Switch(feature=FEAT_STATIONS, ref_id=2, "
            "related_scope=False, code='var[0x40, 24, 0xFF]', "
            "ranges={0: CB(0)}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn("switch(FEAT_STATIONS, SELF, ref_2, tile_type)", output)

    def test_generate_node_resolves_industry_tile_parent_variables(self) -> None:
        node = make_node(
            "ref_58_14 = Switch(feature=FEAT_INDUSTRYTILES, ref_id=58, "
            "related_scope=True, "
            "code='current_date - var[0x46, 0, 0xFFFFFFFF]', "
            "ranges={0: CB(0)}, default=CB(0))"
        )

        output = generate_node(node, [node])

        self.assertIn("switch(FEAT_INDUSTRYTILES, PARENT, ref_58_14,", output)
        self.assertIn("current_date - build_date", output)
        self.assertNotIn("var[0x46", output)


class GenerateIndustryTileDefineTests(unittest.TestCase):

    def test_maps_switch_assignments_registers_and_ranges(self) -> None:
        source = (
            "Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
            "code='TEMP[0x05] = TEMP[0x02] = TEMP[0x01] = 0', "
            "ranges={0: Ref(1)}, default=Ref(1))"
        )
        call = ast.parse(source).body[0].value
        node = Node("Switch", "ref_7_1", call, 1, source)

        output = generate_switch(node)

        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, ref_7_1, "
            "[STORE_TEMP(0, 0x05), STORE_TEMP(0, 0x02), "
            "STORE_TEMP(0, 0x01)])",
            output,
        )
        self.assertIn(
            "ref_1_XX; // TODO: Manually find the matching switch "
            "with ref_id=1 and replace ref_1_XX.",
            output,
        )

    def test_switch_range_and_default_can_reference_random_switch(self) -> None:
        target = make_node(
            "target = RandomSwitch(feature=INDUSTRY, groups=[other])",
            2,
        )
        other = make_node(
            "other = Switch(feature=INDUSTRY, ref_id=243, related_scope=False, "
            "code='1', ranges={}, default=CB(1))",
            3,
        )
        default_target = make_node(
            "default_target = Switch(feature=INDUSTRY, ref_id=244, "
            "related_scope=False, code='1', ranges={}, default=CB(2))",
            4,
        )
        node = make_node(
            "sw = Switch(feature=INDUSTRY, ref_id=242, related_scope=False, "
            "code='1', ranges={0: target}, default=default_target)",
            1,
        )

        output = generate_node(node, [node, target, other, default_target])

        self.assertIn("0: target;", output)
        self.assertIn("default_target;", output)
        self.assertNotIn("TODO", output)

    def test_switch_range_and_default_resolve_action2_refs(self) -> None:
        other = make_node(
            "other = Switch(feature=INDUSTRY, ref_id=243, related_scope=False, "
            "code='1', ranges={}, default=CB(1))",
            2,
        )
        default_target = make_node(
            "default_target = Switch(feature=INDUSTRY, ref_id=244, "
            "related_scope=False, code='1', ranges={}, default=CB(2))",
            3,
        )
        node = make_node(
            "sw = Switch(feature=INDUSTRY, ref_id=242, related_scope=False, "
            "code='1', ranges={0: Ref(243)}, default=Ref(244))",
            1,
        )

        output = generate_node(node, [node, other, default_target])

        self.assertIn("0: other;", output)
        self.assertIn("default_target;", output)
        self.assertNotIn("TODO", output)

    def test_uses_contextual_constants_for_switch_ranges_and_comparisons(self) -> None:
        game_modes = (
            (0, "GAMEMODE_MENU"),
            (1, "GAMEMODE_GAME"),
            (2, "GAMEMODE_EDITOR"),
        )
        for value, constant in game_modes:
            with self.subTest(value=value):
                switch = make_node(
                    "Switch(feature=INDUSTRY, ref_id=4, related_scope=False, "
                    "code='game_mode', "
                    f"ranges={{{value}: ref_4_1}}, default=ref_4_2)"
                )
                output = generate_switch(switch)
                self.assertIn(f"{constant}: ref_4_1;", output)

        comparison = make_node(
            "Switch(feature=INDUSTRY, ref_id=5, related_scope=False, "
            "code='game_mode == 2', "
            "ranges={1: ref_5_1}, default=ref_5_2)"
        )
        output = generate_switch(comparison)

        self.assertIn("game_mode == GAMEMODE_EDITOR", output)

        getbits_comparison = make_node(
            "Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
            "code='getbits(game_mode, 0, 8) == 2', "
            "ranges={1: ref_8_1}, default=ref_8_2)"
        )
        output = generate_switch(getbits_comparison)

        self.assertIn("getbits(game_mode, 0, 8) == GAMEMODE_EDITOR", output)

    def test_preserves_numeric_switch_values_without_unambiguous_context(self) -> None:
        switch = make_node(
            "Switch(feature=INDUSTRY, ref_id=6, related_scope=False, "
            "code='unknown_value', "
            "ranges={2: ref_6_1}, default=ref_6_2)"
        )

        output = generate_switch(switch)

        self.assertIn("2: ref_6_1;", output)

    def test_prefers_canonical_constant_when_context_has_aliases(self) -> None:
        switch = make_node(
            "Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
            "code='climate', "
            "ranges={2: ref_7_1}, default=ref_7_2)"
        )

        output = generate_switch(switch)

        self.assertIn("CLIMATE_TROPIC: ref_7_1;", output)
        self.assertNotIn("CLIMATE_TROPICAL:", output)

    def test_keeps_multiline_switch_instructions_as_separate_expressions(self) -> None:
        source = (
            "Switch(feature=INDUSTRY, ref_id=111, related_scope=False, "
            "code='''\n"
            "    TEMP[0x100] = 56324\n"
            "    var(0x7c, param=(0), shift=3, and=0x1f)\n"
            "''', ranges={(24, 31): CB(256), 12: ref_111_2}, "
            "default=ref_113_3)"
        )
        node = make_node(source)

        output = generate_switch(node)

        self.assertIn(
            "[STORE_TEMP(0xDC04, 0x100), getbits(LOAD_PERM(0x00), 3, 5)]",
            output,
        )
        self.assertIn("0x18 .. 0x1F: return 256;", output)
        self.assertIn("0xC: ref_111_2;", output)
        self.assertNotIn("56324 var[", output)

    def test_removes_cb_wrapper_from_switch_results(self) -> None:
        source = (
            "Switch(feature=INDUSTRY, ref_id=35, related_scope=False, "
            "code='production_level', ranges={0: CB(142)}, default=CB(0))"
        )
        node = make_node(source)

        output = generate_switch(node)

        self.assertIn("0: return 142;", output)
        self.assertIn("return 0;", output)
        self.assertNotIn("CB(", output)

    def test_maps_switch_expression_register_division_and_loads(self) -> None:
        source = (
            "Switch(feature=INDUSTRY, ref_id=16, related_scope=False, "
            "code='TEMP[0x03] = TEMP[3] u/ 2', "
            "ranges={0: ref_7_2}, default=ref_7_2)"
        )
        call = ast.parse(source).body[0].value
        node = Node("Switch", "ref_16_2", call, 2, source)

        output = generate_switch(node)

        self.assertIn(
            "STORE_TEMP(LOAD_TEMP(0x03) / 2, 0x03)",
            output,
        )
        self.assertIn("ref_7_2;", output)

    def test_maps_switch_var_getbits_expression(self) -> None:
        source = (
            "Switch(feature=INDUSTRY, ref_id=12, related_scope=True, "
            "code='TEMP[0x00] = TEMP[0] - "
            "var(0x7c, param=(1), shift=24, and=0xff) + TEMP[4]', "
            "ranges={}, default=Ref(1))"
        )
        call = ast.parse(source).body[0].value
        node = Node("Switch", "ref_12_1", call, 3, source)

        output = generate_switch(node)

        self.assertIn("switch(FEAT_INDUSTRIES, PARENT, ref_12_1", output)
        self.assertIn("LOAD_TEMP(0x00)", output)
        self.assertIn("getbits(LOAD_PERM(0x01), 24, 8)", output)
        self.assertIn("LOAD_TEMP(0x04)", output)
        self.assertIn("STORE_TEMP(", output)

    def test_rewrites_industry_var_64_to_count_or_distance(self) -> None:
        count_masked = make_node(
            "ref_111_5 = Switch(feature=INDUSTRY, ref_id=111, "
            "related_scope=False, code='var[0x64, 0, 0xFFFF, 157]', "
            "ranges={0xFFFF: ref_96_4}, default=ref_111_4)"
        )
        output = generate_switch(count_masked)
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, ref_111_5, industry_count(29)) {",
            output,
        )
        self.assertIn("0: ref_96_4;", output)
        self.assertIn("ref_111_4;", output)
        self.assertIn("TODO: Converted var[0x64] == 0xFFFF", output)

        count_full = make_node(
            "ref_111_6 = Switch(feature=INDUSTRY, ref_id=111, "
            "related_scope=False, code='var(0x64, param=(157))', "
            "ranges={0xFFFFFFFF: ref_96_4}, default=ref_111_4)"
        )
        output = generate_switch(count_full)
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, ref_111_6, industry_count(29)) {",
            output,
        )
        self.assertIn("0: ref_96_4;", output)

        count_default_ttd = make_node(
            "ref_111_7 = Switch(feature=INDUSTRY, ref_id=111, "
            "related_scope=False, code='var[0x64, 0, 0xFFFF, 24]', "
            "ranges={0xFFFF: ref_none}, default=ref_exists)"
        )
        output = generate_switch(count_default_ttd)
        self.assertIn("industry_count(24, 0)", output)
        self.assertIn("0: ref_none;", output)

        distance_masked = make_node(
            "ref_112_1 = Switch(feature=INDUSTRY, ref_id=112, "
            "related_scope=False, code='var[0x64, 0, 0xFFFF, 157]', "
            "ranges={(0, 10): ref_near, 0xFFFF: ref_none}, default=ref_far)"
        )
        output = generate_switch(distance_masked)
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, ref_112_1, industry_distance(29)) {",
            output,
        )
        self.assertIn("0 .. 0xA: ref_near;", output)
        self.assertIn("0xFFFF: ref_none;", output)
        self.assertNotIn("industry_count", output)

        distance_full_default = make_node(
            "ref_112_2 = Switch(feature=INDUSTRY, ref_id=112, "
            "related_scope=False, code='var(0x64, param=(24))', "
            "ranges={(0, 10): ref_near, 0xFFFFFFFF: ref_none}, default=ref_far)"
        )
        output = generate_switch(distance_full_default)
        self.assertIn("industry_distance(24, 0)", output)
        self.assertIn("0xFFFF: ref_none;", output)

        multiline = make_node(
            "ref_112_3 = Switch(feature=INDUSTRY, ref_id=112, "
            "related_scope=False, code='TEMP[0x100] = 1\\nvar[0x64, 0, 0xFFFF, 157]', "
            "ranges={0xFFFF: ref_none}, default=ref_exists)"
        )
        output = generate_switch(multiline)
        self.assertIn("[STORE_TEMP(1, 0x100), industry_count(29)]", output)
        self.assertIn("0: ref_none;", output)

    def test_scales_raw_transported_last_month_pct_ranges_to_percent(self) -> None:
        cases = (
            ("transported_last_month_pct_1", "transported_last_month_pct(CARGO_OUTPUT_1)"),
            ("transported_last_month_pct_2", "transported_last_month_pct(CARGO_OUTPUT_2)"),
            ("var(0x9C)", "transported_last_month_pct(CARGO_OUTPUT_1)"),
            ("var(0x9D)", "transported_last_month_pct(CARGO_OUTPUT_2)"),
            ("var(0x71, param=(1))", "transported_last_month_pct(CARGO_0x01)"),
            (
                "transported_last_month_pct(CARGO_OUTPUT_1)",
                "transported_last_month_pct(CARGO_OUTPUT_1)",
            ),
        )
        for code, expected_expr in cases:
            with self.subTest(code=code):
                node = make_node(
                    "ref_113_3 = Switch(feature=INDUSTRY, ref_id=113, "
                    f"related_scope=False, code='{code}', "
                    "ranges={(0, 0x7F): ref_96_3, (0xA0, 0xFF): ref_97_3}, "
                    "default=ref_113_2)"
                )
                output = generate_switch(node)
                self.assertIn(expected_expr, output)
                self.assertIn("0 .. 50: ref_96_3;", output)
                self.assertIn("63 .. 100: ref_97_3;", output)
                self.assertNotIn("0x7F", output)
                self.assertNotIn("0xA0", output)
                self.assertNotIn("Overlapping percentage ranges", output)

        already_pct = make_node(
            "ref_113_4 = Switch(feature=INDUSTRY, ref_id=113, "
            "related_scope=False, code='transported_last_month_pct(CARGO_OUTPUT_1)', "
            "ranges={(0, 50): ref_low, (63, 100): ref_high}, default=ref_mid)"
        )
        output = generate_switch(already_pct)
        self.assertIn("0 .. 0x32: ref_low;", output)
        self.assertIn("0x3F .. 0x64: ref_high;", output)

        overlapping = make_node(
            "ref_113_5 = Switch(feature=INDUSTRY, ref_id=113, "
            "related_scope=False, code='transported_last_month_pct_1', "
            "ranges={(0, 0x7F): ref_low, (0x80, 0xFF): ref_high}, default=ref_mid)"
        )
        output = generate_switch(overlapping)
        self.assertIn("0 .. 50: ref_low;", output)
        self.assertIn("50 .. 100: ref_high;", output)
        self.assertIn("Overlapping percentage ranges", output)

    def test_optimizes_cmpu_used_results(self) -> None:
        cases = [
            ("{0: ref_less}", "less", "a < b", "1: ref_less;", "ref_other;"),
            ("{1: ref_equal}", "equal", "a == b", "1: ref_equal;", "ref_other;"),
            ("{2: ref_greater}", "greater", "a > b", "1: ref_greater;", "ref_other;"),
            ("{0: ref_less_equal, 1: ref_less_equal}", "le", "a <= b", "1: ref_less_equal;", "ref_other;"),
            ("{1: ref_greater_equal, 2: ref_greater_equal}", "ge", "a >= b", "1: ref_greater_equal;", "ref_other;"),
        ]

        for ranges_text, label, expression, optimized_range, default_text in cases:
            source = (
                "Switch(feature=INDUSTRY, ref_id=112, related_scope=False, "
                f"code='cmpu(a, b)', ranges={ranges_text}, default=ref_other)"
            )
            call = ast.parse(source).body[0].value
            node = Node("Switch", f"cmpu_{label}", call, 1, source)

            output = generate_switch(node)

            self.assertIn(expression, output)
            self.assertIn(optimized_range, output)
            self.assertIn(default_text, output)
            self.assertNotIn("? 0 :", output)

    def test_keeps_ternary_for_0_and_2_or_all_results(self) -> None:
        for ranges_text in (
            "{0: ref_less, 1: ref_equal, 2: ref_greater}",
        ):
            source = (
                "Switch(feature=INDUSTRY, ref_id=112, related_scope=False, "
                f"code='cmpu(a, b)', ranges={ranges_text}, default=ref_other)"
            )
            call = ast.parse(source).body[0].value
            node = Node("Switch", "cmpu_ternary", call, 1, source)

            output = generate_switch(node)

            self.assertIn("? 0 :", output)
            self.assertIn("? 1 :", output)
            self.assertIn("0: ", output)

    def test_uses_extended_contextual_constants_for_known_variables(self) -> None:
        cases = (
            ("INDUSTRY", "terrain_type", 4, "TILETYPE_SNOW"),
            ("INDUSTRY", "nearby_tile_terrain_type(1, 0)", 2, "TILETYPE_RAIN_FOREST"),
            ("INDUSTRY", "nearby_tile_class(0, 1)", 8, "TILE_CLASS_INDUSTRY"),
            ("INDUSTRY", "nearby_tile_water_class(1, 1)", 3, "WATER_CLASS_RIVER"),
            ("INDUSTRY", "nearby_tile_slope(0, 0)", 0, "SLOPE_FLAT"),
            ("OBJECT", "tile_slope", 12, "SLOPE_NE"),
            ("TRAIN", "company_type", 1, "PLAYERTYPE_AI"),
            ("INDUSTRY", "founder_type", 0, "PLAYERTYPE_HUMAN"),
            ("INDUSTRY", "colour", 4, "COLOUR_RED"),
            ("TRAIN", "company_colour1", 15, "COLOUR_WHITE"),
            ("TRAIN", "company_colour2", 8, "COLOUR_BLUE"),
            ("INDUSTRY", "founder_colour1", 6, "COLOUR_GREEN"),
            ("INDUSTRY", "founder_colour2", 3, "COLOUR_YELLOW"),
            ("ROAD_STOP", "stop_type", 1, "RST_TYPE_TRUCK"),
            ("ROAD_STOP", "nearby_tile_stop_type(0, 1)", 0, "RST_TYPE_BUS"),
            ("RAILTYPE", "level_crossing_status", 0, "LEVEL_CROSSING_OPEN"),
            ("RAILTYPE", "level_crossing_status", 1, "LEVEL_CROSSING_CLOSED"),
            ("AIRPORT_TILE", "town_radius_group", 4, "TOWNZONE_CENTRE"),
            ("INDUSTRY", "getbits(nearby_tile_terrain_type(1, 0), 0, 3)", 1, "TILETYPE_DESERT"),
            ("INDUSTRY", "var[0xB3, 0, 0xFF]", 1, "BUILDTYPE_GAMEPLAY"),
            ("INDUSTRY", "var(0x62, param=(1), shift=10, and=0x7)", 4, "TILETYPE_SNOW"),
            ("INDUSTRY", "TEMP[0x100] = 5\\nbuild_type", 2, "BUILDTYPE_GENERATION"),
        )
        for feature, code, value, expected in cases:
            with self.subTest(feature=feature, code=code, value=value):
                node = make_node(
                    f"Switch(feature={feature}, ref_id=10, related_scope=False, "
                    f"code='{code}', ranges={{{value}: ref_ok}}, default=ref_no)"
                )
                output = generate_switch(node)
                self.assertIn(f"{expected}: ref_ok;", output)

    def test_uses_extended_contextual_constants_in_comparisons(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=11, related_scope=False, "
            "code='nearby_tile_terrain_type(1, 0) == 4', "
            "ranges={1: ref_snow}, default=ref_other)"
        )
        output = generate_switch(node)
        self.assertIn("nearby_tile_terrain_type(1, 0) == TILETYPE_SNOW", output)

    def test_keeps_station_tile_type_switch_ranges_numeric(self) -> None:
        node = make_node(
            "Switch(feature=STATION, ref_id=12, related_scope=False, "
            "code='tile_type', ranges={1: ref_layout_1, 2: ref_layout_2}, "
            "default=ref_default)"
        )
        output = generate_switch(node)
        self.assertIn("1: ref_layout_1;", output)
        self.assertIn("2: ref_layout_2;", output)
        self.assertNotIn("TILETYPE_", output)

    def test_formats_extra_callback_info1_getbits_without_false_constants(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
            "code='var(0x10, shift=0, and=0x3)', "
            "ranges={0: CB(42), 1: ref_7_1}, default=ref_7_2)"
        )
        output = generate_switch(node)
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, switch_feat_industries_1, "
            "getbits(extra_callback_info1, 0, 2)) {",
            output,
        )
        self.assertIn("0: return 42;", output)
        self.assertIn("1: ref_7_1;", output)
        self.assertNotIn("SOUND_EVENT_", output)
        self.assertNotIn("IND_CREATION_", output)

    def test_switch_with_none_default_generates_return(self) -> None:
        node = make_node(
            "ref_149_out = Switch(feature=INDUSTRY, ref_id=149, related_scope=False, "
            "code='animation_frame - 16', ranges={0: ref_149_1}, default=None)"
        )

        output = generate_switch(node)

        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, ref_149_out, animation_frame - 16) {",
            output,
        )
        self.assertIn("0: ref_149_1;", output)
        self.assertIn("    return;", output)
        self.assertNotIn("TODO", output)

    def test_switch_with_none_default_in_comparison_does_not_optimize(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=150, related_scope=False, "
            "code='game_mode == 2', ranges={1: ref_150_1}, default=None)"
        )

        output = generate_switch(node)

        self.assertIn("game_mode == GAMEMODE_EDITOR", output)
        self.assertIn("1: ref_150_1;", output)
        self.assertIn("    return;", output)
        self.assertNotIn("TODO", output)


def _generate_callback_switch(
    feature: str,
    callback_ids: list[int],
    code: str,
    range_key: int = 1,
    return_value: int = 1024,
) -> str:
    from grf2nml.generator.action3 import _collect_switch_callback_contexts

    target = "ref_254_3"
    range_items = ", ".join(
        f"{callback_id}: {target}" for callback_id in callback_ids
    )
    dispatcher = make_node(
        f"dispatcher = Switch(feature={feature}, ref_id=240, related_scope=False, "
        f"code='current_callback', ranges={{{range_items}}}, default=CB(0))"
    )
    switch = make_node(
        f"{target} = Switch(feature={feature}, ref_id=254, related_scope=False, "
        f"code={code!r}, ranges={{{range_key}: {return_value}}}, default=0)"
    )
    action3 = make_node(
        f"Action3(feature={feature}, wagon_override=False, ids=[1], maps={{}}, "
        f"default=dispatcher)"
    )
    all_nodes = [dispatcher, switch, action3]
    contexts = _collect_switch_callback_contexts(all_nodes)
    return generate_node(switch, all_nodes, contexts)


class ContextualConstantTests(unittest.TestCase):
    def test_maps_climate_and_game_mode_for_names_and_global_var_specs(self):
        cases = (
            ("game_mode", 2, "GAMEMODE_EDITOR"),
            ("climate", 1, "CLIMATE_ARCTIC"),
            ("var(0x12)", 2, "GAMEMODE_EDITOR"),
            ("var(0x03)", 1, "CLIMATE_ARCTIC"),
            ("var(0x03, shift=0, and=0xFFFFFFFF)", 1, "CLIMATE_ARCTIC"),
            ("var(0x03, 0, 0xFFFFFFFF)", 1, "CLIMATE_ARCTIC"),
            ("var[0x03, 0, 0xFFFFFFFF]", 1, "CLIMATE_ARCTIC"),
        )
        for code, value, constant in cases:
            with self.subTest(code=code):
                switch = make_node(
                    "Switch(feature=FEAT_INDUSTRIES, ref_id=254, "
                    "related_scope=False, "
                    f"code={code!r}, ranges={{{value}: 1024}}, default=0)"
                )
                output = generate_switch(switch)
                self.assertIn(f"{constant}: return 1024;", output)
                self.assertNotIn(f"    {value}: return 1024;", output)

    def test_maps_climate_through_action3_callback_context(self):
        for code in (
            "var(0x03)",
            "climate",
            "var[0x03, 0, 0xFFFFFFFF]",
        ):
            with self.subTest(code=code):
                output = _generate_callback_switch(
                    "FEAT_INDUSTRIES", [0x22, 0x28], code
                )
                self.assertIn("CLIMATE_ARCTIC: return 1024;", output)
                self.assertNotIn("    1: return 1024;", output)

    def test_maps_other_callback_constants(self):
        industry_output = _generate_callback_switch(
            "FEAT_INDUSTRIES", [0x22, 0x28], "var(0x18)"
        )
        self.assertIn("IND_CREATION_RANDOM: return 1024;", industry_output)

        vehicle_output = _generate_callback_switch(
            "FEAT_TRAINS", [0x33], "var(0x10)"
        )
        self.assertIn("SOUND_EVENT_START: return 1024;", vehicle_output)

        industry_name_output = _generate_callback_switch(
            "FEAT_INDUSTRIES", [0x22, 0x28], "extra_callback_info2"
        )
        self.assertIn("IND_CREATION_RANDOM: return 1024;", industry_name_output)

        vehicle_name_output = _generate_callback_switch(
            "FEAT_TRAINS", [0x33], "extra_callback_info1"
        )
        self.assertIn("SOUND_EVENT_START: return 1024;", vehicle_name_output)

    def test_does_not_map_partial_climate_slice(self):
        switch = make_node(
            "Switch(feature=FEAT_INDUSTRIES, ref_id=254, related_scope=False, "
            "code='var(0x03, shift=0, and=0x7F)', ranges={1: 1024}, default=0)"
        )
        output = generate_switch(switch)
        self.assertIn("    1: return 1024;", output)


class SwitchRedundantCasesOptimizationTests(unittest.TestCase):
    """Optymalizacja usuwania zbędnych przypadków switcha gdy wszystkie gałęzie zwracają tę samą wartość."""

    def _make_switch(self, ranges: dict, default, code: str = "1", name: str = "sw_1") -> str:
        ranges_text = ", ".join(f"{k}: {v}" for k, v in ranges.items())
        source = (
            f"Switch(feature=INDUSTRY, ref_id=1, related_scope=False, "
            f"code={code!r}, ranges={{{ranges_text}}}, default={default})"
        )
        call = ast.parse(source).body[0].value
        node = Node("Switch", name, call, 1, source)
        return generate_switch(node)

    def test_all_branches_same_reference(self) -> None:
        """Wszystkie gałęzie zwracają tę samą referencję - przypadki usuwane."""
        output = self._make_switch({0: "ref_child", 1: "ref_child"}, "ref_child")
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, sw_1", output)
        self.assertIn("ref_child;", output)
        self.assertNotIn("0: ref_child;", output)
        self.assertNotIn("1: ref_child;", output)

    def test_all_branches_same_numeric_value(self) -> None:
        """Wszystkie gałęzie zwracają tę samą wartość liczbową."""
        output = self._make_switch({0: "CB(42)", 1: "CB(42)"}, "CB(42)")
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, sw_1", output)
        self.assertIn("return 42;", output)
        self.assertNotIn("0: return 42;", output)
        self.assertNotIn("1: return 42;", output)

    def test_all_branches_same_expression(self) -> None:
        """Wszystkie gałęzie zwracają identyczne wyrażenie."""
        output = self._make_switch(
            {0: "var(0x03)", 1: "var(0x03)"}, "var(0x03)"
        )
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, sw_1", output)
        self.assertIn("return var(3);", output)
        self.assertNotIn("0: return var(3);", output)
        self.assertNotIn("1: return var(3);", output)

    def test_one_branch_different_no_optimization(self) -> None:
        """Jedna gałąź zwraca inną wartość - switch bez zmian."""
        output = self._make_switch(
            {0: "CB(42)", 1: "CB(43)"}, "CB(42)"
        )
        self.assertIn("0: return 42;", output)
        self.assertIn("1: return 43;", output)
        self.assertIn("return 42;", output)

    def test_no_default_no_optimization(self) -> None:
        """Brak gałęzi domyślnej - optymalizacja nie zachodzi."""
        source = (
            "Switch(feature=INDUSTRY, ref_id=1, related_scope=False, "
            "code='1', ranges={0: CB(42), 1: CB(42)})"
        )
        call = ast.parse(source).body[0].value
        node = Node("Switch", "sw_1", call, 1, source)
        output = generate_switch(node)
        self.assertIn("0: return 42;", output)
        self.assertIn("1: return 42;", output)
        self.assertIn("// TODO: Switch has no default value", output)

    def test_multiple_cases_and_default_all_match(self) -> None:
        """Wiele jawnych przypadków i gałąź domyślna - wszystkie tak samo."""
        output = self._make_switch(
            {0: "ref_a", 1: "ref_a", 2: "ref_a", 3: "ref_a"}, "ref_a"
        )
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, sw_1", output)
        self.assertIn("ref_a;", output)
        self.assertNotIn("0: ref_a;", output)
        self.assertNotIn("1: ref_a;", output)
        self.assertNotIn("2: ref_a;", output)
        self.assertNotIn("3: ref_a;", output)

    def test_callback_qualified_names_preserved(self) -> None:
        """Nazwy callback-qualified zachowane po optymalizacji."""
        output = self._make_switch(
            {0: "cb_location_check_switch_ind_child", 1: "cb_location_check_switch_ind_child"},
            "cb_location_check_switch_ind_child"
        )
        self.assertIn("cb_location_check_switch_ind_child;", output)
        self.assertNotIn("0: cb_location_check_switch_ind_child;", output)
        self.assertNotIn("1: cb_location_check_switch_ind_child;", output)

    def test_forward_reference_default(self) -> None:
        """Forward reference do default zachowana."""
        output = self._make_switch({0: "ref_later"}, "ref_later")
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, sw_1", output)
        self.assertIn("ref_later;", output)
        self.assertNotIn("0: ref_later;", output)

    def test_partial_match_no_optimization(self) -> None:
        """Tylko niektóre gałęzie pasują do default - brak optymalizacji."""
        output = self._make_switch(
            {0: "CB(42)", 1: "CB(43)"}, "CB(42)"
        )
        self.assertIn("0: return 42;", output)
        self.assertIn("1: return 43;", output)


if __name__ == "__main__":
    unittest.main()
