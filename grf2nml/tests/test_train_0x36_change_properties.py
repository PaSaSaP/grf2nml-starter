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
    for prop, name in [(7, "loading_speed"), (13, "running_cost_factor"), (20, "cargo_capacity"), (33, "length"), (37, "bitmask_vehicle_info"), (43, "cargo_age_period")]:
      self.assertIn(f"{name}: cb_", output)
