import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert


def convert_switch_code(
  code: str,
  feature: str = "INDUSTRY",
  ranges: str = "{1: CB(0x400)}",
) -> str:
  source = (
    f"target = Switch(feature={feature}, ref_id=1, related_scope=False, code={code!r}, "
    f"ranges={ranges}, default=CB(0))\n"
    f"disp = Switch(feature={feature}, ref_id=2, related_scope=False, "
    "code='build_type', ranges={1: target}, default=CB(0))\n"
    f"Action3(feature={feature}, ids=[1], default=disp)"
  )
  with TemporaryDirectory() as tmp:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "output.nml"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path))
    return output_path.read_text(encoding="utf-8")


class SwitchExpressionAstConvertTests(unittest.TestCase):
  def test_serializes_ternary_not_and_source_hex_literals(self) -> None:
    output = convert_switch_code("!hasbit(TEMP[0x02], 3) ? 0x0A : 0x10")

    self.assertIn(
      "(!hasbit(LOAD_TEMP(0x02), 3) ? 0x0A : 0x10)",
      output,
    )

  def test_distinguishes_logical_not_comparison_and_bitwise_invert(self) -> None:
    output = convert_switch_code("nhasbit(TEMP[0x02], 3) != ~0x2A")

    self.assertIn("!hasbit(LOAD_TEMP(0x02), 3) != ~0x2A", output)

  def test_formats_named_var_and_or_arguments(self) -> None:
    output = convert_switch_code("var(0x44, and=0x0F, or=0x20)")

    self.assertIn("getbits(layout_num, 0, 4)", output)

  def test_maps_exact_variable_and_passes_vavar_parameter(self) -> None:
    output = convert_switch_code(
      "var(0x60, param=(651), shift=0, and=0xFF)",
      "TRAIN",
    )

    self.assertIn("count_veh_id(651)", output)
    self.assertNotIn("var[0x60", output)
    self.assertNotIn("based on NML variable count_veh_id", output)

  def test_maps_exact_variable_without_range_based_narrowing(self) -> None:
    output = convert_switch_code(
      "var(0x60, param=(651), shift=0, and=0xFF)",
      "TRAIN",
      ranges="{}",
    )

    self.assertIn("count_veh_id(651)", output)
    self.assertNotIn("based on NML variable count_veh_id", output)

  def test_preserves_bit_extraction_for_narrow_variable_mapping(self) -> None:
    output = convert_switch_code(
      "var(0x60, param=(651), shift=1, and=0x3)",
      "TRAIN",
    )

    self.assertIn("getbits(count_veh_id(651), 1, 2)", output)
    self.assertNotIn("based on NML variable count_veh_id", output)

  def test_keeps_raw_var_and_basis_comment_when_mapping_fails(self) -> None:
    output = convert_switch_code(
      "var(0x62, param=(not_a_number), shift=0, and=0xF)",
      "TRAIN",
    )

    self.assertIn(
      "var[0x62, 0, 0xF] /* based on NML variable other_veh_curv_info */",
      output,
    )

  def test_normalizes_temp_and_perm_pseudo_stores_in_source_order(self) -> None:
    output = convert_switch_code("TSTO(0x2A, 0x02)\nPSTO(0x31, 0x04)\nTEMP[0x02] + PERM[0x04]")

    store_temp = output.index("STORE_TEMP(0x2A, 0x02)")
    store_perm = output.index("STORE_PERM(0x31, 0x04)")
    temp_load = output.index("LOAD_TEMP(0x02)", store_perm)
    perm_load = output.index("LOAD_PERM(0x04)", temp_load)
    self.assertLess(store_temp, store_perm)
    self.assertLess(store_perm, temp_load)
    self.assertLess(temp_load, perm_load)

  def test_preserves_generated_hex_comment_on_store_values(self) -> None:
    output = convert_switch_code("STORE_PERM(42, 0xFF) + 1")

    self.assertIn("STORE_PERM(42 /* 0x2A */, 0xFF) + 1", output)

  def test_reports_ast_nodes_without_an_explicit_nml_mapping(self) -> None:
    output = convert_switch_code('{"unsupported": 1}')

    self.assertIn("TODO: Switch code cannot be represented by the AST boundary", output)
    self.assertIn("unsupported Dict", output)
