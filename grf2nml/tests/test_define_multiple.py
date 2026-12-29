import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.converter import convert
from grf2nml.generator import generate_node
from grf2nml.parser import parse_file


def run_define_multiple(source: str) -> str:
    with TemporaryDirectory() as d:
        p = Path(d) / "dm.py"
        p.write_text(source, encoding="utf-8")
        nodes = list(parse_file(str(p)))
    return generate_node(nodes[0], nodes)


class DefineMultipleExpansionTests(unittest.TestCase):
    def test_basic_expansion_ids(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=33, count=3, props={'anim_speed': [2, 2, 2]})"
        out = run_define_multiple(src)
        self.assertIn("industry_tile_33", out)
        self.assertIn("industry_tile_34", out)
        self.assertIn("industry_tile_35", out)

    def test_property_values_assigned_per_index(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=10, count=2, props={'substitute_type': [35, 36]})"
        out = run_define_multiple(src)
        self.assertIn("substitute: 35;", out)
        self.assertIn("substitute: 36;", out)

    def test_multiple_properties_order(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=1, count=1, props={'substitute_type': [5], 'anim_speed': [3]})"
        out = run_define_multiple(src)
        self.assertIn("substitute: 5;", out)
        self.assertIn("animation_speed: 3;", out)

    def test_count_one(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=7, count=1, props={'anim_speed': [2]})"
        out = run_define_multiple(src)
        self.assertIn("industry_tile_7", out)
        self.assertEqual(out.count("item(FEAT_INDUSTRYTILES"), 1)

    def test_empty_props(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=5, count=2, props={})"
        out = run_define_multiple(src)
        self.assertIn("industry_tile_5", out)
        self.assertIn("industry_tile_6", out)

    def test_nested_values_preserved(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=1, count=1, props={'x': [[1, 2], [3, 4]]})"
        out = run_define_multiple(src)
        # nested list indexed only outer -> value is [3,4]? Actually count=1 so index 0 -> [1,2]
        self.assertIn("[1, 2]", out) or self.assertIn("1, 2", out)

    def test_two_features_train(self):
        src = "DefineMultiple(feature=TRAIN, first_id=1, count=2, props={'introduction_date': [100, 200]})"
        out = run_define_multiple(src)
        self.assertIn("item(FEAT_TRAINS", out)

    def test_industry_tile_example(self):
        src = """DefineMultiple(feature=INDUSTRY_TILE, first_id=33, count=7, props={'substitute_type': [35, 35, 35, 36, 37, 38, 36]})
"""
        out = run_define_multiple(src)
        for i in range(33, 40):
            self.assertIn("industry_tile_%d" % i, out)
        self.assertEqual(out.count("item(FEAT_INDUSTRYTILES"), 7)

    def test_unsupported_feature_todo(self):
        src = "DefineMultiple(feature=UNKNOWN_FEATURE, first_id=1, count=2, props={'a': [1, 2]})"
        out = run_define_multiple(src)
        self.assertIn("TODO", out)

    def test_invalid_length(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=1, count=3, props={'a': [1, 2]})"
        out = run_define_multiple(src)
        self.assertIn("TODO", out)

    def test_count_zero(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=1, count=0, props={'a': []})"
        out = run_define_multiple(src)
        self.assertEqual(out.strip(), "")


def run_convert_house(source: str, cargo_table=None) -> str:
    with TemporaryDirectory() as d:
        inp = Path(d) / "input.py"
        out = Path(d) / "output.nml"
        inp.write_text(source, encoding="utf-8")
        convert(str(inp), str(out), cargo_table=cargo_table)
        return out.read_text(encoding="utf-8")


def run_generate_house(source: str, cargo_table=None) -> str:
    with TemporaryDirectory() as d:
        p = Path(d) / "input.py"
        p.write_text(source, encoding="utf-8")
        nodes = list(parse_file(str(p)))
    return generate_node(nodes[0], nodes, cargo_labels=cargo_table)


HOUSE_PROPS = {
    "substitute": [7, 9],
    "flags": [8, 0],
    "availability_years": [65340, 65340],
    "population": [140, 0],
    "mail_mult": [22, 0],
    "passengers_acceptance": [3, 3],
    "mail_acceptance": [2, 2],
    "goods_acceptance": [2, 8],
    "authority_impact": [150, 150],
    "removal_cost_mult": [180, 180],
    "name": [56328, 56328],
    "availability_mask": [63496, 0],
    "cb_flags1": [1, 0],
    "probability": [32, 0],
    "cb_flags2": [2, 0],
    "accepted_cargo": [4278321408, 4278518528],
    "min_life": [20, 20],
    "min_year": [1980, 1980],
}


CARGO_TABLE = {0: "COALS", 1: "MAIL", 2: "PAPER", 3: "LIQUOR", 5: "FRUIT"}
HOUSE_SINGLE_PROPS = {key: value[0] for key, value in HOUSE_PROPS.items()}
HOUSE_ITEM9_PROPS = {key: value[1] for key, value in HOUSE_PROPS.items()}
HOUSE_MULTI_PROPS_ONE = {key: [value[0]] for key, value in HOUSE_PROPS.items()}


class HouseDefineMultipleTests(unittest.TestCase):
    def test_special_formats_and_zero_emission(self):
        src = f"DefineMultiple(feature=HOUSE, first_id=8, count=2, props={HOUSE_PROPS!r})"
        out = run_convert_house(src)
        self.assertIn("item(FEAT_HOUSES, house_8, -1, HOUSE_SIZE_1X2)", out)
        self.assertIn("item(FEAT_HOUSES, house_9, -1, HOUSE_SIZE_1X1)", out)
        self.assertEqual(out.count("item(FEAT_HOUSES"), 2)
        self.assertIn("substitute: 7;", out)
        self.assertIn("substitute: 9;", out)
        self.assertIn("years_available: [1980, 0xFFFF];", out)
        self.assertIn(
            "availability_mask: [bitmask(TOWNZONE_INNER_SUBURB), "
            "bitmask(CLIMATE_TEMPERATE, CLIMATE_ARCTIC, CLIMATE_TROPIC, "
            "CLIMATE_TOYLAND, ABOVE_SNOWLINE)];",
            out,
        )
        self.assertIn("availability_mask: [0, 0];", out)
        self.assertIn(
            "// TODO: callback_flags is deprecated (original value: "
            "bitmask(HOUSE_CBF_BUILD, HOUSE_CBF_CARGO_PRODUCTION)), "
            "manual verification required",
            out,
        )
        self.assertIn(
            "// TODO: callback_flags is deprecated (original value: 0), "
            "manual verification required",
            out,
        )
        self.assertNotIn("callback_flags:", out)
        self.assertIn("probability: 2.0;", out)
        self.assertIn("probability: 0.0;", out)
        self.assertIn("population: 140;", out)
        self.assertIn("population: 0;", out)
        self.assertIn("mail_multiplier: 22;", out)
        self.assertIn("mail_multiplier: 0;", out)
        self.assertIn("minimum_lifetime: 20;", out)
        self.assertIn("[[CARGO_0x00, 3], [CARGO_0x01, 2], [CARGO_0x02, 2]]", out)
        self.assertIn("[[CARGO_0x00, 3], [CARGO_0x03, 2], [CARGO_0x05, 8]]", out)
        self.assertIn("name: string(STR_HOUSE_DC08);", out)
        self.assertIn("name: string(STR_HOUSE_DC08);", out)

    def test_count_one_emits_zeros(self):
        src = (
            "DefineMultiple(feature=HOUSE, first_id=20, count=1, props={"
            "'substitute': [7], 'flags': [0], 'extra_flags': [0], "
            "'availability_years': [65340], 'population': [0], "
            "'mail_mult': [0], 'passengers_acceptance': [0], "
            "'mail_acceptance': [0], 'goods_acceptance': [0], "
            "'authority_impact': [0], 'removal_cost_mult': [0], "
            "'name': [56328], 'availability_mask': [0], "
            "'cb_flags1': [0], 'probability': [16], 'cb_flags2': [0], "
            "'accepted_cargo': [4278321408], 'min_life': [0], "
            "'min_year': [1980]})"
        )
        out = run_convert_house(src)
        self.assertIn("item(FEAT_HOUSES, house_20, -1, HOUSE_SIZE_1X2)", out)
        self.assertEqual(out.count("item(FEAT_HOUSES"), 1)
        self.assertIn("substitute: 7;", out)
        self.assertIn("population: 0;", out)
        self.assertIn("mail_multiplier: 0;", out)
        self.assertIn("availability_mask: [0, 0];", out)
        self.assertIn(
            "// TODO: callback_flags is deprecated (original value: 0), "
            "manual verification required",
            out,
        )
        self.assertNotIn("callback_flags:", out)
        self.assertIn("probability: 1.0;", out)
        self.assertIn("minimum_lifetime: 0;", out)

    def test_larger_count_per_index(self):
        src = (
            "DefineMultiple(feature=HOUSE, first_id=8, count=3, props={"
            "'substitute': [7, 10, 9], 'flags': [0, 0, 0], "
            "'availability_years': [65340, 65340, 65340], "
            "'population': [1, 2, 3], 'mail_mult': [0, 0, 0], "
            "'passengers_acceptance': [3, 3, 3], "
            "'mail_acceptance': [2, 2, 2], "
            "'goods_acceptance': [2, 8, 2], "
            "'authority_impact': [0, 0, 0], "
            "'removal_cost_mult': [0, 0, 0], "
            "'name': [56328, 56328, 56328], "
            "'availability_mask': [0, 0, 0], "
            "'cb_flags1': [0, 0, 0], 'probability': [0, 0, 0], "
            "'cb_flags2': [0, 0, 0], "
            "'accepted_cargo': [4278321408, 4278518528, 4278321408], "
            "'min_life': [0, 0, 0], 'min_year': [1980, 1980, 1980]})"
        )
        out = run_convert_house(src)
        self.assertEqual(out.count("item(FEAT_HOUSES"), 3)
        self.assertIn("item(FEAT_HOUSES, house_10, -1, HOUSE_SIZE_1X1)", out)
        self.assertIn("population: 3;", out)
        self.assertIn("probability: 0.0;", out)
        self.assertIn(
            "[[CARGO_0x00, 3], [CARGO_0x01, 2], [CARGO_0x02, 2]]",
            out,
        )
        self.assertIn(
            "[[CARGO_0x00, 3], [CARGO_0x03, 2], [CARGO_0x05, 8]]",
            out,
        )

    def test_malformed_length_stub(self):
        src = (
            "DefineMultiple(feature=HOUSE, first_id=8, count=2, props={"
            "'substitute': [7, 8], 'population': [1]})"
        )
        out = run_convert_house(src)
        self.assertIn("TODO", out)
        self.assertNotIn("item(FEAT_HOUSES", out)

    def test_building_flags_extra_flags(self):
        src = (
            "DefineMultiple(feature=HOUSE, first_id=30, count=1, props={"
            "'substitute': [30], "
            "'flags': [0xE2], "
            "'extra_flags': [0x0E]})"
        )
        out = run_convert_house(src)
        self.assertIn(
            "building_flags: bitmask(HOUSE_FLAG_NOT_SLOPED, "
            "HOUSE_FLAG_ANIMATE, HOUSE_FLAG_CHURCH, HOUSE_FLAG_STADIUM, "
            "HOUSE_FLAG_PROTECTED, HOUSE_FLAG_SYNC_CALLBACK, "
            "HOUSE_FLAG_RANDOM_ANIMATION);",
            out,
        )

    def test_building_flags_order_independent(self):
        src = (
            "DefineMultiple(feature=HOUSE, first_id=35, count=1, props={"
            "'substitute': [30], "
            "'extra_flags': [0x0E], "
            "'flags': [0xE2]})"
        )
        out = run_convert_house(src)
        self.assertEqual(out.count("building_flags:"), 1)
        self.assertIn(
            "building_flags: bitmask(HOUSE_FLAG_NOT_SLOPED, "
            "HOUSE_FLAG_ANIMATE, HOUSE_FLAG_CHURCH, HOUSE_FLAG_STADIUM, "
            "HOUSE_FLAG_PROTECTED, HOUSE_FLAG_SYNC_CALLBACK, "
            "HOUSE_FLAG_RANDOM_ANIMATION);",
            out,
        )

    def test_unknown_extra_flags_bit_todo(self):
        src = (
            "DefineMultiple(feature=HOUSE, first_id=31, count=1, props={"
            "'substitute': [31], 'flags': [0], 'extra_flags': [0x10]})"
        )
        out = run_convert_house(src)
        self.assertIn("TODO: Unknown house extra_flags bits: 0x10", out)

    def test_animation_random_watched(self):
        src = (
            "DefineMultiple(feature=HOUSE, first_id=32, count=1, props={"
            "'substitute': [32], 'flags': [0], 'extra_flags': [0], "
            "'availability_years': [65340], 'population': [0], "
            "'mail_mult': [0], 'passengers_acceptance': [0], "
            "'mail_acceptance': [0], 'goods_acceptance': [0], "
            "'authority_impact': [0], 'removal_cost_mult': [0], "
            "'name': [56328], 'availability_mask': [0], "
            "'cb_flags1': [0], 'probability': [0], 'cb_flags2': [0], "
            "'accepted_cargo': [4278321408], 'min_life': [0], "
            "'min_year': [1980], "
            "'animation_frames': [0x80], "
            "'random_colours': [[1, 2, 3, 4]], "
            "'watched_cargo_types': [[3, 5]]})"
        )
        out = run_convert_house(src)
        self.assertIn("animation_info: [ANIMATION_LOOPING, 1];", out)
        self.assertIn("random_colours: [COLOUR_PALE_GREEN, COLOUR_PINK, COLOUR_YELLOW, COLOUR_RED];", out)
        self.assertIn("watched_cargo_types: [CARGO_0x03, CARGO_0x05];", out)

    def test_extra_flags_generation_only_todo(self):
        src = (
            "DefineMultiple(feature=HOUSE, first_id=33, count=1, props={"
            "'substitute': [30], 'flags': [0], 'extra_flags': [0x01]})"
        )
        out = run_convert_house(src)
        self.assertIn("TODO: Unsupported house extra_flags bit 0x01", out)
        self.assertNotIn("building_flags:", out)

    def test_flags_unknown_high_bit_todo(self):
        src = (
            "DefineMultiple(feature=HOUSE, first_id=34, count=1, props={"
            "'substitute': [30], 'flags': [0x100], 'extra_flags': [0]})"
        )
        out = run_convert_house(src)
        self.assertIn("TODO: Unknown house flags bits: 0x100", out)
        self.assertNotIn("building_flags:", out)

    def test_watched_cargo_types_bytes(self):
        src = (
            "DefineMultiple(feature=HOUSE, first_id=40, count=1, props={"
            "'substitute': [40], 'flags': [0], 'extra_flags': [0], "
            "'watched_cargo_types': [b'\\x02\\x03\\x05']})"
        )
        out = run_convert_house(src)
        self.assertIn("watched_cargo_types: [CARGO_0x03, CARGO_0x05];", out)

    def test_house_max_year_0xff_uses_0xffff(self):
        src = (
            "DefineMultiple(feature=HOUSE, first_id=8, count=1, props={"
            "'substitute': [0], 'flags': [8], 'population': [140], "
            "'mail_mult': [22], 'name': [56328], 'min_life': [20], "
            "'min_year': [1980], 'max_year': [255]})"
        )
        out = run_define_multiple(src)
        self.assertIn("years_available: [1980, 0xFFFF];", out)

    def test_convert_house_max_year_0xff_hex_not_decimal(self):
        src = (
            "DefineMultiple(feature=HOUSE, first_id=8, count=1, props={"
            "'substitute': [0], 'flags': [8], 'population': [140], "
            "'mail_mult': [22], 'name': [56328], 'min_life': [20], "
            "'min_year': [1980], 'max_year': [255]})"
        )
        out = run_convert_house(src)
        self.assertIn("years_available: [1980, 0xFFFF];", out)
        self.assertNotIn("years_available: [1980, 65535];", out)
        self.assertNotIn("years_available: [1980, 2175];", out)

    def test_convert_house_max_year_normal_stays_decimal(self):
        src = (
            "DefineMultiple(feature=HOUSE, first_id=8, count=1, props={"
            "'substitute': [0], 'flags': [8], 'population': [140], "
            "'mail_mult': [22], 'name': [56328], 'min_life': [20], "
            "'min_year': [1980], 'max_year': [2000]})"
        )
        out = run_convert_house(src)
        self.assertIn("years_available: [1980, 2000];", out)
        self.assertNotIn("years_available: [1980, 0xFFFF];", out)

    def test_convert_house_availability_years_0xff0a_forever(self):
        """availability_years = 0xFF0A: low byte 0x0A -> min 1930, high byte 0xFF
        (end year above 150) means "forever" -> 0xFFFF, never 2175."""
        src = (
            "Define(feature=HOUSE, id=59, props={"
            "'availability_years': 65290})"
        )
        out = run_convert_house(src)
        self.assertIn("years_available: [1930, 0xFFFF];", out)
        self.assertNotIn("years_available: [1930, 2175];", out)
        self.assertNotIn("years_available: [1930, 65535];", out)

    def test_convert_define_house_max_year_0xff_uses_0xffff(self):
        src = (
            "Define(feature=HOUSE, id=8, props={"
            "'substitute': 0, 'flags': 8, 'population': 140, "
            "'mail_mult': 22, 'name': 56328, 'min_life': 20, "
            "'min_year': 1980, 'max_year': 255})"
        )
        out = run_convert_house(src)
        self.assertIn("years_available: [1980, 0xFFFF];", out)
        self.assertNotIn("years_available: [1980, 65535];", out)
        self.assertNotIn("years_available: [1980, 2175];", out)

    def test_single_define_house_supported_properties(self):
        src = (
            "Define(feature=HOUSE, id=8, props={"
            "'substitute': 7, 'flags': 8, 'availability_years': 65340, "
            "'population': 140, 'mail_mult': 22, "
            "'passengers_acceptance': 3, 'mail_acceptance': 2, "
            "'goods_acceptance': 2, 'authority_impact': 150, "
            "'removal_cost_mult': 180, 'name': 56328, "
            "'availability_mask': 63496, 'cb_flags1': 1, 'probability': 32, "
            "'cb_flags2': 2, 'accepted_cargo': 4278321408, "
            "'min_life': 20, 'min_year': 1980})"
        )
        out = run_convert_house(src, cargo_table=CARGO_TABLE)
        self.assertIn("substitute: 7;", out)
        self.assertIn("years_available: [1980, 0xFFFF];", out)
        self.assertIn(
            "availability_mask: [bitmask(TOWNZONE_INNER_SUBURB), "
            "bitmask(CLIMATE_TEMPERATE, CLIMATE_ARCTIC, CLIMATE_TROPIC, "
            "CLIMATE_TOYLAND, ABOVE_SNOWLINE)];",
            out,
        )
        self.assertIn(
            "// TODO: callback_flags is deprecated (original value: "
            "bitmask(HOUSE_CBF_BUILD, HOUSE_CBF_CARGO_PRODUCTION)), "
            "manual verification required",
            out,
        )
        self.assertNotIn("callback_flags:", out)
        self.assertIn("probability: 2.0;", out)
        self.assertIn("minimum_lifetime: 20;", out)
        self.assertIn(
            "accepted_cargos: [[COALS, 3], [MAIL, 2], [PAPER, 2]];",
            out,
        )

    def test_single_define_house_unsupported_property_todo(self):
        src = (
            "Define(feature=HOUSE, id=8, props={"
            "'substitute': 7, 'population': 140, "
            "'not_a_house_property': 123})"
        )
        out = run_convert_house(src)
        self.assertIn("substitute: 7;", out)
        self.assertIn("population: 140;", out)
        self.assertIn(
            "// TODO: Unsupported house property 'not_a_house_property': 123",
            out,
        )

    def test_define_multiple_count1_equals_define(self):
        multi_src = (
            "DefineMultiple(feature=HOUSE, first_id=8, count=1, props="
            f"{HOUSE_MULTI_PROPS_ONE!r})"
        )
        define_src = (
            f"Define(feature=HOUSE, id=8, props={HOUSE_SINGLE_PROPS!r})"
        )
        self.assertEqual(
            run_convert_house(multi_src, cargo_table=CARGO_TABLE),
            run_convert_house(define_src, cargo_table=CARGO_TABLE),
        )

    def test_define_multiple_tile_acceptance_matches_single_define(self):
        multi_src = (
            "DefineMultiple(feature=HOUSE, first_id=50, count=1, props={"
            "'substitute': [50], 'tile_acceptance': [[(0, 3), (1, 2)]]})"
        )
        define_src = (
            "Define(feature=HOUSE, id=50, props={"
            "'substitute': 50, 'tile_acceptance': [(0, 3), (1, 2)]})"
        )
        self.assertEqual(
            run_convert_house(multi_src, cargo_table=CARGO_TABLE),
            run_convert_house(define_src, cargo_table=CARGO_TABLE),
        )

    def test_define_multiple_expansion_equals_single_defines(self):
        multi_src = (
            "DefineMultiple(feature=HOUSE, first_id=8, count=2, props="
            f"{HOUSE_PROPS!r})"
        )
        define8_src = (
            f"Define(feature=HOUSE, id=8, props={HOUSE_SINGLE_PROPS!r})"
        )
        define9_src = (
            f"Define(feature=HOUSE, id=9, props={HOUSE_ITEM9_PROPS!r})"
        )
        expected = "\n".join(
            [
                run_generate_house(define8_src, cargo_table=CARGO_TABLE),
                run_generate_house(define9_src, cargo_table=CARGO_TABLE),
            ]
        )
        self.assertEqual(
            run_generate_house(multi_src, cargo_table=CARGO_TABLE),
            expected,
        )

    def test_define_multiple_industry_tile_count1_equals_define(self):
        """INNE FEATURE: INDUSTRY_TILE obsługiwane przez Define i DefineMultiple
        przez tę samą ścieżkę generate_define -> ścieżka ogólna.
        DefineMultiple przyjmuje listy właściwości (po jednej wartości na element)."""
        multi_src = (
            "DefineMultiple(feature=INDUSTRY_TILE, first_id=12, count=1, props="
            "{'substitute_type': [2], 'anim_speed': [3]})"
        )
        define_src = (
            "Define(feature=INDUSTRY_TILE, id=12, props={"
            "'substitute_type': 2, 'anim_speed': 3})"
        )
        self.assertEqual(
            run_convert_house(multi_src),
            run_convert_house(define_src),
        )


class HouseCallbackFlagsDeprecationTests(unittest.TestCase):
    """callback_flags is deprecated for FEAT_HOUSES and must not be emitted
    as an NML property.  Its original value is preserved in a comment."""

    def _house_with_callback_flags(self, cb1: int, cb2: int) -> str:
        return (
            "Define(feature=HOUSE, id=8, props={"
            f"'substitute': 7, 'flags': 8, 'availability_years': 65340, "
            f"'population': 140, 'mail_mult': 22, "
            f"'cb_flags1': {cb1}, 'cb_flags2': {cb2}, "
            f"'probability': 32, 'min_life': 20, 'min_year': 1980}})"
        )

    def test_callback_flags_not_emitted_as_property(self):
        out = run_convert_house(self._house_with_callback_flags(1, 2))
        self.assertNotIn("callback_flags:", out)

    def test_callback_flags_value_preserved_in_comment(self):
        # cb_flags1=1 (HOUSE_CBF_BUILD), cb_flags2=2 (HOUSE_CBF_CARGO_PRODUCTION)
        # => combined = 0x201 = bitmask(HOUSE_CBF_BUILD, HOUSE_CBF_CARGO_PRODUCTION)
        out = run_convert_house(self._house_with_callback_flags(1, 2))
        self.assertIn(
            "// TODO: callback_flags is deprecated (original value: "
            "bitmask(HOUSE_CBF_BUILD, HOUSE_CBF_CARGO_PRODUCTION)), "
            "manual verification required",
            out,
        )

    def test_callback_flags_zero_preserved_in_comment(self):
        out = run_convert_house(self._house_with_callback_flags(0, 0))
        self.assertIn(
            "// TODO: callback_flags is deprecated (original value: 0), "
            "manual verification required",
            out,
        )
        self.assertNotIn("callback_flags:", out)

    def test_other_properties_still_generated(self):
        out = run_convert_house(self._house_with_callback_flags(1, 2))
        self.assertIn("substitute: 7;", out)
        self.assertIn("population: 140;", out)
        self.assertIn("probability: 2.0;", out)
        self.assertIn("minimum_lifetime: 20;", out)


class HouseSizeMappingTests(unittest.TestCase):
    """Default-house substitute is resolved to HOUSE_SIZE_* per external_doc/GRFSpecs/NML_List of default house properties.txt."""

    def _define(self, item_id: int, substitute) -> str:
        props = {} if substitute is None else {"substitute": substitute}
        src = f"Define(feature=HOUSE, id={item_id}, props={props!r})"
        return run_convert_house(src)

    def _multiple(self, item_id: int, substitute) -> str:
        props = {} if substitute is None else {"substitute": [substitute]}
        src = f"DefineMultiple(feature=HOUSE, first_id={item_id}, count=1, props={props!r})"
        return run_convert_house(src)

    def test_substitute_seven_is_1x2(self):
        # external doc: house 07 tall office block -> HOUSE_SIZE_1X2
        out = self._define(8, 7)
        self.assertIn("item(FEAT_HOUSES, house_8, -1, HOUSE_SIZE_1X2) {", out)
        self.assertIn("substitute: 7;", out)

    def test_substitute_twenty_is_2x2(self):
        # external doc: house 20 -> HOUSE_SIZE_2X2
        out = self._define(8, 20)
        self.assertIn("item(FEAT_HOUSES, house_8, -1, HOUSE_SIZE_2X2) {", out)

    def test_substitute_seventyfour_is_2x1(self):
        # external doc: house 74 -> HOUSE_SIZE_2X1
        out = self._define(8, 74)
        self.assertIn("item(FEAT_HOUSES, house_8, -1, HOUSE_SIZE_2X1) {", out)

    def test_substitute_sixty_eight_is_1x2(self):
        # external doc: house 68 -> HOUSE_SIZE_1X2
        out = self._define(8, 68)
        self.assertIn("item(FEAT_HOUSES, house_8, -1, HOUSE_SIZE_1X2) {", out)

    def test_substitute_zero_is_1x1(self):
        # external doc: house 00 -> HOUSE_SIZE_1X1
        out = self._define(8, 0)
        self.assertIn("item(FEAT_HOUSES, house_8, -1, HOUSE_SIZE_1X1) {", out)

    def test_all_ids_minus_one(self):
        for substitute in (0, 7, 20, 74, 99):
            out = self._define(46, substitute)
            self.assertIn(f"item(FEAT_HOUSES, house_46, -1", out)

    def test_define_multiple_separate_sizes(self):
        src = ("DefineMultiple(feature=HOUSE, first_id=8, count=3, props={"
               "'substitute': [7, 20, 74], 'flags': [0, 0, 0]})")
        out = run_convert_house(src)
        self.assertIn("item(FEAT_HOUSES, house_8, -1, HOUSE_SIZE_1X2) {", out)
        self.assertIn("item(FEAT_HOUSES, house_9, -1, HOUSE_SIZE_2X2) {", out)
        self.assertIn("item(FEAT_HOUSES, house_10, -1, HOUSE_SIZE_2X1) {", out)
        self.assertEqual(out.count("item(FEAT_HOUSES"), 3)

    def test_unknown_substitute_no_size_with_todo(self):
        # external doc: house 21 is N/A -> cannot determine size
        out = self._define(8, 21)
        self.assertIn("item(FEAT_HOUSES, house_8, -1) {", out)
        self.assertIn("/// TODO: Cannot determine house size for substitute 21", out)
        self.assertIn("substitute: 21;", out)

    def test_missing_substitute_no_size_with_todo(self):
        out = self._define(8, None)
        self.assertIn("item(FEAT_HOUSES, house_8, -1) {", out)
        self.assertIn("/// TODO: Cannot determine house size: substitute missing or invalid", out)
        self.assertNotIn("substitute:", out)


class HouseBuildingFlagsAndProbabilityTests(unittest.TestCase):
    """Building flags (property 09) and probability (property 18) for FEAT_HOUSES."""

    def _house(self, item_id: int, **props) -> str:
        src = f"Define(feature=HOUSE, id={item_id}, props={props!r})"
        return run_convert_house(src)

    # ---- Building flags (property 09) ----

    def test_building_flag_not_sloped_alone(self):
        # bit 1, value 0x02 -> HOUSE_FLAG_NOT_SLOPED
        out = self._house(8, flags=0x02)
        self.assertIn(
            "building_flags: bitmask(HOUSE_FLAG_NOT_SLOPED);", out
        )

    def test_building_flag_animate_alone(self):
        # bit 5, value 0x20 -> HOUSE_FLAG_ANIMATE
        out = self._house(8, flags=0x20)
        self.assertIn(
            "building_flags: bitmask(HOUSE_FLAG_ANIMATE);", out
        )

    def test_building_flag_church_alone(self):
        # bit 6, value 0x40 -> HOUSE_FLAG_CHURCH
        out = self._house(8, flags=0x40)
        self.assertIn(
            "building_flags: bitmask(HOUSE_FLAG_CHURCH);", out
        )

    def test_building_flag_stadium_alone(self):
        # bit 7, value 0x80 -> HOUSE_FLAG_STADIUM
        out = self._house(8, flags=0x80)
        self.assertIn(
            "building_flags: bitmask(HOUSE_FLAG_STADIUM);", out
        )

    def test_building_flags_combination(self):
        # 0xE2 = 0x02 | 0x20 | 0x40 | 0x80
        out = self._house(8, flags=0xE2)
        self.assertIn(
            "building_flags: bitmask(HOUSE_FLAG_NOT_SLOPED, "
            "HOUSE_FLAG_ANIMATE, HOUSE_FLAG_CHURCH, HOUSE_FLAG_STADIUM);",
            out,
        )

    def test_building_flags_size_bits_not_emitted(self):
        # size bits 0x01, 0x04, 0x08, 0x10 must not appear in building_flags
        out = self._house(8, flags=0x1D)
        self.assertNotIn("building_flags:", out)

    def test_building_flags_size_and_flags_combined(self):
        # 0x02 | 0x04 | 0x08 | 0x10 | 0x20 -> only NOT_SLOPED + ANIMATE
        out = self._house(8, flags=0x02 | 0x04 | 0x08 | 0x10 | 0x20)
        self.assertIn(
            "building_flags: bitmask(HOUSE_FLAG_NOT_SLOPED, "
            "HOUSE_FLAG_ANIMATE);", out
        )
        self.assertNotIn("HOUSE_FLAG_CHURCH", out)
        self.assertNotIn("HOUSE_FLAG_STADIUM", out)

    def test_building_flags_none_not_emitted(self):
        # no flags set -> no building_flags: property at all
        out = self._house(8, flags=0x00)
        self.assertNotIn("building_flags:", out)

    def test_building_flags_unsupported_bits_diagnostic(self):
        # bit 8 (0x100) is beyond the documented range -> diagnostic, no flags
        out = self._house(8, flags=0x100)
        self.assertIn(
            "/// TODO: Unknown house flags bits: 0x100", out
        )
        self.assertNotIn("building_flags:", out)

    def test_building_flags_size_in_item_argument_not_property(self):
        # substitute 7 -> HOUSE_SIZE_1X2 in item() header; size bit 0x01 in
        # flags must not leak into building_flags
        out = self._house(8, substitute=7, flags=0x01 | 0x02)
        self.assertIn("item(FEAT_HOUSES, house_8, -1, HOUSE_SIZE_1X2) {", out)
        self.assertIn(
            "building_flags: bitmask(HOUSE_FLAG_NOT_SLOPED);", out
        )
        # the only HOUSE_FLAG_ in building_flags is NOT_SLOPED; size bits absent
        self.assertNotIn("HOUSE_FLAG_CHURCH", out)
        self.assertNotIn("HOUSE_FLAG_STADIUM", out)

    # ---- Probability (property 18) ----

    def test_probability_zero(self):
        out = self._house(8, probability=0)
        self.assertIn("probability: 0.0;", out)

    def test_probability_one(self):
        out = self._house(8, probability=1)
        self.assertIn("probability: 0.0625;", out)

    def test_probability_eight(self):
        out = self._house(8, probability=8)
        self.assertIn("probability: 0.5;", out)

    def test_probability_sixteen(self):
        out = self._house(8, probability=16)
        self.assertIn("probability: 1.0;", out)

    def test_probability_thirtytwo(self):
        out = self._house(8, probability=32)
        self.assertIn("probability: 2.0;", out)

    def test_probability_sixtyfour(self):
        out = self._house(8, probability=64)
        self.assertIn("probability: 4.0;", out)

    def test_probability_onehundredtwentyeight(self):
        out = self._house(8, probability=128)
        self.assertIn("probability: 8.0;", out)

    def test_probability_twohundredforty(self):
        out = self._house(8, probability=240)
        self.assertIn("probability: 15.0;", out)

    def test_probability_not_converted_to_int(self):
        # fractional results keep the fractional part, e.g. 1 -> 0.0625
        out = self._house(8, probability=1)
        self.assertIn("probability: 0.0625;", out)
        self.assertNotIn("probability: 0;", out)

    def test_probability_exact_float_not_int(self):
        # 240 / 16 = 15.0, emitted as "15.0" not "15"
        out = self._house(8, probability=240)
        self.assertIn("probability: 15.0;", out)
        self.assertNotIn("probability: 15;", out)

    def test_other_feature_not_affected(self):
        # INDUSTRY define must not get building_flags from flags prop
        src = "Define(feature=INDUSTRY, id=31, props={'special_flags': 1})"
        with TemporaryDirectory() as d:
            inp = Path(d) / "i.py"
            outp = Path(d) / "o.nml"
            inp.write_text(src, encoding="utf-8")
            convert(str(inp), str(outp))
            out = outp.read_text(encoding="utf-8")
        self.assertNotIn("building_flags:", out)


if __name__ == "__main__":
    unittest.main()