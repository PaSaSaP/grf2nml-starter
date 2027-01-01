import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.parser import Node, parse_file

from grf2nml.generator import (
  generate_switch,
  generate_define,
  generate_set_description,
)
from grf2nml.main import convert


def convert_source(source: str) -> str:
  with TemporaryDirectory() as directory:
    input_path = Path(directory) / "input.py"
    output_path = Path(directory) / "output.nml"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path))
    return output_path.read_text(encoding="utf-8")


def make_define(source: str) -> Node:
  call = ast.parse(source).body[0].value
  return Node("Define", None, call, 1, source)


def make_set_description(source: str) -> Node:
  call = ast.parse(source).body[0].value
  return Node("SetDescription", None, call, 1, source)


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
  def test_parses_symbolic_properties_and_keeps_todo_in_place(self) -> None:
    node = make_define(
      "Define(feature='INDUSTRY_TILE', id=12, props={"
      "'land_shape_flags': LSF_CANNOT_LOWER_NW_EDGE | "
      "LSF_CANNOT_LOWER_NE_EDGE, 'unmapped_prop': 7, "
      "'substitute_type': 3})"
    )

    self.assertEqual(
      generate_define(node),
      "item(FEAT_INDUSTRYTILES, industry_tile_12, 12) {\n    property {\n        substitute: 3;\n        land_shape_flags: bitmask(LSF_CANNOT_LOWER_NW_EDGE, LSF_CANNOT_LOWER_NE_EDGE);\n        /// TODO: Unsupported property 'unmapped_prop': 7\n    }\n}",
    )

  def test_converts_numeric_land_shape_flags_to_named_constants(self) -> None:
    node = make_define(
      "Define(feature='INDUSTRY_TILE', id=13, props={'land_shape_flags': 32 | 16 | 2 | 0x40, 'substitute_type': 2})"
    )

    output = generate_define(node)

    self.assertIn("substitute: 2;", output)
    self.assertIn(
      "land_shape_flags: bitmask(LSF_CANNOT_LOWER_NE_EDGE, LSF_ONLY_ON_FLAT_LAND, LSF_ALLOW_ON_WATER) | 0x40;",
      output,
    )
    self.assertIn("TODO: Unmapped land_shape_flags bits: 0x40", output)
    self.assertLess(output.index("substitute:"), output.index("land_shape_flags:"))

  def test_decodes_land_shape_flags_as_bitmasks(self) -> None:
    mask_names = (
      (0b000001, "LSF_CANNOT_LOWER_NW_EDGE"),
      (0b000010, "LSF_CANNOT_LOWER_NE_EDGE"),
      (0b000100, "LSF_CANNOT_LOWER_SW_EDGE"),
      (0b001000, "LSF_CANNOT_LOWER_SE_EDGE"),
      (0b010000, "LSF_ONLY_ON_FLAT_LAND"),
      (0b100000, "LSF_ALLOW_ON_WATER"),
    )
    for mask, name in mask_names:
      with self.subTest(mask=mask):
        node = make_define(f"Define(feature='INDUSTRY_TILE', id=13, props={{'land_shape_flags': {mask}}})")
        output = generate_define(node)
        self.assertIn(f"land_shape_flags: bitmask({name});", output)

  def test_keeps_numeric_switch_ranges_for_bitmask_variables(self) -> None:
    switch = make_node(
      "Switch(feature=INDUSTRY_TILE, ref_id=15, "
      "related_scope=False, code='land_shape_flags', "
      "ranges={4: ref_15_1, 5: ref_15_2}, "
      "default=ref_15_3)"
    )

    output = generate_switch(switch)

    self.assertIn("4: ref_15_1;", output)
    self.assertIn("5: ref_15_2;", output)
    self.assertNotIn("LSF_", output)

  def test_wraps_symbolic_industry_tile_flags_in_nml_bitmask(self) -> None:
    node = make_define(
      "Define(feature='INDUSTRY_TILE', id=18, props={"
      "'land_shape_flags': LSF_ONLY_ON_FLAT_LAND | LSF_ALLOW_ON_WATER, "
      "'flags': INDTILE_FLAG_RANDOM_ANIMATION | INDTILE_FLAG_ACCEPT_ALL, "
      "'cb25_triggers': ANIM_TRIGGER_INDTILE_TILE_LOOP | "
      "ANIM_TRIGGER_INDTILE_RECEIVED_CARGO})"
    )

    output = generate_define(node)

    self.assertIn(
      "land_shape_flags: bitmask(LSF_ONLY_ON_FLAT_LAND, LSF_ALLOW_ON_WATER);",
      output,
    )
    self.assertIn(
      "special_flags: bitmask(INDTILE_FLAG_RANDOM_ANIMATION, INDTILE_FLAG_ACCEPT_ALL);",
      output,
    )
    self.assertIn(
      "animation_triggers: bitmask(ANIM_TRIGGER_INDTILE_TILE_LOOP, ANIM_TRIGGER_INDTILE_RECEIVED_CARGO);",
      output,
    )

  def test_wraps_symbolic_industry_spec_flags_in_nml_bitmask(self) -> None:
    node = make_define(
      "Define(feature=INDUSTRY, id=31, props={'special_flags': IND_FLAG_CUT_TREES | IND_FLAG_BUILT_ON_WATER})"
    )

    output = generate_define(node)

    self.assertIn(
      "spec_flags: bitmask(IND_FLAG_CUT_TREES, IND_FLAG_BUILT_ON_WATER);",
      output,
    )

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
      "special_flags: bitmask(INDTILE_FLAG_RANDOM_ANIMATION, INDTILE_FLAG_ACCEPT_ALL);",
      output,
    )
    self.assertIn(
      "animation_triggers: bitmask(ANIM_TRIGGER_INDTILE_CONSTRUCTION_STATE, ANIM_TRIGGER_INDTILE_DISTRIBUTES_CARGO);",
      output,
    )
    self.assertIn("Legacy callback flags are handled", output)
    self.assertNotIn("callback_flags:", output)

  def test_keeps_256_frame_animation_and_warns(self) -> None:
    node = make_define("Define(feature='INDUSTRY_TILE', id=15, props={'anim_info': 511})")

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
      "accept_cargo(CARGO_0x0C, produce_cargo(CARGO_0x04, 1), produce_cargo(CARGO_0x0C, 1))",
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
      "'conflicting_indtypes': (24, 255, 255), "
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
      "closure_msg: TTD_STR_NEWS_INDUSTRY_CLOSURE_GENERAL;",
      output,
    )
    self.assertIn(
      "prod_increase_msg: TTD_STR_NEWS_INDUSTRY_PRODUCTION_INCREASE_GENERAL;",
      output,
    )
    self.assertIn(
      "prod_decrease_msg: TTD_STR_NEWS_INDUSTRY_PRODUCTION_DECREASE_GENERAL;",
      output,
    )
    self.assertIn(
      "new_ind_msg: TTD_STR_NEWS_INDUSTRY_CONSTRUCTION;",
      output,
    )
    self.assertIn("fund_cost_multiplier: 255;", output)
    self.assertIn("cargo_types: [", output)
    self.assertIn("produce_cargo(CARGO_0x04, 0)", output)
    self.assertIn("produce_cargo(CARGO_0x0C, 0)", output)
    self.assertIn("accept_cargo(CARGO_0x0C)", output)
    self.assertIn(
      "random_sound_effects: [SOUND_ARCTIC_SNOW_1, SOUND_ARCTIC_SNOW_2, SOUND_RAINFOREST_3, SOUND_RAINFOREST_4];",
      output,
    )
    self.assertIn(
      "conflicting_ind_types: [INDUSTRYTYPE_TROPICAL_FARM];",
      output,
    )
    self.assertIn(
      "spec_flags: bitmask(IND_FLAG_BUILT_ON_WATER, IND_FLAG_RANDOM_BITS_IN_PRODUCTION_CALLBACK);",
      output,
    )
    self.assertIn("name: string(STR_INDUSTRY_DC75);", output)
    self.assertIn("prospect_chance: 0.75;", output)
    self.assertIn("nearby_station_name: string(STR_INDUSTRY_DC76);", output)
    self.assertIn("Legacy callback flags:", output)
    self.assertIn("IND_CBF_PROD_CB_256_TICKS", output)
    self.assertIn("Legacy extra callback flags:", output)
    self.assertIn("IND_CBF_EXTRA_TEXT_INDUSTRY", output)

  def test_maps_industry_layouts(self) -> None:
    node = make_define(
      "Define(feature=INDUSTRY, id=29, props={'layouts': "
      "[[IndustryLayout.OldTile(xofs=241, yofs=254, id=24), "
      "IndustryLayout.NewTile(xofs=0, yofs=0, id=175), "
      "IndustryLayout.NewTile(xofs=1, yofs=0, id=175), "
      "IndustryLayout.Clear(xofs=127, yofs=128)]]})"
    )

    output = generate_define(node)

    self.assertIn("tilelayout industry_layout_29_0 {", output)
    self.assertIn("-15, -2: 24;", output)
    self.assertIn("0, 0: industry_tile_175;", output)
    self.assertIn("127, -128: clear;", output)
    self.assertIn("layouts: [industry_layout_29_0];", output)


class SetDescriptionTests(unittest.TestCase):
  def test_generates_complete_grf_block(self) -> None:
    """SetDescription generates a complete grf block with direct text fields."""
    node = make_set_description(
      "SetDescription(format_version=7, grfid=b'\\x12\\x09\\x08', name=b'test name', description=b'test desc', )"
    )
    output = generate_set_description(node)
    expected = (
      "grf {\n"
      '    grfid: "\\12\\09\\08";\n'
      '    name: "test name";\n'
      '    desc: "test desc";\n'
      "    version: 1;\n"
      "    min_compatible_version: 1;\n"
      "}\n"
    )
    self.assertEqual(output, expected)

  def test_grfid_character_representation(self) -> None:
    """GRFID ASCII bytes are kept as characters; non-ASCII as \\XX escape."""
    node = make_set_description("SetDescription(format_version=7, grfid=b'Meo\\x97')")
    output = generate_set_description(node)
    self.assertIn('grfid: "Meo\\97";', output)

  def test_grfid_preserves_case(self) -> None:
    """GRFID preserves original letter case."""
    node = make_set_description("SetDescription(format_version=7, grfid=b'AbCd')")
    output = generate_set_description(node)
    self.assertIn('grfid: "AbCd";', output)

  def test_grfid_non_ascii_escape(self) -> None:
    """Non-ASCII GRFID bytes are escaped as \\XX uppercase hex."""
    node = make_set_description("SetDescription(format_version=7, grfid=b'\\x00\\x1f\\xab\\xcd')")
    output = generate_set_description(node)
    self.assertIn('grfid: "\\00\\1F\\AB\\CD";', output)

  def test_grfid_escapes_quote_and_backslash(self) -> None:
    """Quotes and backslashes in GRFID bytes are NML-escaped."""
    node = make_set_description("SetDescription(format_version=7, grfid=b'A\\\"B\\\\')")
    output = generate_set_description(node)
    self.assertIn('grfid: "A\\"B\\\\";', output)

  def test_grfid_del_and_high_bytes_boundary(self) -> None:
    """0x7F is escaped while printable ASCII up to 0x7E is kept."""
    node = make_set_description("SetDescription(format_version=7, grfid=b'\\x7f\\x80\\xff\\x01')")
    output = generate_set_description(node)
    self.assertIn('grfid: "\\7F\\80\\FF\\01";', output)

  def test_grfid_string_input_escapes_non_ascii(self) -> None:
    """String GRFID input is treated as raw text and non-ASCII bytes are escaped."""
    node = make_set_description("SetDescription(format_version=7, grfid='Meo\\x97')")
    output = generate_set_description(node)
    self.assertIn('grfid: "Meo\\97";', output)

  def test_name_and_desc_as_direct_text(self) -> None:
    """name and description are emitted as direct text literals."""
    node = make_set_description(
      "SetDescription(format_version=7, grfid=b'ABCD', name=b'Some Name', description=b'Some Description', )"
    )
    output = generate_set_description(node)
    self.assertIn('name: "Some Name";', output)
    self.assertIn('desc: "Some Description";', output)
    self.assertNotIn("string(STR_GRF_NAME)", output)
    self.assertNotIn("string(STR_GRF_DESCRIPTION)", output)

  def test_description_decodes_non_ascii(self) -> None:
    """Description decodes non-ASCII bytes (e.g. copyright sign)."""
    node = make_set_description(
      "SetDescription(format_version=7, grfid=b'ABCD', description=b'Copyright \\xa9 2005', )"
    )
    output = generate_set_description(node)
    self.assertIn("©", output)

  def test_description_converts_cr_to_lf(self) -> None:
    """Carriage returns in description are converted to newlines."""
    node = make_set_description("SetDescription(format_version=7, grfid=b'ABCD', description=b'line1\\rline2', )")
    output = generate_set_description(node)
    self.assertIn('desc: "line1\\nline2";', output)

  def test_description_escapes_quotes_and_backslashes(self) -> None:
    """Quotes and backslashes in description are escaped."""
    node = make_set_description(
      "SetDescription(format_version=7, grfid=b'ABCD', description=b'say \\\"hi\\\" and \\\\bye\\\\', )"
    )
    output = generate_set_description(node)
    self.assertIn('desc: "say \\"hi\\" and \\\\bye\\\\";', output)

  def test_ignores_format_version(self) -> None:
    """format_version is ignored; version fields are hardcoded to 1."""
    node = make_set_description("SetDescription(format_version=8, grfid=b'TEST')")
    output = generate_set_description(node)
    self.assertIn("version: 1;", output)
    self.assertIn("min_compatible_version: 1;", output)
    self.assertNotIn("format_version", output)

  def test_no_extra_declarations_or_todos(self) -> None:
    """No extra string declarations or TODO comments are generated."""
    node = make_set_description("SetDescription(format_version=7, grfid=b'ABCD')")
    output = generate_set_description(node)
    self.assertNotIn("TODO", output)
    self.assertNotIn("string(STR_GRF_NAME)", output)
    self.assertNotIn("string(STR_GRF_DESCRIPTION)", output)


class ClimatePropertiesTests(unittest.TestCase):
  """Regresyjne testy właściwości klimatycznych TRAIN i HOUSE."""

  def test_train_climates_available_no_climate_disables_item(self) -> None:
    output = convert_source("Define(feature=TRAIN, id=727, props={'climates_available': grf.NO_CLIMATE})")
    self.assertIn("disable_item(FEAT_TRAINS, 727);", output)
    self.assertNotIn("item(FEAT_TRAINS, train_", output)
    self.assertNotIn("property {", output)
    self.assertNotIn("climates_available: NO_CLIMATE;", output)

  def test_train_climates_available_no_climate_keeps_other_properties(self) -> None:
    output = convert_source(
      "Define(feature=TRAIN, id=727, props={'climates_available': grf.NO_CLIMATE, 'cargo_capacity': 20})"
    )
    self.assertIn("item(FEAT_TRAINS, train_727, 727) {", output)
    self.assertIn("climates_available: NO_CLIMATE;", output)
    self.assertIn("cargo_capacity: 20;", output)
    self.assertNotIn("disable_item(FEAT_TRAINS, 727);", output)

  def test_train_climates_available_multiple_all_no_climate_disables_range(self) -> None:
    output = convert_source(
      "DefineMultiple(feature=TRAIN, first_id=7, count=3, props={"
      "'climates_available': [grf.NO_CLIMATE, grf.NO_CLIMATE, grf.NO_CLIMATE]})"
    )
    self.assertIn("disable_item(FEAT_TRAINS, 7, 9);", output)
    self.assertNotIn("item(FEAT_TRAINS, train_", output)
    self.assertNotIn("property {", output)

  def test_train_climates_available_multiple_all_no_climate_keeps_extra_properties(self) -> None:
    output = convert_source(
      "DefineMultiple(feature=TRAIN, first_id=7, count=3, props={"
      "'climates_available': [grf.NO_CLIMATE, grf.NO_CLIMATE, grf.NO_CLIMATE],"
      " 'cargo_capacity': [20, 30, 40]})"
    )
    self.assertNotIn("disable_item(FEAT_TRAINS", output)
    self.assertEqual(output.count("item(FEAT_TRAINS, train_"), 3)
    self.assertIn("item(FEAT_TRAINS, train_7, 7) {", output)
    self.assertIn("item(FEAT_TRAINS, train_8, 8) {", output)
    self.assertIn("item(FEAT_TRAINS, train_9, 9) {", output)
    self.assertEqual(output.count("climates_available: NO_CLIMATE;"), 3)
    self.assertIn("cargo_capacity: 20;", output)
    self.assertIn("cargo_capacity: 30;", output)
    self.assertIn("cargo_capacity: 40;", output)
    self.assertNotIn("property {}", output)

  def test_train_climates_available_multiple_all_no_climate_with_extra_count_one(self) -> None:
    output = convert_source(
      "DefineMultiple(feature=TRAIN, first_id=7, count=1, props={"
      "'climates_available': [grf.NO_CLIMATE], 'cargo_capacity': [20]})"
    )
    self.assertNotIn("disable_item(FEAT_TRAINS", output)
    self.assertIn("item(FEAT_TRAINS, train_7, 7) {", output)
    self.assertIn("climates_available: NO_CLIMATE;", output)
    self.assertIn("cargo_capacity: 20;", output)

  def test_train_climates_available_multiple_count_one_uses_single_id(self) -> None:
    output = convert_source(
      "DefineMultiple(feature=TRAIN, first_id=7, count=1, props={'climates_available': [grf.NO_CLIMATE]})"
    )
    self.assertIn("disable_item(FEAT_TRAINS, 7);", output)
    self.assertNotIn("disable_item(FEAT_TRAINS, 7, 7);", output)
    self.assertNotIn("item(FEAT_TRAINS, train_", output)

  def test_train_climates_available_multiple_partial_generates_all_items(self) -> None:
    output = convert_source(
      "DefineMultiple(feature=TRAIN, first_id=7, count=4, props={"
      "'climates_available': [grf.NO_CLIMATE, grf.NO_CLIMATE, 0x0F, grf.NO_CLIMATE]})"
    )
    self.assertNotIn("disable_item(FEAT_TRAINS", output)
    for item_id in range(7, 11):
      self.assertIn(f"item(FEAT_TRAINS, train_{item_id}, {item_id}) {{", output)
    self.assertEqual(output.count("climates_available: NO_CLIMATE;"), 3)
    self.assertIn(
      "climates_available: bitmask(CLIMATE_TEMPERATE, CLIMATE_ARCTIC, CLIMATE_TROPIC, CLIMATE_TOYLAND);",
      output,
    )
    self.assertNotIn("property {}", output)

  def test_train_climates_available_multiple_partial_with_extra_properties_generates_all_items(self) -> None:
    output = convert_source(
      "DefineMultiple(feature=TRAIN, first_id=7, count=3, props={"
      "'climates_available': [grf.NO_CLIMATE, 0x0F, grf.NO_CLIMATE],"
      " 'cargo_capacity': [20, 30, 40]})"
    )
    self.assertNotIn("disable_item(FEAT_TRAINS", output)
    for item_id, capacity in ((7, 20), (8, 30), (9, 40)):
      self.assertIn(f"item(FEAT_TRAINS, train_{item_id}, {item_id}) {{", output)
      self.assertIn(f"cargo_capacity: {capacity};", output)
    self.assertEqual(output.count("climates_available: NO_CLIMATE;"), 2)
    self.assertIn(
      "climates_available: bitmask(CLIMATE_TEMPERATE, CLIMATE_ARCTIC, CLIMATE_TROPIC, CLIMATE_TOYLAND);", output
    )
    self.assertNotIn("property {}", output)

  def test_train_climates_available_all(self) -> None:
    output = convert_source("Define(feature=TRAIN, id=1, props={'climates_available': 0x0F})")
    self.assertIn(
      "climates_available: bitmask(CLIMATE_TEMPERATE, CLIMATE_ARCTIC, CLIMATE_TROPIC, CLIMATE_TOYLAND);", output
    )

  def test_train_climates_available_subset(self) -> None:
    output = convert_source("Define(feature=TRAIN, id=1, props={'climates_available': 0x05})")
    self.assertIn("climates_available: bitmask(CLIMATE_TEMPERATE, CLIMATE_TROPIC);", output)

  def test_house_availability_mask_no_climate(self) -> None:
    output = convert_source(
      "Define(feature=HOUSE, id=8, props={'substitute': 0, 'population': 140, 'availability_mask': 0x000F})"
    )
    self.assertIn(
      "availability_mask: [bitmask(TOWNZONE_EDGE, TOWNZONE_OUTSKIRT, TOWNZONE_OUTER_SUBURB, TOWNZONE_INNER_SUBURB), 0];",
      output,
    )

  def test_house_availability_mask_all_climates(self) -> None:
    output = convert_source(
      "Define(feature=HOUSE, id=8, props={'substitute': 0, 'population': 140, 'availability_mask': 0xF00F})"
    )
    self.assertIn(
      "availability_mask: [bitmask(TOWNZONE_EDGE, TOWNZONE_OUTSKIRT, TOWNZONE_OUTER_SUBURB, TOWNZONE_INNER_SUBURB), bitmask(CLIMATE_TEMPERATE, CLIMATE_ARCTIC, CLIMATE_TROPIC, CLIMATE_TOYLAND)];",
      output,
    )

  def test_define_multiple_train_invalid_count_climates(self) -> None:
    output = convert_source(
      "DefineMultiple(feature=TRAIN, first_id=0, count=116, props={'climates_available': [0, 0]})"
    )
    self.assertIn("TODO: DefineMultiple property 'climates_available' has invalid length", output)


class GlobalVarBasecostTests(unittest.TestCase):
  """Regresyjne testy emisji basecost z GLOBAL_VAR (Define i DefineMultiple)."""

  def test_define_single_basecost(self) -> None:
    output = convert_source("Define(feature=GLOBAL_VAR, id=8, props={'basecost': 3})")
    self.assertIn("basecost {\n    PR_BUILD_TUNNEL: 3;\n}", output)

  def test_define_single_basecost_list_form(self) -> None:
    output = convert_source("Define(feature=GLOBAL_VAR, id=15, props={'basecost': [0]})")
    self.assertIn("basecost {\n    PR_BUILD_VEHICLE_TRAIN: 0;\n}", output)

  def test_define_multiple_basecost_single_shared_block(self) -> None:
    output = convert_source("DefineMultiple(feature=GLOBAL_VAR, first_id=0, count=2, props={'basecost': [1, 2]})")
    self.assertIn("basecost {\n    PR_STATION_VALUE: 1;\n    PR_BUILD_RAIL: 2;\n}", output)
    self.assertEqual(output.count("basecost {"), 1)

  def test_define_multiple_user_example(self) -> None:
    output = convert_source("DefineMultiple(feature=GLOBAL_VAR, first_id=15, count=2, props={'basecost': [0, 0]})")
    self.assertIn("basecost {\n    PR_BUILD_VEHICLE_TRAIN: 0;\n    PR_BUILD_VEHICLE_WAGON: 0;\n}", output)
    self.assertEqual(output.count("basecost {"), 1)

  def test_define_multiple_unknown_index_has_todo(self) -> None:
    output = convert_source("DefineMultiple(feature=GLOBAL_VAR, first_id=200, count=1, props={'basecost': [1]})")
    self.assertIn("// TODO: basecost has no supported entries (index 200/value 1)", output)
    self.assertNotIn("PR_", output)

  def test_define_multiple_unsupported_value_has_todo(self) -> None:
    output = convert_source("DefineMultiple(feature=GLOBAL_VAR, first_id=0, count=1, props={'basecost': ['x']})")
    self.assertIn("unsupported value at index 0", output)

  def test_define_multiple_mixed_valid_and_unknown_index(self) -> None:
    output = convert_source("DefineMultiple(feature=GLOBAL_VAR, first_id=70, count=2, props={'basecost': [70, 71]})")
    self.assertIn("PR_MAINTENANCE_AIRPORT: 70;", output)
    self.assertIn("// TODO: Unsupported basecost index 71 or value 71", output)
    self.assertEqual(output.count("basecost {"), 1)

  def test_global_var_without_basecost_still_todo(self) -> None:
    output = convert_source("Define(feature=GLOBAL_VAR, id=1, props={'name': 'x'})")
    self.assertIn("TODO: GLOBAL_VAR definition (id=1) is not supported", output)


class TrainCbFlagsDeprecationTests(unittest.TestCase):
  def test_cb_flags_not_emitted_as_property(self) -> None:
    source = "Define(feature=TRAIN, id=651, props={'cb_flags': 40, 'speed': 100})\n"
    output = convert_source(source)
    self.assertNotIn("cb_flags:", output)
    self.assertNotIn("callback_flags:", output)
    self.assertNotIn("// TODO", output)
    self.assertIn("speed: 100 km/h;", output)
    self.assertIn("// NOTICE: callback_flags is deprecated (original value: bitmask(CB15, CB19))", output)


class TrainCallbackFlagsDeprecationTests(unittest.TestCase):
  def test_callback_flags_not_emitted_as_property(self) -> None:
    source = "Define(feature=TRAIN, id=1, props={'callback_flags': 3, 'speed': 100})\n"
    output = convert_source(source)
    self.assertNotIn("callback_flags:", output)
    self.assertIn("speed: 100 km/h;", output)
    self.assertIn("// NOTICE: callback_flags is deprecated (original value: bitmask(CB10, CB11))", output)

  def test_callback_flags_zero_preserved_in_comment(self) -> None:
    source = "Define(feature=TRAIN, id=2, props={'callback_flags': 0, 'speed': 100})\n"
    output = convert_source(source)
    self.assertNotIn("callback_flags:", output)
    self.assertIn("speed: 100 km/h;", output)
    self.assertIn("// NOTICE: callback_flags is deprecated (original value: 0)", output)

  def test_callback_flags_high_byte_preserved(self) -> None:
    source = "Define(feature=TRAIN, id=3, props={'callback_flags': 1, 'callback_flags_high': 1, 'speed': 100})\n"
    output = convert_source(source)
    self.assertNotIn("callback_flags:", output)
    self.assertIn("speed: 100 km/h;", output)
    self.assertIn("// NOTICE: callback_flags is deprecated (original value: bitmask(CB10, CB161))", output)
