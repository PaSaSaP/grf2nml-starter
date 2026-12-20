import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert
from grf2nml.generator.action3 import _collect_switch_callback_names
from grf2nml.parser import parse_file


def convert_source(source: str) -> str:
    with TemporaryDirectory() as tmp:
        input_path = Path(tmp) / "input.py"
        output_path = Path(tmp) / "out.nml"
        input_path.write_text(source, encoding="utf-8")
        convert(str(input_path), str(output_path))
        return output_path.read_text(encoding="utf-8")


def switch_block(output: str, name: str) -> str:
    marker = f"switch(FEAT_INDUSTRIES, SELF, {name},"
    start = output.find(marker)
    if start == -1:
        import re

        pattern = (
            rf"switch\(FEAT_INDUSTRIES, SELF, cb_\w+_\w+_ind_{re.escape(name)},\s*"
        )
        match = re.search(pattern, output)
        if match:
            start = match.start()
        else:
            raise ValueError(f"Switch {name} not found in output")
    end = output.find("\nswitch(", start)
    if end == -1:
        end = len(output)
    return output[start:end]


class CallbackReturnCodeTests(unittest.TestCase):
    def test_simple_location_chain_replaces_documented_code(self) -> None:
        source = "\n".join(
            [
                "loc_child = Switch(feature=INDUSTRY, ref_id=20, "
                "related_scope=False, code='game_mode', "
                "ranges={0x400: CB(0x400), 0x12: CB(0x12)}, default=CB(0))",
                "loc = Switch(feature=INDUSTRY, ref_id=21, "
                "related_scope=False, code='build_type', "
                "ranges={1: loc_child}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=22, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: loc}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[1], default=disp)",
            ]
        )
        output = convert_source(source)
        block = switch_block(output, "loc_child")
        self.assertIn("0x400: return CB_RESULT_LOCATION_ALLOW;", block)
        self.assertIn("0x12: return 18;", block)

    def test_multi_level_and_later_defined_references(self) -> None:
        source = "\n".join(
            [
                "first = Switch(feature=INDUSTRY, ref_id=1, "
                "related_scope=False, code='build_type', "
                "ranges={1: second}, default=CB(0))",
                "second = Switch(feature=INDUSTRY, ref_id=2, "
                "related_scope=False, code='build_type', "
                "ranges={1: third}, default=CB(0))",
                "third = Switch(feature=INDUSTRY, ref_id=3, "
                "related_scope=False, code='build_type', "
                "ranges={0x400: CB(0x400)}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=4, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: first}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[1], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "0x400: return CB_RESULT_LOCATION_ALLOW;",
            switch_block(output, "third"),
        )
        self.assertIn(
            "BUILDTYPE_GAMEPLAY: cb_location_check_switch_ind_second;",
            switch_block(output, "first"),
        )
        self.assertIn(
            "BUILDTYPE_GAMEPLAY: cb_location_check_switch_ind_third;",
            switch_block(output, "second"),
        )

    def test_switch_and_randomswitch_chain(self) -> None:
        source = "\n".join(
            [
                "rand = RandomSwitch(feature=INDUSTRY, ref_id=5, "
                "groups=[rand_target])",
                "rand_target = Switch(feature=INDUSTRY, ref_id=6, "
                "related_scope=False, code='build_type', "
                "ranges={0x400: CB(0x400)}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=7, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: rand}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[1], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "random_switch(FEAT_INDUSTRIES, SELF, cb_location_check_rswitch_ind_rand)",
            output,
        )
        self.assertIn(
            "1: cb_location_check_switch_ind_rand_target;", output
        )
        self.assertIn(
            "0x400: return CB_RESULT_LOCATION_ALLOW;",
            switch_block(output, "rand_target"),
        )

    def test_switch_without_callback_context_keeps_numeric(self) -> None:
        source = "\n".join(
            [
                "plain = Switch(feature=INDUSTRY, ref_id=8, "
                "related_scope=False, code='build_type', "
                "ranges={0x400: CB(0x400)}, default=CB(0))",
            ]
        )
        output = convert_source(source)
        block = switch_block(output, "plain")
        self.assertIn("0x400: return 1024;", block)
        self.assertNotIn("CB_RESULT_LOCATION_ALLOW", block)

    def test_context_not_inferred_from_feature_or_name(self) -> None:
        source = "\n".join(
            [
                "fake_location = Switch(feature=INDUSTRY, ref_id=9, "
                "related_scope=False, code='build_type', "
                "ranges={0x400: CB(0x400)}, default=CB(0))",
            ]
        )
        output = convert_source(source)
        block = switch_block(output, "fake_location")
        self.assertIn("0x400: return 1024;", block)
        self.assertNotIn("CB_RESULT_LOCATION_ALLOW", block)

    def test_shared_switch_with_different_mappings_keeps_numeric(self) -> None:
        source = "\n".join(
            [
                "shared = Switch(feature=INDUSTRY, ref_id=70, "
                "related_scope=False, code='build_type', "
                "ranges={0x400: CB(0x400)}, default=CB(0))",
                "loc_disp = Switch(feature=INDUSTRY, ref_id=71, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: shared}, default=CB(0))",
                "cargo_disp = Switch(feature=INDUSTRY, ref_id=72, "
                "related_scope=False, code='current_callback', "
                "ranges={0x37: shared}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=loc_disp)",
                "Action3(feature=INDUSTRY, ids=[11], default=cargo_disp)",
            ]
        )
        output = convert_source(source)
        block = switch_block(output, "shared")
        self.assertIn("0x400: return 1024;", block)
        self.assertNotIn("CB_RESULT_LOCATION_ALLOW", block)
        self.assertNotIn("CB_RESULT_NO_TEXT", block)

    def test_shared_switch_with_agreement_replaces(self) -> None:
        source = "\n".join(
            [
                "agree = Switch(feature=INDUSTRY, ref_id=39, "
                "related_scope=False, code='build_type', "
                "ranges={0x02: CB(0x02)}, default=CB(0))",
                "disp_a = Switch(feature=INDUSTRY, ref_id=40, "
                "related_scope=False, code='current_callback', "
                "ranges={0x29: agree}, default=CB(0))",
                "disp_b = Switch(feature=INDUSTRY, ref_id=41, "
                "related_scope=False, code='current_callback', "
                "ranges={0x35: agree}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[7], default=disp_a)",
                "Action3(feature=INDUSTRY, ids=[8], default=disp_b)",
            ]
        )
        output = convert_source(source)
        block = switch_block(output, "agree")
        self.assertIn("return CB_RESULT_IND_PROD_DOUBLE;", block)
        self.assertIn("return CB_RESULT_IND_PROD_NO_CHANGE;", block)

    def test_callback_without_code_keeps_numeric(self) -> None:
        source = "\n".join(
            [
                "loc = Switch(feature=INDUSTRY, ref_id=10, "
                "related_scope=False, code='build_type', "
                "ranges={0x02: CB(0x02), 0x400: CB(0x400)}, "
                "default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=11, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: loc}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[1], default=disp)",
            ]
        )
        output = convert_source(source)
        block = switch_block(output, "loc")
        self.assertIn("return 2;", block)
        self.assertIn("0x400: return CB_RESULT_LOCATION_ALLOW;", block)
        self.assertNotIn("CB_RESULT_IND_PROD_DOUBLE", block)

    def test_callback_without_mapping_keeps_numeric(self) -> None:
        source = "\n".join(
            [
                "colour_switch = Switch(feature=INDUSTRY, ref_id=12, "
                "related_scope=False, code='build_type', "
                "ranges={0x400: CB(0x400)}, default=CB(0))",
                "colour_disp = Switch(feature=INDUSTRY, ref_id=13, "
                "related_scope=False, code='current_callback', "
                "ranges={0x14A: colour_switch}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[1], default=colour_disp)",
            ]
        )
        output = convert_source(source)
        block = switch_block(output, "colour_switch")
        self.assertIn("0x400: return 1024;", block)
        self.assertNotIn("CB_RESULT_LOCATION_ALLOW", block)

    def test_cyclic_references(self) -> None:
        source = "\n".join(
            [
                "cycle_a = Switch(feature=INDUSTRY, ref_id=20, "
                "related_scope=False, code='build_type', "
                "ranges={1: cycle_b, 0x400: CB(0x400)}, default=CB(0))",
                "cycle_b = Switch(feature=INDUSTRY, ref_id=21, "
                "related_scope=False, code='build_type', "
                "ranges={1: cycle_a, 0x400: CB(0x400)}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=22, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: cycle_a}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[1], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "0x400: return CB_RESULT_LOCATION_ALLOW;",
            switch_block(output, "cycle_a"),
        )
        self.assertIn(
            "0x400: return CB_RESULT_LOCATION_ALLOW;",
            switch_block(output, "cycle_b"),
        )

    def test_reference_to_later_defined_switch(self) -> None:
        source = "\n".join(
            [
                "early = Switch(feature=INDUSTRY, ref_id=40, "
                "related_scope=False, code='build_type', "
                "ranges={1: late}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=41, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: early}, default=CB(0))",
                "late = Switch(feature=INDUSTRY, ref_id=42, "
                "related_scope=False, code='build_type', "
                "ranges={0x400: CB(0x400)}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[1], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "0x400: return CB_RESULT_LOCATION_ALLOW;",
            switch_block(output, "late"),
        )
        self.assertIn(
            "BUILDTYPE_GAMEPLAY: cb_location_check_switch_ind_late;",
            switch_block(output, "early"),
        )

    def test_case_labels_and_expressions_are_not_replaced(self) -> None:
        source = "\n".join(
            [
                "expr_switch = Switch(feature=INDUSTRY, ref_id=30, "
                "related_scope=False, code='build_type + 0x400', "
                "ranges={0: CB(0x12)}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=31, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: expr_switch}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[1], default=disp)",
            ]
        )
        output = convert_source(source)
        block = switch_block(output, "expr_switch")
        self.assertIn("build_type + 0x400", block)
        self.assertIn("0: return 18;", block)


class CallbackContextCollectorTests(unittest.TestCase):
    def test_shared_none_and_unrelated_switches(self) -> None:
        source = "\n".join(
            [
                "shared = Switch(feature=INDUSTRY, ref_id=70, "
                "related_scope=False, code='build_type', "
                "ranges={0x400: CB(0x400)}, default=CB(0))",
                "loc_disp = Switch(feature=INDUSTRY, ref_id=71, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: shared}, default=CB(0))",
                "cargo_disp = Switch(feature=INDUSTRY, ref_id=72, "
                "related_scope=False, code='current_callback', "
                "ranges={0x37: shared}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=loc_disp)",
                "Action3(feature=INDUSTRY, ids=[11], default=cargo_disp)",
                "plain = Switch(feature=INDUSTRY, ref_id=73, "
                "related_scope=False, code='build_type', "
                "ranges={0x400: CB(0x400)}, default=CB(0))",
                "noncb_default = Switch(feature=INDUSTRY, ref_id=74, "
                "related_scope=False, code='build_type', "
                "ranges={1: noncb_child}, default=CB(0))",
                "noncb_child = Switch(feature=INDUSTRY, ref_id=75, "
                "related_scope=False, code='build_type', "
                "ranges={0x400: CB(0x400)}, default=CB(0))",
                "noncb_disp = Switch(feature=INDUSTRY, ref_id=76, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: noncb_default, 0x22: CB(0)}, "
                "default=noncb_child)",
                "Action3(feature=INDUSTRY, ids=[12], default=noncb_disp)",
            ]
        )
        with TemporaryDirectory() as tmp:
            source_path = Path(tmp) / "input.py"
            source_path.write_text(source, encoding="utf-8")
            nodes = list(parse_file(str(source_path)))
        names = _collect_switch_callback_names(nodes)
        self.assertEqual(
            set(names["shared"]),
            {"location_check", "cargo_subtype_display"},
        )
        self.assertNotIn("plain", names)
        self.assertEqual(set(names["noncb_child"]), {None, "location_check"})


if __name__ == "__main__":
    unittest.main()