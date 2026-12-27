import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.parser import Node, parse_file

from grf2nml.converter import convert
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
                "LOAD_PERM(0x00)",
            ),
            (
                "var(0x7C, param=(3), shift=8, and=0xFF)",
                "getbits(LOAD_PERM(0x03), 8, 8)",
            ),
            (
                "var(0x7C, param=(5), shift=8, and=0x55)",
                "(getbits(LOAD_PERM(0x05), 8, 7) & 0x55)",
            ),
            (
                "var(0x7C, param=(7), shift=24, and=0x80)",
                "(getbits(LOAD_PERM(0x07), 24, 8) & 0x80)",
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
            ("var[0x7D, 0, 0xFFFFFFFF, 3]", "LOAD_TEMP(0x03)"),
            (
                "var[0x7D, 8, 0xFF, 5]",
                "getbits(LOAD_TEMP(0x05), 8, 8)",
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
                "STORE_PERM(LOAD_PERM(0x00), 0x00)",
            ),
            (
                "PSTO(((LOAD_PERM(0) & 0xFF) << 8) + "
                "(LOAD_PERM(0) & 0xFFFF00FF), 0)",
                "STORE_PERM(((LOAD_PERM(0x00) & 0xFF) << 8) | "
                "(LOAD_PERM(0x00) & 0xFFFF00FF), 0x00)",
            ),
            (
                "PSTO(((LOAD_PERM(0) & 0xFF) << 8) + "
                "(LOAD_PERM(0) & 0xFF00), 0)",
                "STORE_PERM(((LOAD_PERM(0x00) & 0xFF) << 8) + "
                "(LOAD_PERM(0x00) & 0xFF00), 0x00)",
            ),
            (
                "PSTO((getbits(LOAD_PERM(0), 8, 8) - 1) * 256 + "
                "(getbits(LOAD_PERM(0), 0, 32) & 0xFFFF00FF), 0)",
                "STORE_PERM(((getbits(LOAD_PERM(0x00), 8, 8) - 1) << 8) + "
                "(LOAD_PERM(0x00) & 0xFFFF00FF), 0x00)",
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
            "STORE_PERM((LOAD_PERM(0x03) & 0xFFFF00FF) | "
            "((getbits(LOAD_PERM(0x03), 8, 8) + 1) << 8), 0x03)",
            output,
        )

    def test_stores_full_persistent_storage_registers_with_psto(self) -> None:
        examples = (
            ("PSTO(0x12345678, 0)", "STORE_PERM(0x12345678, 0x00)"),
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
            (
                "var[0x61, 5, 0x7, 0]",
                "FEAT_INDUSTRIES",
                "getbits(nearby_tile_random_bits(0, 0), 5, 3)",
            ),
            (
                "var[0x61, 0, 0xFF, 0]",
                "FEAT_INDUSTRIES",
                "nearby_tile_random_bits(0, 0)",
            ),
            (
                "var[0x61, 5, 0x7, 240]",
                "FEAT_INDUSTRIES",
                "getbits(nearby_tile_random_bits(0, 15), 5, 3)",
            ),
            (
                "var[0x61, 5, 0x7, 240]",
                "FEAT_INDUSTRYTILES",
                "getbits(nearby_tile_animation_frame(0, -1), 5, 3)",
            ),
            (
                "var[0x61, 0, 0x81, 0]",
                "FEAT_INDUSTRIES",
                "(getbits(nearby_tile_random_bits(0, 0), 0, 8) & 0x81)",
            ),
            (
                "(var[0x61, 5, 0x7, 0] & 1)",
                "FEAT_INDUSTRIES",
                "(getbits(nearby_tile_random_bits(0, 0), 5, 3) & 1)",
            ),
            (
                "var[0x67, 16, 0x7, 1]",
                "FEAT_INDUSTRIES",
                "var[0x67, 16, 0x7, 1] /* based on NML variable industry_count */",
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
                "getbits(LOAD_PERM(0x01), 24, 8)",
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

    def test_maps_documented_global_variables(self) -> None:
        examples = (
            ("var(0x23)", "FEAT_GLOBALVARS", "current_date"),
            ("var(0x24)", "FEAT_GLOBALVARS", "current_year"),
            ("var(0xA3)", "FEAT_GLOBALVARS", "current_date"),
            ("var(0xA4)", "FEAT_GLOBALVARS", "current_year"),
            ("var(0x03)", "FEAT_GLOBALVARS", "climate"),
            ("var(0x83)", "FEAT_GLOBALVARS", "climate"),
            ("var[0x03, 0, 0xFFFFFFFF]", "FEAT_GLOBALVARS", "climate"),
            ("var[0x03]", "FEAT_GLOBALVARS", "climate"),
            ("var[0x23]", "FEAT_GLOBALVARS", "current_date"),
            ("var[0x0B]", "FEAT_GLOBALVARS", "ttdpatch_version"),
            ("var[0x1D]", "FEAT_GLOBALVARS", "ttd_platform"),
            ("var(0x0E)", "FEAT_GLOBALVARS", "traininfo_y_offset"),
            ("var(0x8E)", "FEAT_GLOBALVARS", "traininfo_y_offset"),
            ("var(0x0D)", "FEAT_GLOBALVARS", "current_palette"),
            ("var(0x8D)", "FEAT_GLOBALVARS", "current_palette"),
            ("var(0x1D)", "FEAT_GLOBALVARS", "ttd_platform"),
            ("var(0x9D)", "FEAT_GLOBALVARS", "ttd_platform"),
            ("var(0x21)", "FEAT_GLOBALVARS", "openttd_version"),
            ("var(0xA1)", "FEAT_GLOBALVARS", "openttd_version"),
            ("var(0x0B)", "FEAT_GLOBALVARS", "ttdpatch_version"),
            ("var(0x8B)", "FEAT_GLOBALVARS", "ttdpatch_version"),
            ("var(0x84)", "FEAT_GLOBALVARS", "loading_stage"),
            ("var(0x85)", "FEAT_GLOBALVARS", "ttdpatch_flags"),
            ("var(0x92)", "FEAT_GLOBALVARS", "game_mode"),
            ("var(0xA2)", "FEAT_GLOBALVARS", "difficulty_level"),
            ("var[0x86, 4, 1]", "FEAT_GLOBALVARS", "traffic_side"),
            ("var(0x8A)", "FEAT_GLOBALVARS", "animation_counter"),
            ("var[0x82, 0, 0xFF]", "FEAT_GLOBALVARS", "current_month"),
            ("var[0x82, 8, 0x1F]", "FEAT_GLOBALVARS", "current_day_of_month"),
            ("var[0x82, 15, 1]", "FEAT_GLOBALVARS", "is_leapyear"),
            ("var[0x82, 16, 0x1FF]", "FEAT_GLOBALVARS", "current_day_of_year"),
            ("var[0x02, 0, 0xFF]", "FEAT_GLOBALVARS", "current_month"),
            ("var[0x02, 8, 0x1F]", "FEAT_GLOBALVARS", "current_day_of_month"),
            ("var[0x02, 15, 1]", "FEAT_GLOBALVARS", "is_leapyear"),
            ("var[0x02, 16, 0x1FF]", "FEAT_GLOBALVARS", "current_day_of_year"),
            ("var[0x06, 4, 1]", "FEAT_GLOBALVARS", "traffic_side"),
            ("var[0x0A, 0, 0xFFFF]", "FEAT_GLOBALVARS", "animation_counter"),
            ("var[0x0C, 0, 0xFFFF]", "FEAT_GLOBALVARS", "current_callback"),
            ("var[0x10, 0, 0xFFFFFFFF]", "FEAT_GLOBALVARS", "extra_callback_info1"),
            ("var[0x18, 0, 0xFFFFFFFF]", "FEAT_GLOBALVARS", "extra_callback_info2"),
            ("var[0x1B, 0, 0x3F]", "FEAT_GLOBALVARS", "display_options"),
            ("var[0x1C, 0, 0xFFFFFFFF]", "FEAT_GLOBALVARS", "last_computed_result"),
            ("var[0x20, 0, 0xFF]", "FEAT_GLOBALVARS", "snowline_height"),
            ("var[0x22, 0, 0xFF]", "FEAT_GLOBALVARS", "difficulty_level"),
        )

        for expression, feature, expected in examples:
            with self.subTest(expression=expression):
                formatted, todo = _format_switch_expression(expression, feature)
                self.assertEqual(formatted, expected)
                self.assertIsNone(todo)

    def test_leaves_ambiguous_global_reads_raw(self) -> None:
        expressions = (
            "var[0x02, 0, 0xFFFFFFFF]",
            "var[0x02]",
            "var[0x02, 0, 0xFFFF]",
            "var[0x06, 0, 0xFFFFFFFF]",
            "var[0x06]",
            "var[0x0A, 0, 0xFFFFFFFF]",
            "var[0x0A]",
            "var[0x03, 0, 0xFFFF]",
            "var[0x0C, 0, 0xFFFFFFFF]",
            "var[0x1B, 0, 0xFFFFFFFF]",
            "var[0x20, 0, 0xFFFFFFFF]",
            "var[0x22, 0, 0xFFFFFFFF]",
            "var[0x0D, 0, 0xFFFFFFFF]",
            "var[0x85, 0, 0xFFFFFFFF]",
            "var[0x92, 0, 0xFFFFFFFF]",
            "var[0xA2, 0, 0xFFFFFFFF]",
            "var[0x0E, 0, 0xFFFFFFFF]",
            "var[0x00, 0, 0xFFFFFFFF]",
            "var[0x00]",
            "var[0x01, 0, 0xFFFFFFFF]",
            "var[0x01]",
            "var[0x0F, 0, 0xFFFFFFFF]",
            "var[0x11, 0, 0xFF]",
            "var[0x13, 0, 0xFFFFFFFF]",
            "var[0x1E, 0, 0xFFFFFFFF]",
            "var[0x25, 0, 0xFFFFFFFF]",
            "var[0x86, 0, 0xFFFFFFFF]",
        )

        for expression in expressions:
            with self.subTest(expression=expression):
                formatted, todo = _format_switch_expression(
                    expression, "FEAT_GLOBALVARS"
                )
                self.assertIsNone(todo)
                self.assertTrue(formatted.startswith("var["), formatted)

    def test_global_mapping_is_feature_independent(self) -> None:
        for feature in (
            "FEAT_GLOBALVARS",
            "FEAT_INDUSTRIES",
            "FEAT_TOWNS",
            "FEAT_RAILTYPES",
        ):
            with self.subTest(feature=feature):
                formatted, todo = _format_switch_expression("var(0x23)", feature)
                self.assertEqual(formatted, "current_date")
                self.assertIsNone(todo)

    def test_global_variable_in_generated_switch(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
            "code='var(0x23)', ranges={0: CB(1)}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn("current_date", output)

    def test_global_variable_in_parent_scope_switch(self) -> None:
        node = make_node(
            "ref_1 = Switch(feature=FEAT_INDUSTRYTILES, ref_id=1, "
            "related_scope=True, code='var(0x23)', "
            "ranges={0: CB(0)}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn("switch(FEAT_INDUSTRYTILES, PARENT, ref_1, current_date)", output)


class HouseTownAction2VariableTests(unittest.TestCase):
    def test_house_0x7d_coordinates_map(self) -> None:
        examples = (
            ("var[0x7D, 0, 0xFF, 0xFF]", "relative_x"),
            ("var[0x7D, 8, 0xFF, 0xFF]", "relative_y"),
            ("var[0x7D, 0, 0xFFFF, 0xFF]", "relative_pos"),
            ("var[0x7D, 16, 0xFF, 0xFF]", "house_tile"),
            ("var[0x7D, 24, 0xFF, 0xFF]", "house_type_id"),
            ("var[0x7D, 0, 0xFFFF]", "relative_pos"),
            ("var[0x7D, 16, 0xFF]", "house_tile"),
            ("var[0x7D, 24, 0xFF]", "house_type_id"),
        )
        for expression, expected in examples:
            with self.subTest(expression=expression):
                formatted, todo = _format_switch_expression(
                    expression, "FEAT_HOUSES"
                )
                self.assertEqual(formatted, expected)
                self.assertIsNone(todo)

    def test_house_parent_scope_reads_town_variables(self) -> None:
        node = make_node(
            "ref_1 = Switch(feature=HOUSE, ref_id=1, related_scope=True, "
            "code='var(0x94, 0, 0xFFFF)', ranges={0: CB(1)}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn("town_zone_0_radius_square", output)
        self.assertNotIn("TODO", output)

    def test_towns_variables_map(self) -> None:
        examples = (
            ("var(0x94, 0, 0xFFFF)", "town_zone_0_radius_square"),
            ("var(0xCA, 0, 0xFF)", "percent_transported_passengers"),
            ("var(0x40, 1, 0x01)", "cities_enabled"),
            ("var(0xB6, 0, 0xFFFF)", "num_houses"),
            ("var(0x82, 0, 0xFFFF)", "population"),
            (
                "var(0x61, 0, 0xFFFFFFFF, 1)",
                "this_month_production(CARGO_0x01)",
            ),
        )
        for expression, expected in examples:
            with self.subTest(expression=expression):
                formatted, todo = _format_switch_expression(
                    expression, "FEAT_TOWNS"
                )
                self.assertEqual(formatted, expected)
                self.assertIsNone(todo)

    def test_towns_persistent_storage_is_supported(self) -> None:
        formatted, todo = _format_switch_expression(
            "var(0x7C, param=(0))", "FEAT_TOWNS"
        )
        self.assertEqual(formatted, "LOAD_PERM(0x00)")
        self.assertIsNone(todo)

    def test_legacy_town_persistent_storage_stays_raw(self) -> None:
        formatted, todo = _format_switch_expression(
            "var(0x7C, param=(0))", "TOWN"
        )
        self.assertTrue(formatted.startswith("var[0x7C"))
        self.assertIn("TODO: Persistent Storage", formatted)
        self.assertIsNone(todo)

    def test_industry_0x7d_temp_storage_still_works(self) -> None:
        formatted, todo = _format_switch_expression(
            "var[0x7D, 0, 0xFFFFFFFF, 3]", "FEAT_INDUSTRIES"
        )
        self.assertEqual(formatted, "LOAD_TEMP(0x03)")
        self.assertIsNone(todo)

    def test_va2_house_and_town_tables_include_new_entries(self) -> None:
        houses = VA2_VARIABLE_TABLES["FEAT_HOUSES"]
        self.assertEqual(houses["relative_pos"]["var"], 0x7D)
        self.assertEqual(houses["relative_pos"]["start"], 0)
        self.assertEqual(houses["relative_pos"]["size"], 16)
        self.assertEqual(houses["house_type_id"]["start"], 24)
        self.assertEqual(houses["same_class_count_town"]["start"], 16)
        towns = VA2_VARIABLE_TABLES["FEAT_TOWNS"]
        self.assertEqual(towns["town_zone_0_radius_square"]["var"], 0x94)
        self.assertEqual(towns["percent_transported_passengers"]["var"], 0xCA)
        self.assertEqual(towns["cities_enabled"]["start"], 1)
        self.assertEqual(towns["num_houses"]["var"], 0xB6)

    def test_convert_house_and_town_variables(self) -> None:
        source = (
            "ref_house = Define(feature=HOUSE, id=1, props={'substitute': 1})\n"
            "ref_industry = Define(feature=INDUSTRY, id=2, props={})\n"
            "Switch(feature=HOUSE, ref_id=1, related_scope=False, "
            "code='var[0x7D, 0, 0xFFFF, 0xFF]', "
            "ranges={0: Ref(2)}, default=Ref(2))\n"
            "Switch(feature=INDUSTRY, ref_id=2, related_scope=True, "
            "code='var(0x94, 0, 0xFFFF)', "
            "ranges={0: Ref(1)}, default=Ref(1))\n"
            "Switch(feature=INDUSTRY, ref_id=2, related_scope=True, "
            "code='var(0x7C, param=(0))', "
            "ranges={0: Ref(1)}, default=Ref(1))\n"
        )
        with TemporaryDirectory() as d:
            input_path = Path(d) / "input.py"
            output_path = Path(d) / "output.nml"
            input_path.write_text(source, encoding="utf-8")
            convert(str(input_path), str(output_path))
            output = output_path.read_text(encoding="utf-8")

        self.assertIn("relative_pos", output)
        self.assertIn("town_zone_0_radius_square", output)
        self.assertIn("LOAD_PERM(0x00)", output)
        self.assertNotIn("TODO: Persistent Storage", output)
