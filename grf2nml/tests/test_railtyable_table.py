import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from grf2nml.cargotable import CargoTable
from grf2nml.converter import convert
from grf2nml.generator.define_features.train_properties.track_type import (
  TRACK_TYPE_SPEC,
  _adapt_train_track_type,
)
from grf2nml.generator.property_specs import PropertyContext
from grf2nml.label_tables import (
  ConversionTables,
  RailtypeTable,
  RailtypeTableError,
  coerce_conversion_tables,
  parse_railtyable_table,
)
from grf2nml.main import main


def convert_with_railtyable_table(source: str, table_source: str | None) -> str:
  with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    input_path = directory / "input.py"
    output_path = directory / "output.nml"
    input_path.write_text(source, encoding="utf-8")
    kwargs = {}
    if table_source is not None:
      table_path = directory / "railtyable_table.txt"
      table_path.write_text(table_source, encoding="utf-8")
      kwargs["railtyable_table"] = table_path
    convert(str(input_path), str(output_path), **kwargs)
    return output_path.read_text(encoding="utf-8")


def convert_with_tables(
  source: str,
  cargo_source: str | None,
  rail_source: str | None,
) -> str:
  with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    input_path = directory / "input.py"
    output_path = directory / "output.nml"
    input_path.write_text(source, encoding="utf-8")
    kwargs = {}
    if cargo_source is not None:
      cargo_path = directory / "cargotable.txt"
      cargo_path.write_text(cargo_source, encoding="utf-8")
      kwargs["cargotable"] = cargo_path
    if rail_source is not None:
      rail_path = directory / "railtyable_table.txt"
      rail_path.write_text(rail_source, encoding="utf-8")
      kwargs["railtyable_table"] = rail_path
    convert(str(input_path), str(output_path), **kwargs)
    return output_path.read_text(encoding="utf-8")


class RailtypeTableParsingTests(unittest.TestCase):
  def test_parses_ordered_four_byte_labels(self) -> None:
    table = parse_railtyable_table(
      'railtyptable {\n    "RAIL",\n    "ELRL",\n    "MONO",\n}\n'
    )
    self.assertEqual(
      table.labels,
      {0: "RAIL", 1: "ELRL", 2: "MONO"},
    )

  def test_accepts_bare_identifiers(self) -> None:
    table = parse_railtyable_table("railtypetable {\n    RAIL,\n    ELRL,\n}\n")
    self.assertEqual(table.labels, {0: "RAIL", 1: "ELRL"})

  def test_handles_comments_crlf_and_bom(self) -> None:
    source = '\ufeffrailtyptable /* block */ {\r\n    // comment\r\n    "RAIL",\r\n    "ELRL",\r\n}\r\n'
    table = parse_railtyable_table(source)
    self.assertEqual(table.labels, {0: "RAIL", 1: "ELRL"})

  def test_rejects_entry_with_wrong_length(self) -> None:
    with self.assertRaises(RailtypeTableError) as context:
      parse_railtyable_table('railtyptable {\n    "RAI",\n}\n')
    self.assertIn("expected exactly 4", str(context.exception))

  def test_accepts_railtypetable_keyword(self) -> None:
    table = parse_railtyable_table('railtypetable {\n    "RAIL",\n    "ELRL",\n}\n')
    self.assertEqual(table.labels, {0: "RAIL", 1: "ELRL"})

  def test_rejects_wrong_keyword(self) -> None:
    with self.assertRaises(RailtypeTableError):
      parse_railtyable_table('cargotable {\n    "RAIL",\n}\n')

  def test_rejects_missing_file(self) -> None:
    with tempfile.TemporaryDirectory() as tmp, self.assertRaises(RailtypeTableError):
      RailtypeTable.load(Path(tmp) / "missing.txt")

  def test_coercion_supports_mapping_and_conversion_tables(self) -> None:
    tables = coerce_conversion_tables(
      cargotable={0: "A"},
      railtyable_table={0: "RAIL", 1: "ELRL"},
    )
    self.assertIsInstance(tables.cargotable, CargoTable)
    self.assertEqual(tables.cargotable.labels, {0: "A"})
    self.assertEqual(tables.effective_railtyable_table.entries(), ["RAIL", "ELRL"])
    self.assertIsInstance(coerce_conversion_tables(railtyable_table={0: "RAIL"}).railtyable_table, RailtypeTable)


class PropertyContextRailtypeTests(unittest.TestCase):
  def test_property_context_track_type_uses_effective_table(self) -> None:
    context = PropertyContext(
      conversion_tables=ConversionTables(railtyable_table=RailtypeTable({3: "DDDD"})),
    )
    formatted = _adapt_train_track_type(3, TRACK_TYPE_SPEC, context)
    self.assertIsNone(formatted.todo)
    self.assertEqual(formatted.value, "DDDD")


RAILTYPE_SWITCH_CASES = (
  ("current_railtype", "current_railtype"),
  ("tile_supports_railtype", "tile_supports_railtype(RAIL)"),
  ("tile_powers_railtype", "tile_powers_railtype(RAIL)"),
  ("tile_is_railtype", "tile_is_railtype(RAIL)"),
  ("tile_has_railtype_badge", "tile_has_railtype_badge(BADGE)"),
)


def switch_case_source(code: str) -> str:
  return (
    "Define(feature=TRAIN, id=1, props={})\n"
    f"Switch(feature=TRAIN, ref_id=7, related_scope=False, code='{code}', "
    "ranges={0: CB(1), 1: CB(2), 3: CB(4)}, default=CB(0))\n"
    "Action3(feature=TRAIN, ids=[1], default=ref)\n"
  )


class RailtypeSwitchTests(unittest.TestCase):
  def test_all_railtyable_switch_vavars_map_case_labels(self) -> None:
    table_source = 'railtyptable {\n    "RAIL",\n    "ELRL",\n    "MONO",\n    "DDDD",\n}\n'
    for variable, code in RAILTYPE_SWITCH_CASES:
      with self.subTest(variable=variable):
        output = convert_with_railtyable_table(switch_case_source(code), table_source)
        self.assertIn(f"switch(FEAT_TRAINS, SELF, switch_feat_trains_2, {code})", output)
        self.assertIn("    RAIL: return 1;", output)
        self.assertIn("    ELRL: return 2;", output)
        self.assertIn("    DDDD: return 4;", output)
        self.assertNotIn("    0: return 1;", output)
        self.assertNotIn("    1: return 2;", output)
        self.assertNotIn("    3: return 4;", output)

  def test_missing_railtyable_switch_index_falls_back_to_numeric(self) -> None:
    table_source = 'railtyptable {\n    "RAIL",\n    "ELRL",\n}\n'
    output = convert_with_railtyable_table(
      switch_case_source("current_railtype"),
      table_source,
    )
    self.assertIn("    3: return 4;", output)

  def test_switch_without_table_keeps_numeric_cases(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      directory = Path(tmp)
      input_path = directory / "input.py"
      output_path = directory / "output.nml"
      input_path.write_text(switch_case_source("current_railtype"), encoding="utf-8")
      convert(str(input_path), str(output_path))
      text = output_path.read_text(encoding="utf-8")
      self.assertIn("    0: return 1;", text)
      self.assertIn("    1: return 2;", text)
      self.assertIn("    3: return 4;", text)


def switch_range_case_source(code: str, ranges: str) -> str:
  return (
    "Define(feature=TRAIN, id=1, props={})\n"
    f"Switch(feature=TRAIN, ref_id=7, related_scope=False, code='{code}', ranges={ranges}, default=CB(0))\n"
    "Action3(feature=TRAIN, ids=[1], default=ref)\n"
  )


class RailtypeSwitchRangeTests(unittest.TestCase):
  def test_switch_range_maps_both_ends(self) -> None:
    table_source = 'railtyptable {\n    "RAIL",\n    "ELRL",\n    "MONO",\n    "DDDD",\n}\n'
    output = convert_with_railtyable_table(
      switch_range_case_source("current_railtype", "{(0, 2): CB(1)}"),
      table_source,
    )
    self.assertIn("    RAIL .. MONO: return 1;", output)

  def test_switch_range_maps_mixed_ends(self) -> None:
    table_source = 'railtyptable {\n    "RAIL",\n    "ELRL",\n    "MONO",\n}\n'
    output = convert_with_railtyable_table(
      switch_range_case_source("current_railtype", "{(0, 3): CB(1)}"),
      table_source,
    )
    self.assertIn("    RAIL .. 3: return 1;", output)

  def test_switch_range_missing_ends_stays_numeric(self) -> None:
    table_source = 'railtyptable {\n    "RAIL",\n}\n'
    output = convert_with_railtyable_table(
      switch_range_case_source("current_railtype", "{(1, 3): CB(1)}"),
      table_source,
    )
    self.assertIn("    1 .. 3: return 1;", output)

  def test_switch_range_without_table_stays_numeric(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      directory = Path(tmp)
      input_path = directory / "input.py"
      output_path = directory / "output.nml"
      input_path.write_text(
        switch_range_case_source("current_railtype", "{(0, 2): CB(1)}"),
        encoding="utf-8",
      )
      convert(str(input_path), str(output_path))
      text = output_path.read_text(encoding="utf-8")
      self.assertIn("    0 .. 2: return 1;", text)


class CargoTypeInVehSwitchTests(unittest.TestCase):
  def test_cargo_type_in_veh_single_values_map_to_labels(self) -> None:
    output = convert_with_tables(
      switch_range_case_source("cargo_type_in_veh", "{0: CB(1), 1: CB(2)}"),
      "cargotable {\n    \"CERE\",\n    \"FOOD\",\n}\n",
      None,
    )
    self.assertIn("    CERE: return 1;", output)
    self.assertIn("    FOOD: return 2;", output)

  def test_cargo_type_in_veh_range_maps_both_ends(self) -> None:
    output = convert_with_tables(
      switch_range_case_source("cargo_type_in_veh", "{(0, 2): CB(3)}"),
      "cargotable {\n    \"CERE\",\n    \"FOOD\",\n    \"MONO\",\n}\n",
      None,
    )
    self.assertIn("    CERE .. MONO: return 3;", output)

  def test_cargo_type_in_veh_mixed_ends_fall_back_per_end(self) -> None:
    output = convert_with_tables(
      switch_range_case_source("cargo_type_in_veh", "{(0, 3): CB(1)}"),
      "cargotable {\n    \"CERE\",\n    \"FOOD\",\n    \"MONO\",\n}\n",
      None,
    )
    self.assertIn("    CERE .. 3: return 1;", output)

  def test_cargo_type_in_veh_missing_ends_stay_numeric(self) -> None:
    output = convert_with_tables(
      switch_range_case_source("cargo_type_in_veh", "{(1, 3): CB(1)}"),
      "cargotable {\n    \"CERE\",\n}\n",
      None,
    )
    self.assertIn("    1 .. 3: return 1;", output)

  def test_cargo_type_in_veh_without_table_stays_numeric(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      directory = Path(tmp)
      input_path = directory / "input.py"
      output_path = directory / "output.nml"
      input_path.write_text(
        switch_range_case_source("cargo_type_in_veh", "{0: CB(1), (0, 2): CB(2)}"),
        encoding="utf-8",
      )
      convert(str(input_path), str(output_path))
      text = output_path.read_text(encoding="utf-8")
      self.assertIn("    0: return 1;", text)
      self.assertIn("    0 .. 2: return 2;", text)


class VehicleTypePathTests(unittest.TestCase):
  def test_vehicle_type_paths_reject_numeric_parameters(self) -> None:
    from nml import generic

    from grf2nml.generator.data.action2_variables import (
      vehicle_railtype,
      vehicle_roadtype,
      vehicle_tramtype,
    )

    for helper in (vehicle_railtype, vehicle_roadtype, vehicle_tramtype):
      with self.subTest(helper=helper.__name__), self.assertRaises(generic.ScriptError):
          helper("vehicle_railtype", [0], None, None)


class MissingLabelTests(unittest.TestCase):
  def test_missing_external_track_type_index_falls_back_to_numeric(self) -> None:
    output = convert_with_railtyable_table(
      "Define(feature=TRAIN, id=0, props={'track_type': 3})",
      'railtyptable {\n    "AAAA",\n    "BBBB",\n}\n',
    )
    self.assertIn("track_type: 3;", output)
    self.assertNotIn("track_type: CCCC;", output)

  def test_missing_external_track_type_list_index_falls_back_per_entry(self) -> None:
    output = convert_with_railtyable_table(
      "Define(feature=TRAIN, id=0, props={'track_type_list': [3, 0]})",
      'railtyptable {\n    "AAAA",\n    "BBBB",\n}\n',
    )
    self.assertIn("track_type: [3, AAAA];", output)


class RailtypeTableConversionTests(unittest.TestCase):
  SOURCE = """
DefineMultiple(feature=GLOBAL_VAR, first_id=0, count=2, props={
  'railtyable_table': [b'RAIL', b'ELRL']
})
Define(feature=TRAIN, id=0, props={'track_type': 0})
Define(feature=TRAIN, id=1, props={'track_type_list': [1, 0]})
Define(feature=TRAIN, id=2, props={'track_type': 3})
"""

  def test_external_table_overrides_inline_and_maps_indices(self) -> None:
    output = convert_with_railtyable_table(
      self.SOURCE,
      'railtyptable {\n    "AAAA",\n    "BBBB",\n    "CCCC",\n    "DDDD",\n}\n',
    )
    self.assertIn("railtypetable {\n    AAAA,\n    BBBB,\n    CCCC,\n    DDDD\n}", output)
    self.assertIn("track_type: AAAA;", output)
    self.assertIn("track_type: [BBBB, AAAA];", output)
    self.assertIn("track_type: DDDD;", output)

  def test_inline_table_is_used_for_track_type_without_external(self) -> None:
    output = convert_with_railtyable_table(
      self.SOURCE.replace(
        "Define(feature=TRAIN, id=2, props={'track_type': 3})",
        "Define(feature=TRAIN, id=2, props={'track_type': 1})",
      ),
      None,
    )
    self.assertIn("track_type: ELRL;", output)
    self.assertIn("track_type: [ELRL, RAIL];", output)

  def test_no_table_preserves_default_track_types(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      directory = Path(tmp)
      input_path = directory / "input.py"
      output_path = directory / "output.nml"
      input_path.write_text(
        "Define(feature=TRAIN, id=0, props={'track_type': 1})\n"
        "Define(feature=TRAIN, id=1, props={'track_type_list': [2, 0]})\n",
        encoding="utf-8",
      )
      convert(str(input_path), str(output_path))
      text = output_path.read_text(encoding="utf-8")
      self.assertIn("track_type: MONO;", text)
      self.assertIn("track_type: [MGLV, RAIL];", text)

  def test_split_uses_same_external_table(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      directory = Path(tmp)
      input_path = directory / "input.py"
      table_path = directory / "railtyable_table.txt"
      output_path = directory / "output.nml"
      split_dir = directory / "split"
      input_path.write_text(
        "DefineMultiple(feature=GLOBAL_VAR, first_id=0, count=2, props={\n"
        "  'railtyable_table': [b'RAIL', b'ELRL']\n"
        "})\n"
        "Define(feature=TRAIN, id=0, props={'track_type': 3})\n",
        encoding="utf-8",
      )
      table_path.write_text(
        'railtyptable {\n    "AAAA",\n    "BBBB",\n    "CCCC",\n    "DDDD",\n}\n',
        encoding="utf-8",
      )
      convert(
        str(input_path),
        str(output_path),
        railtyable_table=table_path,
        split_dir=split_dir,
      )
      split_text = "\n".join(
          path.read_text(encoding="utf-8") for path in sorted(split_dir.glob("*.pnml"))
        )
      self.assertIn("AAAA", split_text)
      self.assertIn("track_type: DDDD;", split_text)

  def test_action3_cargo_maps_ignore_railtyable_table(self) -> None:
    output = convert_with_tables(
      "DefineMultiple(feature=GLOBAL_VAR, first_id=0, count=2, props={'cargo_table': [b'CERE', b'FOOD']})\n"
      "Define(feature=TRAIN, id=1, props={})\n"
      "Action3(feature=TRAIN, ids=[1], maps={0: CB(0), 1: CB(1)}, default=CB(2))\n",
      "cargotable {\n    \"CERE\",\n    \"FOOD\",\n}\n",
      'railtyptable {\n    "AAAA",\n    "BBBB",\n    "CCCC",\n    "DDDD",\n}\n',
    )
    self.assertIn("CERE:", output)
    self.assertIn("FOOD:", output)
    self.assertNotIn("AAAA:", output)
    self.assertNotIn("BBBB:", output)


  def test_switch_variables_ignore_railtyable_table(self) -> None:
    output = convert_with_tables(
      "Define(feature=TRAIN, id=1, props={})\n"
      "ref = Switch(feature=TRAIN, ref_id=7, related_scope=False, code='current_railtype', ranges={0: CB(1)}, default=CB(0))\n"
      "Action3(feature=TRAIN, ids=[1], default=ref)\n",
      None,
      'railtyptable {\n    "AAAA",\n    "BBBB",\n    "CCCC",\n    "DDDD",\n}\n',
    )
    self.assertIn("current_railtype", output)
    self.assertNotIn("DDDD", output)
    self.assertNotIn("railtypetable", output)


  def test_convert_accepts_railtype_table_alias(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      directory = Path(tmp)
      input_path = directory / "input.py"
      table_path = directory / "railtyable_table.txt"
      output_path = directory / "output.nml"
      input_path.write_text(
        "Define(feature=TRAIN, id=0, props={'track_type': 3})\n",
        encoding="utf-8",
      )
      table_path.write_text(
        'railtyptable {\n    "AAAA",\n    "BBBB",\n    "CCCC",\n    "DDDD",\n}\n',
        encoding="utf-8",
      )
      convert(str(input_path), str(output_path), railtype_table=str(table_path))
      text = output_path.read_text(encoding="utf-8")
      self.assertIn("track_type: DDDD;", text)

  def test_convert_rejects_both_table_arguments(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      directory = Path(tmp)
      input_path = directory / "input.py"
      table_path = directory / "railtyable_table.txt"
      output_path = directory / "output.nml"
      input_path.write_text(
        "Define(feature=TRAIN, id=0, props={'track_type': 3})\n",
        encoding="utf-8",
      )
      table_path.write_text(
        'railtyptable {\n    "AAAA",\n    "BBBB",\n}\n',
        encoding="utf-8",
      )
      with self.assertRaises(TypeError):
        convert(
          str(input_path),
          str(output_path),
          railtyable_table=str(table_path),
          railtype_table=str(table_path),
        )

  def test_cli_accepts_railtyable_table_alias(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      directory = Path(tmp)
      input_path = directory / "input.py"
      table_path = directory / "railtyable_table.txt"
      output_path = directory / "output.nml"
      input_path.write_text(
        "DefineMultiple(feature=GLOBAL_VAR, first_id=0, count=2, props={\n"
        "  'railtyable_table': [b'RAIL', b'ELRL']\n"
        "})\n"
        "Define(feature=TRAIN, id=0, props={'track_type': 1})\n",
        encoding="utf-8",
      )
      table_path.write_text(
        'railtyptable {\n    "AAAA",\n    "BBBB",\n}\n',
        encoding="utf-8",
      )
      argv = [
        "grf2nml",
        str(input_path),
        "-o",
        str(output_path),
        "--railtyable-table",
        str(table_path),
      ]
      with mock.patch.object(sys, "argv", argv):
        main()
      text = output_path.read_text(encoding="utf-8")
      self.assertIn("track_type: BBBB;", text)


if __name__ == "__main__":
  unittest.main()