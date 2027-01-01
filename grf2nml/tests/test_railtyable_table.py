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


class RailtypeTableParsingTests(unittest.TestCase):
  def test_parses_ordered_four_byte_labels(self) -> None:
    table = parse_railtyable_table(
      'railtyptable {\n    "RAIL",\n    "ELRL",\n    "MONO",\n}\n'
    )
    self.assertEqual(
      table.labels,
      {0: "RAIL", 1: "ELRL", 2: "MONO"},
    )

  def test_handles_comments_crlf_and_bom(self) -> None:
    source = '\ufeffrailtyptable /* block */ {\r\n    // comment\r\n    "RAIL",\r\n    "ELRL",\r\n}\r\n'
    table = parse_railtyable_table(source)
    self.assertEqual(table.labels, {0: "RAIL", 1: "ELRL"})

  def test_rejects_entry_with_wrong_length(self) -> None:
    with self.assertRaises(RailtypeTableError) as context:
      parse_railtyable_table('railtyptable {\n    "RAI",\n}\n')
    self.assertIn("expected exactly 4", str(context.exception))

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