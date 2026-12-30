"""Tests for FEAT_RAILTYPES Define conversion.

All cases go through the public convert() API and assert the generated NML.
"""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert


def _convert(source: str) -> str:
  with TemporaryDirectory() as directory:
    input_path = Path(directory) / "railtype.py"
    output_path = Path(directory) / "output.nml"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path))
    return output_path.read_text(encoding="utf-8")


RAILTYPE_PROPERTIES = {
  "label": "SHIN",
  "toolbar_caption": "STR_EL_RAIL",
  "menu_text": "STR_EL_RAIL",
  "build_window_caption": "STR_BUILD_CAPTION",
  "autoreplace_text": "STR_AUTOREPLACE",
  "new_engine_text": "STR_NEW_ENGINE",
  "construction_cost": 100,
  "map_colour": 0x12,
  "introduction_date": 0,
  "sort_order": 7,
  "name": "STR_EL_RAIL",
  "maintenance_cost": 5,
  "compatible_railtype_list": ["RAIL", "ELRL"],
  "powered_railtype_list": ["RAIL"],
  "railtype_flags": 0,
  "curve_speed_multiplier": 100,
  "station_graphics": 1,
  "speed_limit": 500,
  "acceleration_model": 2,
  "requires_railtype_list": ["ELRL"],
  "introduces_railtype_list": ["RAIL"],
  "alternative_railtype_list": ["RAIL"],
  "badges": ["speed/high"],
}


def _railtype_define(props: dict, item_id: int = 0) -> str:
  entries = ", ".join(f"{key!r}: {value!r}" for key, value in props.items())
  return f"Define(feature='RAILTYPE', id={item_id}, props={{{entries}}})"


class RailtypeDefineTests(unittest.TestCase):
  def test_define_all_properties(self) -> None:
    output = _convert(_railtype_define(RAILTYPE_PROPERTIES))
    self.assertIn("item(FEAT_RAILTYPES, railtype_0, 0) {", output)
    self.assertIn('label: "SHIN";', output)
    self.assertIn("toolbar_caption: string(STR_EL_RAIL);", output)
    self.assertIn("menu_text: string(STR_EL_RAIL);", output)
    self.assertIn("build_window_caption: string(STR_BUILD_CAPTION);", output)
    self.assertIn("autoreplace_text: string(STR_AUTOREPLACE);", output)
    self.assertIn("new_engine_text: string(STR_NEW_ENGINE);", output)
    self.assertIn("construction_cost: 100;", output)
    self.assertIn("map_colour: 18;", output)
    self.assertIn("introduction_date: date(0,1,1);", output)
    self.assertIn("sort_order: 7;", output)
    self.assertIn("name: string(STR_EL_RAIL);", output)
    self.assertIn("maintenance_cost: 5;", output)
    self.assertIn('compatible_railtype_list: ["RAIL", "ELRL"];', output)
    self.assertIn('powered_railtype_list: ["RAIL"];', output)
    self.assertIn("railtype_flags: 0;", output)
    self.assertIn("curve_speed_multiplier: 100;", output)
    self.assertIn("station_graphics: RAILTYPE_STATION_MONORAIL;", output)
    self.assertIn("speed_limit: 500;", output)
    self.assertIn("acceleration_model: ACC_MODEL_MAGLEV;", output)
    self.assertIn('requires_railtype_list: ["ELRL"];', output)
    self.assertIn('introduces_railtype_list: ["RAIL"];', output)
    self.assertIn('alternative_railtype_list: ["RAIL"];', output)
    self.assertIn('badges: ["speed/high"];', output)
    self.assertNotIn("// TODO", output)

  def test_define_lists_accept_packed_and_count_prefixed_bytes(self) -> None:
    for value in (b"RAILELRL", b"\x02RAILELRL", b"RAIL", b"\x01RAIL"):
      with self.subTest(value=value):
        output = _convert(_railtype_define({"compatible_railtype_list": value}))
        self.assertIn(
          'compatible_railtype_list: ["RAIL", "ELRL"];'
          if value in (b"RAILELRL", b"\x02RAILELRL")
          else 'compatible_railtype_list: ["RAIL"];',
          output,
        )
        self.assertNotIn("// TODO", output)

  def test_define_flags_zero_and_bits(self) -> None:
    output = _convert(_railtype_define({"railtype_flags": 1 << 0}))
    self.assertIn("railtype_flags: bitmask(RAILTYPE_FLAG_CATENARY);", output)
    self.assertNotIn("// TODO", output)

    output = _convert(_railtype_define({"railtype_flags": 0}))
    self.assertIn("railtype_flags: 0;", output)
    self.assertNotIn("// TODO", output)

    output = _convert(_railtype_define({"railtype_flags": (1 << 0) | (1 << 1)}))
    self.assertIn("railtype_flags: bitmask(RAILTYPE_FLAG_CATENARY, RAILTYPE_FLAG_NO_LEVEL_CROSSING);", output)
    self.assertNotIn("// TODO", output)

  def test_define_date_variants(self) -> None:
    cases = {
      100: "date(0,4,10)",
      (1950, 1, 1): "date(1950,1,1)",
      "date(1950,1,1)": "date(1950,1,1)",
      "1950-01-01": "date(1950,1,1)",
    }
    for value, expected in cases.items():
      with self.subTest(value=value):
        output = _convert(_railtype_define({"introduction_date": value}))
        self.assertIn(f"introduction_date: {expected};", output)
        self.assertNotIn("// TODO", output)

  def test_define_badges_accepts_single_string(self) -> None:
    output = _convert(_railtype_define({"badges": "speed/high"}))
    self.assertIn('badges: ["speed/high"];', output)
    self.assertNotIn("// TODO", output)

  def test_define_invalid_values_emit_todo(self) -> None:
    cases = {
      "label": b"AB",
      "speed_limit": 0x10000,
      "map_colour": 0x100,
      "sort_order": 0x100,
      "construction_cost": 0x10000,
      "maintenance_cost": 0x100,
      "curve_speed_multiplier": 0x100,
      "station_graphics": 3,
      "acceleration_model": 3,
      "introduction_date": (0, 2, 30),
    }
    for key, value in cases.items():
      with self.subTest(key=key):
        output = _convert(_railtype_define({key: value}))
        self.assertIn("// TODO", output)

  def test_define_unsupported_property_emits_todo(self) -> None:
    output = _convert(_railtype_define({"unknown_property": 1}))
    self.assertIn("// TODO: Unsupported railtype property", output)


class RailtypeDefineMultipleTests(unittest.TestCase):
  def test_define_multiple_expands_with_first_id(self) -> None:
    source = (
      "DefineMultiple(\n"
      "    feature='RAILTYPE',\n"
      "    first_id=3,\n"
      "    count=2,\n"
      "    props={\n"
      "        'label': ['SHIN', 'ELRL'],\n"
      "        'name': ['STR_EL_RAIL', 'STR_EL_RAIL2'],\n"
      "        'compatible_railtype_list': [['RAIL'], ['ELRL']],\n"
      "        'railtype_flags': [0, 1 << 1],\n"
      "        'introduction_date': [0, 100],\n"
      "        'sort_order': [0, 1],\n"
      "    }\n"
      ")"
    )
    output = _convert(source)
    self.assertIn("item(FEAT_RAILTYPES, railtype_3, 3) {", output)
    self.assertIn("item(FEAT_RAILTYPES, railtype_4, 4) {", output)
    self.assertIn('label: "SHIN";', output)
    self.assertIn('label: "ELRL";', output)
    self.assertIn("name: string(STR_EL_RAIL);", output)
    self.assertIn("name: string(STR_EL_RAIL2);", output)
    self.assertIn("railtype_flags: 0;", output)
    self.assertIn("railtype_flags: bitmask(RAILTYPE_FLAG_NO_LEVEL_CROSSING);", output)
    self.assertIn("introduction_date: date(0,1,1);", output)
    self.assertIn("introduction_date: date(0,4,10);", output)
    self.assertIn("sort_order: 0;", output)
    self.assertIn("sort_order: 1;", output)
    self.assertNotIn("// TODO", output)

  def test_define_multiple_rejects_wrong_length(self) -> None:
    source = "DefineMultiple(\n    feature='RAILTYPE',\n    first_id=0,\n    count=2,\n    props={'label': ['SHIN']}\n)"
    output = _convert(source)
    self.assertIn("// TODO", output)
    self.assertNotIn("item(FEAT_RAILTYPES", output)


if __name__ == "__main__":
  unittest.main()
