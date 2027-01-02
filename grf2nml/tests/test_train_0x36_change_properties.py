import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert


def convert_source(source: str) -> str:
  with TemporaryDirectory() as tmp:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "out.nml"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path))
    return output_path.read_text(encoding="utf-8")


MAPPING = {
  0x07: "loading_speed",
  0x09: "speed",
  0x0B: "power",
  0x0D: "running_cost_factor",
  0x14: "cargo_capacity",
  0x16: "weight",
  0x17: "cost_factor",
  0x1F: "tractive_effort_coefficient",
  0x21: "length",
  0x25: "bitmask_vehicle_info",
  0x2B: "cargo_age_period",
  0x2E: "curve_speed_mod",
}


class Train036Tests(unittest.TestCase):
  def _source(self, prop_id: int, switch_name: str = "target") -> str:
    return (
      f"sub = Switch(feature=TRAIN, ref_id=1, related_scope=False, "
      f"code='getbits(extra_callback_info1, 0, 8)', ranges={{{prop_id}: {switch_name}}}, default=CB(0))\n"
      f"{switch_name} = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='1', ranges={{}}, default=CB(1))\n"
      f"disp = Switch(feature=TRAIN, ref_id=3, related_scope=False, code='current_callback', ranges={{0x36: sub}}, default=CB(0))\n"
      f"Action3(feature=TRAIN, wagon_override=False, ids=[1], default=disp)\n"
    )

  def test_all_mappings(self) -> None:
    for prop_id, name in MAPPING.items():
      output = convert_source(self._source(prop_id))
      self.assertIn(f"{name}: cb_", output, msg=f"prop 0x{prop_id:02X}")

  def test_getbits_dispatcher_matches_equivalent_integer_literals(self) -> None:
    source = self._source(0x07).replace(
      "getbits(extra_callback_info1, 0, 8)",
      "getbits(extra_callback_info1, (0x00), 0x08)",
    )

    output = convert_source(source)

    self.assertIn("loading_speed: cb_", output)

  def test_invalid_subdispatcher_code_keeps_todo(self) -> None:
    source = (
      "sub = Switch(feature=TRAIN, ref_id=1, related_scope=False, code='1', ranges={0x07: target}, default=CB(0))\n"
      "target = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='1', ranges={}, default=CB(1))\n"
      "disp = Switch(feature=TRAIN, ref_id=3, related_scope=False, code='current_callback', ranges={0x36: sub}, default=CB(0))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=disp)\n"
    )
    output = convert_source(source)
    self.assertIn("No unique NML callback name", output)

  def test_unknown_property_keeps_todo(self) -> None:
    source = (
      "sub = Switch(feature=TRAIN, ref_id=1, related_scope=False, code='getbits(extra_callback_info1, 0, 8)', ranges={0x99: target}, default=CB(0))\n"
      "target = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='1', ranges={}, default=CB(1))\n"
      "disp = Switch(feature=TRAIN, ref_id=3, related_scope=False, code='current_callback', ranges={0x36: sub}, default=CB(0))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=disp)\n"
    )
    output = convert_source(source)
    self.assertIn("Unsupported property 153", output)

  def test_regression_0x10(self) -> None:
    source = (
      "disp = Switch(feature=TRAIN, ref_id=3, related_scope=False, code='current_callback', ranges={0x10: target}, default=CB(0))\n"
      "target = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='1', ranges={}, default=CB(1))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=disp)\n"
    )
    output = convert_source(source)
    self.assertIn("visual_effect_and_powered", output)

  def test_multiline_store_subdispatcher(self) -> None:
    source = (
      "sub = Switch(feature=TRAIN, ref_id=1, related_scope=False, "
      "code='TEMP[0x100] = 1\\ngetbits(extra_callback_info1, 0, 8)', "
      "ranges={0x07: target}, default=CB(0))\n"
      "target = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='1', "
      "ranges={}, default=CB(1))\n"
      "disp = Switch(feature=TRAIN, ref_id=3, related_scope=False, "
      "code='current_callback', ranges={0x36: sub}, default=CB(0))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=disp)\n"
    )
    output = convert_source(source)
    self.assertIn("loading_speed: cb_", output)

  def test_real_example_extra_callback_info1_byte(self) -> None:
    source = (
      "ref_118_18 = Switch(feature=TRAIN, ref_id=0, related_scope=False, code='climate', default=CB(20))\n"
      "ref_118_17 = Switch(feature=TRAIN, ref_id=0, related_scope=False, code='climate', default=CB(20))\n"
      "ref_118_16 = Switch(feature=TRAIN, ref_id=0, related_scope=False, code='climate', default=CB(20))\n"
      "ref_118_15 = Switch(feature=TRAIN, ref_id=0, related_scope=False, code='climate', default=CB(20))\n"
      "ref_118_14 = Switch(feature=TRAIN, ref_id=0, related_scope=False, code='climate', default=CB(20))\n"
      "ref_118_13 = Switch(feature=TRAIN, ref_id=0, related_scope=False, code='climate', default=CB(20))\n"
      "ref_118_12 = Switch(feature=TRAIN, ref_id=0, related_scope=False, code='climate', default=CB(20))\n"
      "ref_105_6 = Switch(feature=TRAIN, ref_id=105, related_scope=False, code='extra_callback_info1_byte', ranges={7: ref_118_18, 13: ref_118_17, 20: ref_118_16, 33: ref_118_15, 37: ref_118_14, 43: ref_118_13}, default=ref_118_12)\n"
      "ref_105_7 = Switch(feature=TRAIN, ref_id=105, related_scope=False, code='current_callback', ranges={45: CB(1), 54: ref_105_6}, default=CB(0))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[506], maps={}, default=ref_105_7)\n"
    )
    output = convert_source(source)
    for prop, name in [
      (7, "loading_speed"),
      (13, "running_cost_factor"),
      (20, "cargo_capacity"),
      (33, "length"),
      (37, "bitmask_vehicle_info"),
      (43, "cargo_age_period"),
    ]:
      self.assertIn(f"{name}: cb_", output)

  def _length_source(self, target_body: str) -> str:
    return (
      "sub = Switch(feature=TRAIN, ref_id=1, related_scope=False, code='getbits(extra_callback_info1, 0, 8)', "
      "ranges={0x21: tlen}, default=CB(0))\n"
      f"{target_body}\n"
      "disp = Switch(feature=TRAIN, ref_id=3, related_scope=False, code='current_callback', "
      "ranges={0x36: sub}, default=CB(0))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=disp)\n"
    )

  def test_length_constants_transform(self) -> None:
    for grf_value, expected in [(0, 8), (1, 7), (3, 5), (7, 1)]:
      source = self._length_source(
        f"tlen = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='1', ranges={{}}, default=CB({grf_value}))"
      )
      output = convert_source(source)
      self.assertIn(f"return {expected};", output)

  def test_length_dynamic_expression(self) -> None:
    source = self._length_source(
      "tlen = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='1', ranges={}, default=CB(var(0x63)))"
    )
    output = convert_source(source)
    self.assertIn("return 8 - var(99);", output)

  def test_length_ranges_and_default(self) -> None:
    source = self._length_source(
      "tlen = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='1', "
      "ranges={0: CB(2), 1: CB(5)}, default=CB(7))"
    )
    output = convert_source(source)
    self.assertIn("return 6;", output)
    self.assertIn("return 3;", output)
    self.assertIn("return 1;", output)

  def test_length_recursive_chain(self) -> None:
    source = self._length_source(
      "tlen = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='1', ranges={}, default=tmid)\n"
      "tmid = Switch(feature=TRAIN, ref_id=4, related_scope=False, code='1', ranges={}, default=CB(3))"
    )
    output = convert_source(source)
    self.assertIn("return 5;", output)

  def test_length_shared_intermediate_other_callback(self) -> None:
    source = (
      "sub = Switch(feature=TRAIN, ref_id=1, related_scope=False, code='getbits(extra_callback_info1, 0, 8)', "
      "ranges={0x21: shared}, default=CB(0))\n"
      "shared = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='1', ranges={}, default=CB(3))\n"
      "disp = Switch(feature=TRAIN, ref_id=3, related_scope=False, code='current_callback', "
      "ranges={0x36: sub, 0x01: shared}, default=CB(0))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=disp)\n"
    )
    output = convert_source(source)
    self.assertIn("return 3;", output)
    self.assertNotIn("return 5;", output)


class SwitchReturnFormatterTests(unittest.TestCase):
  def test_operators(self) -> None:
    import ast

    from grf2nml.generator.switch_return_formatter import make_return_transform

    value = ast.Constant(value=5)
    self.assertEqual(ast.unparse(make_return_transform("+", 5)(value)), "5 + 5")
    self.assertEqual(ast.unparse(make_return_transform("-", 8)(value)), "5 - 8")
    self.assertEqual(ast.unparse(make_return_transform("*", 2)(value)), "5 * 2")


if __name__ == "__main__":
  unittest.main()
