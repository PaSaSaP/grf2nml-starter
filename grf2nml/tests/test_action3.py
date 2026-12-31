import os
import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.converter import convert
from grf2nml.parser import Node, parse_file

from grf2nml.generator import generate_node
from grf2nml.generator.callback_results import callback_return_constant


def convert_source(source: str, cargo_labels: object | None = None) -> str:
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
      "FEAT_OBJECTS": "obj",
    }
    abbrev = abbrev_map.get(feature, feature.lower())
    pattern = (
      rf"switch\({feature}, SELF, cb_\w+_\w+_{abbrev}_"
      rf"{re.escape(name)},\s*"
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
  def test_expands_industry_action3_dispatcher_into_graphics_callbacks(self) -> None:
    dispatcher = make_node(
      "ref_255_2 = Switch(feature=INDUSTRY, ref_id=255, "
      "related_scope=False, code='current_callback', "
      "ranges={40: ref_241_1, 41: CB(0), 56: CB(226), 330: CB(12)}, "
      "default=ref_255_1)",
      1,
    )
    ref_target = make_node(
      "ref_241_1 = Switch(feature=INDUSTRY, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))",
      2,
    )
    default_target = make_node(
      "ref_255_1 = Switch(feature=INDUSTRY, ref_id=255, related_scope=False, code='1', ranges={}, default=CB(0))",
      3,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY, wagon_override=False, ids=[29], maps={}, default=ref_255_2)",
      4,
    )

    output = generate_node(
      action3,
      [dispatcher, ref_target, default_target, action3],
    )

    self.assertIn(
      "item(FEAT_INDUSTRIES, industry_29, 29) {",
      output,
    )
    self.assertIn(
      "location_check: ref_241_1;",
      output,
    )
    self.assertIn(
      "random_prod_change: return CB_RESULT_IND_PROD_NO_CHANGE;",
      output,
    )
    self.assertIn(
      "extra_text_fund: return 226;",
      output,
    )
    self.assertIn("colour: return COLOUR_ORANGE;", output)
    self.assertIn("produce_256_ticks: ref_255_1;", output)
    self.assertIn("expanded from Action2 dispatcher ref_255_2", output)
    self.assertIn(
      "/// This item maps callback bindings from the original Action3.",
      output,
    )
    self.assertIn(
      "/// Callback entries expanded from Action2 dispatcher ref_255_2.",
      output,
    )
    self.assertNotIn("CB(", output)
    self.assertNotIn("TODO: Action3", output)

  def test_maps_industry_tile_action3_default_graphics(self) -> None:
    switch = make_node(
      "ref_255_8 = Switch(feature=INDUSTRY_TILE, ref_id=255, related_scope=False, code='1', ranges={}, default=CB(1))",
      1,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[175], maps={}, default=ref_255_8)",
      2,
    )

    output = generate_node(action3, [switch, action3])

    self.assertIn(
      "item(FEAT_INDUSTRYTILES, industry_tile_175, 175) {",
      output,
    )
    self.assertIn("default: ref_255_8;", output)
    self.assertNotIn("/// TODO:", output)
    self.assertNotIn("// TODO:", output)

  def test_expands_industry_tile_action3_callback_dispatcher(self) -> None:
    dispatcher = make_node(
      "ref_255_8 = Switch(feature=INDUSTRY_TILE, ref_id=255, "
      "related_scope=False, code='getbits(current_callback, 0, 8)', "
      "ranges={0x26: ref_240_1, 0x2B: ref_242_1}, "
      "default=ref_255_7)",
      1,
    )
    callback_target = make_node(
      "ref_240_1 = Switch(feature=INDUSTRY_TILE, ref_id=240, related_scope=False, code='1', ranges={}, default=CB(1))",
      2,
    )
    cargo_target = make_node(
      "ref_242_1 = Switch(feature=INDUSTRY_TILE, ref_id=242, related_scope=False, code='1', ranges={}, default=CB(2))",
      3,
    )
    default_target = make_node(
      "ref_255_7 = Switch(feature=INDUSTRY_TILE, ref_id=255, related_scope=False, code='1', ranges={}, default=CB(0))",
      4,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[175], maps={}, default=ref_255_8)",
      5,
    )

    output = generate_node(
      action3,
      [
        dispatcher,
        callback_target,
        cargo_target,
        default_target,
        action3,
      ],
    )

    self.assertIn("anim_next_frame: ref_240_1;", output)
    self.assertIn("cargo_amount_accept: ref_242_1;", output)
    self.assertIn("default: ref_255_7;", output)
    self.assertNotIn("default: ref_255_8;", output)

  def test_expands_action3_dispatcher_with_cross_type_targets(self) -> None:
    dispatcher = make_node(
      "dispatcher = Switch(feature=INDUSTRY, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x28: random_target, 0x29: switch_target}, "
      "default=random_default)",
      1,
    )
    random_target = make_node(
      "random_target = RandomSwitch(feature=INDUSTRY, groups=[switch_target])",
      2,
    )
    switch_target = make_node(
      "switch_target = Switch(feature=INDUSTRY, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))",
      3,
    )
    random_default = make_node(
      "random_default = RandomSwitch(feature=INDUSTRY, groups=[switch_target])",
      4,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY, wagon_override=False, ids=[1], maps={}, default=dispatcher)",
      5,
    )

    output = generate_node(
      action3,
      [dispatcher, random_target, switch_target, random_default, action3],
    )

    self.assertIn("location_check: random_target;", output)
    self.assertIn("random_prod_change: switch_target;", output)
    self.assertIn("produce_256_ticks: random_default;", output)
    self.assertNotIn("/// TODO:", output)
    self.assertNotIn("// TODO:", output)

  def test_action3_default_random_switch_with_cross_type_groups(self) -> None:
    switch_target = make_node(
      "switch_target = Switch(feature=INDUSTRY, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))",
      1,
    )
    random_inner = make_node(
      "random_inner = RandomSwitch(feature=INDUSTRY, groups=[switch_target])",
      2,
    )
    random_target = make_node(
      "random_target = RandomSwitch(feature=INDUSTRY, groups=[switch_target, random_inner])",
      3,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY, wagon_override=False, ids=[1], maps={}, default=random_target)",
      4,
    )

    output = generate_node(
      action3,
      [random_target, switch_target, random_inner, action3],
    )

    self.assertIn("default: random_target;", output)
    self.assertNotIn("/// TODO:", output)
    self.assertNotIn("// TODO:", output)

    random_output = generate_node(
      random_target,
      [random_target, switch_target, random_inner, random_target],
    )
    self.assertIn("1: switch_target;", random_output)
    self.assertIn("1: random_inner;", random_output)
    self.assertNotIn("TODO", random_output)

  def test_expands_action3_mixed_named_and_ref_targets(self) -> None:
    dispatcher = make_node(
      "dispatcher = Switch(feature=INDUSTRY, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x28: Ref(241), 0x29: random_target}, "
      "default=random_default)",
      1,
    )
    random_target = make_node(
      "random_target = RandomSwitch(feature=INDUSTRY, groups=[switch_target])",
      2,
    )
    switch_target = make_node(
      "switch_target = Switch(feature=INDUSTRY, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))",
      3,
    )
    random_default = make_node(
      "random_default = RandomSwitch(feature=INDUSTRY, groups=[switch_target])",
      4,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY, wagon_override=False, ids=[1], maps={}, default=dispatcher)",
      5,
    )

    output = generate_node(
      action3,
      [dispatcher, random_target, switch_target, random_default, action3],
    )

    self.assertIn("location_check: switch_target;", output)
    self.assertIn("random_prod_change: random_target;", output)
    self.assertIn("produce_256_ticks: random_default;", output)
    self.assertNotIn("/// TODO:", output)
    self.assertNotIn("// TODO:", output)

  def test_collects_callback_contexts_through_random_switch(self) -> None:
    from grf2nml.generator.action3 import _collect_switch_callback_contexts

    dispatcher = make_node(
      "dispatcher = Switch(feature=INDUSTRY, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x28: random_target}, default=CB(0))",
      1,
    )
    random_target = make_node(
      "random_target = RandomSwitch(feature=INDUSTRY, groups=[switch_target])",
      2,
    )
    switch_target = make_node(
      "switch_target = Switch(feature=INDUSTRY, ref_id=241, "
      "related_scope=False, code='extra_callback_info2', "
      "ranges={}, default=CB(7))",
      3,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY, wagon_override=False, ids=[1], maps={}, default=dispatcher)",
      4,
    )

    contexts = _collect_switch_callback_contexts([dispatcher, random_target, switch_target, action3])

    self.assertIn("switch_target", contexts)
    self.assertEqual(
      contexts["switch_target"],
      {"extra_callback_info2": "ind_creation"},
    )

  def test_expands_action3_callback_dispatchers_for_other_features(self) -> None:
    examples = (
      ("TRAIN", 0x01, "random_trigger"),
      ("RV", 0x01, "random_trigger"),
      ("SHIP", 0x01, "random_trigger"),
      ("AIRCRAFT", 0x01, "random_trigger"),
      ("STATION", 0x13, "availability"),
      ("CANAL", 0x147, "sprite_offset"),
      ("HOUSE", 0x17, "construction_check"),
      ("CARGO", 0x39, "profit"),
      ("AIRPORT", 0x155, "additional_text"),
      ("OBJECT", 0x157, "tile_check"),
      ("AIRPORT_TILE", 0x150, "foundations"),
      ("ROAD_STOP", 0x13, "availability"),
    )
    for feature, callback_id, callback_name in examples:
      with self.subTest(feature=feature):
        dispatcher = make_node(
          f"ref_240_1 = Switch(feature={feature}, ref_id=240, "
          "related_scope=False, code='current_callback', "
          f"ranges={{{callback_id}: CB(1)}}, default=CB(0))",
          1,
        )
        action3 = make_node(
          f"Action3(feature={feature}, wagon_override=False, ids=[1], maps={{}}, default=ref_240_1)",
          2,
        )

        output = generate_node(action3, [dispatcher, action3])

        expected_return = "return 1"
        constant = callback_return_constant(1, {callback_name})
        if constant is not None:
          expected_return = f"return {constant}"
        self.assertIn(f"{callback_name}: {expected_return};", output)
        self.assertIn("default: return 0;", output)

  def test_keeps_cargo_mapped_action3_features_unsupported(self) -> None:
    action3 = make_node(
      "Action3(feature=RAILTYPE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      1,
    )

    output = generate_node(action3, [action3])

    self.assertIn("item(FEAT_RAILTYPES, item_1, 1) {", output)
    self.assertIn("/// TODO: Unresolved Action2 switch reference", output)
    self.assertNotIn("generate_stub", output)

  def test_maps_extra_callback_info_from_action3_callbacks(self) -> None:
    source = "\n".join(
      [
        "ref_loc_child = Switch(feature=INDUSTRY, ref_id=20, "
        "related_scope=False, code='extra_callback_info2', "
        "ranges={0: CB(42), 1: ref_rand, 2: ref_fund, 3: ref_prosp}, "
        "default=CB(0))",
        "ref_loc = Switch(feature=INDUSTRY, ref_id=21, "
        "related_scope=False, code='build_type', "
        "ranges={1: ref_loc_child}, default=CB(0))",
        "ref_cb = Switch(feature=INDUSTRY, ref_id=22, "
        "related_scope=False, code='current_callback', "
        "ranges={0x28: ref_loc}, default=CB(0))",
        "Action3(feature=INDUSTRY, ids=[1], default=ref_cb)",
        "ref_snd = Switch(feature=TRAIN, ref_id=30, "
        "related_scope=False, code='getbits(extra_callback_info1, 0, 8)', "
        "ranges={1: CB(5), 2: CB(42)}, default=CB(0))",
        "ref_snd_cb = Switch(feature=TRAIN, ref_id=31, "
        "related_scope=False, code='current_callback', "
        "ranges={0x33: ref_snd}, default=CB(0))",
        "Action3(feature=TRAIN, ids=[2], default=ref_snd_cb)",
        "ref_shared = Switch(feature=INDUSTRY, ref_id=40, "
        "related_scope=False, code='extra_callback_info2', "
        "ranges={0: ref_a}, default=ref_b)",
        "ref_shared_cb = Switch(feature=INDUSTRY, ref_id=41, "
        "related_scope=False, code='current_callback', "
        "ranges={0x28: ref_shared, 0x2F: ref_shared}, default=CB(0))",
        "Action3(feature=INDUSTRY, ids=[3], default=ref_shared_cb)",
      ]
    )
    with TemporaryDirectory() as directory:
      input_path = Path(directory) / "callbacks.py"
      input_path.write_text(source, encoding="utf-8")
      nodes = list(parse_file(str(input_path)))

    loc_output = generate_node(nodes[0], nodes)
    self.assertIn("IND_CREATION_GENERATION: return 42;", loc_output)
    self.assertIn("IND_CREATION_RANDOM: ref_rand;", loc_output)
    self.assertIn("IND_CREATION_FUND: ref_fund;", loc_output)
    self.assertIn("IND_CREATION_PROSPECT: ref_prosp;", loc_output)

    snd_output = generate_node(nodes[4], nodes)
    self.assertIn("SOUND_EVENT_START: return 5;", snd_output)
    self.assertIn("SOUND_EVENT_TUNNEL: return 42;", snd_output)

    shared_output = generate_node(nodes[7], nodes)
    self.assertIn("0: ref_a;", shared_output)
    self.assertNotIn("IND_CREATION_", shared_output)

  def test_omits_item_id_on_subsequent_blocks_for_same_item(self) -> None:
    from grf2nml.main import convert

    source = "\n".join(
      [
        "Define(feature=INDUSTRY, id=29, props={'substitute_type': 5})",
        "ref_255_1 = Switch(feature=INDUSTRY, ref_id=255, related_scope=False, code='1', ranges={}, default=CB(0))",
        "Action3(feature=INDUSTRY, wagon_override=False, ids=[29], maps={}, default=ref_255_1)",
        "Define(feature=INDUSTRY_TILE, id=29, props={'substitute_type': 1})",
        "Define(feature=INDUSTRY_TILE, id=29, props={'anim_speed': 2})",
        "ref_255_2 = Switch(feature=INDUSTRY_TILE, ref_id=255, "
        "related_scope=False, code='1', ranges={}, default=CB(0))",
        "Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[29, 29], maps={}, default=ref_255_2)",
      ]
    )
    with TemporaryDirectory() as directory:
      input_path = Path(directory) / "items.py"
      output_path = Path(directory) / "items.nml"
      input_path.write_text(source, encoding="utf-8")
      convert(str(input_path), str(output_path))
      output = output_path.read_text(encoding="utf-8")

    self.assertEqual(output.count("item(FEAT_INDUSTRIES, industry_29, 29) {"), 1)
    self.assertEqual(output.count("item(FEAT_INDUSTRIES, industry_29) {"), 1)
    self.assertEqual(output.count("item(FEAT_INDUSTRYTILES, industry_tile_29, 29) {"), 1)
    self.assertEqual(output.count("item(FEAT_INDUSTRYTILES, industry_tile_29) {"), 3)

    # Also verify standalone generate_node(node, all_nodes) without declared_items
    with TemporaryDirectory() as directory:
      input_path = Path(directory) / "standalone.py"
      input_path.write_text(source, encoding="utf-8")
      nodes = list(parse_file(str(input_path)))
    ind_def_out = generate_node(nodes[0], nodes)
    ind_a3_out = generate_node(nodes[2], nodes)
    self.assertIn("item(FEAT_INDUSTRIES, industry_29, 29) {", ind_def_out)
    self.assertIn("item(FEAT_INDUSTRIES, industry_29) {", ind_a3_out)
    self.assertNotIn("item(FEAT_INDUSTRIES, industry_29, 29) {", ind_a3_out)


class CallbackFeatureScopingTests(unittest.TestCase):
  """Rozwiązywanie nazw callbacków jest izolowane per feature (feature, callback_id)."""

  def _dispatcher_and_action3(self, feature: str, callback_id: int):
    dispatcher = make_node(
      f"ref_240_1 = Switch(feature={feature}, ref_id=240, "
      "related_scope=False, code='current_callback', "
      f"ranges={{{callback_id}: CB(1)}}, default=CB(0))",
      1,
    )
    action3 = make_node(
      f"Action3(feature={feature}, wagon_override=False, ids=[1], maps={{}}, default=ref_240_1)",
      2,
    )
    return dispatcher, action3

  def test_same_callback_id_in_different_features_resolves_independently(self) -> None:
    # Ten sam ID callbacku (0x15) w różnych feature ma różne nazwy NML i
    # nie może powodować ze sobą konfliktu.
    for feature, callback_id, expected_name in (
      ("TRAIN", 0x15, "cargo_capacity"),
      ("AIRCRAFT", 0x15, "passenger_capacity"),
    ):
      with self.subTest(feature=feature, callback_id=callback_id):
        dispatcher, action3 = self._dispatcher_and_action3(feature, callback_id)
        output = generate_node(action3, [dispatcher, action3])
        self.assertIn(f"{expected_name}: return 1;", output)
        self.assertNotIn("No unique NML callback name", output)

  def test_train_callback_resolves(self) -> None:
    dispatcher, action3 = self._dispatcher_and_action3("TRAIN", 0x01)
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("random_trigger: return 1;", output)
    self.assertNotIn("No unique NML callback name", output)

  def test_house_callback_resolves(self) -> None:
    dispatcher, action3 = self._dispatcher_and_action3("HOUSE", 0x17)
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("construction_check: return 1;", output)
    self.assertNotIn("No unique NML callback name", output)

  def test_within_feature_conflict_is_reported(self) -> None:
    # W obrębie FEAT_TRAINS ID 0x36 ma wiele różnych nazw (length, speed,
    # weight, ...) — to rzeczywisty konflikt, zgłaszany zamiast dowolnego
    # wyboru nazwy.
    dispatcher, action3 = self._dispatcher_and_action3("TRAIN", 0x36)
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn(
      "// TODO: No unique NML callback name for FEAT_TRAINS callback ID 0x36",
      output,
    )

  def test_existing_industry_mapping_kept_without_regression(self) -> None:
    dispatcher, action3 = self._dispatcher_and_action3("INDUSTRY", 0x28)
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("location_check: return 1;", output)
    self.assertNotIn("No unique NML callback name", output)


class CallbackDiagnosticTests(unittest.TestCase):
  """Brak jednoznacznej nazwy ma konkretną przyczynę (konflikt wewnątrz feature), nie z ID z innego feature."""

  def _train_action3_source(self, callback_id: int) -> str:
    return (
      f"ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, "
      f"code='current_callback', ranges={{{callback_id}: CB(1)}}, default=CB(0))\n"
      "Action3(feature=TRAIN, ids=[1], maps={}, default=ref_240_1)\n"
    )

  def test_train_0x2D_conflict_lists_colour_mapping_names(self) -> None:
    output = convert_source(self._train_action3_source(0x2D))
    # callback 0x2D maps uniquely to colour_mapping after purchase_colour_mapping was disabled
    self.assertIn("colour_mapping: return 1;", output)
    self.assertNotIn("purchase_colour_mapping", output)
    self.assertNotIn("maps to multiple NML names", output)
    self.assertNotIn("callback is not defined for feature FEAT_TRAINS", output)

  def test_train_0x36_conflict_lists_all_vehicle_names(self) -> None:
    output = convert_source(self._train_action3_source(0x36))
    self.assertIn("0x36", output)
    self.assertIn("maps to multiple NML names", output)
    # Konkretne nazwy z konfliktu odróżnianych przez var10/flag_bit.
    for name in ("loading_speed", "length", "speed", "weight", "tractive_effort_coefficient"):
      self.assertIn(name, output)
    self.assertIn("distinguished by var10/flag_bit", output)
    self.assertNotIn("callback is not defined for feature FEAT_TRAINS", output)

  def test_same_id_in_other_feature_does_not_change_train_diagnostic(self) -> None:
    # Dodanie HOUSE z tym samym ID nie może zmienić diagnostyki TRAIN —
    # przestrzeń nazw jest per feature.
    output = convert_source(
      self._train_action3_source(0x36)
      + "ref_house_241_1 = Switch(feature=HOUSE, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(0))\n"
    )
    train_line = next(line for line in output.splitlines() if "FEAT_TRAINS callback ID 0x36" in line)
    self.assertIn("maps to multiple NML names", train_line)
    self.assertIn("FEAT_TRAINS", train_line)


class DirectReturnValueConversionTests(unittest.TestCase):
  """Bezpośrednie return <liczba> w Action3 są konwertowane na nazwane stałe."""

  def test_anim_next_frame_converted_from_direct_return(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=INDUSTRY_TILE, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x26: CB(0xFE)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("anim_next_frame: return CB_RESULT_NEXT_FRAME;", output)

  def test_animation_stopped_from_direct_return(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=INDUSTRY_TILE, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x26: CB(0xFF)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("anim_next_frame: return CB_RESULT_STOP_ANIMATION;", output)

  def test_anim_control_converted_from_direct_return(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=INDUSTRY_TILE, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x25: CB(0xFE)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("anim_control: return CB_RESULT_START_ANIMATION;", output)

  def test_tile_check_converted_from_direct_return(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=INDUSTRY_TILE, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x2F: CB(0x400)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("tile_check: return CB_RESULT_LOCATION_ALLOW;", output)

  def test_location_check_converted_from_direct_return(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=INDUSTRY, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x28: CB(0x401)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("location_check: return CB_RESULT_LOCATION_DISALLOW;", output)

  def test_random_prod_change_converted_from_direct_return(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=INDUSTRY, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x29: CB(0x02)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("random_prod_change: return CB_RESULT_IND_PROD_DOUBLE;", output)

  def test_monthly_prod_change_converted(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=INDUSTRY, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x35: CB(0x0D)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn(
      "monthly_prod_change: return CB_RESULT_IND_PROD_DECREMENT_BY_1;",
      output,
    )

  def test_cargo_subtype_display_converted(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=INDUSTRY, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x37: CB(0x400)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("cargo_subtype_display: return CB_RESULT_NO_TEXT;", output)

  def test_unmapped_value_preserved(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=INDUSTRY, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x38: CB(226)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("extra_text_fund: return 226;", output)

  def test_unmapped_anim_speed_preserved(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=INDUSTRY_TILE, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x27: CB(100)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("anim_speed: return 100;", output)

  def test_stations_anim_next_frame_converted(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=STATION, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x141: CB(0xFE)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=STATION, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("anim_next_frame: return CB_RESULT_NEXT_FRAME;", output)

  def test_stations_tile_check_converted(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=STATION, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x149: CB(0x408)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=STATION, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn(
      "tile_check: return CB_RESULT_LOCATION_DISALLOW_NOT_ON_RIVER;",
      output,
    )

  def test_houses_foundations_converted(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=HOUSE, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x14E: CB(0x01)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=HOUSE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("foundations: return CB_RESULT_FOUNDATIONS;", output)

  def test_houses_autoslope_converted(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=HOUSE, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x14F: CB(0x00)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=HOUSE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("autoslope: return CB_RESULT_AUTOSLOPE;", output)

  def test_objects_tile_check_converted(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=OBJECT, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x157: CB(0x402)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=OBJECT, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn(
      "tile_check: return CB_RESULT_LOCATION_DISALLOW_ONLY_RAINFOREST;",
      output,
    )

  def test_airport_tiles_foundations_converted(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=AIRPORT_TILE, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x150: CB(0x01)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=AIRPORT_TILE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("foundations: return CB_RESULT_FOUNDATIONS;", output)

  def test_production_flag_with_bitmask(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=INDUSTRY, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x29: CB(0x02 | 0x80)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn(
      "random_prod_change: return CB_RESULT_IND_PROD_DOUBLE | bitmask(7);",
      output,
    )

  def test_switch_reference_still_converted(self) -> None:
    source = "\n".join(
      [
        "ref_240_1 = Switch(feature=INDUSTRY_TILE, ref_id=240, "
        "related_scope=False, code='current_callback', "
        "ranges={0x26: ref_child}, default=CB(0))",
        "ref_child = Switch(feature=INDUSTRY_TILE, ref_id=241, "
        "related_scope=False, code='1', "
        "ranges={0xFE: CB(0xFE)}, default=CB(0))",
        "Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      ]
    )
    output = convert_source(source)
    self.assertIn(
      "anim_next_frame: cb_anim_next_frame_switch_it_ref_child;",
      output,
    )
    self.assertIn(
      "0xFE: return CB_RESULT_NEXT_FRAME;",
      switch_block(output, "ref_child", "FEAT_INDUSTRYTILES"),
    )

  def test_plain_return_outside_callback_unchanged(self) -> None:
    action3 = make_node(
      "Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[1], maps={}, default=CB(254))",
      1,
    )
    output = generate_node(action3, [action3])
    self.assertIn("default: return 254;", output)

  def test_direct_return_with_expression(self) -> None:
    dispatcher = make_node(
      "ref_240_1 = Switch(feature=INDUSTRY_TILE, ref_id=240, "
      "related_scope=False, code='current_callback', "
      "ranges={0x26: CB(0xFE)}, default=CB(0))",
      1,
    )
    action3 = make_node(
      "Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)",
      2,
    )
    output = generate_node(action3, [dispatcher, action3])
    self.assertIn("anim_next_frame: return CB_RESULT_NEXT_FRAME;", output)


class ConvertDispatcherAction3Tests(unittest.TestCase):
  def _convert(self, source: str, cargo_labels: object | None = None) -> str:
    return convert_source(source, cargo_labels=cargo_labels)

  def test_convert_train_dispatcher(self) -> None:
    source = """ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_TRAINS, SELF, ref_240_1, current_callback)", output)
    self.assertIn("random_trigger: cb_random_trigger_switch_veh_ref_241_1;", output)
    self.assertIn("default: return 0;", output)
    self.assertIn("item(FEAT_TRAINS, item_1, 1) {", output)

  def test_convert_rv_dispatcher(self) -> None:
    source = """ref_240_1 = Switch(feature=RV, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=RV, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=RV, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_ROADVEHS, SELF, ref_240_1, current_callback)", output)
    self.assertIn("random_trigger: cb_random_trigger_switch_veh_ref_241_1;", output)
    self.assertIn("item(FEAT_ROADVEHS, item_1, 1) {", output)

  def test_convert_ship_dispatcher(self) -> None:
    source = """ref_240_1 = Switch(feature=SHIP, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=SHIP, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=SHIP, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_SHIPS, SELF, ref_240_1, current_callback)", output)
    self.assertIn("random_trigger: cb_random_trigger_switch_veh_ref_241_1;", output)
    self.assertIn("item(FEAT_SHIPS, item_1, 1) {", output)

  def test_convert_aircraft_dispatcher(self) -> None:
    source = """ref_240_1 = Switch(feature=AIRCRAFT, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=AIRCRAFT, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=AIRCRAFT, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_AIRCRAFT, SELF, ref_240_1, current_callback)", output)
    self.assertIn("random_trigger: cb_random_trigger_switch_veh_ref_241_1;", output)
    self.assertIn("item(FEAT_AIRCRAFT, item_1, 1) {", output)

  def test_convert_station_dispatcher(self) -> None:
    source = """ref_240_1 = Switch(feature=STATION, ref_id=240, related_scope=False, code='current_callback', ranges={19: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=STATION, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=STATION, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_STATIONS, SELF, ref_240_1, current_callback)", output)
    self.assertIn("availability: cb_availability_switch_sta_ref_241_1;", output)
    self.assertIn("item(FEAT_STATIONS, item_1, 1) {", output)

  def test_convert_house_dispatcher(self) -> None:
    source = """ref_240_1 = Switch(feature=HOUSE, ref_id=240, related_scope=False, code='current_callback', ranges={23: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=HOUSE, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=HOUSE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_HOUSES, SELF, ref_240_1, current_callback)", output)
    self.assertIn("construction_check: cb_construction_check_switch_obj_ref_241_1;", output)
    self.assertIn("item(FEAT_HOUSES, house_1, -1) {", output)

  def test_convert_house_dispatcher_maps_purchase(self) -> None:
    source = """ref_240_1 = Switch(feature=HOUSE, ref_id=240, related_scope=False, code='current_callback', ranges={23: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=HOUSE, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
ref_39_19 = Switch(feature=HOUSE, ref_id=39, related_scope=False, code='1', ranges={}, default=CB(4))
Action3(feature=HOUSE, wagon_override=False, ids=[1], maps={0xFF: ref_39_19}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_HOUSES, SELF, ref_240_1, current_callback)", output)
    self.assertIn("purchase: cb_purchase_switch_obj_ref_39_19;", output)
    self.assertNotIn("/// TODO:", output)
    self.assertNotIn("// TODO:", output)
    self.assertIn("item(FEAT_HOUSES, house_1, -1) {", output)

  def test_convert_train_dispatcher_maps_purchase(self) -> None:
    source = """ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
ref_39_19 = Switch(feature=TRAIN, ref_id=39, related_scope=False, code='1', ranges={}, default=CB(4))
Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={0xFF: ref_39_19}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_TRAINS, SELF, ref_240_1, current_callback)", output)
    self.assertIn("purchase: cb_purchase_switch_veh_ref_39_19;", output)
    self.assertNotIn("/// TODO:", output)
    self.assertNotIn("// TODO:", output)

  def test_convert_train_dispatcher_maps_purchase_and_waiting(self) -> None:
    source = """ref_240_1 = Switch(feature=STATION, ref_id=240, related_scope=False, code='current_callback', ranges={19: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=STATION, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
ref_39_19 = Switch(feature=STATION, ref_id=39, related_scope=False, code='1', ranges={}, default=CB(4))
Action3(feature=STATION, wagon_override=False, ids=[1], maps={0xFE: ref_39_19, 0xFF: ref_39_19}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_STATIONS, SELF, ref_240_1, current_callback)", output)
    self.assertIn("0xFE: ref_39_19;", output)
    self.assertIn("purchase: ref_39_19;", output)
    self.assertNotIn("/// TODO:", output)
    self.assertNotIn("// TODO:", output)

  def test_convert_train_dispatcher_maps_cargo_labels(self) -> None:
    source = """ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
ref_39_19 = Switch(feature=TRAIN, ref_id=39, related_scope=False, code='1', ranges={}, default=CB(4))
Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={0: ref_39_19, 0xFF: ref_39_19}, default=ref_240_1)
"""
    output = self._convert(source, cargo_labels={0: "PASS", 1: "MAIL"})
    self.assertIn("PASS: ref_39_19;", output)
    self.assertIn("purchase: ref_39_19;", output)
    self.assertNotIn("CARGO_0x00:", output)
    self.assertNotIn("/// TODO:", output)
    self.assertNotIn("// TODO:", output)

  def test_convert_train_dispatcher_maps_cargo_no_table(self) -> None:
    source = """ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
ref_39_19 = Switch(feature=TRAIN, ref_id=39, related_scope=False, code='1', ranges={}, default=CB(4))
Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={0: ref_39_19, 1: ref_39_19, 2: ref_39_19}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("CARGO_0x00: ref_39_19;", output)
    self.assertIn("CARGO_0x01: ref_39_19;", output)
    self.assertIn("CARGO_0x02: ref_39_19;", output)
    self.assertNotIn("/// TODO:", output)
    self.assertNotIn("// TODO:", output)

  def test_convert_train_dispatcher_maps_cargo_partial_table(self) -> None:
    source = """ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
ref_39_19 = Switch(feature=TRAIN, ref_id=39, related_scope=False, code='1', ranges={}, default=CB(4))
Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={0: ref_39_19, 1: ref_39_19, 3: ref_39_19}, default=ref_240_1)
"""
    output = self._convert(source, cargo_labels={0: "PASS"})
    self.assertIn("PASS: ref_39_19;", output)
    self.assertIn("CARGO_0x01: ref_39_19;", output)
    self.assertIn("CARGO_0x03: ref_39_19;", output)
    self.assertNotIn("/// TODO:", output)
    self.assertNotIn("// TODO:", output)

  def test_convert_object_dispatcher(self) -> None:
    source = """ref_240_1 = Switch(feature=OBJECT, ref_id=240, related_scope=False, code='current_callback', ranges={0x157: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=OBJECT, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=OBJECT, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_OBJECTS, SELF, ref_240_1, current_callback)", output)
    self.assertIn("tile_check: cb_tile_check_switch_obj_ref_241_1;", output)
    self.assertIn("item(FEAT_OBJECTS, item_1, 1) {", output)

  def test_convert_airport_dispatcher(self) -> None:
    source = """ref_240_1 = Switch(feature=AIRPORT, ref_id=240, related_scope=False, code='current_callback', ranges={341: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=AIRPORT, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=AIRPORT, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_AIRPORTS, SELF, ref_240_1, current_callback)", output)
    self.assertIn("additional_text: cb_additional_text_switch_feat_airports_ref_241_1;", output)
    self.assertIn("item(FEAT_AIRPORTS, item_1, 1) {", output)

  def test_convert_canal_dispatcher(self) -> None:
    source = """ref_240_1 = Switch(feature=CANAL, ref_id=240, related_scope=False, code='current_callback', ranges={327: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=CANAL, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=CANAL, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_CANALS, SELF, ref_240_1, current_callback)", output)
    self.assertIn("sprite_offset: cb_sprite_offset_switch_feat_canals_ref_241_1;", output)
    self.assertIn("item(FEAT_CANALS, item_1, 1) {", output)

  def test_convert_road_stop_dispatcher(self) -> None:
    source = """ref_240_1 = Switch(feature=ROAD_STOP, ref_id=240, related_scope=False, code='current_callback', ranges={19: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=ROAD_STOP, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=ROAD_STOP, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_ROADSTOPS, SELF, ref_240_1, current_callback)", output)
    self.assertIn("availability: cb_availability_switch_feat_roadstops_ref_241_1;", output)
    self.assertIn("item(FEAT_ROADSTOPS, item_1, 1) {", output)

  def test_convert_industry_dispatcher_still_works(self) -> None:
    source = """ref_240_1 = Switch(feature=INDUSTRY, ref_id=240, related_scope=False, code='current_callback', ranges={40: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=INDUSTRY, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=INDUSTRY, wagon_override=False, ids=[29], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_INDUSTRIES, SELF, ref_240_1, current_callback)", output)
    self.assertIn("location_check: cb_location_check_switch_ind_ref_241_1;", output)
    self.assertIn("item(FEAT_INDUSTRIES, industry_29, 29) {", output)

  def test_convert_industry_tile_dispatcher_still_works(self) -> None:
    source = """ref_240_1 = Switch(feature=INDUSTRY_TILE, ref_id=240, related_scope=False, code='current_callback', ranges={0x27: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=INDUSTRY_TILE, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[175], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_INDUSTRYTILES, SELF, ref_240_1, current_callback)", output)
    self.assertIn("anim_speed: cb_anim_speed_switch_it_ref_241_1;", output)
    self.assertIn("item(FEAT_INDUSTRYTILES, industry_tile_175, 175) {", output)


class ConvertDispatcherNoCallbackNamesTests(unittest.TestCase):
  def _convert(self, source: str) -> str:
    return convert_source(source)

  def test_convert_railtype_dispatcher_with_todo_comments(self) -> None:
    source = """ref_240_1 = Switch(feature=RAILTYPE, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=RAILTYPE, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=RAILTYPE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_RAILTYPES, SELF, ref_240_1, current_callback)", output)
    self.assertIn("/// TODO: No unique NML callback name for FEAT_RAILTYPES callback ID 0x1", output)
    self.assertIn("item(FEAT_RAILTYPES, item_1, 1) {", output)

  def test_convert_roadtype_dispatcher_with_todo_comments(self) -> None:
    source = """ref_240_1 = Switch(feature=ROADTYPE, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=ROADTYPE, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=ROADTYPE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_ROADTYPES, SELF, ref_240_1, current_callback)", output)
    self.assertIn("/// TODO: No unique NML callback name for FEAT_ROADTYPES callback ID 0x1", output)
    self.assertIn("item(FEAT_ROADTYPES, item_1, 1) {", output)

  def test_convert_tramtype_dispatcher_with_todo_comments(self) -> None:
    source = """ref_240_1 = Switch(feature=TRAMTYPE, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=TRAMTYPE, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=TRAMTYPE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_TRAMTYPES, SELF, ref_240_1, current_callback)", output)
    self.assertIn("/// TODO: No unique NML callback name for FEAT_TRAMTYPES callback ID 0x1", output)
    self.assertIn("item(FEAT_TRAMTYPES, item_1, 1) {", output)

  def test_convert_badge_dispatcher_with_todo_comments(self) -> None:
    source = """ref_240_1 = Switch(feature=BADGE, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=BADGE, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=BADGE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("switch(FEAT_BADGES, SELF, ref_240_1, current_callback)", output)
    self.assertIn("/// TODO: No unique NML callback name for FEAT_BADGES callback ID 0x1", output)
    self.assertIn("item(FEAT_BADGES, item_1, 1) {", output)


class ConvertDispatcherNotRecognizedTests(unittest.TestCase):
  def _convert(self, source: str) -> str:
    return convert_source(source)

  def test_convert_dispatcher_not_recognized_when_code_is_not_current_callback(self) -> None:
    source = """ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='extra_callback_info2', ranges={1: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertNotIn("switch(FEAT_TRAINS, SELF, ref_240_1, current_callback)", output)
    self.assertIn("item(FEAT_TRAINS, item_1, 1) {", output)

  def test_convert_dispatcher_not_recognized_when_default_is_not_switch(self) -> None:
    source = """ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={}, default=CB(0))
"""
    output = self._convert(source)
    self.assertNotIn("random_trigger:", output)
    self.assertIn("item(FEAT_TRAINS, item_1, 1) {", output)
    self.assertIn("default: return 0;", output)

  def test_convert_dispatcher_not_recognized_for_unknown_feature(self) -> None:
    source = """ref_240_1 = Switch(feature=UNKNOWN_FEATURE, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=UNKNOWN_FEATURE, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=UNKNOWN_FEATURE, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("TODO: Action3", output)

  def test_convert_dispatcher_not_recognized_when_no_default(self) -> None:
    source = """ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1})
ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={})
"""
    output = self._convert(source)
    self.assertNotIn("random_trigger:", output)
    self.assertIn("item(FEAT_TRAINS, item_1, 1) {", output)
    self.assertIn("/// TODO: FEAT_TRAINS Action3 has no default target", output)


class ConvertCargoAmountAcceptHexTests(unittest.TestCase):
  def _convert(self, source: str) -> str:
    return convert_source(source)

  def test_convert_cargo_amount_accept_hex_formatting(self) -> None:
    source = """ref_dispatcher = Switch(feature=INDUSTRY_TILE, ref_id=255, related_scope=False, code='current_callback', ranges={0x2B: ref_242_1}, default=CB(0))
ref_242_1 = Switch(feature=INDUSTRY_TILE, ref_id=242, related_scope=False, code='getbits(LOAD_PERM(0x0), 0, 3)', ranges={1: CB(8), 2: CB(128), 3: CB(136), 4: CB(2048), 5: CB(2056), 6: CB(2176), 7: CB(2184)}, default=CB(0))
Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[1], maps={}, default=ref_dispatcher)
"""
    output = self._convert(source)
    self.assertIn("cb_cargo_amount_accept_switch_it_ref_242_1", output)
    self.assertIn(
      "switch(FEAT_INDUSTRYTILES, SELF, cb_cargo_amount_accept_switch_it_ref_242_1, getbits(LOAD_PERM(0x00), 0, 3))",
      output,
    )
    self.assertIn("1: return 0x08;", output)
    self.assertIn("2: return 0x80;", output)
    self.assertIn("3: return 0x88;", output)
    self.assertIn("4: return 0x800;", output)
    self.assertIn("5: return 0x808;", output)
    self.assertIn("6: return 0x880;", output)
    self.assertIn("7: return 0x888;", output)
    self.assertIn("return 0;", output)
    self.assertNotIn("return 8;", output)
    self.assertNotIn("return 128;", output)

  def test_convert_cargo_amount_accept_default_return_zero_preserved(self) -> None:
    source = """ref_dispatcher = Switch(feature=INDUSTRY_TILE, ref_id=255, related_scope=False, code='current_callback', ranges={0x2B: ref_242_1}, default=CB(0))
ref_242_1 = Switch(feature=INDUSTRY_TILE, ref_id=242, related_scope=False, code='getbits(LOAD_PERM(0x0), 0, 3)', ranges={1: CB(8)}, default=CB(0))
Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[1], maps={}, default=ref_dispatcher)
"""
    output = self._convert(source)
    self.assertIn("1: return 0x08;", output)
    self.assertIn("    return 0;", output)
    self.assertNotIn("return 0x00;", output)


class ConvertCargoAmountAcceptRegressionTests(unittest.TestCase):
  def _convert(self, source: str) -> str:
    return convert_source(source)

  def test_convert_other_callback_stays_decimal(self) -> None:
    source = """ref_dispatcher = Switch(feature=INDUSTRY_TILE, ref_id=255, related_scope=False, code='current_callback', ranges={0x26: ref_242_1}, default=CB(0))
ref_242_1 = Switch(feature=INDUSTRY_TILE, ref_id=242, related_scope=False, code='1', ranges={}, default=CB(100))
Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[1], maps={}, default=ref_dispatcher)
"""
    output = self._convert(source)
    self.assertIn("anim_next_frame: cb_anim_next_frame_switch_it_ref_242_1;", output)
    self.assertIn("return 100;", output)
    self.assertNotIn("return 0x64;", output)

  def test_convert_location_check_stays_decimal(self) -> None:
    source = """ref_dispatcher = Switch(feature=INDUSTRY, ref_id=255, related_scope=False, code='current_callback', ranges={0x28: ref_242_1}, default=CB(0))
ref_242_1 = Switch(feature=INDUSTRY, ref_id=242, related_scope=False, code='1', ranges={}, default=CB(500))
Action3(feature=INDUSTRY, wagon_override=False, ids=[1], maps={}, default=ref_dispatcher)
"""
    output = self._convert(source)
    self.assertIn("location_check: cb_location_check_switch_ind_ref_242_1;", output)
    self.assertIn("return 500;", output)
    self.assertNotIn("return 0x1F4;", output)

  def test_convert_plain_return_stays_decimal(self) -> None:
    source = """ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='1', ranges={}, default=CB(42))
Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={}, default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("return 42;", output)
    self.assertNotIn("return 0x2A;", output)

  def test_convert_cargo_amount_accept_shared_no_hex(self) -> None:
    source = """ref_dispatcher = Switch(feature=INDUSTRY_TILE, ref_id=255, related_scope=False, code='current_callback', ranges={0x2B: ref_242_1, 0x26: ref_242_1}, default=CB(0))
ref_242_1 = Switch(feature=INDUSTRY_TILE, ref_id=242, related_scope=False, code='getbits(LOAD_PERM(0x0), 0, 3)', ranges={1: CB(8)}, default=CB(0))
Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[1], maps={}, default=ref_dispatcher)
"""
    output = self._convert(source)
    self.assertIn("1: return 8;", output)
    self.assertNotIn("1: return 0x08;", output)


class ConvertAnimationHexTests(unittest.TestCase):
  def _convert(self, source: str) -> str:
    return convert_source(source)

  def test_convert_anim_control_hex_formatting(self) -> None:
    source = """ref_dispatcher = Switch(feature=HOUSE, ref_id=255, related_scope=False, code='current_callback', ranges={0x1B: ref_242_1}, default=CB(0))
ref_242_1 = Switch(feature=HOUSE, ref_id=242, related_scope=False, code='1', ranges={1: CB(100), 2: CB(200), 3: CB(300)}, default=CB(0))
Action3(feature=HOUSE, wagon_override=False, ids=[1], maps={}, default=ref_dispatcher)
"""
    output = self._convert(source)
    self.assertIn("anim_control: cb_anim_control_switch_obj_ref_242_1;", output)
    self.assertIn("switch(FEAT_HOUSES, SELF, cb_anim_control_switch_obj_ref_242_1, 1)", output)
    self.assertIn("1: return 0x64;", output)
    self.assertIn("2: return 0xC8;", output)
    self.assertIn("3: return 0x12C;", output)
    self.assertIn("return 0;", output)

  def test_convert_anim_control_named_constant_priority(self) -> None:
    source = """ref_dispatcher = Switch(feature=HOUSE, ref_id=255, related_scope=False, code='current_callback', ranges={0x1B: ref_242_1}, default=CB(0))
ref_242_1 = Switch(feature=HOUSE, ref_id=242, related_scope=False, code='1', ranges={1: CB(254)}, default=CB(0))
Action3(feature=HOUSE, wagon_override=False, ids=[1], maps={}, default=ref_dispatcher)
"""
    output = self._convert(source)
    self.assertIn("anim_control: cb_anim_control_switch_obj_ref_242_1;", output)
    self.assertIn("1: return CB_RESULT_START_ANIMATION;", output)
    self.assertNotIn("1: return 0xFE;", output)

  def test_convert_construction_anim_hex_formatting(self) -> None:
    source = """ref_dispatcher = Switch(feature=HOUSE, ref_id=255, related_scope=False, code='current_callback', ranges={0x1C: ref_242_1}, default=CB(0))
ref_242_1 = Switch(feature=HOUSE, ref_id=242, related_scope=False, code='1', ranges={1: CB(75)}, default=CB(0))
Action3(feature=HOUSE, wagon_override=False, ids=[1], maps={}, default=ref_dispatcher)
"""
    output = self._convert(source)
    self.assertIn("construction_anim: cb_construction_anim_switch_obj_ref_242_1;", output)
    self.assertIn("1: return 0x4B;", output)

  def test_convert_watched_cargo_accepted_hex_formatting(self) -> None:
    source = """ref_dispatcher = Switch(feature=HOUSE, ref_id=255, related_scope=False, code='current_callback', ranges={0x148: ref_242_1}, default=CB(0))
ref_242_1 = Switch(feature=HOUSE, ref_id=242, related_scope=False, code='1', ranges={1: CB(150)}, default=CB(0))
Action3(feature=HOUSE, wagon_override=False, ids=[1], maps={}, default=ref_dispatcher)
"""
    output = self._convert(source)
    self.assertIn("watched_cargo_accepted: cb_watched_cargo_accepted_switch_obj_ref_242_1;", output)
    self.assertIn("1: return 0x96;", output)

  def test_convert_animation_return_zero_preserved(self) -> None:
    source = """ref_dispatcher = Switch(feature=HOUSE, ref_id=255, related_scope=False, code='current_callback', ranges={0x1B: ref_242_1}, default=CB(0))
ref_242_1 = Switch(feature=HOUSE, ref_id=242, related_scope=False, code='1', ranges={1: CB(100)}, default=CB(0))
Action3(feature=HOUSE, wagon_override=False, ids=[1], maps={}, default=ref_dispatcher)
"""
    output = self._convert(source)
    self.assertIn("1: return 0x64;", output)
    self.assertIn("    return 0;", output)
    self.assertNotIn("return 0x00;", output)


class ConvertAnimationRegressionTests(unittest.TestCase):
  def _convert(self, source: str) -> str:
    return convert_source(source)

  def test_convert_other_callback_stays_decimal_after_animation_hex(self) -> None:
    source = """ref_dispatcher = Switch(feature=HOUSE, ref_id=255, related_scope=False, code='current_callback', ranges={0x17: ref_242_1}, default=CB(0))
ref_242_1 = Switch(feature=HOUSE, ref_id=242, related_scope=False, code='1', ranges={}, default=CB(42))
Action3(feature=HOUSE, wagon_override=False, ids=[1], maps={}, default=ref_dispatcher)
"""
    output = self._convert(source)
    self.assertIn("construction_check: cb_construction_check_switch_obj_ref_242_1;", output)
    self.assertIn("return 42;", output)
    self.assertNotIn("return 0x2A;", output)

  def test_convert_animation_shared_no_hex(self) -> None:
    source = """ref_dispatcher = Switch(feature=HOUSE, ref_id=255, related_scope=False, code='current_callback', ranges={0x1B: ref_242_1, 0x17: ref_242_1}, default=CB(0))
ref_242_1 = Switch(feature=HOUSE, ref_id=242, related_scope=False, code='1', ranges={1: CB(100)}, default=CB(0))
Action3(feature=HOUSE, wagon_override=False, ids=[1], maps={}, default=ref_dispatcher)
"""
    output = self._convert(source)
    self.assertIn("1: return 100;", output)
    self.assertNotIn("1: return 0x64;", output)

  def test_convert_train_visual_effect_without_create_effect(self) -> None:
    source = """ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={0x10: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=TRAIN, wagon_override=False, ids=[1], default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("visual_effect_and_powered: cb_visual_effect_and_powered_switch_veh_ref_241_1;", output)
    self.assertNotIn("effect_spawn_model_and_powered:", output)
    self.assertNotIn("create_effect", output)

  def test_convert_train_visual_effect_with_create_effect(self) -> None:
    source = """ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={0x10: ref_241_1, 0x160: ref_242_1}, default=CB(0))
ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
ref_242_1 = Switch(feature=TRAIN, ref_id=242, related_scope=False, code='1', ranges={}, default=CB(2))
Action3(feature=TRAIN, wagon_override=False, ids=[1], default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("effect_spawn_model_and_powered: cb_visual_effect_and_powered_switch_veh_ref_241_1;", output)
    self.assertIn("create_effect: cb_create_effect_switch_veh_ref_242_1;", output)
    self.assertNotIn("visual_effect_and_powered:", output)

  def test_convert_train_visual_effect_switch_with_conditions(self) -> None:
    source = """ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={0x10: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='cargo_type', ranges={0: CB(0x00), 1: CB(0x10)}, default=CB(0x20))
ref_242_1 = Switch(feature=TRAIN, ref_id=242, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=TRAIN, wagon_override=False, ids=[1], default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("visual_effect_and_powered: cb_visual_effect_and_powered_switch_veh_ref_241_1;", output)
    self.assertNotIn("effect_spawn_model_and_powered:", output)
    self.assertNotIn("create_effect", output)
    # The switch itself contains the conditional logic
    self.assertIn("switch(FEAT_TRAINS, SELF, cb_visual_effect_and_powered_switch_veh_ref_241_1, cargo_type)", output)

  def test_convert_train_visual_effect_with_create_effect_and_conditions(self) -> None:
    source = """ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={0x10: ref_241_1, 0x160: ref_242_1}, default=CB(0))
ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='cargo_type', ranges={0: CB(0x00), 1: CB(0x10)}, default=CB(0x20))
ref_242_1 = Switch(feature=TRAIN, ref_id=242, related_scope=False, code='1', ranges={}, default=CB(2))
Action3(feature=TRAIN, wagon_override=False, ids=[1], default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("effect_spawn_model_and_powered: cb_visual_effect_and_powered_switch_veh_ref_241_1;", output)
    self.assertIn("create_effect: cb_create_effect_switch_veh_ref_242_1;", output)
    self.assertNotIn("visual_effect_and_powered:", output)

  def test_convert_train_visual_effect_only_one_property_emitted(self) -> None:
    # Without create_effect -> visual_effect_and_powered only
    source = """ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={0x10: ref_241_1}, default=CB(0))
ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
Action3(feature=TRAIN, wagon_override=False, ids=[1], default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("visual_effect_and_powered: cb_visual_effect_and_powered_switch_veh_ref_241_1;", output)
    self.assertNotIn("effect_spawn_model_and_powered:", output)

    # With create_effect -> effect_spawn_model_and_powered only
    source = """ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={0x10: ref_241_1, 0x160: ref_242_1}, default=CB(0))
ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))
ref_242_1 = Switch(feature=TRAIN, ref_id=242, related_scope=False, code='1', ranges={}, default=CB(2))
Action3(feature=TRAIN, wagon_override=False, ids=[1], default=ref_240_1)
"""
    output = self._convert(source)
    self.assertIn("effect_spawn_model_and_powered: cb_visual_effect_and_powered_switch_veh_ref_241_1;", output)
    self.assertNotIn("visual_effect_and_powered:", output)


class ConvertTrainVisualEffectReturnTests(unittest.TestCase):
  def _convert(self, source):
    with TemporaryDirectory() as tmpdir:
      input_path = os.path.join(tmpdir, "input.py")
      output_path = os.path.join(tmpdir, "out.nml")
      with open(input_path, "w", encoding="utf-8") as handle:
        handle.write(source)
      convert(input_path, output_path)
      with open(output_path, "r", encoding="utf-8") as handle:
        return handle.read()

  def test_visual_effect_return_56_and_200(self):
    source = (
      "ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={0x10: ref_241_1}, default=CB(0))\n"
      "ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={0: CB(56), 1: CB(200)}, default=CB(0))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=ref_240_1)\n"
    )
    output = self._convert(source)
    self.assertIn("visual_effect_and_powered(VISUAL_EFFECT_ELECTRIC, 0, ENABLE_WAGON_POWER)", output)
    self.assertIn("visual_effect_and_powered(VISUAL_EFFECT_DISABLE, 0, DISABLE_WAGON_POWER)", output)

  def test_visual_effect_all_effects(self):
    cases = [
      (0x00, "VISUAL_EFFECT_DEFAULT"),
      (0x10, "VISUAL_EFFECT_STEAM"),
      (0x20, "VISUAL_EFFECT_DIESEL"),
      (0x30, "VISUAL_EFFECT_ELECTRIC"),
      (0x40, "VISUAL_EFFECT_DISABLE"),
    ]
    for val, effect in cases:
      source = (
        "ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={0x10: ref_241_1}, default=CB(0))\n"
        "ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(%d))\n"
        "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=ref_240_1)\n" % val
      )
      output = self._convert(source)
      offset = (val & 0x0F) - 8
      self.assertIn("visual_effect_and_powered(%s, %d, ENABLE_WAGON_POWER)" % (effect, offset), output)

  def test_visual_effect_offsets(self):
    for val in (0x00, 0x08, 0x0F):
      source = (
        "ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={0x10: ref_241_1}, default=CB(0))\n"
        "ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(%d))\n"
        "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=ref_240_1)\n" % val
      )
      output = self._convert(source)
      offset = (val & 0x0F) - 8
      self.assertIn("visual_effect_and_powered(VISUAL_EFFECT_DEFAULT, %d, ENABLE_WAGON_POWER)" % offset, output)

  def test_visual_effect_wagon_power(self):
    for val, powered in ((0x00, "ENABLE_WAGON_POWER"), (0x80, "DISABLE_WAGON_POWER")):
      source = (
        "ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={0x10: ref_241_1}, default=CB(0))\n"
        "ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(%d))\n"
        "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=ref_240_1)\n" % val
      )
      output = self._convert(source)
      self.assertIn("visual_effect_and_powered(VISUAL_EFFECT_DEFAULT, -8, %s)" % powered, output)

  def test_visual_effect_default_switch_branch(self):
    source = (
      "ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={0x10: ref_241_1}, default=CB(56))\n"
      "ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=ref_240_1)\n"
    )
    output = self._convert(source)
    self.assertIn("default: return 56;", output)


class ConvertAction3MapsContextualNamingTests(unittest.TestCase):
  def _convert(self, source, cargo_labels=None):
    with TemporaryDirectory() as tmpdir:
      input_path = os.path.join(tmpdir, "input.py")
      output_path = os.path.join(tmpdir, "out.nml")
      with open(input_path, "w", encoding="utf-8") as handle:
        handle.write(source)
      convert(input_path, output_path, cargo_labels=cargo_labels)
      with open(output_path, "r", encoding="utf-8") as handle:
        return handle.read()

  def test_maps_purchase_dedicated_switch(self):
    source = (
      "ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))\n"
      "ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))\n"
      "ref_39_19 = Switch(feature=TRAIN, ref_id=39, related_scope=False, code='1', ranges={}, default=CB(4))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={0xFF: ref_39_19}, default=ref_240_1)\n"
    )
    output = self._convert(source)
    self.assertIn("purchase: cb_purchase_switch_veh_ref_39_19;", output)

  def test_maps_cargo_with_label(self):
    source = (
      "ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))\n"
      "ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))\n"
      "ref_39_19 = Switch(feature=TRAIN, ref_id=39, related_scope=False, code='1', ranges={}, default=CB(4))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={0: ref_39_19}, default=ref_240_1)\n"
    )
    output = self._convert(source, cargo_labels={0: "GOOD"})
    self.assertIn("GOOD: cb_GOOD_switch_veh_ref_39_19;", output)

  def test_maps_cargo_without_label(self):
    source = (
      "ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))\n"
      "ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))\n"
      "ref_39_19 = Switch(feature=TRAIN, ref_id=39, related_scope=False, code='1', ranges={}, default=CB(4))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={0x0A: ref_39_19}, default=ref_240_1)\n"
    )
    output = self._convert(source)
    self.assertIn("cb_cargo_0A_switch_veh_ref_39_19;", output)

  def test_maps_shared_switch_not_renamed(self):
    source = (
      "ref_240_1 = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='current_callback', ranges={1: ref_241_1}, default=CB(0))\n"
      "ref_241_1 = Switch(feature=TRAIN, ref_id=241, related_scope=False, code='1', ranges={}, default=CB(1))\n"
      "ref_39_19 = Switch(feature=TRAIN, ref_id=39, related_scope=False, code='1', ranges={}, default=CB(4))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={0: ref_39_19, 0xFF: ref_39_19}, default=ref_240_1)\n"
    )
    output = self._convert(source, cargo_labels={0: "GOOD"})
    self.assertIn("GOOD: ref_39_19;", output)
    self.assertIn("purchase: ref_39_19;", output)


if __name__ == "__main__":
  unittest.main()
