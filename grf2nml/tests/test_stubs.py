import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.converter import convert
from grf2nml.parser import Node, parse_file

from grf2nml.generator import (
  generate_node,
  generate_stub,
)


def make_node(source: str, line: int = 1) -> Node:
  statement = ast.parse(source).body[0]
  if isinstance(statement, ast.Assign):
    name = statement.targets[0].id
    call = statement.value
  else:
    name = None
    call = statement.value
  return Node(call.func.id, name, call, line, source)


def convert_source(source: str) -> str:
  with TemporaryDirectory() as directory:
    input_path = Path(directory) / "input.py"
    output_path = Path(directory) / "output.nml"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path))
    return output_path.read_text(encoding="utf-8")


class GenerateIndustryTileDefineTests(unittest.TestCase):
  def test_stub_includes_kind_name_and_line(self) -> None:
    call = ast.parse("UnknownKind(ref_id=1)").body[0].value
    node = Node("UnknownKind", "ref_99", call, 42, "UnknownKind(ref_id=1)")

    output = generate_stub(node)

    self.assertIn("UnknownKind", output)
    self.assertIn("line 42", output)
    self.assertIn("source name: ref_99", output)
    self.assertIn("TODO", output)

  def test_stub_includes_reason_when_provided(self) -> None:
    call = ast.parse("SomeUnsupportedKind()").body[0].value
    node = Node("SomeUnsupportedKind", None, call, 7, "SomeUnsupportedKind()")

    output = generate_stub(node, reason="no generator for kind 'SomeUnsupportedKind'")

    self.assertIn("no generator for kind 'SomeUnsupportedKind'", output)
    self.assertIn("line 7", output)

  def test_stub_mentions_not_supported(self) -> None:
    call = ast.parse("FooBar()").body[0].value
    node = Node("FooBar", None, call, 3, "FooBar()")

    output = generate_stub(node)

    self.assertIn("not supported by the generator yet", output)

  def test_generate_node_uses_stub_for_unimplemented_kind(self) -> None:
    call = ast.parse("FooBarAction(ref_id=1)").body[0].value
    node = Node("FooBarAction", "ref_1", call, 5, "FooBarAction(...)")
    all_nodes = [node]

    output = generate_node(node, all_nodes)

    self.assertIn("TODO", output)
    self.assertIn("line 5", output)
    self.assertIn("ref_1", output)
    self.assertIn("no generator for kind 'FooBarAction'", output)

  def test_stub_for_node_without_name(self) -> None:
    call = ast.parse("Action3()").body[0].value
    node = Node("Action3", None, call, 10, "Action3()")

    output = generate_stub(node, reason="missing name")

    self.assertIn("line 10", output)
    self.assertNotIn("source name:", output)
    self.assertIn("missing name", output)


class ComputeParametersTests(unittest.TestCase):
  """Obsługa ComputeParameters (Action 0D) generuje poprawny kod NML."""

  def test_example_assignment_from_value(self) -> None:
    """target=17, operation=0, source1=255(value), source2=0, value=0 → param[0x11] = 0x00000000;"""
    output = convert_source(
      "ComputeParameters(target=17, operation=0, if_undefined=False, source1=255, source2=0, value=0)"
    )
    self.assertIn("param[0x11] = 0x00000000;", output)

  def test_assignment_from_parameter(self) -> None:
    """operation=0, source1=10 → param[0x05] = param[0x0A];"""
    output = convert_source("ComputeParameters(target=5, operation=0, source1=10, source2=3)")
    self.assertIn("param[0x05] = param[0x0A];", output)

  def test_all_operations_generate_nml(self) -> None:
    """Wszystkie operacje 0x00-0x0C generują kod NML (z wyjątkiem if_undefined)."""
    expected = {
      0x00: "param[0x05] = param[0x0A];",
      0x01: "param[0x05] = param[0x0A] + param[0x03];",
      0x02: "param[0x05] = param[0x0A] - param[0x03];",
      0x03: "param[0x05] = param[0x0A] * param[0x03];",
      0x04: "param[0x05] = param[0x0A] * param[0x03];",
      0x05: "param[0x05] = param[0x0A] << param[0x03];",
      0x06: "param[0x05] = param[0x0A] >> param[0x03];",
      0x07: "param[0x05] = param[0x0A] & param[0x03];",
      0x08: "param[0x05] = param[0x0A] | param[0x03];",
      0x09: "param[0x05] = param[0x0A] / param[0x03];",
      0x0A: "param[0x05] = param[0x0A] / param[0x03];",
      0x0B: "param[0x05] = param[0x0A] % param[0x03];",
      0x0C: "param[0x05] = param[0x0A] % param[0x03];",
    }
    for op_code, expected_nml in expected.items():
      with self.subTest(op=op_code):
        output = convert_source(f"ComputeParameters(target=5, operation=0x{op_code:02X}, source1=10, source2=3)")
        self.assertIn(expected_nml, output)

  def test_if_undefined_via_operation_bit_generates_todo(self) -> None:
    """Bit 0x80 w operacji → TODO (brak warunkowego zapisu w NML)."""
    output = convert_source("ComputeParameters(target=5, operation=0x80, source1=10, source2=3)")
    self.assertIn("TODO:", output)
    self.assertIn("if_conditional=True", output)

  def test_if_undefined_via_field_generates_todo(self) -> None:
    """if_undefined=True → TODO."""
    output = convert_source("ComputeParameters(target=5, operation=0, source1=10, source2=3, if_undefined=True)")
    self.assertIn("TODO:", output)
    self.assertIn("if_conditional=True", output)

  def test_source1_ff_uses_value_int(self) -> None:
    """source1=255 z value=42 → używa wartości 42 (HEX)."""
    output = convert_source("ComputeParameters(target=5, operation=0, source1=255, source2=0, value=42)")
    self.assertIn("param[0x05] = 0x0000002A;", output)

  def test_source1_ff_uses_value_bytes(self) -> None:
    """source1=255 z value=b'\\x00\\x00\\x00\\x01' → LE uint32 = 16777216 (HEX)."""
    output = convert_source(
      "ComputeParameters(target=5, operation=0, source1=255, source2=0, value=b'\\x00\\x00\\x00\\x01')"
    )
    self.assertIn("param[0x05] = 0x01000000;", output)

  def test_numeric_constant_assignment_hex(self) -> None:
    """Numeric constants are written in HEX instead of decimal."""
    output = convert_source("ComputeParameters(target=5, operation=0, source1=255, source2=0, value=1279869266)")
    self.assertIn("param[0x05] = 0x4C494152;", output)

  def test_numeric_constant_assignment_ascii_comment(self) -> None:
    """A printable 32-bit constant gets a little-endian ASCII comment."""
    output = convert_source("ComputeParameters(target=126, operation=0, source1=255, source2=0, value=1279869266)")
    self.assertIn('param[0x7E] = 0x4C494152; /// "RAIL"', output)

  def test_numeric_constant_assignment_non_ascii_has_no_comment(self) -> None:
    """A 32-bit value with a non-printable byte is HEX without a comment."""
    output = convert_source("ComputeParameters(target=5, operation=0, source1=255, source2=0, value=0x00414243)")
    self.assertIn("param[0x05] = 0x00414243;", output)
    self.assertNotIn("; ///", output)

  def test_numeric_constant_hex_little_endian_order(self) -> None:
    """Bytes are read little-endian: 0x44434241 is 'ABCD', not 'DCBA'."""
    output = convert_source("ComputeParameters(target=5, operation=0, source1=255, source2=0, value=0x44434241)")
    self.assertIn('param[0x05] = 0x44434241; /// "ABCD"', output)

  def test_numeric_constant_bytes_little_endian_comment(self) -> None:
    """A 4-byte ASCII value keeps byte order and gets the comment."""
    output = convert_source("ComputeParameters(target=126, operation=0, source1=255, source2=0, value=b'RAIL')")
    self.assertIn('param[0x7E] = 0x4C494152; /// "RAIL"', output)

  def test_numeric_constant_operand_hex(self) -> None:
    """A value-derived constant in a compound expression is HEX too."""
    output = convert_source("ComputeParameters(target=5, operation=1, source1=3, source2=255, value=1279869266)")
    self.assertIn("param[0x05] = param[0x03] + 0x4C494152;", output)
    self.assertNotIn("; ///", output)

  def test_source2_ff_uses_value(self) -> None:
    """source2=255 z value=10 → dodaje 10 (HEX)."""
    output = convert_source("ComputeParameters(target=5, operation=1, source1=3, source2=255, value=10)")
    self.assertIn("param[0x05] = param[0x03] + 0x0000000A;", output)

  def test_source2_fe_special_access_generates_todo(self) -> None:
    """source2=254 (specjalny dostęp) z danymi patch variable → TODO."""
    output = convert_source(
      "ComputeParameters(target=5, operation=0, source1=10, source2=254, value=b'\\xff\\xff\\x00\\x00')"
    )
    self.assertIn("TODO:", output)
    self.assertIn("param[0x05] = <TTDPatch variable:", output)

  def test_shift_by_zero_is_noop(self) -> None:
    """Przesunięcie o 0 → bez zmian (tylko source1)."""
    output = convert_source("ComputeParameters(target=5, operation=5, source1=10, source2=0)")
    self.assertIn("param[0x05] = param[0x0A];", output)

  def test_unsigned_shift_value_negative_is_right_shift(self) -> None:
    """source2=0xFF, value=0xFFFFFFE1 (signed -31) → param[0x7C] >> 31."""
    output = convert_source(
      "ComputeParameters(target=124, operation=5, if_undefined=False, source1=124, source2=255, value=4294967265)"
    )
    self.assertIn("param[0x7C] = param[0x7C] >> 31;", output)

  def test_unsigned_shift_value_positive_is_left_shift(self) -> None:
    """source2=0xFF, value=5 → param[0x7C] << 5."""
    output = convert_source(
      "ComputeParameters(target=124, operation=5, if_undefined=False, source1=124, source2=255, value=5)"
    )
    self.assertIn("param[0x7C] = param[0x7C] << 5;", output)

  def test_unsigned_shift_value_negative_small(self) -> None:
    """source2=0xFF, value=0xFFFFFFFB (signed -5) → param[0x7C] >> 5."""
    output = convert_source(
      "ComputeParameters(target=124, operation=5, if_undefined=False, source1=124, source2=255, value=4294967291)"
    )
    self.assertIn("param[0x7C] = param[0x7C] >> 5;", output)

  def test_signed_shift_value_negative_is_right_shift(self) -> None:
    """operation=0x06, source2=0xFF, value=0xFFFFFFE1 (signed -31) → param[0x7C] >> 31."""
    output = convert_source(
      "ComputeParameters(target=124, operation=6, if_undefined=False, source1=124, source2=255, value=4294967265)"
    )
    self.assertIn("param[0x7C] = param[0x7C] >> 31;", output)

  def test_signed_shift_value_positive_is_left_shift(self) -> None:
    """operation=0x06, source2=0xFF, value=5 → param[0x7C] << 5."""
    output = convert_source(
      "ComputeParameters(target=124, operation=6, if_undefined=False, source1=124, source2=255, value=5)"
    )
    self.assertIn("param[0x7C] = param[0x7C] << 5;", output)

  def test_missing_target_generates_todo(self) -> None:
    output = convert_source("ComputeParameters(operation=0, source1=10, source2=3)")
    self.assertIn("TODO:", output)
    self.assertIn("missing required fields: target", output)

  def test_missing_operation_generates_todo(self) -> None:
    output = convert_source("ComputeParameters(target=5, source1=10, source2=3)")
    self.assertIn("TODO:", output)
    self.assertIn("missing required fields: operation", output)

  def test_unknown_fields_generates_todo(self) -> None:
    output = convert_source("ComputeParameters(param1=1, param2=2)")
    self.assertIn("TODO:", output)
    self.assertIn("missing required fields: target, operation", output)

  def test_other_grf_parameter_read(self) -> None:
    """Reading parameter from another GRF → param["GRFID", N]."""
    output = convert_source("ComputeParameters(target=5, operation=0, source1=3, source2=254, value=b'ABCD')")
    self.assertIn('param[0x05] = param["ABCD", 0x03];', output)

  def test_other_grf_parameter_read_newgrf_version(self) -> None:
    """source1=254 (NewGRF version) → param["GRFID", 254]."""
    output = convert_source("ComputeParameters(target=16, operation=0, source1=254, source2=254, value=b'ABCD')")
    self.assertIn('param[0x10] = param["ABCD", 0xFE];', output)

  def test_patch_variable_read_generates_todo(self) -> None:
    """TTDPatch variable read without NML equivalent → TODO."""
    output = convert_source(
      "ComputeParameters(target=5, operation=0, source1=0, source2=254, value=b'\\xff\\xff\\x00\\x00')"
    )
    self.assertIn("TODO:", output)
    self.assertIn("miscmods", output)
    self.assertIn("var=0x00", output)

  def test_patch_variable_read_map_size(self) -> None:
    """TTDPatch var 0x13 (map size) → NML map_size."""
    output = convert_source(
      "ComputeParameters(target=10, operation=0, source1=19, source2=254, value=b'\\xff\\xff\\x00\\x00')"
    )
    self.assertIn("param[0x0A] = map_size;", output)
    self.assertNotIn("TODO:", output)

  def test_patch_variable_read_starting_year(self) -> None:
    """TTDPatch var 0x0B (startyear) → NML starting_year."""
    output = convert_source(
      "ComputeParameters(target=5, operation=0, source1=11, source2=254, value=b'\\xff\\xff\\x00\\x00')"
    )
    self.assertIn("param[0x05] = starting_year;", output)
    self.assertNotIn("TODO:", output)

  def test_patch_variable_read_freight_trains(self) -> None:
    """TTDPatch var 0x0E (freighttrains) → NML freight_trains."""
    output = convert_source(
      "ComputeParameters(target=5, operation=0, source1=14, source2=254, value=b'\\xff\\xff\\x00\\x00')"
    )
    self.assertIn("param[0x05] = freight_trains;", output)
    self.assertNotIn("TODO:", output)

  def test_patch_variable_read_plane_speed(self) -> None:
    """TTDPatch var 0x10 (planespeed) → NML plane_speed."""
    output = convert_source(
      "ComputeParameters(target=5, operation=0, source1=16, source2=254, value=b'\\xff\\xff\\x00\\x00')"
    )
    self.assertIn("param[0x05] = plane_speed;", output)
    self.assertNotIn("TODO:", output)

  def test_patch_variable_read_base_sprite_2cc(self) -> None:
    """TTDPatch var 0x11 (dual company colors) → NML base_sprite_2cc."""
    output = convert_source(
      "ComputeParameters(target=5, operation=0, source1=17, source2=254, value=b'\\xff\\xff\\x00\\x00')"
    )
    self.assertIn("param[0x05] = base_sprite_2cc;", output)
    self.assertNotIn("TODO:", output)

  def test_patch_variable_read_max_height_level(self) -> None:
    """TTDPatch var 0x14 (maximum height level) → NML max_height_level."""
    output = convert_source(
      "ComputeParameters(target=5, operation=0, source1=20, source2=254, value=b'\\xff\\xff\\x00\\x00')"
    )
    self.assertIn("param[0x05] = max_height_level;", output)
    self.assertNotIn("TODO:", output)

  def test_patch_variable_read_base_sprite_foundations(self) -> None:
    """TTDPatch var 0x15 (extra foundations) → NML base_sprite_foundations."""
    output = convert_source(
      "ComputeParameters(target=5, operation=0, source1=21, source2=254, value=b'\\xff\\xff\\x00\\x00')"
    )
    self.assertIn("param[0x05] = base_sprite_foundations;", output)
    self.assertNotIn("TODO:", output)

  def test_patch_variable_read_base_sprite_shores(self) -> None:
    """TTDPatch var 0x16 (coast sprites) → NML base_sprite_shores."""
    output = convert_source(
      "ComputeParameters(target=5, operation=0, source1=22, source2=254, value=b'\\xff\\xff\\x00\\x00')"
    )
    self.assertIn("param[0x05] = base_sprite_shores;", output)
    self.assertNotIn("TODO:", output)

  def test_patch_variable_read_map_seed(self) -> None:
    """TTDPatch var 0x17 (map seed) → NML map_seed."""
    output = convert_source(
      "ComputeParameters(target=5, operation=0, source1=23, source2=254, value=b'\\xff\\xff\\x00\\x00')"
    )
    self.assertIn("param[0x05] = map_seed;", output)
    self.assertNotIn("TODO:", output)

  def test_grm_reserve_general_sprites(self) -> None:
    """GRM Reserve on feature 0x08 → param[target] = reserve_sprites(count)."""
    output = convert_source(
      "ComputeParameters(target=16, operation=0, source1=0, source2=254, value=b'\\xff\\x08\\x12\\x00')"
    )
    self.assertIn("param[0x10] = reserve_sprites(18);", output)
    self.assertNotIn("TODO:", output)

  def test_grm_find_general_sprites_generates_todo(self) -> None:
    """GRM Find on feature 0x08 → TODO (no NML equivalent)."""
    output = convert_source(
      "ComputeParameters(target=16, operation=0, source1=1, source2=254, value=b'\\xff\\x08\\x05\\x00')"
    )
    self.assertIn("TODO:", output)
    self.assertIn("Find", output)
    self.assertIn("feature=0x08", output)

  def test_grm_check_trains_generates_todo(self) -> None:
    """GRM Check on feature 0x00 → TODO."""
    output = convert_source(
      "ComputeParameters(target=16, operation=0, source1=2, source2=254, value=b'\\xff\\x00\\x0a\\x00')"
    )
    self.assertIn("TODO:", output)
    self.assertIn("Check", output)
    self.assertIn("feature=0x00", output)

  def test_grm_get_owner_cargos_generates_todo(self) -> None:
    """GRM Get Owner on feature 0x0B → TODO."""
    output = convert_source(
      "ComputeParameters(target=16, operation=0, source1=6, source2=254, value=b'\\xff\\x0b\\x01\\x00')"
    )
    self.assertIn("TODO:", output)
    self.assertIn("Get Owner", output)
    self.assertIn("feature=0x0B", output)

  def test_special_access_if_undefined_generates_todo(self) -> None:
    """if_undefined=True with special access → TODO."""
    output = convert_source(
      "ComputeParameters(target=5, operation=0x80, source1=3, source2=254, value=b'ABCD', if_undefined=True)"
    )
    self.assertIn("TODO:", output)
    self.assertIn("if_conditional=True", output)

  def test_byte_order_grm_reserve_from_integer(self) -> None:
    """value=1181951 (0x001208FF) as int → little-endian bytes FF 08 12 00 → GRM Reserve."""
    output = convert_source("ComputeParameters(target=16, operation=0, source1=0, source2=254, value=1181951)")
    self.assertIn("param[0x10] = reserve_sprites(18);", output)
    self.assertNotIn("\nreserve_sprites(18);\n", output)
    self.assertNotIn("reserve_sprites return value", output)

  def test_byte_order_grm_reserve_from_bytes(self) -> None:
    """value=b'\\xff\\x08\\x12\\x00' → same GRM Reserve as integer equivalent."""
    output = convert_source(
      "ComputeParameters(target=16, operation=0, source1=0, source2=254, value=b'\\xff\\x08\\x12\\x00')"
    )
    self.assertIn("param[0x10] = reserve_sprites(18);", output)
    self.assertNotIn("\nreserve_sprites(18);\n", output)
    self.assertNotIn("reserve_sprites return value", output)

  def test_other_grf_parameter_read_bytes_value(self) -> None:
    """Regular other-GRF read with bytes value → param[\"GRFID\", N]."""
    output = convert_source("ComputeParameters(target=5, operation=0, source1=3, source2=254, value=b'ABCD')")
    self.assertIn('param[0x05] = param["ABCD", 0x03];', output)

  def test_other_grf_parameter_read_non_ascii_bytes_value(self) -> None:
    """Non-ASCII GRFID bytes are escaped as uppercase \\XX in other-GRF reads."""
    output = convert_source("ComputeParameters(target=5, operation=0, source1=3, source2=254, value=b'Meo\\x97')")
    self.assertIn('param[0x05] = param["Meo\\97", 0x03];', output)

  def test_value_none_special_access_generates_todo(self) -> None:
    """value=None with source2=0xFE → TODO (cannot determine mechanism)."""
    output = convert_source("ComputeParameters(target=16, operation=0, source1=0, source2=254, value=None)")
    self.assertIn("TODO:", output)
    self.assertIn("param[0x10] = <uninterpretable value field:", output)

  def test_unsupported_construct_with_arguments(self) -> None:
    """Nieobsługiwana konstrukcja z argumentami generuje TODO."""
    output = convert_source("FooBarConstruct(arg1='test', arg2=42)")
    construct_todos = [line for line in output.splitlines() if "TODO:" in line and "Review every" not in line]
    self.assertEqual(len(construct_todos), 1)
    self.assertIn("FooBarConstruct", construct_todos[0])

  def test_multiple_unsupported_constructs(self) -> None:
    """Wiele nieobsługiwanych konstrukcji w jednym wejściu."""
    output = convert_source("ComputeParameters(x=1)\nBarBaz(y=2)\nQuxQux(z=3)")
    self.assertIn("ComputeParameters", output)
    self.assertIn("BarBaz", output)
    self.assertIn("QuxQux", output)
    # Każda nieobsługiwana konstrukcja generuje swój propre TODO
    todo_lines = [line for line in output.splitlines() if "TODO:" in line and "Review every" not in line]
    self.assertEqual(len(todo_lines), 3)

  def test_supported_construct_no_todo(self) -> None:
    """Poprawnie obsługiwana konstrukcja nie generuje construct-specific TODO."""
    output = convert_source(
      "Switch(feature=INDUSTRY, ref_id=1, related_scope=False, code='1', ranges={0: 1}, default=1)"
    )
    # Nagłówek zawiera "TODO", ale nie powinien być TODO dla konstrukcji
    construct_todos = [line for line in output.splitlines() if "TODO:" in line and "Review every" not in line]
    self.assertEqual(len(construct_todos), 0)

  def test_parser_yields_unsupported_as_node(self) -> None:
    """Parser zwraca nieobsługiwane konstrukcje jako węzły (nie pomija ich)."""
    source = (
      "ComputeParameters(x=1)\n"
      "Switch(feature=INDUSTRY, ref_id=1, related_scope=False, "
      "code='1', ranges={0: 1}, default=1)"
    )
    with TemporaryDirectory() as directory:
      input_path = Path(directory) / "input.py"
      input_path.write_text(source, encoding="utf-8")
      nodes = list(parse_file(str(input_path)))
    kinds = [node.kind for node in nodes]
    self.assertIn("ComputeParameters", kinds)
    self.assertIn("Switch", kinds)
