import ast
import unittest

from grf2nml.parser import Node

from grf2nml.generator import (
  generate_action3,
  generate_define,
  generate_error_message,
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
    node = make_define("Define(feature='CARGO', id=0, props={'base_price': 4322})")
    output = generate_define(node)
    self.assertIn("price_factor: 105.1054;", output)

  def test_weight_conversion(self) -> None:
    node = make_define("Define(feature='CARGO', id=0, props={'weight': 48})")
    output = generate_define(node)
    self.assertIn("weight: 3;", output)

  def test_weight_whole_number(self) -> None:
    node = make_define("Define(feature='CARGO', id=0, props={'weight': 16})")
    output = generate_define(node)
    self.assertIn("weight: 1;", output)

  def test_cargo_classes_bitmask(self) -> None:
    node = make_define("Define(feature='CARGO', id=0, props={'cargo_classes': 1})")
    output = generate_define(node)
    self.assertIn("cargo_classes: bitmask(CC_PASSENGERS);", output)

  def test_cargo_classes_empty(self) -> None:
    node = make_define("Define(feature='CARGO', id=0, props={'cargo_classes': 0})")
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
        node = make_define(f"Define(feature='CARGO', id=0, props={{'town_growth_effect': {value}}})")
        output = generate_define(node)
        self.assertIn(f"town_growth_effect: {expected};", output)

  def test_town_growth_multiplier_divides_by_256(self) -> None:
    node = make_define("Define(feature='CARGO', id=0, props={'town_growth_multiplier': 1024})")
    output = generate_define(node)
    self.assertIn("town_growth_multiplier: 4;", output)

  def test_town_growth_multiplier_fractional(self) -> None:
    node = make_define("Define(feature='CARGO', id=0, props={'town_growth_multiplier': 300})")
    output = generate_define(node)
    self.assertIn("town_growth_multiplier: 1.1719;", output)

  def test_new_cargo_sprite(self) -> None:
    node = make_define("Define(feature='CARGO', id=7, props={'sprite': 65535})")
    output = generate_define(node)
    self.assertIn("sprite: NEW_CARGO_SPRITE;", output)

  def test_unsupported_cargo_property_generates_todo(self) -> None:
    node = make_define("Define(feature='CARGO', id=0, props={'unknown_prop': 42})")
    output = generate_define(node)
    self.assertIn(
      "// TODO: Unsupported cargo property 'unknown_prop': 42",
      output,
    )

  def test_maps_bit_number_to_number(self) -> None:
    """bit_number mapuje się na NML number."""
    node = make_define("Define(feature='CARGO', id=0, props={'bit_number': 4})")
    output = generate_define(node)
    self.assertIn("number: 4;", output)
    self.assertNotIn("TODO:", output)

  def test_maps_one_text_to_units_of_cargo(self) -> None:
    """one_text (TextID) mapuje się na units_of_cargo jako stała NML."""
    node = make_define("Define(feature='CARGO', id=0, props={'one_text': 83})")
    output = generate_define(node)
    self.assertIn("units_of_cargo: TTD_STR_ITEMS;", output)
    self.assertNotIn("TODO:", output)

  def test_maps_many_text_to_items_of_cargo(self) -> None:
    """many_text (TextID) mapuje się na items_of_cargo jako stała NML."""
    node = make_define("Define(feature='CARGO', id=0, props={'many_text': 115})")
    output = generate_define(node)
    self.assertIn("items_of_cargo: TTD_STR_QUANTITY_LIVESTOCK;", output)
    self.assertNotIn("TODO:", output)

  def test_maps_label_bytes_to_cargo_label(self) -> None:
    """label (bytes) dekoduje się na cargo_label jako ciąg znaków."""
    node = make_define("Define(feature='CARGO', id=0, props={'label': b'LVST'})")
    output = generate_define(node)
    self.assertIn('cargo_label: "LVST";', output)
    self.assertNotIn("TODO:", output)


class CargoAction3Tests(unittest.TestCase):
  def _make_nodes_with_action2(self, default_name: str, ref_id: int) -> list[Node]:
    action3 = make_action3(f"Action3(feature='CARGO', ids=[3], default={default_name})")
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
    node = make_action3("Action3(feature='CARGO', ids=[3], default=ref_42_1)")
    declared = {("FEAT_CARGOS", "3")}
    output = generate_action3(node, [node], declared_items=declared)
    self.assertEqual(output, "")

  def test_cargo_action3_mixed_declared_and_undeclared(self) -> None:
    nodes = self._make_nodes_with_action2("ref_42_1", 42)
    action3 = make_action3("Action3(feature='CARGO', ids=[3, 5], default=ref_42_1)")
    all_nodes = nodes + [action3]
    declared = {("FEAT_CARGOS", "3")}
    output = generate_action3(action3, all_nodes, declared_items=declared)
    self.assertIn("cargo_5", output)
    self.assertNotIn("cargo_3", output)


class CargoMergeTests(unittest.TestCase):
  def test_define_with_new_cargo_sprite_resolves_action3_graphics(self) -> None:
    action3_node = make_action3("Action3(feature='CARGO', ids=[9], default=ref_100_1)")
    switch_node = make_switch(
      "Switch(feature='VEHICLE', ref_id=100, code='1', ranges={0: 1}, default=1)",
      "ref_100_1",
    )
    define_node = make_define("Define(feature='CARGO', id=9, props={'sprite': 65535, 'weight': 32})")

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
    define_node = make_define("Define(feature='CARGO', id=9, props={'sprite': 65535, 'weight': 32})")
    action3_node = make_action3("Action3(feature='CARGO', ids=[9], default=ref_100_1)")
    switch_node = make_switch(
      "Switch(feature='VEHICLE', ref_id=100, code='1', ranges={0: 1}, default=1)",
      "ref_100_1",
    )

    define_output = generate_define(define_node, all_nodes=[define_node, switch_node, action3_node])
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
    node = make_define("Define(feature='GLOBAL_VAR', id=36, props={'lang_cases': {1: b't'}})")
    output = generate_define(node)
    self.assertIn("// TODO: GLOBAL_VAR definition (id=36) is not supported", output)
    self.assertNotIn("item(", output)
    self.assertNotIn("property {", output)
    self.assertNotIn("lang_cases", output)

  def test_define_strings_generates_no_output(self) -> None:
    node = make_define_strings("DefineStrings(id=0)")
    output = generate_node(node, [node])
    self.assertEqual(output, "")

  def test_define_strings_ignored_between_other_elements(self) -> None:
    define_strings = make_define_strings("DefineStrings(id=0)")
    cargo_define = make_define("Define(feature='CARGO', id=5, props={'weight': 32})")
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
        "ref_200_1 = Switch(feature='VEHICLE', ref_id=200, code='1', ranges={0: 1}, default=1)",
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
        "ref_300_1 = Switch(feature='VEHICLE', ref_id=300, code='1', ranges={0: 1}, default=1)",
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
      "/// Generated by grf2nml-starter\n/// This is a partial conversion. Review every TODO before compiling.\n\n",
    )
    self.assertNotIn("DefineStrings", output)


class GlobalVarCargoTableDefineMultipleTests(unittest.TestCase):
  """Regresja: cargo_table w DefineMultiple(GLOBAL_VAR) generuje blok cargotable.

  cargo_table jest pojedynczą wspólną właściwością (GRF property 09), a nie
  listą per-ID, więc jej długość jest niezależna od `count`.  Analoga do
  obsługi pojedynczego Define(GLOBAL_VAR) — obie ścieżki emitują ten sam blok.
  """

  def _convert(self, source: str) -> str:
    from tempfile import TemporaryDirectory
    from pathlib import Path

    with TemporaryDirectory() as directory:
      input_path = Path(directory) / "cargo.py"
      output_path = Path(directory) / "output.nml"
      input_path.write_text(source, encoding="utf-8")
      convert(str(input_path), str(output_path))
      return output_path.read_text(encoding="utf-8")

  def _assert_cargotable_block(self, output: str, labels: list[str]) -> None:
    self.assertIn("cargotable {", output)
    for index, label in enumerate(labels):
      if index == len(labels) - 1:
        self.assertNotIn(f'    "{label}",', output)
        self.assertIn(f'    "{label}"\n', output)
      else:
        self.assertIn(f'    "{label}",', output)
    self.assertIn("}\n", output)
    self.assertNotIn("// TODO", output)

  def test_define_multiple_global_var_cargo_table_exact(self):
    output = self._convert(
      "DefineMultiple(\n"
      "    feature=GLOBAL_VAR,\n"
      "    first_id=0,\n"
      "    count=3,\n"
      "    props={'cargo_table': [b'PASS', b'MAIL', b'COAL']}\n"
      ")"
    )
    self._assert_cargotable_block(output, ["PASS", "MAIL", "COAL"])

  def test_define_multiple_global_var_cargo_table_count1(self):
    output = self._convert("DefineMultiple(feature=GLOBAL_VAR, first_id=0, count=1, props={'cargo_table': [b'PASS']})")
    self._assert_cargotable_block(output, ["PASS"])

  def test_define_multiple_global_var_cargo_table_length_independent_of_count(self):
    # cargo_table length jest liczbą ładunków, nie liczbą zmiennych GLOBAL_VAR.
    output = self._convert(
      "DefineMultiple(feature=GLOBAL_VAR, first_id=0, count=2, props={'cargo_table': [b'PASS', b'MAIL', b'COAL']})"
    )
    self._assert_cargotable_block(output, ["PASS", "MAIL", "COAL"])

  def test_define_multiple_global_var_cargo_table_count5_one_entry(self):
    output = self._convert("DefineMultiple(feature=GLOBAL_VAR, first_id=0, count=5, props={'cargo_table': [b'COAL']})")
    self._assert_cargotable_block(output, ["COAL"])

  def test_define_single_global_var_cargo_table(self):
    output = self._convert("Define(feature=GLOBAL_VAR, id=0, props={'cargo_table': [b'PASS', b'MAIL', b'COAL']})")
    self._assert_cargotable_block(output, ["PASS", "MAIL", "COAL"])

  def test_define_multiple_global_var_cargo_table_string_entries(self):
    output = self._convert(
      "DefineMultiple(feature=GLOBAL_VAR, first_id=0, count=2, props={'cargo_table': ['PASS', 'MAIL']})"
    )
    self._assert_cargotable_block(output, ["PASS", "MAIL"])

  def test_normal_global_var_properties_still_todo(self):
    # Inne niż cargo_table/basecost properties GLOBAL_VAR nadal dają TODO.
    output = self._convert("Define(feature=GLOBAL_VAR, id=36, props={'lang_cases': {1: b't'}})")
    self.assertIn("// TODO: GLOBAL_VAR definition (id=36) is not supported", output)
    self.assertNotIn("cargotable", output)

  def test_define_multiple_global_var_basecost_still_works(self):
    output = self._convert("DefineMultiple(feature=GLOBAL_VAR, first_id=15, count=2, props={'basecost': [0, 0]})")
    self.assertIn("PR_BUILD_VEHICLE_TRAIN: 0;", output)
    self.assertIn("PR_BUILD_VEHICLE_WAGON: 0;", output)
    self.assertNotIn("cargotable", output)

  def test_define_multiple_global_var_basecost_with_modifysprites_still_works(self):
    output = self._convert(
      "ModifySprites([{'num': 126, 'size': 1, 'offset': 8}, {'num': 125, 'size': 1, 'offset': 9}])\n"
      "DefineMultiple(feature=GLOBAL_VAR, first_id=15, count=2, props={'basecost': [0, 0]})"
    )
    self.assertIn("PR_BUILD_VEHICLE_TRAIN: param[0x7D];", output)
    self.assertIn("PR_BUILD_VEHICLE_WAGON: param[0x7C];", output)


class GlobalVarCargoTableEntryFormattingTests(unittest.TestCase):
  """cargo_table literals are formatted per byte, not as whole-entry hex."""

  def _convert(self, source: str) -> str:
    from pathlib import Path
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as directory:
      input_path = Path(directory) / "cargo.py"
      output_path = Path(directory) / "output.nml"
      input_path.write_text(source, encoding="utf-8")
      convert(str(input_path), str(output_path))
      return output_path.read_text(encoding="utf-8")

  def _cargotable_single_entry(self, entry_source: str) -> str:
    return self._convert(f"Define(feature=GLOBAL_VAR, id=0, props={{'cargo_table': [{entry_source}]}})")

  def test_define_single_global_var_cargo_table_control_bytes_are_hex(self):
    output = self._cargotable_single_entry("b'\\x00\\x01\\x02\\x03'")
    self.assertIn('    "\\00\\01\\02\\03"\n', output)

  def test_define_single_global_var_cargo_table_mixed_bytes_keep_ascii_literal(self):
    output = self._cargotable_single_entry("b'A\\xFFB\\x00'")
    self.assertIn('    "A\\FFB\\00"\n', output)
    self.assertNotIn('    "\\41\\FF\\42\\00"', output)

  def test_define_single_global_var_cargo_table_ascii_prefix_not_fully_hex(self):
    output = self._cargotable_single_entry("b'ALA\\x00'")
    self.assertIn('    "ALA\\00"\n', output)
    self.assertNotIn('    "\\41\\4C\\41\\00"', output)

  def test_define_single_global_var_cargo_table_non_ascii_str_is_hex(self):
    output = self._cargotable_single_entry("'ALA\\xff'")
    self.assertIn('    "ALA\\FF"\n', output)

  def test_define_single_global_var_cargo_table_escapes_quote_and_backslash(self):
    output = self._cargotable_single_entry(repr(b'A"B\\C'))
    self.assertIn('    "A\\"B\\\\C"\n', output)

  def test_define_multiple_global_var_cargo_table_mixed_bytes(self):
    output = self._convert(
      "DefineMultiple(feature=GLOBAL_VAR, first_id=0, count=1, props={'cargo_table': [b'A\\xFFB\\x00']})"
    )
    self.assertIn('    "A\\FFB\\00"\n', output)
    self.assertNotIn("// TODO", output)


def make_error_message(source: str) -> Node:
  call = ast.parse(source).body[0].value
  return Node("ErrorMessage", None, call, 1, source)


class ErrorMessageTests(unittest.TestCase):
  def test_custom_message_fatal(self) -> None:
    """message=0xFF z poziomem FATAL i lang 0x7F — tekst bezpośrednio."""
    node = make_error_message("ErrorMessage(severity=3, lang=127, message=255, text_param=b'Test message', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      'error(FATAL, "Test message");\n',
    )

  def test_custom_message_notice(self) -> None:
    """message=0xFF z poziomem NOTICE."""
    node = make_error_message("ErrorMessage(severity=0, lang=127, message=255, text_param=b'Notice text', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x7F, text: "Notice text"\nerror(NOTICE, string(STR_ERROR_MESSAGE));',
    )

  def test_custom_message_warning(self) -> None:
    """message=0xFF z poziomem WARNING."""
    node = make_error_message("ErrorMessage(severity=1, lang=127, message=255, text_param=b'Warning text', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x7F, text: "Warning text"\nerror(WARNING, string(STR_ERROR_MESSAGE));',
    )

  def test_custom_message_error(self) -> None:
    """message=0xFF z poziomem ERROR."""
    node = make_error_message("ErrorMessage(severity=2, lang=127, message=255, text_param=b'Error text', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x7F, text: "Error text"\nerror(ERROR, string(STR_ERROR_MESSAGE));',
    )

  def test_severity_bit_0x80(self) -> None:
    """severity=131 (0x83) = FATAL z bitem inicjalizacji, lang 0x7F."""
    node = make_error_message(
      "ErrorMessage(severity=131, lang=127, message=255, text_param=b'Fatal during init', params=[])"
    )
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      'error(FATAL, "Fatal during init");\n',
    )

  def test_lang_0x7f(self) -> None:
    """lang=127 (0x7F) - wszystkie jezyki, poziom FATAL."""
    node = make_error_message("ErrorMessage(severity=3, lang=127, message=255, text_param=b'Test', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      'error(FATAL, "Test");\n',
    )

  def test_builtin_message_requires_ttdpatch(self) -> None:
    """message-id=0x00 -> REQUIRES_TTDPATCH."""
    node = make_error_message("ErrorMessage(severity=0, lang=127, message=0, text_param='2.5', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x7F, text: "2.5"\nerror(NOTICE, REQUIRES_TTDPATCH, "2.5");',
    )

  def test_builtin_message_requires_dos_windows(self) -> None:
    """message-id=0x01 -> REQUIRES_DOS_WINDOWS."""
    node = make_error_message("ErrorMessage(severity=1, lang=127, message=1, text_param='DOS', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x7F, text: "DOS"\nerror(WARNING, REQUIRES_DOS_WINDOWS, "DOS");',
    )

  def test_builtin_message_used_with(self) -> None:
    """message-id=0x02 -> USED_WITH."""
    node = make_error_message("ErrorMessage(severity=2, lang=127, message=2, text_param='multihead 0', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x7F, text: "multihead 0"\nerror(ERROR, USED_WITH, "multihead 0");',
    )

  def test_builtin_message_invalid_parameter(self) -> None:
    """message-id=0x03 -> INVALID_PARAMETER z extra_text i parameter1."""
    node = make_error_message("ErrorMessage(severity=3, lang=127, message=3, text_param='5', params=[5])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x7F, text: "5"\nerror(FATAL, INVALID_PARAMETER, "5", 5);',
    )

  def test_builtin_message_must_load_before(self) -> None:
    """message-id=0x04 -> MUST_LOAD_BEFORE."""
    node = make_error_message("ErrorMessage(severity=3, lang=127, message=4, text_param='Other GRF', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x7F, text: "Other GRF"\nerror(FATAL, MUST_LOAD_BEFORE, "Other GRF");',
    )

  def test_builtin_message_must_load_after(self) -> None:
    """message-id=0x05 -> MUST_LOAD_AFTER."""
    node = make_error_message("ErrorMessage(severity=3, lang=127, message=5, text_param='Other GRF', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x7F, text: "Other GRF"\nerror(FATAL, MUST_LOAD_AFTER, "Other GRF");',
    )

  def test_builtin_message_requires_openttd(self) -> None:
    """message-id=0x06 -> REQUIRES_OPENTTD."""
    node = make_error_message("ErrorMessage(severity=0, lang=127, message=6, text_param='1.5', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x7F, text: "1.5"\nerror(NOTICE, REQUIRES_OPENTTD, "1.5");',
    )

  def test_with_one_parameter(self) -> None:
    """Jeden parametr GRF jako parameter1, FATAL + lang 0x7F + message 0xFF."""
    node = make_error_message("ErrorMessage(severity=3, lang=127, message=255, text_param=b'Test', params=[42])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      'error(FATAL, "Test");\n',
    )

  def test_with_two_parameters(self) -> None:
    """Dwa parametry GRF jako parameter1 i parameter2."""
    node = make_error_message("ErrorMessage(severity=3, lang=127, message=3, text_param='5', params=[5, 10])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x7F, text: "5"\nerror(FATAL, INVALID_PARAMETER, "5", 5, 10);',
    )

  def test_without_text_param(self) -> None:
    """Komunikat wbudowany bez text_param."""
    node = make_error_message("ErrorMessage(severity=3, lang=127, message=4, params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x7F, text: ""\nerror(FATAL, MUST_LOAD_BEFORE);',
    )

  def test_unsupported_message_id(self) -> None:
    """Niewspierany message-id generuje TODO."""
    node = make_error_message("ErrorMessage(severity=0, lang=127, message=99, text_param=b'Test', params=[])")
    output = generate_error_message(node, [node])
    self.assertIn("TODO", output)
    self.assertIn("Unsupported error message ID: 99", output)

  def test_fatal_lang_not_0x7f_keeps_comment(self) -> None:
    """FATAL z lang-id innym niż 0x7F zachowuje komentarz językowy."""
    node = make_error_message("ErrorMessage(severity=3, lang=2, message=255, text_param=b'Test', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x02, text: "Test"\nerror(FATAL, string(STR_ERROR_MESSAGE));',
    )

  def test_fatal_message_not_0xff_keeps_comment(self) -> None:
    """FATAL z message-id innym niż 0xFF zachowuje komentarz językowy."""
    node = make_error_message("ErrorMessage(severity=3, lang=127, message=4, text_param=b'Other GRF', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x7F, text: "Other GRF"\nerror(FATAL, MUST_LOAD_BEFORE, "Other GRF");',
    )

  def test_fatal_lang_0x7f_message_0xff_with_escaping(self) -> None:
    """Tekst z cudzysłowami i backslashami jest poprawnie escapowany."""
    node = make_error_message(
      'ErrorMessage(severity=3, lang=127, message=255, text_param=b"He said \\"hi\\" and \\\\bye\\\\", params=[])'
    )
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      'error(FATAL, "He said \\"hi\\" and \\\\bye\\\\");\n',
    )


class ErrorMessageConvertTests(unittest.TestCase):
  def _convert(self, source: str) -> str:
    from tempfile import TemporaryDirectory
    from pathlib import Path

    with TemporaryDirectory() as directory:
      input_path = Path(directory) / "error.py"
      output_path = Path(directory) / "output.nml"
      input_path.write_text(source, encoding="utf-8")
      convert(str(input_path), str(output_path))
      return output_path.read_text(encoding="utf-8")

  def test_convert_custom_error_message(self) -> None:
    source = (
      "ErrorMessage(severity=131, lang=127, message=255, "
      "text_param=b'This file is for OpenTTD only. "
      "Please download the version of the file for TTDP.', params=[])"
    )
    output = self._convert(source)
    self.assertIn(
      'error(FATAL, "This file is for OpenTTD only. Please download the version of the file for TTDP.");',
      output,
    )
    self.assertNotIn("TODO: Unsupported error message", output)

  def test_convert_builtin_error_message(self) -> None:
    source = "ErrorMessage(severity=0, lang=127, message=6, text_param='1.5', params=[])"
    output = self._convert(source)
    self.assertIn('/// ErrorMessage: lang-id: 0x7F, text: "1.5"', output)
    self.assertIn('error(NOTICE, REQUIRES_OPENTTD, "1.5");', output)
    self.assertNotIn("TODO: Unsupported error message", output)

  def test_error_message_between_other_elements(self) -> None:
    """Obecność ErrorMessage nie wpływa na inne elementy."""
    source = "\n".join(
      [
        "ErrorMessage(severity=3, lang=127, message=255, text_param=b'Error', params=[])",
        "Define(feature='CARGO', id=5, props={'weight': 32})",
      ]
    )
    output = self._convert(source)
    self.assertIn('error(FATAL, "Error");', output)
    self.assertIn("item(FEAT_CARGOS, cargo_5, 5) {", output)

  def test_empty_text(self) -> None:
    """Pusty text_param generuje komentarz z pustym tekstem."""
    node = make_error_message("ErrorMessage(severity=3, lang=0, message=255, text_param=b'', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x00, text: ""\nerror(FATAL, string(STR_ERROR_MESSAGE));',
    )

  def test_text_with_quotes(self) -> None:
    """Cudzysłowy w tekście są poprawnie escapowane."""
    node = make_error_message(
      'ErrorMessage(severity=2, lang=3, message=255, text_param=b"He said \\"hello\\"", params=[])'
    )
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x03, text: "He said \\"hello\\""\nerror(ERROR, string(STR_ERROR_MESSAGE));',
    )

  def test_text_with_backslash(self) -> None:
    """Backslash w tekście jest poprawnie escapowany."""
    node = make_error_message(
      "ErrorMessage(severity=1, lang=0, message=255, text_param=b'path\\\\to\\\\file', params=[])"
    )
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x00, text: "path\\\\to\\\\file"\nerror(WARNING, string(STR_ERROR_MESSAGE));',
    )

  def test_text_with_newline(self) -> None:
    """Znak nowej linii w tekście jest escapowany do \\n."""
    node = make_error_message("ErrorMessage(severity=3, lang=127, message=255, text_param=b'line1\\nline2', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      'error(FATAL, "line1\\nline2");\n',
    )

  def test_lang_0x00(self) -> None:
    """lang=0 (0x00) jest poprawnie formatowane w komentarzu."""
    node = make_error_message("ErrorMessage(severity=0, lang=0, message=255, text_param=b'Zero language', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x00, text: "Zero language"\nerror(NOTICE, string(STR_ERROR_MESSAGE));',
    )

  def test_lang_0x03(self) -> None:
    """lang=3 (0x03) jest poprawnie formatowane w komentarzu."""
    node = make_error_message("ErrorMessage(severity=2, lang=3, message=255, text_param=b'Language 3', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x03, text: "Language 3"\nerror(ERROR, string(STR_ERROR_MESSAGE));',
    )

  def test_empty_bytes_text_fatal(self) -> None:
    """Pusty text_param (b'') z FATAL → error(FATAL, ""), bez komentarza."""
    node = make_error_message("ErrorMessage(severity=3, lang=127, message=255, text_param=b'', params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      'error(FATAL, "");\n',
    )

  def test_empty_string_text_fatal(self) -> None:
    """Pusty text_param ("") z FATAL → error(FATAL, ""), bez komentarza."""
    node = make_error_message('ErrorMessage(severity=3, lang=127, message=255, text_param="", params=[])')
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      'error(FATAL, "");\n',
    )

  def test_none_text_param_not_empty(self) -> None:
    """text_param=None nie jest traktowane jako pusty tekst — zachowuje komentarz i string(STR_ERROR_MESSAGE)."""
    node = make_error_message("ErrorMessage(severity=3, lang=127, message=255, params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      '/// ErrorMessage: lang-id: 0x7F, text: ""\nerror(FATAL, string(STR_ERROR_MESSAGE));',
    )

  def test_text_in_message_field_fatal(self) -> None:
    """Tekst w polu message (bytes), text_param=None → używa message jako tekstu."""
    node = make_error_message("ErrorMessage(severity=131, lang=127, message=b'1.0.5', text_param=None, params=[])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      'error(FATAL, "1.0.5");\n',
    )

  def test_text_in_text_param_field_fatal(self) -> None:
    """Tekst w polu text_param (bajty) z FATAL → używa text_param jako tekstu."""
    node = make_error_message(
      "ErrorMessage(severity=131, lang=127, message=255, text_param=b'Test message', params=[])"
    )
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      'error(FATAL, "Test message");\n',
    )

  def test_text_in_message_field_with_params(self) -> None:
    """Tekst w message z parametrami → text z message, params dołączone."""
    node = make_error_message("ErrorMessage(severity=131, lang=127, message=b'1.0.5', text_param=None, params=[1, 2])")
    output = generate_error_message(node, [node])
    self.assertEqual(
      output,
      'error(FATAL, "1.0.5", 1, 2);\n',
    )
