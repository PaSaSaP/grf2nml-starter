import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.parser import Node, parse_file

from grf2nml.generator import (
    generate_switch,
    ACTION2_VARIABLE_TABLES,
    VA2_VARIABLE_TABLES,
    INDUSTRY_VARIABLE_ALIASES,
    _format_switch_expression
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

    def test_reads_persistent_storage_register_and_bitfields(self) -> None:
        examples = (
            (
                "var(0x7C, param=(0))",
                "LOAD_PERM(0x0)",
            ),
            (
                "var(0x7C, param=(3), shift=8, and=0xFF)",
                "getbits(LOAD_PERM(0x3), 8, 8)",
            ),
            (
                "var(0x7C, param=(5), shift=8, and=0x55)",
                "(getbits(LOAD_PERM(0x5), 8, 7) & 0x55)",
            ),
            (
                "var(0x7C, param=(7), shift=24, and=0x80)",
                "(getbits(LOAD_PERM(0x7), 24, 8) & 0x80)",
            ),
            (
                "var(0x7C, param=(255), shift=0, and=0xFFFFFFFF)",
                "LOAD_PERM(0xFF)",
            ),
            (
                "var(0x7C, param=(6), shift=0, and=0)",
                "0",
            ),
        )
        for expression, expected in examples:
            with self.subTest(expression=expression):
                node = make_node(
                    "Switch(feature=INDUSTRY, ref_id=16, "
                    "related_scope=False, "
                    f"code='{expression}', ranges={{}}, default=CB(0))"
                )
                output = generate_switch(node)
                self.assertIn(expected, output)

    def test_reads_temp_storage_register_and_bitfields(self) -> None:
        examples = (
            ("var[0x7D, 0, 0xFFFFFFFF, 3]", "LOAD_TEMP(0x3)"),
            (
                "var[0x7D, 8, 0xFF, 5]",
                "getbits(LOAD_TEMP(0x5), 8, 8)",
            ),
            (
                "var(0x7D, param=(127), shift=24, and=0x80)",
                "(getbits(LOAD_TEMP(0x7F), 24, 8) & 0x80)",
            ),
        )
        for expression, expected in examples:
            with self.subTest(expression=expression):
                node = make_node(
                    "Switch(feature=INDUSTRY, ref_id=16, "
                    "related_scope=False, "
                    f"code={expression!r}, ranges={{}}, default=CB(0))"
                )
                output = generate_switch(node)
                self.assertIn(expected, output)

    def test_keeps_unsupported_temp_storage_reads_raw(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=16, related_scope=False, "
            "code='var[0x7D, 0, 0xFFFFFFFF, 128]', "
            "ranges={}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn("var[0x7D", output)
        self.assertIn("TODO: Temporary Storage access", output)

    def test_reads_grf_parameters_through_var_7f(self) -> None:
        examples = (
            ("var[0x7F, 0, 0xFF, 10]", "getbits(param[0x0A], 0, 8)"),
            ("var[0x7F, 3, 0x1, 0]", "getbits(param[0x00], 3, 1)"),
            ("var(0x7F, param=(2))", "param[0x02]"),
            (
                "var[0x7F, 8, 0x55, 3]",
                "(getbits(param[0x03], 8, 7) & 0x55)",
            ),
            (
                "var[0x7F, 31, 0x1, 255]",
                "getbits(param[0xFF], 31, 1)",
            ),
            ("var[0x7F, 0, 0, 1]", "0"),
        )
        for expression, expected in examples:
            with self.subTest(expression=expression):
                node = make_node(
                    "Switch(feature=INDUSTRY, ref_id=16, "
                    "related_scope=False, "
                    f"code={expression!r}, ranges={{}}, default=CB(0))"
                )
                output = generate_switch(node)
                self.assertIn(expected, output)

    def test_keeps_dynamic_var_7f_parameter_access_raw(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=16, related_scope=False, "
            "code='var[0x7F, 3, 0x1, TEMP[0]]', "
            "ranges={}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn("var[0x7F", output)
        self.assertIn("TODO: GRF parameter access", output)

    def test_simplifies_full_width_getbits_and_safe_bit_arithmetic(self) -> None:
        examples = (
            (
                "PSTO(getbits(LOAD_PERM(0), 0, 32), 0)",
                "STORE_PERM(LOAD_PERM(0), 0x0)",
            ),
            (
                "PSTO(((LOAD_PERM(0) & 0xFF) << 8) + "
                "(LOAD_PERM(0) & 0xFFFF00FF), 0)",
                "STORE_PERM(((LOAD_PERM(0) & 0xFF) << 8) | "
                "(LOAD_PERM(0) & 0xFFFF00FF), 0x0)",
            ),
            (
                "PSTO(((LOAD_PERM(0) & 0xFF) << 8) + "
                "(LOAD_PERM(0) & 0xFF00), 0)",
                "STORE_PERM(((LOAD_PERM(0) & 0xFF) << 8) + "
                "(LOAD_PERM(0) & 0xFF00), 0x0)",
            ),
            (
                "PSTO((getbits(LOAD_PERM(0), 8, 8) - 1) * 256 + "
                "(getbits(LOAD_PERM(0), 0, 32) & 0xFFFF00FF), 0)",
                "STORE_PERM(((getbits(LOAD_PERM(0), 8, 8) - 1) << 8) + "
                "(LOAD_PERM(0) & 0xFFFF00FF), 0x0)",
            ),
        )
        for expression, expected in examples:
            with self.subTest(expression=expression):
                node = make_node(
                    "Switch(feature=INDUSTRY, ref_id=16, "
                    "related_scope=False, "
                    f"code={expression!r}, ranges={{}}, default=CB(0))"
                )
                output = generate_switch(node)
                self.assertIn(expected, output)

    def test_keeps_unsupported_persistent_storage_reads_raw(self) -> None:
        examples = (
            "var(0x7C, shift=8, and=0xFF)",
            "var(0x7C, param=(TEMP[0]), shift=8, and=0xFF)",
            "var(0x7C, param=(256), shift=8, and=0xFF)",
            "var(0x7C, param=(-1), shift=8, and=0xFF)",
            "var(0x7C, param=(0), shift=32, and=0xFF)",
            "var(0x7C, param=(0), shift=8, and=0x100000000)",
        )
        for expression in examples:
            with self.subTest(expression=expression):
                node = make_node(
                    "Switch(feature=INDUSTRY, ref_id=16, "
                    "related_scope=False, "
                    f"code='{expression}', ranges={{}}, default=CB(0))"
                )
                output = generate_switch(node)
                self.assertIn("var[0x7C", output)
                self.assertIn("TODO: Persistent Storage access", output)

    def test_keeps_grfid_overridden_persistent_storage_reads_raw(self) -> None:
        examples = (
            "var(0x7C, param=(3), shift=8, and=0xFF)",
            "TEMP[0x100] = 0x41424344\n"
            "var(0x7C, param=(3), shift=8, and=0xFF)",
            "STORE_TEMP(0x41424344, 0x100); "
            "var(0x7C, param=(3), shift=8, and=0xFF)",
        )
        for expression in examples:
            with self.subTest(expression=expression):
                node = make_node(
                    "Switch(feature=TOWN, ref_id=16, "
                    "related_scope=False, "
                    f"code={expression!r}, ranges={{}}, default=CB(0))"
                )
                output = generate_switch(node)
                self.assertIn("var[0x7C", output)
                self.assertIn("may use a GRFID from TEMP[0x100]", output)

    def test_stores_persistent_storage_values_without_dropping_other_bits(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=16, related_scope=False, "
            "code='PSTO((var(0x7C, param=(3)) & 0xFFFF00FF) | "
            "((var(0x7C, param=(3), shift=8, and=0xFF) + 1) << 8), 3)', "
            "ranges={}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn(
            "STORE_PERM((LOAD_PERM(0x3) & 0xFFFF00FF) | "
            "((getbits(LOAD_PERM(0x3), 8, 8) + 1) << 8), 0x3)",
            output,
        )

    def test_stores_full_persistent_storage_registers_with_psto(self) -> None:
        examples = (
            ("PSTO(0x12345678, 0)", "STORE_PERM(0x12345678, 0x0)"),
            ("PSTO(42, 255)", "STORE_PERM(42, 0xFF)"),
        )
        for expression, expected in examples:
            with self.subTest(expression=expression):
                node = make_node(
                    "Switch(feature=INDUSTRY, ref_id=16, "
                    "related_scope=False, "
                    f"code='{expression}', ranges={{}}, default=CB(0))"
                )
                output = generate_switch(node)
                self.assertIn(expected, output)

    def test_modernizes_industry_variable_aliases(self) -> None:
        examples = {
            "transported_last_month_pct_1":
                "transported_last_month_pct(CARGO_OUTPUT_1)",
            "waiting_cargo_2":
                "incoming_cargo_waiting(CARGO_INPUT_2)",
            "production_rate_1":
                "production_rate(CARGO_OUTPUT_1)",
            "produced_this_month_2":
                "this_month_production(CARGO_OUTPUT_2)",
        }

        for old_name, modern_expression in examples.items():
            source = (
                "Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                f"code='{old_name}', ranges={{}}, default=Ref(1))"
            )
            call = ast.parse(source).body[0].value
            node = Node("Switch", "industry_alias_test", call, 1, source)

            output = generate_switch(node)

            self.assertIn(modern_expression, output)

    def test_maps_action2_variables_to_named_industry_variables(self) -> None:
        examples = {
            "var(0x93)": "production_level",
            "var(0x62, param=(1), shift=10, and=0x7)": "nearby_tile_terrain_type(1, 0)",
            "var(0x71, param=(1))": "transported_last_month_pct(CARGO_0x01)",
            "var(0x45, shift=24, and=0xf)": "founder_colour1",
        }

        for expression, modern_name in examples.items():
            source = (
                "Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                f"code='{expression}', ranges={{}}, default=Ref(1))"
            )
            call = ast.parse(source).body[0].value
            node = Node("Switch", "industry_var_test", call, 1, source)

            output = generate_switch(node)

            self.assertIn(modern_name, output)
            self.assertNotIn("var(0x", output)

    def test_selects_narrow_named_variable_when_switch_ranges_fit(self) -> None:
        examples = (
            ("{1: CB(1)}", "build_type"),
            ("{3: CB(1)}", "build_type"),
            ("{(0, 3): CB(1)}", "build_type"),
        )
        for ranges, expected in examples:
            with self.subTest(ranges=ranges):
                node = make_node(
                    "Switch(feature=INDUSTRY, ref_id=15, "
                    "related_scope=False, "
                    "code='var(0xb3, shift=0, and=0xff)', "
                    f"ranges={ranges}, default=CB(0))"
                )

                output = generate_switch(node)

                self.assertIn(f", {expected}) {{", output)
                self.assertNotIn("var[0xB3", output)

    def test_maps_industry_build_type_switch_from_action2_byte_var(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=15, related_scope=False, "
            "code='var(0xb3, shift=0, and=0xff)', "
            "ranges={1: ref_14_2}, default=ref_15_1)"
        )

        output = generate_switch(node)

        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, switch_feat_industries_1, build_type) {",
            output,
        )
        self.assertIn("BUILDTYPE_GAMEPLAY: ref_14_2;", output)
        self.assertIn("ref_15_1;", output)

    def test_keeps_raw_variable_when_switch_range_exceeds_named_width(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=15, related_scope=False, "
            "code='var(0xb3, shift=0, and=0xff)', "
            "ranges={4: CB(1)}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn("var[0xB3, 0, 0xFF]", output)
        self.assertIn("based on VA2 variable build_type", output)
        self.assertIn("4: return 1;", output)
        self.assertNotIn("BUILDTYPE_", output)

    def test_does_not_use_switch_ranges_for_transformed_variable_expressions(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=15, related_scope=False, "
            "code='var(0xb3, shift=0, and=0xff) + 1', "
            "ranges={1: CB(1)}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn("var[0xB3, 0, 0xFF]", output)
        self.assertNotIn(", build_type)", output)

    def test_narrow_named_variables_respect_switch_domain(self) -> None:
        checked = set()
        for feature, variables in ACTION2_VARIABLE_TABLES.items():
            for entry in variables.values():
                size = int(entry.get("size", 32))
                start = int(entry.get("start", 0))
                key = (feature, entry.get("var"), start, size)
                if (
                    size >= 8
                    or key in checked
                    or entry.get("param_function")
                    or entry.get("replaced_by")
                    or entry.get("value_function")
                ):
                    continue
                checked.add(key)
                maximum = (1 << size) - 1
                node = make_node(
                    f"Switch(feature={feature}, ref_id=1, "
                    "related_scope=False, "
                    f"code='var(0x{int(entry['var']):X}, "
                    f"shift={start}, and=0xff)', "
                    f"ranges={{{maximum}: CB(1)}}, default=CB(0))"
                )

                output = generate_switch(node)

                self.assertNotIn(
                    f"var[0x{int(entry['var']):X}",
                    output,
                    f"{feature} var 0x{int(entry['var']):X} "
                    f"shift {start} ({size} bits)",
                )

    def test_maps_va2_variables_using_exact_bitfields(self) -> None:
        examples = (
            ("var(0x10)", "FEAT_INDUSTRYTILES", "extra_callback_info1"),
            (
                "var(0x10, and=0xFF)",
                "FEAT_INDUSTRYTILES",
                "getbits(extra_callback_info1, 0, 8)",
            ),
            (
                "var(0x10, shift=8, and=0xFF)",
                "FEAT_INDUSTRYTILES",
                "getbits(extra_callback_info1, 8, 8)",
            ),
            (
                "var(0x0C, and=0xFF)",
                "FEAT_INDUSTRYTILES",
                "getbits(current_callback, 0, 8)",
            ),
            (
                "var(0x10, and=0xF)",
                "FEAT_INDUSTRYTILES",
                "getbits(extra_callback_info1, 0, 4)",
            ),
            (
                "var(0x5F, shift=8, and=0xFF)",
                "FEAT_TRAINS",
                "getbits(random_bits, 0, 8)",
            ),
            (
                "var(0x40, shift=24, and=0xF)",
                "FEAT_STATIONS",
                "getbits(tile_type, 0, 4)",
            ),
            (
                "var(0x45, shift=24, and=0xFF)",
                "FEAT_INDUSTRIES",
                "var[0x45, 24, 0xFF] /* based on VA2 variable founder_colour1 */",
            ),
            (
                "var(0x10, and=0xA)",
                "FEAT_INDUSTRYTILES",
                "(getbits(extra_callback_info1, 0, 4) & 0xA)",
            ),
            (
                "var(0x9C, shift=0, and=0x1)",
                "FEAT_INDUSTRIES",
                "var[0x9C, 0, 0x1] /* based on VA2 variable transported_last_month_pct_1; NML variable transported_last_month_pct */",
            ),
        )

        for expression, feature, expected in examples:
            with self.subTest(expression=expression):
                formatted, todo = _format_switch_expression(
                    expression, feature
                )
                self.assertEqual(formatted, expected)
                self.assertIsNone(todo)

    def test_rewrites_bare_va2_variables_and_preserves_surrounding_operations(self) -> None:
        examples = (
            (
                "extra_callback_info1_byte",
                "FEAT_INDUSTRYTILES",
                "getbits(extra_callback_info1, 0, 8)",
            ),
            (
                "extra_callback_info1_byte_2",
                "FEAT_INDUSTRYTILES",
                "getbits(extra_callback_info1, 8, 8)",
            ),
            (
                "extra_callback_info1_byte & 0xF",
                "FEAT_INDUSTRYTILES",
                "getbits(extra_callback_info1, 0, 8) & 0xF",
            ),
            (
                '"extra_callback_info1_byte"',
                "FEAT_INDUSTRYTILES",
                '"extra_callback_info1_byte"',
            ),
        )

        for expression, feature, expected in examples:
            with self.subTest(expression=expression):
                formatted, todo = _format_switch_expression(expression, feature)
                self.assertEqual(formatted, expected)
                self.assertIsNone(todo)

    def test_generates_nml_for_bare_va2_variable_names(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY_TILE, ref_id=5, related_scope=False, "
            "code='extra_callback_info1_byte & 0xF', ranges={}, default=Ref(1))"
        )

        output = generate_switch(node)

        self.assertIn(
            "getbits(extra_callback_info1, 0, 8) & 0xF",
            output,
        )
        self.assertNotIn("extra_callback_info1_byte", output)

    def test_va2_scalar_variables_map_through_action2_ranges(self) -> None:
        for feature, variables in VA2_VARIABLE_TABLES.items():
            for name, entry in variables.items():
                with self.subTest(feature=feature, name=name):
                    if entry.get("param_function"):
                        continue

                    formatted, todo = _format_switch_expression(
                        name, feature
                    )

                    self.assertIsNone(todo)
                    if feature == "FEAT_INDUSTRIES" and name in INDUSTRY_VARIABLE_ALIASES:
                        self.assertEqual(formatted, INDUSTRY_VARIABLE_ALIASES[name])
                        continue

                    source_start = int(entry["start"])
                    source_end = source_start + int(entry["size"])
                    source_transform = (
                        entry.get("value_function"),
                        entry.get("value_function_args"),
                        entry.get("param_function"),
                        entry.get("param_function_args"),
                    )
                    candidates = []
                    for target_name, target in ACTION2_VARIABLE_TABLES.get(
                        feature, {}
                    ).items():
                        if target.get("var") != entry.get("var"):
                            continue
                        target_start = int(target.get("start", 0))
                        target_end = target_start + int(target.get("size", 32))
                        if not (
                            target_start <= source_start
                            and source_end <= target_end
                        ):
                            continue
                        if target.get("param_function") or target.get("replaced_by"):
                            continue
                        target_transform = (
                            target.get("value_function"),
                            target.get("value_function_args"),
                            target.get("param_function"),
                            target.get("param_function_args"),
                        )
                        exact = (target_start, target_end) == (
                            source_start,
                            source_end,
                        )
                        if exact and target_transform == source_transform:
                            candidates.append((target_name, target, target_start, target_end))
                        elif source_transform == (None, None, None, None) and target_transform == (
                            None,
                            None,
                            None,
                            None,
                        ):
                            candidates.append((target_name, target, target_start, target_end))

                    if not candidates:
                        self.assertTrue(
                            formatted.startswith("var["),
                            f"{name} has no safe Action2 equivalent: {formatted!r}",
                        )
                        self.assertIn(f"based on VA2 variable {name}", formatted)
                        continue

                    target_name, _, target_start, target_end = min(
                        candidates,
                        key=lambda candidate: (
                            candidate[3] - candidate[2],
                            candidate[2] != source_start,
                            candidate[0],
                        ),
                    )
                    expected = (
                        target_name
                        if (target_start, target_end) == (source_start, source_end)
                        else (
                            f"getbits({target_name}, "
                            f"{source_start - target_start}, "
                            f"{source_end - source_start})"
                        )
                    )
                    self.assertEqual(formatted, expected)

    def test_normalizes_va2_feature_names_before_variable_mapping(self) -> None:
        node = make_node(
            "Switch(feature=TRAIN, ref_id=4, related_scope=False, "
            "code='var(0x5F, shift=8, and=0xFF)', ranges={}, default=Ref(1))"
        )

        output = generate_switch(node)

        self.assertIn("switch(FEAT_TRAINS,", output)
        self.assertIn("random_bits", output)

    def test_decodes_action2_variable_parameters(self) -> None:
        examples = (
            (
                "nearby_tile_animation_frame(240)",
                "FEAT_INDUSTRYTILES",
                "nearby_tile_animation_frame(0, -1)",
            ),
            (
                "nearby_tile_animation_frame(240)",
                "FEAT_INDUSTRIES",
                "nearby_tile_animation_frame(0, 15)",
            ),
            (
                "var(0x61, param=(240))",
                "FEAT_INDUSTRYTILES",
                "nearby_tile_animation_frame(0, -1)",
            ),
            (
                "var(0x63, param=(240))",
                "FEAT_INDUSTRIES",
                "nearby_tile_animation_frame(0, 15)",
            ),
            (
                "other_veh_x_offset(0xF0)",
                "FEAT_TRAINS",
                "other_veh_x_offset(-16)",
            ),
            (
                "var(0x62, param=(240), shift=8)",
                "FEAT_TRAINS",
                "other_veh_x_offset(-16)",
            ),
            (
                "nearest_house_matching_criterion(0x81)",
                "FEAT_HOUSES",
                "nearest_house_matching_criterion(1, SEARCH_HOUSE_BY_GRFID)",
            ),
            (
                "platform_count(0x40)",
                "FEAT_STATIONS",
                "platform_count(PLATFORM_SAME_STATION)",
            ),
            (
                "tile_is_railtype(0x4C524C45)",
                "FEAT_TRAINS",
                "tile_is_railtype(ELRL)",
            ),
            (
                "var(0x63, param=(0x4C524C45), shift=3, and=0x1)",
                "FEAT_TRAINS",
                "tile_is_railtype(ELRL)",
            ),
            (
                "cargo_accepted_nearby_ever(1)",
                "FEAT_HOUSES",
                "cargo_accepted_nearby_ever(CARGO_0x01)",
            ),
            (
                "cargo_accepted_nearby_ever(1, -1, 2)",
                "FEAT_HOUSES",
                "cargo_accepted_nearby_ever(CARGO_0x01, -1, 2)",
            ),
            (
                "var(0x64, param=(1))",
                "FEAT_HOUSES",
                "cargo_accepted_nearby_ever(CARGO_0x01)",
            ),
            (
                "var(0x67, param=(1), shift=16, and=0xFF)",
                "FEAT_INDUSTRIES",
                "var[0x67, 16, 0xFF, 1] /* based on NML variable industry_count */",
            ),
        )

        for expression, feature, expected in examples:
            with self.subTest(expression=expression, feature=feature):
                formatted, todo = _format_switch_expression(expression, feature)
                self.assertEqual(formatted, expected)
                self.assertIsNone(todo)

    def test_action2_parameter_function_categories(self) -> None:
        examples = (
            (
                "nearby_tile_animation_frame(240)",
                "FEAT_INDUSTRYTILES",
                "nearby_tile_animation_frame(0, -1)",
            ),
            (
                "nearby_tile_animation_frame(240)",
                "FEAT_INDUSTRIES",
                "nearby_tile_animation_frame(0, 15)",
            ),
            (
                "other_veh_x_offset(0xF0)",
                "FEAT_TRAINS",
                "other_veh_x_offset(-16)",
            ),
            (
                "nearest_house_matching_criterion(0x81)",
                "FEAT_HOUSES",
                "nearest_house_matching_criterion(1, SEARCH_HOUSE_BY_GRFID)",
            ),
            (
                "platform_count(0x40)",
                "FEAT_STATIONS",
                "platform_count(PLATFORM_SAME_STATION)",
            ),
            (
                "tile_is_railtype(0x4C524C45)",
                "FEAT_TRAINS",
                "tile_is_railtype(ELRL)",
            ),
            (
                "has_badge(0x4C42414C)",
                "FEAT_INDUSTRYTILES",
                "has_badge(LABL)",
            ),
            (
                "production_rate(1)",
                "FEAT_INDUSTRIES",
                "production_rate(CARGO_0x01)",
            ),
            (
                "cargo_accepted_nearby_ever(1)",
                "FEAT_HOUSES",
                "cargo_accepted_nearby_ever(CARGO_0x01)",
            ),
            (
                "industry_layout_count(1, 2)",
                "FEAT_INDUSTRIES",
                "industry_layout_count(1, 2)",
            ),
        )

        for expression, feature, expected in examples:
            with self.subTest(expression=expression, feature=feature):
                formatted, todo = _format_switch_expression(expression, feature)
                self.assertEqual(formatted, expected)
                self.assertIsNone(todo)

    def test_uses_direct_nml_var_syntax_for_unnamed_variables(self) -> None:
        examples = {
            "var(0x02)": "current_month",
            "var(0x02, shift=8, and=0x1F)": "current_day_of_month",
            "var(0x7C, param=(1), shift=24, and=0xFF)":
                "getbits(LOAD_PERM(0x1), 24, 8)",
        }

        for expression, expected in examples.items():
            source = (
                "Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                f"code='{expression}', ranges={{}}, default=Ref(1))"
            )
            call = ast.parse(source).body[0].value
            node = Node("Switch", "direct_var_test", call, 1, source)

            output = generate_switch(node)

            self.assertIn(expected, output)
