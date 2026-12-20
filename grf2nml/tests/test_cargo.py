import ast
import unittest

from grf2nml.parser import Node

from grf2nml.generator import (
    generate_action3,
    generate_define,
    generate_node,
)
from grf2nml.main import convert


def make_define(source: str) -> Node:
    call = ast.parse(source).body[0].value
    return Node("Define", None, call, 1, source)


def make_action3(source: str, name: str | None = None) -> Node:
    if name is not None:
        statement = ast.parse(f"{name} = " + source).body[0]
        call = statement.value
    else:
        statement = ast.parse(source).body[0]
        call = statement.value
    return Node("Action3", name, call, 1, source)


def make_switch(source: str, name: str) -> Node:
    statement = ast.parse(f"{name} = " + source).body[0]
    call = statement.value
    return Node("Switch", name, call, 1, source)


def make_global_var(source: str) -> Node:
    call = ast.parse(source).body[0].value
    return Node("GLOBAL_VAR", None, call, 1, source)


def make_define_strings(source: str) -> Node:
    call = ast.parse(source).body[0].value
    return Node("DefineStrings", None, call, 1, source)


class CargoDefineTests(unittest.TestCase):

    def test_maps_basic_cargo_properties(self) -> None:
        node = make_define(
            "Define(feature='CARGO', id=5, props={"
            "'weight': 32, 'base_price': 4322, "
            "'cargo_classes': 0x000A | 0x0014, "
            "'town_growth_effect': 0x0B, "
            "'town_growth_multiplier': 512, "
            "'sprite': 1001})"
        )

        output = generate_define(node)

        self.assertIn("item(FEAT_CARGOS, cargo_5, 5) {", output)
        self.assertIn("weight: 2;", output)
        self.assertIn("price_factor: 105.1054;", output)
        self.assertIn(
            "cargo_classes: bitmask(CC_MAIL, CC_EXPRESS, CC_ARMOURED, CC_BULK);",
            output,
        )
        self.assertIn("town_growth_effect: TOWNGROWTH_FOOD;", output)
        self.assertIn("town_growth_multiplier: 2;", output)
        self.assertIn("sprite: 1001;", output)

    def test_price_factor_precision(self) -> None:
        node = make_define(
            "Define(feature='CARGO', id=0, props={'base_price': 4322})"
        )
        output = generate_define(node)
        self.assertIn("price_factor: 105.1054;", output)

    def test_weight_conversion(self) -> None:
        node = make_define(
            "Define(feature='CARGO', id=0, props={'weight': 48})"
        )
        output = generate_define(node)
        self.assertIn("weight: 3;", output)

    def test_weight_whole_number(self) -> None:
        node = make_define(
            "Define(feature='CARGO', id=0, props={'weight': 16})"
        )
        output = generate_define(node)
        self.assertIn("weight: 1;", output)

    def test_cargo_classes_bitmask(self) -> None:
        node = make_define(
            "Define(feature='CARGO', id=0, props={'cargo_classes': 1})"
        )
        output = generate_define(node)
        self.assertIn("cargo_classes: bitmask(CC_PASSENGERS);", output)

    def test_cargo_classes_empty(self) -> None:
        node = make_define(
            "Define(feature='CARGO', id=0, props={'cargo_classes': 0})"
        )
        output = generate_define(node)
        self.assertIn("cargo_classes: bitmask(NO_CARGO_CLASS);", output)

    def test_town_growth_effect_mapping(self) -> None:
        for value, expected in [
            (0x00, "TOWNGROWTH_PASSENGERS"),
            (0x02, "TOWNGROWTH_MAIL"),
            (0x05, "TOWNGROWTH_GOODS"),
            (0x09, "TOWNGROWTH_WATER"),
            (0x0B, "TOWNGROWTH_FOOD"),
            (0xFF, "TOWNGROWTH_NONE"),
        ]:
            with self.subTest(value=value):
                node = make_define(
                    f"Define(feature='CARGO', id=0, props={{'town_growth_effect': {value}}})"
                )
                output = generate_define(node)
                self.assertIn(f"town_growth_effect: {expected};", output)

    def test_town_growth_multiplier_divides_by_256(self) -> None:
        node = make_define(
            "Define(feature='CARGO', id=0, props={'town_growth_multiplier': 1024})"
        )
        output = generate_define(node)
        self.assertIn("town_growth_multiplier: 4;", output)

    def test_town_growth_multiplier_fractional(self) -> None:
        node = make_define(
            "Define(feature='CARGO', id=0, props={'town_growth_multiplier': 300})"
        )
        output = generate_define(node)
        self.assertIn("town_growth_multiplier: 1.1719;", output)

    def test_new_cargo_sprite(self) -> None:
        node = make_define(
            "Define(feature='CARGO', id=7, props={'sprite': 65535})"
        )
        output = generate_define(node)
        self.assertIn("sprite: NEW_CARGO_SPRITE;", output)

    def test_unsupported_cargo_property_generates_todo(self) -> None:
        node = make_define(
            "Define(feature='CARGO', id=0, props={'unknown_prop': 42})"
        )
        output = generate_define(node)
        self.assertIn(
            "// TODO: Unsupported cargo property 'unknown_prop': 42",
            output,
        )

    def test_maps_bit_number_to_number(self) -> None:
        """bit_number mapuje się na NML number."""
        node = make_define(
            "Define(feature='CARGO', id=0, props={'bit_number': 4})"
        )
        output = generate_define(node)
        self.assertIn("number: 4;", output)
        self.assertNotIn("TODO:", output)

    def test_maps_one_text_to_units_of_cargo(self) -> None:
        """one_text (TextID) mapuje się na units_of_cargo jako stała NML."""
        node = make_define(
            "Define(feature='CARGO', id=0, props={'one_text': 83})"
        )
        output = generate_define(node)
        self.assertIn("units_of_cargo: TTD_STR_ITEMS;", output)
        self.assertNotIn("TODO:", output)

    def test_maps_many_text_to_items_of_cargo(self) -> None:
        """many_text (TextID) mapuje się na items_of_cargo jako stała NML."""
        node = make_define(
            "Define(feature='CARGO', id=0, props={'many_text': 115})"
        )
        output = generate_define(node)
        self.assertIn("items_of_cargo: TTD_STR_QUANTITY_LIVESTOCK;", output)
        self.assertNotIn("TODO:", output)

    def test_maps_label_bytes_to_cargo_label(self) -> None:
        """label (bytes) dekoduje się na cargo_label jako ciąg znaków."""
        node = make_define(
            "Define(feature='CARGO', id=0, props={'label': b'LVST'})"
        )
        output = generate_define(node)
        self.assertIn('cargo_label: "LVST";', output)
        self.assertNotIn("TODO:", output)


class CargoAction3Tests(unittest.TestCase):

    def _make_nodes_with_action2(self, default_name: str, ref_id: int) -> list[Node]:
        action3 = make_action3(
            f"Action3(feature='CARGO', ids=[3], default={default_name})"
        )
        switch = make_switch(
            f"Switch(feature='VEHICLE', ref_id={ref_id}, code='1', ranges={{0: 1}}, default=1)",
            default_name,
        )
        return [switch, action3]

    def test_cargo_action3_generates_graphics_block(self) -> None:
        nodes = self._make_nodes_with_action2("ref_42_1", 42)
        action3 = nodes[-1]
        output = generate_action3(action3, nodes)
        self.assertIn("item(FEAT_CARGOS, cargo_3, 3) {", output)
        self.assertIn("    graphics {", output)
        self.assertIn("        default: ref_42_1;", output)

    def test_cargo_action3_skips_declared_cargo(self) -> None:
        node = make_action3(
            "Action3(feature='CARGO', ids=[3], default=ref_42_1)"
        )
        declared = {("FEAT_CARGOS", "3")}
        output = generate_action3(
            node, [node], declared_items=declared
        )
        self.assertEqual(output, "")

    def test_cargo_action3_mixed_declared_and_undeclared(self) -> None:
        nodes = self._make_nodes_with_action2("ref_42_1", 42)
        action3 = make_action3(
            "Action3(feature='CARGO', ids=[3, 5], default=ref_42_1)"
        )
        all_nodes = nodes + [action3]
        declared = {("FEAT_CARGOS", "3")}
        output = generate_action3(
            action3, all_nodes, declared_items=declared
        )
        self.assertIn("cargo_5", output)
        self.assertNotIn("cargo_3", output)


class CargoMergeTests(unittest.TestCase):

    def test_define_with_new_cargo_sprite_resolves_action3_graphics(self) -> None:
        action3_node = make_action3(
            "Action3(feature='CARGO', ids=[9], default=ref_100_1)"
        )
        switch_node = make_switch(
            "Switch(feature='VEHICLE', ref_id=100, code='1', ranges={0: 1}, default=1)",
            "ref_100_1",
        )
        define_node = make_define(
            "Define(feature='CARGO', id=9, props={'sprite': 65535, 'weight': 32})"
        )

        define_output = generate_define(
            define_node,
            all_nodes=[define_node, switch_node, action3_node],
        )
        self.assertIn("item(FEAT_CARGOS, cargo_9, 9) {", define_output)
        self.assertIn("sprite: NEW_CARGO_SPRITE;", define_output)
        self.assertIn("    graphics {", define_output)
        self.assertIn("        default: ref_100_1;", define_output)

        action3_output = generate_action3(
            action3_node,
            [define_node, switch_node, action3_node],
            declared_items={("FEAT_CARGOS", "9")},
        )
        self.assertEqual(action3_output, "")

    def test_define_generates_item_and_action3_skips(self) -> None:
        define_node = make_define(
            "Define(feature='CARGO', id=9, props={'sprite': 65535, 'weight': 32})"
        )
        action3_node = make_action3(
            "Action3(feature='CARGO', ids=[9], default=ref_100_1)"
        )
        switch_node = make_switch(
            "Switch(feature='VEHICLE', ref_id=100, code='1', ranges={0: 1}, default=1)",
            "ref_100_1",
        )

        define_output = generate_define(
            define_node, all_nodes=[define_node, switch_node, action3_node]
        )
        self.assertIn("item(FEAT_CARGOS, cargo_9, 9) {", define_output)
        self.assertIn("sprite: NEW_CARGO_SPRITE;", define_output)

        action3_output = generate_action3(
            action3_node,
            [define_node, switch_node, action3_node],
            declared_items={("FEAT_CARGOS", "9")},
        )
        self.assertEqual(action3_output, "")


class GlobalVarDefineStringsTests(unittest.TestCase):

    def test_global_var_generates_stub(self) -> None:
        node = make_global_var("GLOBAL_VAR(id=0, name='test_var')")
        output = generate_node(node, [node])
        self.assertIn("TODO", output)
        self.assertIn("GLOBAL_VAR", output)

    def test_define_global_var_generates_single_todo_no_item(self) -> None:
        node = make_define(
            "Define(feature='GLOBAL_VAR', id=36, props={'lang_cases': {1: b't'}})"
        )
        output = generate_define(node)
        self.assertIn(
            "// TODO: GLOBAL_VAR definition (id=36) is not supported", output
        )
        self.assertNotIn("item(", output)
        self.assertNotIn("property {", output)
        self.assertNotIn("lang_cases", output)

    def test_define_strings_generates_no_output(self) -> None:
        node = make_define_strings("DefineStrings(id=0)")
        output = generate_node(node, [node])
        self.assertEqual(output, "")

    def test_define_strings_ignored_between_other_elements(self) -> None:
        define_strings = make_define_strings("DefineStrings(id=0)")
        cargo_define = make_define(
            "Define(feature='CARGO', id=5, props={'weight': 32})"
        )
        all_nodes = [
            cargo_define,
            define_strings,
            cargo_define,
        ]
        output = generate_node(cargo_define, all_nodes)
        self.assertIn("item(FEAT_CARGOS, cargo_5, 5) {", output)
        self.assertNotIn("DefineStrings", output)
        self.assertNotIn("TODO", output)

    def test_other_unsupported_elements_still_generate_todo(self) -> None:
        node = make_global_var("GLOBAL_VAR(id=0, name='test_var')")
        output = generate_node(node, [node])
        self.assertIn("TODO", output)
        self.assertIn("GLOBAL_VAR", output)


class CargoConvertIntegrationTests(unittest.TestCase):

    def _convert(self, source: str) -> str:
        from tempfile import TemporaryDirectory
        from pathlib import Path

        with TemporaryDirectory() as directory:
            input_path = Path(directory) / "cargo.py"
            output_path = Path(directory) / "output.nml"
            input_path.write_text(source, encoding="utf-8")
            convert(str(input_path), str(output_path))
            return output_path.read_text(encoding="utf-8")

    def test_convert_cargo_define_and_action3(self) -> None:
        source = "\n".join(
            [
                "Define(feature='CARGO', id=12, props={"
                "'weight': 48, 'base_price': 4322, "
                "'cargo_classes': 0x000A | 0x0014, "
                "'town_growth_effect': 0x0B, "
                "'town_growth_multiplier': 512, "
                "'sprite': 1001})",
                "ref_200_1 = Switch(feature='VEHICLE', ref_id=200, "
                "code='1', ranges={0: 1}, default=1)",
                "Action3(feature='CARGO', ids=[12], default=ref_200_1)",
            ]
        )
        output = self._convert(source)
        self.assertIn("item(FEAT_CARGOS, cargo_12, 12) {", output)
        self.assertIn("price_factor: 105.1054;", output)
        self.assertIn("weight: 3;", output)
        self.assertIn("town_growth_effect: TOWNGROWTH_FOOD;", output)
        self.assertIn("town_growth_multiplier: 2;", output)
        self.assertIn("sprite: 1001;", output)

    def test_convert_cargo_new_cargo_sprite_with_action3(self) -> None:
        source = "\n".join(
            [
                "Define(feature='CARGO', id=13, props={'sprite': 65535})",
                "ref_300_1 = Switch(feature='VEHICLE', ref_id=300, "
                "code='1', ranges={0: 1}, default=1)",
                "Action3(feature='CARGO', ids=[13], default=ref_300_1)",
            ]
        )
        output = self._convert(source)
        self.assertIn("item(FEAT_CARGOS, cargo_13, 13) {", output)
        self.assertIn("sprite: NEW_CARGO_SPRITE;", output)
        self.assertIn("    graphics {", output)
        self.assertIn("        default: ref_300_1;", output)

    def test_convert_global_var_stub(self) -> None:
        source = "GLOBAL_VAR(id=0, name='global_var_0')"
        output = self._convert(source)
        self.assertIn("TODO", output)
        self.assertIn("GLOBAL_VAR", output)

    def test_convert_define_strings_generates_no_output(self) -> None:
        source = "DefineStrings(id=0)"
        output = self._convert(source)
        self.assertEqual(
            output,
            "/// Generated by grf2nml-starter\n"
            "/// This is a partial conversion. Review every TODO before compiling.\n"
            "\n",
        )
        self.assertNotIn("DefineStrings", output)
