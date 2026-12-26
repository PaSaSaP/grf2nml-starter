import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert
from grf2nml.generator.action3 import _collect_switch_callback_names
from grf2nml.parser import parse_file


def convert_source(source: str, cargo_labels=None) -> str:
    with TemporaryDirectory() as tmp:
        input_path = Path(tmp) / "input.py"
        output_path = Path(tmp) / "out.nml"
        input_path.write_text(source, encoding="utf-8")
        convert(str(input_path), str(output_path), cargo_labels=cargo_labels)
        return output_path.read_text(encoding="utf-8")


def switch_block(output: str, name: str, feature: str = "FEAT_INDUSTRIES") -> str:
    marker = f"switch({feature}, SELF, {name},"
    start = output.find(marker)
    if start == -1:
        import re

        abbrev_map = {
            "FEAT_INDUSTRIES": "ind",
            "FEAT_INDUSTRYTILES": "it",
            "FEAT_HOUSES": "obj",
        }
        abbrev = abbrev_map.get(feature, feature.lower())
        pattern = (
            rf"switch\({feature}, SELF, cb_\w+_\w+_{abbrev}_{re.escape(name)},\s*"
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
        self.assertEqual(set(names["noncb_child"]), {"produce_256_ticks", "location_check"})


class TileCheckLocationCheckTests(unittest.TestCase):
    """tile_check używa tego samego mapowania co location_check."""

    def test_tile_check_uses_location_check_mapping(self) -> None:
        source = "\n".join(
            [
                "tile_child = Switch(feature=INDUSTRY_TILE, ref_id=20, "
                "related_scope=False, code='nearby_tile_terrain_type(3, 3)', "
                "ranges={0: CB(0x400), 1: CB(0x402)}, default=CB(0))",
                "tile_disp = Switch(feature=INDUSTRY_TILE, ref_id=21, "
                "related_scope=False, code='current_callback', "
                "ranges={0x2F: tile_child}, default=CB(0))",
                "Action3(feature=INDUSTRY_TILE, ids=[1], default=tile_disp)",
            ]
        )
        output = convert_source(source)
        block = switch_block(
            output, "tile_child", feature="FEAT_INDUSTRYTILES"
        )
        self.assertIn(
            "TILETYPE_NORMAL: return CB_RESULT_LOCATION_ALLOW;", block
        )
        self.assertIn(
            "TILETYPE_DESERT: return CB_RESULT_LOCATION_DISALLOW_ONLY_RAINFOREST;",
            block,
        )

    def test_location_check_mapping_no_regression(self) -> None:
        source = "\n".join(
            [
                "loc_child = Switch(feature=INDUSTRY, ref_id=20, "
                "related_scope=False, code='game_mode', "
                "ranges={0x400: CB(0x400), 0x408: CB(0x408)}, default=CB(0))",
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
        self.assertIn(
            "0x400: return CB_RESULT_LOCATION_ALLOW;", block
        )
        self.assertIn(
            "0x408: return CB_RESULT_LOCATION_DISALLOW_NOT_ON_RIVER;", block
        )


class AnimControlSharedMappingTests(unittest.TestCase):
    """construction_anim i watched_cargo_accepted używają mapowania anim_control."""

    def test_construction_anim_uses_anim_control_mapping(self) -> None:
        source = "\n".join(
            [
                "anim_child = Switch(feature=HOUSE, ref_id=20, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(0xFD), 2: CB(0xFE), 3: CB(0xFF)}, default=CB(0))",
                "anim_disp = Switch(feature=HOUSE, ref_id=21, "
                "related_scope=False, code='current_callback', "
                "ranges={0x1C: anim_child}, default=CB(0))",
                "Action3(feature=HOUSE, ids=[1], default=anim_disp)",
            ]
        )
        output = convert_source(source)
        block = switch_block(output, "anim_child", feature="FEAT_HOUSES")
        self.assertIn(
            "BUILDTYPE_GAMEPLAY: return CB_RESULT_DO_NOTHING;", block
        )
        self.assertIn(
            "BUILDTYPE_GENERATION: return CB_RESULT_START_ANIMATION;", block
        )
        self.assertIn(
            "BUILDTYPE_EDITOR: return CB_RESULT_STOP_ANIMATION;", block
        )

    def test_watched_cargo_accepted_uses_anim_control_mapping(self) -> None:
        source = "\n".join(
            [
                "wc_child = Switch(feature=HOUSE, ref_id=21, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(0xFD)}, default=CB(0))",
                "wc_disp = Switch(feature=HOUSE, ref_id=22, "
                "related_scope=False, code='current_callback', "
                "ranges={0x148: wc_child}, default=CB(0))",
                "Action3(feature=HOUSE, ids=[1], default=wc_disp)",
            ]
        )
        output = convert_source(source)
        block = switch_block(output, "wc_child", feature="FEAT_HOUSES")
        self.assertIn(
            "BUILDTYPE_GAMEPLAY: return CB_RESULT_DO_NOTHING;", block
        )

    def test_anim_control_mapping_no_regression(self) -> None:
        source = "\n".join(
            [
                "anim_child = Switch(feature=HOUSE, ref_id=22, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(0xFE), 2: CB(0xFF)}, default=CB(0))",
                "anim_disp = Switch(feature=HOUSE, ref_id=23, "
                "related_scope=False, code='current_callback', "
                "ranges={0x1B: anim_child}, default=CB(0))",
                "Action3(feature=HOUSE, ids=[1], default=anim_disp)",
            ]
        )
        output = convert_source(source)
        block = switch_block(output, "anim_child", feature="FEAT_HOUSES")
        self.assertIn(
            "BUILDTYPE_GAMEPLAY: return CB_RESULT_START_ANIMATION;", block
        )
        self.assertIn(
            "BUILDTYPE_GENERATION: return CB_RESULT_STOP_ANIMATION;", block
        )


class DifferentSemanticsSameValueTests(unittest.TestCase):
    """Callbacki z tymi samymi wartościami ale różną semantyką
    nie są scalane w jedno mapowanie."""

    def test_cargo_subtype_text_and_start_stop_independent(self) -> None:
        source = "\n".join(
            [
                "cst_child = Switch(feature=INDUSTRY, ref_id=30, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(0x400)}, default=CB(0))",
                "cst_disp = Switch(feature=INDUSTRY, ref_id=31, "
                "related_scope=False, code='current_callback', "
                "ranges={0x37: cst_child}, default=CB(0))",
                "ss_child = Switch(feature=INDUSTRY, ref_id=32, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(0x400)}, default=CB(0))",
                "ss_disp = Switch(feature=INDUSTRY, ref_id=33, "
                "related_scope=False, code='current_callback', "
                "ranges={0x3A: ss_child}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[1], default=cst_disp)",
                "Action3(feature=INDUSTRY, ids=[2], default=ss_disp)",
            ]
        )
class DifferentSemanticsSameValueTests(unittest.TestCase):
    """Callbacki z tymi samymi wartościami ale różną semantyką
    nie są scalane w jedno mapowanie."""

    def test_anim_control_and_anim_next_frame_independent(self) -> None:
        source = "\n".join(
            [
                "ac_child = Switch(feature=HOUSE, ref_id=30, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(0xFE)}, default=CB(0))",
                "ac_disp = Switch(feature=HOUSE, ref_id=31, "
                "related_scope=False, code='current_callback', "
                "ranges={0x1B: ac_child}, default=CB(0))",
                "anf_child = Switch(feature=HOUSE, ref_id=32, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(0xFE)}, default=CB(0))",
                "anf_disp = Switch(feature=HOUSE, ref_id=33, "
                "related_scope=False, code='current_callback', "
                "ranges={0x1A: anf_child}, default=CB(0))",
                "Action3(feature=HOUSE, ids=[1], default=ac_disp)",
                "Action3(feature=HOUSE, ids=[2], default=anf_disp)",
            ]
        )
        output = convert_source(source)
        ac_block = switch_block(output, "ac_child", feature="FEAT_HOUSES")
        anf_block = switch_block(output, "anf_child", feature="FEAT_HOUSES")
        self.assertIn(
            "BUILDTYPE_GAMEPLAY: return CB_RESULT_START_ANIMATION;", ac_block
        )
        self.assertIn(
            "BUILDTYPE_GAMEPLAY: return CB_RESULT_NEXT_FRAME;", anf_block
        )


class FlagsPreservedTests(unittest.TestCase):
    """Dodatkowe flagi i modyfikatory bitowe są zachowywane."""

    def test_location_check_with_extra_bits_keeps_numeric(self) -> None:
        source = "\n".join(
            [
                "loc_child = Switch(feature=INDUSTRY, ref_id=20, "
                "related_scope=False, code='game_mode', "
                "ranges={1: CB(0x401)}, default=CB(0))",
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
        self.assertIn("GAMEMODE_GAME: return CB_RESULT_LOCATION_DISALLOW;", block)

    def test_anim_control_with_unknown_bits_keeps_numeric(self) -> None:
        source = "\n".join(
            [
                "anim_child = Switch(feature=HOUSE, ref_id=20, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(0x1FD)}, default=CB(0))",
                "anim_disp = Switch(feature=HOUSE, ref_id=21, "
                "related_scope=False, code='current_callback', "
                "ranges={0x1B: anim_child}, default=CB(0))",
                "Action3(feature=HOUSE, ids=[1], default=anim_disp)",
            ]
        )
        output = convert_source(source)
        block = switch_block(output, "anim_child", feature="FEAT_HOUSES")
        self.assertIn("BUILDTYPE_GAMEPLAY: return 0x1FD;", block)


class PlainNumbersUnchangedTests(unittest.TestCase):
    """Zwykłe liczby niebędące wartościami zwracanymi callbacku
    nie są zmieniane."""

    def test_plain_number_not_callback_return_unchanged(self) -> None:
        source = "\n".join(
            [
                "plain = Switch(feature=INDUSTRY, ref_id=30, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(0x400)}, default=CB(0))",
            ]
        )
        output = convert_source(source)
        block = switch_block(output, "plain")
        self.assertIn("BUILDTYPE_GAMEPLAY: return 1024;", block)
        self.assertNotIn("CB_RESULT_LOCATION_ALLOW", block)


class LocationCheckCompleteMappingTests(unittest.TestCase):
    """Wszystkie udokumentowane wartosci location_check dla location_check i tile_check."""

    LOCATION_CHECK_VALUES = {
        0x400: "CB_RESULT_LOCATION_ALLOW",
        0x401: "CB_RESULT_LOCATION_DISALLOW",
        0x402: "CB_RESULT_LOCATION_DISALLOW_ONLY_RAINFOREST",
        0x403: "CB_RESULT_LOCATION_DISALLOW_ONLY_DESERT",
        0x404: "CB_RESULT_LOCATION_DISALLOW_ONLY_ABOVE_SNOWLINE",
        0x405: "CB_RESULT_LOCATION_DISALLOW_ONLY_BELOW_SNOWLINE",
        0x406: "CB_RESULT_LOCATION_DISALLOW_NOT_ON_OPEN_SEA",
        0x407: "CB_RESULT_LOCATION_DISALLOW_NOT_ON_CANAL",
        0x408: "CB_RESULT_LOCATION_DISALLOW_NOT_ON_RIVER",
    }

    def test_location_check_all_values(self) -> None:
        """location_check zamienia wszystkie udokumentowane wartosci na nazwy stalych."""
        for value, constant in self.LOCATION_CHECK_VALUES.items():
            with self.subTest(value=value):
                source = "\n".join(
                    [
                        "loc_child = Switch(feature=INDUSTRY, ref_id=20, "
                        "related_scope=False, code='game_mode', "
                        f"ranges={{1: CB(0x{value:03X})}}, default=CB(0))",
                        "loc_disp = Switch(feature=INDUSTRY, ref_id=21, "
                        "related_scope=False, code='current_callback', "
                        "ranges={0x28: loc_child}, default=CB(0))",
                        "Action3(feature=INDUSTRY, ids=[1], default=loc_disp)",
                    ]
                )
                output = convert_source(source)
                block = switch_block(output, "loc_child")
                self.assertIn(
                    f"GAMEMODE_GAME: return {constant};", block
                )

    def test_tile_check_all_values(self) -> None:
        """tile_check zamienia wszystkie udokumentowane wartosci na nazwy stalych."""
        tile_type_keys = [
            "TILETYPE_NORMAL",
            "TILETYPE_DESERT",
            "TILETYPE_SNOW",
            "TILETYPE_RAINFOREST",
            "TILETYPE_TROPIC",
            "TILETYPE_WATER",
            "TILETYPE_OCEAN",
            "TILETYPE_CANAL",
            "TILETYPE_RIVER",
        ]
        for (value, constant), tile_key in zip(
            sorted(self.LOCATION_CHECK_VALUES.items()), tile_type_keys
        ):
            with self.subTest(value=value):
                ranges_str = f"{{{tile_key}: CB(0x{value:03X})}}"
                source = "\n".join(
                    [
                        "tile_child = Switch(feature=INDUSTRY_TILE, ref_id=20, "
                        "related_scope=False, code='nearby_tile_terrain_type(3, 3)', "
                        f"ranges={ranges_str}, default=CB(0))",
                        "tile_disp = Switch(feature=INDUSTRY_TILE, ref_id=21, "
                        "related_scope=False, code='current_callback', "
                        "ranges={0x2F: tile_child}, default=CB(0))",
                        "Action3(feature=INDUSTRY_TILE, ids=[1], default=tile_disp)",
                    ]
                )
                output = convert_source(source)
                block = switch_block(
                    output, "tile_child", feature="FEAT_INDUSTRYTILES"
                )
                self.assertIn(
                    f"{tile_key}: return {constant};", block
                )

    def test_location_check_and_tile_check_share_same_mapping(self) -> None:
        """location_check i tile_check uzywaja tego samego zestawu stalych."""
        for value, constant in self.LOCATION_CHECK_VALUES.items():
            with self.subTest(value=value):
                loc_source = "\n".join(
                    [
                        "loc_child = Switch(feature=INDUSTRY, ref_id=20, "
                        "related_scope=False, code='game_mode', "
                        f"ranges={{1: CB(0x{value:03X})}}, default=CB(0))",
                        "loc_disp = Switch(feature=INDUSTRY, ref_id=21, "
                        "related_scope=False, code='current_callback', "
                        "ranges={0x28: loc_child}, default=CB(0))",
                        "Action3(feature=INDUSTRY, ids=[1], default=loc_disp)",
                    ]
                )
                loc_output = convert_source(loc_source)
                loc_block = switch_block(loc_output, "loc_child")

                tile_source = "\n".join(
                    [
                        "tile_child = Switch(feature=INDUSTRY_TILE, ref_id=20, "
                        "related_scope=False, code='nearby_tile_terrain_type(3, 3)', "
                        f"ranges={{TILETYPE_NORMAL: CB(0x{value:03X})}}, default=CB(0))",
                        "tile_disp = Switch(feature=INDUSTRY_TILE, ref_id=21, "
                        "related_scope=False, code='current_callback', "
                        "ranges={0x2F: tile_child}, default=CB(0))",
                        "Action3(feature=INDUSTRY_TILE, ids=[1], default=tile_disp)",
                    ]
                )
                tile_output = convert_source(tile_source)
                tile_block = switch_block(
                    tile_output, "tile_child", feature="FEAT_INDUSTRYTILES"
                )

                self.assertIn(f"return {constant};", loc_block)
                self.assertIn(f"return {constant};", tile_block)


class ItemGraphicsDefaultTests(unittest.TestCase):
    """Obsługa wpisu default w sekcji graphics item()."""

    def test_industry_default_becomes_produce_256_ticks(self) -> None:
        """Industry z samym default (bez zakresu 0x00) otrzymuje produce_256_ticks."""
        source = "\n".join(
            [
                "ref_100_2 = Switch(feature=INDUSTRY, ref_id=2, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(1)}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=1, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: ref_100_2}, default=ref_100_2)",
                "Action3(feature=INDUSTRY, ids=[1], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "produce_256_ticks: ref_100_2;", output
        )
        self.assertNotIn("default:", output)

    def test_industry_default_stays_default_with_0x00_range(self) -> None:
        """Industry z zakresem 0x00 nie zamienia default na produce_256_ticks."""
        source = "\n".join(
            [
                "ref_100_2 = Switch(feature=INDUSTRY, ref_id=2, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(1)}, default=CB(0))",
                "ref_200_3 = Switch(feature=INDUSTRY, ref_id=3, "
                "related_scope=False, code='build_type', "
                "ranges={2: CB(2)}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=1, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: ref_100_2, 0x00: ref_200_3}, "
                "default=ref_100_2)",
                "Action3(feature=INDUSTRY, ids=[1], default=disp)",
            ]
        )
        output = convert_source(source)
        # Zakres 0x00 jest obecny, więc default zostaje default
        self.assertIn(
            "default: ref_100_2;", output
        )
        self.assertNotIn("produce_256_ticks", output)

    def test_other_feature_default_not_produce_256_ticks(self) -> None:
        """default dla innych feature nie jest automatycznie produce_256_ticks."""
        source = "\n".join(
            [
                "ref_300_4 = Switch(feature=STATION, ref_id=4, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(1)}, default=CB(0))",
                "disp = Switch(feature=STATION, ref_id=5, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: ref_300_4}, default=ref_300_4)",
                "Action3(feature=STATION, ids=[1], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "default: cb_default_switch_sta_ref_300_4;", output
        )
        self.assertNotIn("produce_256_ticks", output)


class CargoCallbackReturnTests(unittest.TestCase):
    """Wyniki cargo_input i cargo_output zamieniane na etykiety cargotype."""

    def _cargo_chain(
        self, callback_id: int, cargo_switch_name: str = "ref_cargo"
    ) -> str:
        return "\n".join(
            [
                f"{cargo_switch_name} = Switch(feature=INDUSTRY, ref_id=251, "
                "related_scope=False, code='getbits(extra_callback_info1, 0, 8)', "
                "ranges={0: CB(16), 1: CB(17)}, default=CB(255))",
                f"ref_disp = Switch(feature=INDUSTRY, ref_id=255, "
                "related_scope=False, code='current_callback', "
                f"ranges={{{callback_id}: {cargo_switch_name}}}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[29], maps={}, default=ref_disp)",
            ]
        )

    def test_cargo_output_returns_cargotype_labels(self) -> None:
        """cargo_output (0x14C) zwraca cargotype(etykieta) zamiast liczby."""
        output = convert_source(
            self._cargo_chain(332),
            cargo_labels={16: "FOOD", 17: "PASS"},
        )
        block = switch_block(output, "ref_cargo")
        self.assertIn("0: return FOOD;", block)
        self.assertIn("1: return PASS;", block)

    def test_cargo_input_returns_cargotype_labels(self) -> None:
        """cargo_input (0x14B) zwraca etykietę cargo zamiast liczby."""
        output = convert_source(
            self._cargo_chain(331, "ref_cargo_in"),
            cargo_labels={16: "FOOD", 17: "PASS"},
        )
        block = switch_block(output, "ref_cargo_in")
        self.assertIn("0: return FOOD;", block)
        self.assertIn("1: return PASS;", block)

    def test_cargo_terminator_255_unchanged(self) -> None:
        """0xFF pozostaje terminatorem, nie zostaje zamienione na symbol cargo."""
        output = convert_source(
            self._cargo_chain(332),
            cargo_labels={16: "FOOD", 17: "PASS"},
        )
        block = switch_block(output, "ref_cargo")
        self.assertIn("return 255;", block)
        self.assertNotIn("cargotype", block)

    def test_cargo_without_cargotable_keeps_numeric(self) -> None:
        """Bez tabeli cargo wyniki pozostają liczbami."""
        output = convert_source(self._cargo_chain(332))
        block = switch_block(output, "ref_cargo")
        self.assertIn("0: return 16;", block)
        self.assertIn("1: return 17;", block)
        self.assertIn("return 255;", block)
        self.assertNotIn("cargotype", block)

    def test_cargo_missing_label_keeps_numeric(self) -> None:
        """Brak etykiety w tabeli tłumaczenia zostawia wartość numeryczną."""
        source = "\n".join(
            [
                "ref_cargo = Switch(feature=INDUSTRY, ref_id=251, "
                "related_scope=False, code='getbits(extra_callback_info1, 0, 8)', "
                "ranges={0: CB(16), 99: CB(99)}, default=CB(255))",
                "ref_disp = Switch(feature=INDUSTRY, ref_id=255, "
                "related_scope=False, code='current_callback', "
                "ranges={332: ref_cargo}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[29], maps={}, default=ref_disp)",
            ]
        )
        output = convert_source(source, cargo_labels={16: "FOOD"})
        block = switch_block(output, "ref_cargo")
        self.assertIn("0: return FOOD;", block)
        self.assertIn("0x63: return 99;", block)

    def test_other_callback_keeps_numeric(self) -> None:
        """Inny callback (stop_accept_cargo, 0x3D) nie używa symbolu cargo."""
        source = "\n".join(
            [
                "ref_stop = Switch(feature=INDUSTRY, ref_id=252, "
                "related_scope=False, code='getbits(extra_callback_info2, 0, 8)', "
                "ranges={0: CB(16)}, default=CB(0))",
                "ref_disp = Switch(feature=INDUSTRY, ref_id=255, "
                "related_scope=False, code='current_callback', "
                "ranges={61: ref_stop}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[29], maps={}, default=ref_disp)",
            ]
        )
        output = convert_source(source, cargo_labels={16: "FOOD"})
        block = switch_block(output, "ref_stop")
        self.assertIn("0: return 16;", block)
        self.assertNotIn("cargotype", block)

    def test_dynamic_result_not_transformed(self) -> None:
        """Nieliterałowy wynik (wywołanie var) nie jest zamieniany."""
        source = "\n".join(
            [
                "ref_cargo = Switch(feature=INDUSTRY, ref_id=251, "
                "related_scope=False, code='getbits(extra_callback_info1, 0, 8)', "
                "ranges={0: CB(var(0x0C))}, default=CB(255))",
                "ref_disp = Switch(feature=INDUSTRY, ref_id=255, "
                "related_scope=False, code='current_callback', "
                "ranges={332: ref_cargo}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[29], maps={}, default=ref_disp)",
            ]
        )
        output = convert_source(
            source, cargo_labels={16: "FOOD"}
        )
        block = switch_block(output, "ref_cargo")
        self.assertIn("0: return var(12);", block)
        self.assertIn("return 255;", block)
        self.assertNotIn("cargotype", block)

    def test_nested_chain_uses_callback_context(self) -> None:
        """Kontekst pochodzi z łańcucha Action3 -> dyspozytor -> switch.

        Tylko switch osiągnięty przez dyspozytor cargo_output dostaje
        symbol cargo; ten sam wynik w switchu obsługiwanym przez inny
        callback pozostaje liczbą.
        """
        source = "\n".join(
            [
                "ref_cargo = Switch(feature=INDUSTRY, ref_id=251, "
                "related_scope=False, code='getbits(extra_callback_info1, 0, 8)', "
                "ranges={0: CB(16)}, default=CB(255))",
                "cargo_disp = Switch(feature=INDUSTRY, ref_id=255, "
                "related_scope=False, code='current_callback', "
                "ranges={332: ref_cargo}, default=CB(0))",
                "ref_loc = Switch(feature=INDUSTRY, ref_id=253, "
                "related_scope=False, code='build_type', "
                "ranges={0: CB(16)}, default=CB(0))",
                "loc_disp = Switch(feature=INDUSTRY, ref_id=256, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: ref_loc}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[29], maps={}, default=cargo_disp)",
                "Action3(feature=INDUSTRY, ids=[30], maps={}, default=loc_disp)",
            ]
        )
        output = convert_source(source, cargo_labels={16: "FOOD"})
        cargo_block = switch_block(output, "ref_cargo")
        loc_block = switch_block(output, "ref_loc")
        self.assertIn("0: return FOOD;", cargo_block)
        self.assertIn("return 255;", cargo_block)
        self.assertNotIn("cargotype", cargo_block)
        self.assertIn("return 16;", loc_block)
        self.assertNotIn("cargotype", loc_block)


if __name__ == "__main__":
    unittest.main()