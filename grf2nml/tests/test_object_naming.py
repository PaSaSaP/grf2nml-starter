import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert
from grf2nml.generator.action3 import (
    _build_object_new_names,
    _collect_object_callback_names,
    _collect_switch_callback_names,
    _feature_abbreviation,
)
from grf2nml.generator.constants import FEATURE_ABBREVIATIONS
from grf2nml.parser import parse_file


def convert_source(source: str) -> str:
    with TemporaryDirectory() as tmp:
        input_path = Path(tmp) / "input.py"
        output_path = Path(tmp) / "out.nml"
        input_path.write_text(source, encoding="utf-8")
        convert(str(input_path), str(output_path))
        return output_path.read_text(encoding="utf-8")


def find_block(output: str, pattern: str) -> str:
    match = re.search(pattern, output)
    if match is None:
        raise AssertionError(f"Pattern not found in output: {pattern}")
    start = match.start()
    end = output.find("\nswitch(", start)
    if end == -1:
        end = len(output)
    return output[start:end]


class FeatureAbbreviationTests(unittest.TestCase):
    def test_feature_abbreviations(self) -> None:
        self.assertEqual(FEATURE_ABBREVIATIONS["FEAT_INDUSTRYTILES"], "it")
        self.assertEqual(FEATURE_ABBREVIATIONS["FEAT_INDUSTRIES"], "ind")
        self.assertEqual(FEATURE_ABBREVIATIONS["FEAT_TRAINS"], "veh")
        self.assertEqual(FEATURE_ABBREVIATIONS["FEAT_STATIONS"], "sta")
        self.assertEqual(FEATURE_ABBREVIATIONS["FEAT_OBJECTS"], "obj")


class SwitchRenameTests(unittest.TestCase):
    """1. Zmiana nazwy switcha w callbacku."""

    def test_switch_renamed_with_callback_context(self) -> None:
        source = "\n".join(
            [
                "disp = Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                "code='current_callback', ranges={0x28: target}, default=CB(0))",
                "target = Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, cb_location_check_switch_ind_target,",
            output,
        )
        self.assertNotIn("switch(FEAT_INDUSTRIES, SELF, target,", output)

    def test_switch_without_callback_keeps_original_name(self) -> None:
        source = "\n".join(
            [
                "plain = Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
            ]
        )
        output = convert_source(source)
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, plain,", output)
        self.assertNotIn("cb_", output)


class RandomSwitchRenameTests(unittest.TestCase):
    """2. Zmiana nazwy random_switch w callbacku."""

    def test_random_switch_renamed_with_callback_context(self) -> None:
        source = "\n".join(
            [
                "rand_target = Switch(feature=INDUSTRY, ref_id=6, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(1)}, default=CB(0))",
                "rand = RandomSwitch(feature=INDUSTRY, ref_id=5, "
                "groups=[rand_target])",
                "disp = Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                "code='current_callback', ranges={0x28: rand}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "random_switch(FEAT_INDUSTRIES, SELF, cb_location_check_rswitch_ind_rand)",
            output,
        )
        self.assertNotIn("random_switch(FEAT_INDUSTRIES, SELF, rand)", output)


class SpriteLayoutRenameTests(unittest.TestCase):
    """3. Zmiana nazwy spritelayoutu osiągalnego z callbacku."""

    def test_spritelayout_renamed_with_callback_context(self) -> None:
        source = "\n".join(
            [
                "ref_0_12 = SpriteLayout(feature=INDUSTRY_TILE, ref_id=12, "
                "ground=ImageFile('ground.png'))",
                "ref_2_4 = Switch(feature=INDUSTRY_TILE, ref_id=4, "
                "related_scope=False, code='getbits(terrain_type, 0, 3)', "
                "ranges={0: ref_0_12}, default=ref_0_12)",
                "disp = Switch(feature=INDUSTRY_TILE, ref_id=3, related_scope=False, "
                "code='current_callback', ranges={0x2F: ref_2_4}, default=CB(0))",
                "Action3(feature=INDUSTRY_TILE, ids=[10], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "random_switch(FEAT_INDUSTRIES, SELF, cb_location_check_rswitch_ind_rand)",
            output,
        )
        self.assertNotIn("random_switch(FEAT_INDUSTRIES, SELF, rand)", output)


class SpriteLayoutRenameTests(unittest.TestCase):
    """3. Zmiana nazwy spritelayoutu osiągalnego z callbacku."""

    def test_spritelayout_renamed_with_callback_context(self) -> None:
        import ast

        from grf2nml.parser import Node
        from grf2nml.generator.sprites import generate_sprite_layout

        call = ast.parse(
            "SpriteLayout(feature=INDUSTRY_TILE, ref_id=12)"
        ).body[0].value
        node = Node("SpriteLayout", "ref_0_12", call, 12, "source")
        result = generate_sprite_layout(
            node,
            [],
            object_new_names={
                "ref_0_12": "cb_tile_check_tilelayout_it_ref_0_12"
            },
        )
        self.assertIn(
            "/// TODO: Sprite layout cb_tile_check_tilelayout_it_ref_0_12 ",
            result,
        )

    def test_spritelayout_without_callback_keeps_original_name(self) -> None:
        import ast

        from grf2nml.parser import Node
        from grf2nml.generator.sprites import generate_sprite_layout

        call = ast.parse(
            "SpriteLayout(feature=INDUSTRY_TILE, ref_id=12)"
        ).body[0].value
        node = Node("SpriteLayout", "plain_layout", call, 12, "source")
        result = generate_sprite_layout(node, [], object_new_names=None)
        self.assertIn("/// TODO: Sprite layout plain_layout ", result)


class MultiLevelChainTests(unittest.TestCase):
    """4. Propagacja kontekstu przez wielopoziomowy łańcuch switchy."""

    def test_multi_level_chain_propagates_context(self) -> None:
        source = "\n".join(
            [
                "leaf = Switch(feature=INDUSTRY, ref_id=3, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "mid = Switch(feature=INDUSTRY, ref_id=2, related_scope=False, "
                "code='build_type', ranges={1: leaf}, default=CB(0))",
                "root = Switch(feature=INDUSTRY, ref_id=1, related_scope=False, "
                "code='build_type', ranges={1: mid}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                "code='current_callback', ranges={0x28: root}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=disp)",
            ]
        )
        output = convert_source(source)
        expected = "cb_location_check_switch_ind_"
        self.assertIn(f"switch(FEAT_INDUSTRIES, SELF, {expected}root,", output)
        self.assertIn(f"switch(FEAT_INDUSTRIES, SELF, {expected}mid,", output)
        self.assertIn(f"switch(FEAT_INDUSTRIES, SELF, {expected}leaf,", output)
        self.assertIn(
            f"BUILDTYPE_GAMEPLAY: {expected}mid;",
            find_block(output, r"switch\(FEAT_INDUSTRIES, SELF, cb_\w+_\w+_ind_root,"),
        )
        self.assertIn(
            f"BUILDTYPE_GAMEPLAY: {expected}leaf;",
            find_block(output, r"switch\(FEAT_INDUSTRIES, SELF, cb_\w+_\w+_ind_mid,"),
        )


class SwitchAndRandomSwitchComboTests(unittest.TestCase):
    """5. Propagacja przez kombinacje switch i random_switch."""

    def test_switch_to_random_switch_propagates(self) -> None:
        source = "\n".join(
            [
                "rand_target = Switch(feature=INDUSTRY, ref_id=6, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(1)}, default=CB(0))",
                "rand = RandomSwitch(feature=INDUSTRY, ref_id=5, "
                "groups=[rand_target])",
                "disp = Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                "code='current_callback', ranges={0x28: rand}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "random_switch(FEAT_INDUSTRIES, SELF, cb_location_check_rswitch_ind_rand)",
            output,
        )
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, cb_location_check_switch_ind_rand_target,",
            output,
        )
        self.assertIn(
            "1: cb_location_check_switch_ind_rand_target;",
            find_block(
                output,
                r"random_switch\(FEAT_INDUSTRIES, SELF, cb_\w+_\w+_ind_rand\)",
            ),
        )


class DifferentCallbacksAndFeaturesTests(unittest.TestCase):
    """6. Różne callbacki i feature'y."""

    def test_location_callback_industry_tiles(self) -> None:
        source = "\n".join(
            [
                "child = Switch(feature=INDUSTRY_TILE, ref_id=2, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY_TILE, ref_id=1, related_scope=False, "
                "code='current_callback', ranges={0x2F: child}, default=CB(0))",
                "Action3(feature=INDUSTRY_TILE, ids=[10], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "switch(FEAT_INDUSTRYTILES, SELF, cb_tile_check_switch_it_child,",
            output,
        )

    def test_random_prod_change_industries(self) -> None:
        source = "\n".join(
            [
                "target = Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                "code='current_callback', ranges={0x29: target}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, cb_random_prod_change_switch_ind_target,",
            output,
        )


class ForwardReferenceTests(unittest.TestCase):
    """7. Forward references."""

    def test_forward_reference_renamed(self) -> None:
        source = "\n".join(
            [
                "disp = Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                "code='current_callback', ranges={0x28: target}, default=CB(0))",
                "target = Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, cb_location_check_switch_ind_target,",
            output,
        )


class SharedSwitchUnambiguousTests(unittest.TestCase):
    """8. Współdzielony switch z jednoznacznym kontekstem."""

    def test_shared_switch_single_context_renamed(self) -> None:
        source = "\n".join(
            [
                "shared = Switch(feature=INDUSTRY, ref_id=70, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "disp1 = Switch(feature=INDUSTRY, ref_id=71, related_scope=False, "
                "code='current_callback', ranges={0x28: shared}, default=CB(0))",
                "disp2 = Switch(feature=INDUSTRY, ref_id=72, related_scope=False, "
                "code='current_callback', ranges={0x28: shared}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=disp1)",
                "Action3(feature=INDUSTRY, ids=[11], default=disp2)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, cb_location_check_switch_ind_shared,",
            output,
        )


class SharedSwitchAmbiguousTests(unittest.TestCase):
    """9. Współdzielony switch z niejednoznacznym kontekstem."""

    def test_shared_switch_ambiguous_context_keeps_original_name(self) -> None:
        source = "\n".join(
            [
                "shared = Switch(feature=INDUSTRY, ref_id=70, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "loc_disp = Switch(feature=INDUSTRY, ref_id=71, related_scope=False, "
                "code='current_callback', ranges={0x28: shared}, default=CB(0))",
                "cargo_disp = Switch(feature=INDUSTRY, ref_id=72, related_scope=False, "
                "code='current_callback', ranges={0x37: shared}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=loc_disp)",
                "Action3(feature=INDUSTRY, ids=[11], default=cargo_disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, shared,", output)
        self.assertNotIn("cb_.*switch_ind_shared", output)


class ObjectsWithoutCallbackTests(unittest.TestCase):
    """10. Obiekty bez kontekstu callbacku zachowuja nazwy."""

    def test_objects_without_callback_keep_original_names(self) -> None:
        source = "\n".join(
            [
                "plain = Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "plain_rand = RandomSwitch(feature=INDUSTRY, ref_id=9, groups=[plain])",
                "plain_layout = SpriteLayout(feature=INDUSTRY_TILE, ref_id=12, "
                "ground=ImageFile('ground.png'))",
            ]
        )
        output = convert_source(source)
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, plain,", output)
        self.assertIn("random_switch(FEAT_INDUSTRIES, SELF, plain_rand)", output)
        self.assertNotIn("cb_", output)


class SpritesetNotRenamedTests(unittest.TestCase):
    """11. Brak zmian nazw spritesetów."""

    def test_spriteset_names_unchanged(self) -> None:
        source = "\n".join(
            [
                "spriteset = FileSprite('sprite.png')",
                "disp = Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                "code='current_callback', ranges={0x28: CB(0)}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertNotIn("cb_", output)


class ReferenceCorrectnessTests(unittest.TestCase):
    """12. Poprawność wszystkich referencji po zmianie nazw."""

    def test_references_use_new_names(self) -> None:
        source = "\n".join(
            [
                "child = Switch(feature=INDUSTRY, ref_id=2, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "parent = Switch(feature=INDUSTRY, ref_id=1, related_scope=False, "
                "code='build_type', ranges={1: child}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                "code='current_callback', ranges={0x28: parent}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=disp)",
            ]
        )
        output = convert_source(source)
        parent_new = "cb_location_check_switch_ind_parent"
        child_new = "cb_location_check_switch_ind_child"
        self.assertIn(
            f"switch(FEAT_INDUSTRIES, SELF, {parent_new},", output
        )
        self.assertIn(
            f"switch(FEAT_INDUSTRIES, SELF, {child_new},", output
        )
        self.assertIn(
            f"BUILDTYPE_GAMEPLAY: {child_new};",
            find_block(
                output,
                rf"switch\(FEAT_INDUSTRIES, SELF, {re.escape(parent_new)},",
            ),
        )
        self.assertIn(f"0x28: {parent_new};", output)


class CollectorDirectTests(unittest.TestCase):
    def test_collect_object_callback_names_ambiguous_shared(self) -> None:
        source = "\n".join(
            [
                "shared = Switch(feature=INDUSTRY, ref_id=70, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "loc_disp = Switch(feature=INDUSTRY, ref_id=71, related_scope=False, "
                "code='current_callback', ranges={0x28: shared}, default=CB(0))",
                "cargo_disp = Switch(feature=INDUSTRY, ref_id=72, related_scope=False, "
                "code='current_callback', ranges={0x37: shared}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=loc_disp)",
                "Action3(feature=INDUSTRY, ids=[11], default=cargo_disp)",
            ]
        )
        with TemporaryDirectory() as tmp:
            source_path = Path(tmp) / "input.py"
            source_path.write_text(source, encoding="utf-8")
            nodes = list(parse_file(str(source_path)))
        names = _collect_object_callback_names(nodes)
        self.assertEqual(
            {n for n in names["shared"] if n is not None},
            {"location_check", "cargo_subtype_display"},
        )

    def test_build_object_new_names_skips_ambiguous(self) -> None:
        source = "\n".join(
            [
                "shared = Switch(feature=INDUSTRY, ref_id=70, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "loc_disp = Switch(feature=INDUSTRY, ref_id=71, related_scope=False, "
                "code='current_callback', ranges={0x28: shared}, default=CB(0))",
                "cargo_disp = Switch(feature=INDUSTRY, ref_id=72, related_scope=False, "
                "code='current_callback', ranges={0x37: shared}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=loc_disp)",
                "Action3(feature=INDUSTRY, ids=[11], default=cargo_disp)",
            ]
        )
        with TemporaryDirectory() as tmp:
            source_path = Path(tmp) / "input.py"
            source_path.write_text(source, encoding="utf-8")
            nodes = list(parse_file(str(source_path)))
        names = _collect_object_callback_names(nodes)
        new_names = _build_object_new_names(nodes, names)
        self.assertNotIn("shared", new_names)


class GeneralSharedSwitchContextTests(unittest.TestCase):
    """Ogólne rozpoznawanie kontekstu dla współdzielonych switchy (wiele definicji)."""

    def test_many_definitions_same_context_renamed(self) -> None:
        lines = [
            "shared = Switch(feature=INDUSTRY_TILE, ref_id=31, "
            "related_scope=False, code='build_type', ranges={1: CB(1)}, default=CB(0))",
        ]
        for i in range(1, 6):
            lines.append(
                f"disp{i} = Switch(feature=INDUSTRY_TILE, ref_id={100 + i}, "
                f"related_scope=False, code='current_callback', "
                f"ranges={{0x2F: shared}}, default=CB(0))"
            )
        for i in range(1, 6):
            lines.append(f"Action3(feature=INDUSTRY_TILE, ids=[{i}], default=disp{i})")
        output = convert_source("\n".join(lines))
        self.assertIn("cb_tile_check_switch_it_shared", output)
        self.assertNotIn("switch(FEAT_INDUSTRYTILES, SELF, shared,", output)

    def test_layout_and_switch_same_context_renamed(self) -> None:
        source = "\n".join(
            [
                "shared = Switch(feature=INDUSTRY_TILE, ref_id=31, "
                "related_scope=False, code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "lay = SpriteLayout(feature=INDUSTRY_TILE, ref_id=12, "
                "ground=ImageFile('g.png'), ranges={0x100: shared}, default=shared)",
                "disp = Switch(feature=INDUSTRY_TILE, ref_id=7, related_scope=False, "
                "code='current_callback', ranges={0x2F: lay}, default=CB(0))",
                "Action3(feature=INDUSTRY_TILE, ids=[10], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn("cb_tile_check_switch_it_shared", output)

    def test_two_different_contexts_keeps_original(self) -> None:
        source = "\n".join(
            [
                "shared = Switch(feature=INDUSTRY, ref_id=70, "
                "related_scope=False, code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "loc_disp = Switch(feature=INDUSTRY, ref_id=71, related_scope=False, "
                "code='current_callback', ranges={0x28: shared}, default=CB(0))",
                "cargo_disp = Switch(feature=INDUSTRY, ref_id=72, related_scope=False, "
                "code='current_callback', ranges={0x37: shared}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=loc_disp)",
                "Action3(feature=INDUSTRY, ids=[11], default=cargo_disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, shared,", output)
        self.assertNotIn("cb_tile_check_switch_ind_shared", output)

    def test_nested_paths_same_context_renamed(self) -> None:
        source = "\n".join(
            [
                "leaf = Switch(feature=INDUSTRY, ref_id=3, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "mid = Switch(feature=INDUSTRY, ref_id=2, related_scope=False, "
                "code='build_type', ranges={1: leaf}, default=CB(0))",
                "disp_a = Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                "code='current_callback', ranges={0x28: mid}, default=CB(0))",
                "disp_b = Switch(feature=INDUSTRY, ref_id=9, related_scope=False, "
                "code='current_callback', ranges={0x28: mid}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=disp_a)",
                "Action3(feature=INDUSTRY, ids=[11], default=disp_b)",
            ]
        )
        output = convert_source(source)
        self.assertIn("cb_location_check_switch_ind_leaf", output)

    def test_nested_paths_different_contexts_keeps_original(self) -> None:
        source = "\n".join(
            [
                "leaf = Switch(feature=INDUSTRY, ref_id=3, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "disp_a = Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                "code='current_callback', ranges={0x28: leaf}, default=CB(0))",
                "disp_b = Switch(feature=INDUSTRY, ref_id=9, related_scope=False, "
                "code='current_callback', ranges={0x29: leaf}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=disp_a)",
                "Action3(feature=INDUSTRY, ids=[11], default=disp_b)",
            ]
        )
        output = convert_source(source)
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, leaf,", output)

    def test_no_context_keeps_original(self) -> None:
        source = "\n".join(
            [
                "plain = Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
            ]
        )
        output = convert_source(source)
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, plain,", output)


class SwitchNamingDiagnosticTests(unittest.TestCase):
    """Diagnostyczne komentarze dla switchy bez nazwy callbackowej."""

    def test_no_context_comment(self) -> None:
        source = "\n".join(
            [
                "plain = Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
            ]
        )
        output = convert_source(source)
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, plain,", output)
        self.assertIn("// Switch plain: no callback name - no callback context", output)

    def test_ambiguous_context_comment(self) -> None:
        source = "\n".join(
            [
                "shared = Switch(feature=INDUSTRY, ref_id=70, "
                "related_scope=False, code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "loc_disp = Switch(feature=INDUSTRY, ref_id=71, related_scope=False, "
                "code='current_callback', ranges={0x28: shared}, default=CB(0))",
                "cargo_disp = Switch(feature=INDUSTRY, ref_id=72, related_scope=False, "
                "code='current_callback', ranges={0x37: shared}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=loc_disp)",
                "Action3(feature=INDUSTRY, ids=[11], default=cargo_disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, shared,", output)
        self.assertIn(
            "// Switch shared: no callback name - ambiguous callback contexts: cargo_subtype_display, location_check",
            output,
        )

    def test_context_lost_on_path_comment(self) -> None:
        source = "\n".join(
            [
                "shared = Switch(feature=INDUSTRY, ref_id=70, "
                "related_scope=False, code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=71, related_scope=False, "
                "code='current_callback', ranges={0x7FFF: shared, 0x7FFE: shared}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, shared,", output)
        self.assertIn("// Switch shared: no callback name - context lost on all paths", output)

    def test_same_context_multiple_paths_renamed_no_comment(self) -> None:
        lines = [
            "shared = Switch(feature=INDUSTRY_TILE, ref_id=31, "
            "related_scope=False, code='build_type', ranges={1: CB(1)}, default=CB(0))",
        ]
        for i in range(1, 4):
            lines.append(
                f"disp{i} = Switch(feature=INDUSTRY_TILE, ref_id={100 + i}, "
                f"related_scope=False, code='current_callback', "
                f"ranges={{0x2F: shared}}, default=CB(0))"
            )
        for i in range(1, 4):
            lines.append(f"Action3(feature=INDUSTRY_TILE, ids=[{i}], default=disp{i})")
        output = convert_source("\n".join(lines))
        self.assertIn("cb_tile_check_switch_it_shared", output)
        self.assertNotIn("// Switch shared: no callback name", output)


class SharedSwitchDefaultContextTests(unittest.TestCase):
    """Naprawa: switch, który jest domyslnym 'default' Action3 bez dyspozytora,
    nie może dostawać kontekstu 'default' jeśli jego realne użycia to jeden callback.
    """

    def test_many_cargo_users_default_action3_does_not_poison(self) -> None:
        # ref_242_10: wiele uzyć w cargo_amount_accept, odwołuje się do ref_238_8.
        # Dodatkowo jest domyslnym 'default' Action3 BEZ dyspozytora (spurious default).
        source = "\n".join(
            [
                "ref_242_10 = Switch(feature=INDUSTRY_TILE, ref_id=242, "
                "related_scope=False, code='build_type', "
                "ranges={BUILDTYPE_GAMEPLAY: ref_238_8}, default=CB(4095))",
                "ref_238_8 = Switch(feature=INDUSTRY_TILE, ref_id=238, "
                "related_scope=False, code='current_date - build_date', "
                "ranges={0x00: CB(0), 0x5D: CB(0)}, default=CB(4095))",
                "cargo1 = Switch(feature=INDUSTRY_TILE, ref_id=100, "
                "related_scope=False, code='current_callback', "
                "ranges={0x2B: ref_242_10}, default=CB(0))",
                "cargo2 = Switch(feature=INDUSTRY_TILE, ref_id=101, "
                "related_scope=False, code='current_callback', "
                "ranges={0x2B: ref_242_10}, default=CB(0))",
                "Action3(feature=INDUSTRY_TILE, ids=[1], default=cargo1)",
                "Action3(feature=INDUSTRY_TILE, ids=[2], default=cargo2)",
                "Action3(feature=INDUSTRY_TILE, ids=[3], default=ref_242_10)",
            ]
        )
        output = convert_source(source)
        self.assertIn("cb_cargo_amount_accept_switch_it_ref_242_10", output)
        self.assertIn(
            "cb_cargo_amount_accept_switch_it_ref_238_8", output
        )
        self.assertNotIn("no callback name - ambiguous", output)

    def test_same_callback_multiple_paths_renamed(self) -> None:
        source = "\n".join(
            [
                "shared = Switch(feature=INDUSTRY, ref_id=70, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(1)}, default=CB(0))",
                "d1 = Switch(feature=INDUSTRY, ref_id=71, related_scope=False, "
                "code='current_callback', ranges={0x28: shared}, default=CB(0))",
                "d2 = Switch(feature=INDUSTRY, ref_id=72, related_scope=False, "
                "code='current_callback', ranges={0x28: shared}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=d1)",
                "Action3(feature=INDUSTRY, ids=[11], default=d2)",
            ]
        )
        output = convert_source(source)
        self.assertIn("cb_location_check_switch_ind_shared", output)
        self.assertNotIn("// Switch shared: no callback name", output)

    def test_truly_shared_different_callbacks_keeps_original(self) -> None:
        source = "\n".join(
            [
                "shared = Switch(feature=INDUSTRY, ref_id=70, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(1)}, default=CB(0))",
                "loc = Switch(feature=INDUSTRY, ref_id=71, related_scope=False, "
                "code='current_callback', ranges={0x28: shared}, default=CB(0))",
                "cargo = Switch(feature=INDUSTRY, ref_id=72, related_scope=False, "
                "code='current_callback', ranges={0x37: shared}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=loc)",
                "Action3(feature=INDUSTRY, ids=[11], default=cargo)",
            ]
        )
        output = convert_source(source)
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, shared,", output)
        self.assertIn(
            "// Switch shared: no callback name - ambiguous callback contexts: "
            "cargo_subtype_display, location_check",
            output,
        )

    def test_multi_level_nesting_same_context(self) -> None:
        source = "\n".join(
            [
                "leaf = Switch(feature=INDUSTRY, ref_id=3, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "mid = Switch(feature=INDUSTRY, ref_id=2, related_scope=False, "
                "code='build_type', ranges={1: leaf}, default=CB(0))",
                "root = Switch(feature=INDUSTRY, ref_id=1, related_scope=False, "
                "code='build_type', ranges={1: mid}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                "code='current_callback', ranges={0x28: root}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn("cb_location_check_switch_ind_leaf", output)
        self.assertIn("cb_location_check_switch_ind_mid", output)
        self.assertIn("cb_location_check_switch_ind_root", output)

    def test_child_extra_context_does_not_affect_parent(self) -> None:
        # mid ma dodatkowe uzycie w location_check, ale root (jego parent)
        # ma tylko cargo_input i nie może dostać kontekstu location_check.
        source = "\n".join(
            [
                "mid = Switch(feature=INDUSTRY, ref_id=3, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
                "root = Switch(feature=INDUSTRY, ref_id=1, related_scope=False, "
                "code='build_type', ranges={1: mid}, default=CB(0))",
                "cargo = Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                "code='current_callback', ranges={0x14b: root}, default=CB(0))",
                "loc = Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
                "code='current_callback', ranges={0x28: mid}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[10], default=cargo)",
                "Action3(feature=INDUSTRY, ids=[11], default=loc)",
            ]
        )
        output = convert_source(source)
        # root: tylko cargo_input (przypadek poprawny)
        self.assertIn("cb_cargo_input_switch_ind_root", output)
        # mid: rzeczywiście ambigous (cargo_input przez root + location_check),
        # ale root nie powinien być złamaną przez mid.
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, mid,", output)
        self.assertIn(
            "// Switch mid: no callback name - ambiguous callback contexts: "
            "cargo_input, location_check",
            output,
        )

    def test_no_context_keeps_original_with_comment(self) -> None:
        source = "\n".join(
            [
                "plain = Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
                "code='build_type', ranges={1: CB(1)}, default=CB(0))",
            ]
        )
        output = convert_source(source)
        self.assertIn("switch(FEAT_INDUSTRIES, SELF, plain,", output)
        self.assertIn(
            "// Switch plain: no callback name - no callback context", output
        )


def _switch_contexts(source: str) -> dict[str, frozenset]:
    with TemporaryDirectory() as tmp:
        input_path = Path(tmp) / "input.py"
        input_path.write_text(source, encoding="utf-8")
        nodes = list(parse_file(str(input_path)))
    names = _collect_switch_callback_names(nodes)
    return {
        node.name: names.get(node.name, frozenset())
        for node in nodes
        if node.kind == "Switch" and node.name
    }


class DispatcherBoundaryContextTests(unittest.TestCase):
    def test_graphics_dispatcher_plain_dependency_no_leak(self) -> None:
        # A -> D -> S (graphics dispatcher). T -> S jako zwykła zależność.
        # B -> U -> T, gdzie U.default=T daje T kontekst "default".
        # Bez poprawki "default" przeciekałby przez T->S do S i jej sub-switchy.
        source = "\n".join(
            [
                "sub_a = Switch(feature=INDUSTRY_TILE, ref_id=300, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(1)}, default=CB(0))",
                "sub_b = Switch(feature=INDUSTRY_TILE, ref_id=301, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(2)}, default=CB(0))",
                "S = Switch(feature=INDUSTRY_TILE, ref_id=1, "
                "related_scope=False, code='current_callback', "
                "ranges={0x2B: sub_a, 0x37: sub_b}, default=CB(0))",
                "D = Switch(feature=INDUSTRY_TILE, ref_id=2, "
                "related_scope=False, code='current_callback', "
                "ranges={0x2B: S}, default=CB(0))",
                "Action3(feature=INDUSTRY_TILE, ids=[1], default=D)",
                "T = Switch(feature=INDUSTRY_TILE, ref_id=3, "
                "related_scope=False, code='build_type', "
                "ranges={1: S}, default=CB(0))",
                "U = Switch(feature=INDUSTRY_TILE, ref_id=4, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: T}, default=T)",
                "Action3(feature=INDUSTRY_TILE, ids=[2], default=U)",
            ]
        )
        contexts = _switch_contexts(source)
        self.assertEqual(contexts["S"], frozenset({"cargo_amount_accept"}))
        self.assertEqual(contexts["sub_a"], frozenset({"cargo_amount_accept"}))
        self.assertEqual(contexts["sub_b"], frozenset({"cargo_amount_accept"}))
        # T nadal ma swojego legalnego "default" jako domysł U.
        self.assertIn("default", contexts["T"])
        self.assertNotIn("cargo_amount_accept", contexts["T"])
        self.assertNotIn(
            "ambiguous callback contexts: cargo_amount_accept, default",
            convert_source(source),
        )

    def test_large_multiple_plain_deps_into_boundary_no_leak(self) -> None:
        source = "\n".join(
            [
                "sub_a = Switch(feature=INDUSTRY_TILE, ref_id=300, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(1)}, default=CB(0))",
                "sub_b = Switch(feature=INDUSTRY_TILE, ref_id=301, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(2)}, default=CB(0))",
                "S = Switch(feature=INDUSTRY_TILE, ref_id=1, "
                "related_scope=False, code='current_callback', "
                "ranges={0x2B: sub_a, 0x37: sub_b}, default=CB(0))",
                "D = Switch(feature=INDUSTRY_TILE, ref_id=2, "
                "related_scope=False, code='current_callback', "
                "ranges={0x2B: S}, default=CB(0))",
                "Action3(feature=INDUSTRY_TILE, ids=[1], default=D)",
                "P1 = Switch(feature=INDUSTRY_TILE, ref_id=11, "
                "related_scope=False, code='build_type', "
                "ranges={1: S}, default=CB(0))",
                "P2 = Switch(feature=INDUSTRY_TILE, ref_id=12, "
                "related_scope=False, code='build_type', "
                "ranges={1: S}, default=CB(0))",
                "P3 = Switch(feature=INDUSTRY_TILE, ref_id=13, "
                "related_scope=False, code='build_type', "
                "ranges={1: S}, default=CB(0))",
                "U1 = Switch(feature=INDUSTRY_TILE, ref_id=21, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: P1}, default=P1)",
                "U2 = Switch(feature=INDUSTRY_TILE, ref_id=22, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: P2}, default=P2)",
                "U3 = Switch(feature=INDUSTRY_TILE, ref_id=23, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: P3}, default=P3)",
                "Action3(feature=INDUSTRY_TILE, ids=[2], default=U1)",
                "Action3(feature=INDUSTRY_TILE, ids=[3], default=U2)",
                "Action3(feature=INDUSTRY_TILE, ids=[4], default=U3)",
            ]
        )
        contexts = _switch_contexts(source)
        for name in ("S", "sub_a", "sub_b"):
            self.assertEqual(contexts[name], frozenset({"cargo_amount_accept"}))
        # Plain switchy P1..P3 zachowują swoje legalne "default".
        for name in ("P1", "P2", "P3"):
            self.assertIn("default", contexts[name])
            self.assertNotIn("cargo_amount_accept", contexts[name])

    def test_legitimate_default_still_supported(self) -> None:
        # "default" nie może być arbitralnie odfiltrowany: domysł dispatchera
        # wskazujący na zwykły switch nadal musi dawać kontekst "default".
        source = "\n".join(
            [
                "T = Switch(feature=INDUSTRY_TILE, ref_id=50, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(1)}, default=CB(0))",
                "U = Switch(feature=INDUSTRY_TILE, ref_id=51, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: T}, default=T)",
                "Action3(feature=INDUSTRY_TILE, ids=[1], default=U)",
            ]
        )
        contexts = _switch_contexts(source)
        self.assertIn("default", contexts["T"])
        output = convert_source(source)
        self.assertIn("cb_default_switch_it_T", output)

    def test_plain_shared_switch_stays_ambiguous(self) -> None:
        # Zwykly switch wspoldzielony przez dwa dispatchere z roznymi
        # kontekstami nadal ma byc ambigous (nie blokujmy nadmiarowo).
        # 0x14b = cargo_input, 0x28 = location_check dla FEAT_INDUSTRY.
        source = "\n".join(
            [
                "S = Switch(feature=INDUSTRY, ref_id=1, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(1)}, default=CB(0))",
                "D1 = Switch(feature=INDUSTRY, ref_id=2, "
                "related_scope=False, code='current_callback', "
                "ranges={0x14b: S}, default=CB(0))",
                "D2 = Switch(feature=INDUSTRY, ref_id=3, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: S}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[1], default=D1)",
                "Action3(feature=INDUSTRY, ids=[2], default=D2)",
            ]
        )
        contexts = _switch_contexts(source)
        self.assertEqual(
            contexts["S"],
            frozenset({"cargo_input", "location_check"}),
        )

    def test_shared_via_multiple_paths_single_context_renamed(self) -> None:
        source = "\n".join(
            [
                "S = Switch(feature=INDUSTRY_TILE, ref_id=1, "
                "related_scope=False, code='build_type', "
                "ranges={1: CB(1)}, default=CB(0))",
                "D1 = Switch(feature=INDUSTRY_TILE, ref_id=2, "
                "related_scope=False, code='current_callback', "
                "ranges={0x2B: S}, default=CB(0))",
                "D2 = Switch(feature=INDUSTRY_TILE, ref_id=3, "
                "related_scope=False, code='current_callback', "
                "ranges={0x2B: S}, default=CB(0))",
                "P1 = Switch(feature=INDUSTRY_TILE, ref_id=4, "
                "related_scope=False, code='build_type', "
                "ranges={1: S}, default=CB(0))",
                "Action3(feature=INDUSTRY_TILE, ids=[1], default=D1)",
                "Action3(feature=INDUSTRY_TILE, ids=[2], default=D2)",
                "Action3(feature=INDUSTRY_TILE, ids=[3], default=P1)",
            ]
        )
        contexts = _switch_contexts(source)
        self.assertEqual(contexts["S"], frozenset({"cargo_amount_accept"}))
        self.assertIn("cb_cargo_amount_accept_switch_it_S", convert_source(source))


if __name__ == "__main__":
    unittest.main()
