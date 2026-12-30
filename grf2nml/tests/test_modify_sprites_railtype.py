"""Tests for GLOBAL_VAR.railtype_table conversion and ModifySprites handling.

All cases go through the public convert() API and assert the generated NML.
The railtype table property (GRF 0x12) has four-byte entries; basecost has
one-byte entries and is used as a regression for the shared mechanism.
"""

import ast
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


def _railtype_define_multiple(
  entries: str,
  first_id: int = 0,
  count: int | None = None,
) -> str:
  if count is None:
    count = len(ast.literal_eval(entries))
  return (
    "DefineMultiple(\n"
    f"    feature=GLOBAL_VAR,\n"
    f"    first_id={first_id},\n"
    f"    count={count},\n"
    f"    props={{'railtype_table': {entries}}}\n"
    ")"
  )


class RailtypeTableDefineTests(unittest.TestCase):
  def test_define_railtype_table(self) -> None:
    output = _convert("Define(feature=GLOBAL_VAR, id=0, props={'railtype_table': [b'RAIL', b'ELRL']})")
    self.assertIn("railtypetable {", output)
    self.assertIn("    RAIL,", output)
    self.assertIn("    ELRL\n", output)
    self.assertNotIn("// TODO", output)

  def test_define_multiple_railtype_table_one_entry(self) -> None:
    output = _convert(_railtype_define_multiple("[b'RAIL']"))
    self.assertIn("railtypetable {", output)
    self.assertIn("    RAIL\n", output)
    self.assertNotIn("// TODO", output)

  def test_define_multiple_railtype_table_multiple_entries(self) -> None:
    output = _convert(_railtype_define_multiple("[b'RAIL', b'ELRL', b'MONO']"))
    self.assertIn("railtypetable {", output)
    self.assertIn("    RAIL,", output)
    self.assertIn("    ELRL,", output)
    self.assertIn("    MONO\n", output)
    self.assertNotIn("// TODO", output)

  def test_define_multiple_railtype_table_string_entries(self) -> None:
    output = _convert(_railtype_define_multiple("['RAIL', 'ELRL']"))
    self.assertIn("    RAIL,", output)
    self.assertIn("    ELRL\n", output)

  def test_define_multiple_railtype_table_first_id_does_not_change_labels(self) -> None:
    output = _convert(_railtype_define_multiple("[b'RAIL', b'ELRL']", first_id=5))
    self.assertIn("    RAIL,", output)
    self.assertIn("    ELRL\n", output)
    self.assertNotIn("// TODO", output)

  def test_define_multiple_railtype_table_non_identifier_is_quoted(self) -> None:
    output = _convert(_railtype_define_multiple("[b'3RDR']"))
    self.assertIn('    "3RDR"\n', output)

  def test_define_multiple_railtype_table_length_mismatch(self) -> None:
    output = _convert(_railtype_define_multiple("[b'RAIL', b'ELRL']", count=3))
    self.assertIn("TODO", output)
    self.assertNotIn("railtypetable {", output)

  def test_define_multiple_railtype_table_unsupported_entry(self) -> None:
    output = _convert(_railtype_define_multiple("[1234567890]"))
    self.assertIn("TODO", output)
    self.assertNotIn("railtypetable {", output)

  def test_define_multiple_railtype_table_invalid_count(self) -> None:
    output = _convert(_railtype_define_multiple("[b'RAIL']", count=0))
    self.assertIn("TODO", output)
    self.assertNotIn("railtypetable {", output)


class RailtypeTableEntryFormattingTests(unittest.TestCase):
  """railtype_table literals are formatted per byte, not as whole-entry hex."""

  def test_define_railtype_table_mixed_bytes_keep_ascii_literal(self):
    output = _convert("Define(feature=GLOBAL_VAR, id=0, props={'railtype_table': [b'A\\xFFB\\x00']})")
    self.assertIn('    "A\\FFB\\00"\n', output)
    self.assertNotIn('    "\\41\\FF\\42\\00"', output)
    self.assertNotIn("// TODO", output)

  def test_define_multiple_railtype_table_mixed_bytes_keep_ascii_literal(self):
    output = _convert(_railtype_define_multiple("[b'A\\xFFB\\x00', b'C\\x01']"))
    self.assertIn('    "A\\FFB\\00",\n', output)
    self.assertIn('    "C\\01"\n', output)
    self.assertNotIn('    "\\41\\FF\\42\\00"', output)

  def test_define_railtype_table_non_ascii_bytes_quoted_hex(self):
    output = _convert("Define(feature=GLOBAL_VAR, id=0, props={'railtype_table': [b'RAIL\\xff']})")
    self.assertIn('    "RAIL\\FF"\n', output)

  def test_define_railtype_table_ascii_control_bytes_hex(self):
    output = _convert("Define(feature=GLOBAL_VAR, id=0, props={'railtype_table': [b'ALA\\x00']})")
    self.assertIn('    "ALA\\00"\n', output)


class RailtypeTableModifySpritesTests(unittest.TestCase):
  def test_modify_sprites_whole_entry(self) -> None:
    output = _convert(
      "ModifySprites([{'num': 126, 'size': 4, 'offset': 18}])\n" + _railtype_define_multiple("[b'RAIL', b'ELRL']")
    )
    self.assertIn("railtypetable {", output)
    self.assertIn("    RAIL,", output)
    self.assertIn("    ELRL\n", output)
    self.assertIn("TODO", output)
    self.assertIn("entry 0: whole entry bytes 0..3", output)
    self.assertIn("parameter 126", output)
    # Dynamic labels cannot be expressed in NML; no param expression is emitted.
    self.assertNotIn("param[", output)

  def test_modify_sprites_partial_entry(self) -> None:
    output = _convert(
      "ModifySprites([{'num': 126, 'size': 2, 'offset': 20}])\n" + _railtype_define_multiple("[b'RAIL', b'ELRL']")
    )
    self.assertIn("railtypetable {", output)
    self.assertIn("TODO", output)
    self.assertIn("entry 0: partial entry bytes 2..3", output)
    self.assertIn("parameter 126", output)
    self.assertNotIn("param[", output)

  def test_modify_sprites_boundary_between_entries(self) -> None:
    output = _convert(
      "ModifySprites([{'num': 126, 'size': 6, 'offset': 20}])\n" + _railtype_define_multiple("[b'RAIL', b'ELRL']")
    )
    self.assertIn("railtypetable {", output)
    self.assertIn("TODO", output)
    self.assertIn("entry 0: partial entry bytes 2..3", output)
    self.assertIn("entry 1: whole entry bytes 0..3", output)
    self.assertIn("boundaries", output)
    self.assertNotIn("param[", output)

  def test_modify_sprites_different_parameters(self) -> None:
    output = _convert(
      "ModifySprites([{'num': 200, 'size': 4, 'offset': 18}, "
      "{'num': 125, 'size': 4, 'offset': 22}])\n" + _railtype_define_multiple("[b'RAIL', b'ELRL']")
    )
    self.assertIn("TODO", output)
    self.assertIn("parameter 200", output)
    self.assertIn("parameter 125", output)
    self.assertNotIn("param[", output)

  def test_modify_sprites_range_starting_before_table(self) -> None:
    output = _convert(
      "ModifySprites([{'num': 126, 'size': 6, 'offset': 16}])\n" + _railtype_define_multiple("[b'RAIL', b'ELRL']")
    )
    # Bytes 16..21 cover the whole first label even though the range starts
    # before the table (which starts at 0x12 = 18).
    self.assertIn("entry 0: whole entry bytes 0..3", output)
    self.assertIn("TODO", output)
    self.assertNotIn("param[", output)

  def test_modify_sprites_second_entry_whole(self) -> None:
    output = _convert(
      "ModifySprites([{'num': 126, 'size': 4, 'offset': 22}])\n" + _railtype_define_multiple("[b'RAIL', b'ELRL']")
    )
    self.assertIn("railtypetable {", output)
    self.assertIn("TODO", output)
    self.assertIn("entry 1: whole entry bytes 0..3", output)
    self.assertIn("parameter 126", output)
    self.assertNotIn("param[", output)

  def test_modify_sprites_out_of_range_keeps_static_block(self) -> None:
    output = _convert(
      "ModifySprites([{'num': 126, 'size': 4, 'offset': 100}])\n" + _railtype_define_multiple("[b'RAIL', b'ELRL']")
    )
    self.assertIn("railtypetable {", output)
    self.assertIn("    RAIL,", output)
    self.assertNotIn("// TODO", output)

  def test_modify_sprites_single_byte_overlaps_entry(self) -> None:
    output = _convert(
      "ModifySprites([{'num': 126, 'size': 1, 'offset': 18}])\n" + _railtype_define_multiple("[b'RAIL', b'ELRL']")
    )
    # A one-byte range covers only the first byte of the first label, so the
    # static block must carry an explicit TODO rather than pretend the label
    # is unchanged.
    self.assertIn("TODO", output)
    self.assertIn("partial entry bytes 0..0", output)

  def test_define_with_modify_sprites(self) -> None:
    output = _convert(
      "ModifySprites([{'num': 126, 'size': 4, 'offset': 18}])\n"
      "Define(feature=GLOBAL_VAR, id=0, props={'railtype_table': [b'RAIL', b'ELRL']})"
    )
    self.assertIn("railtypetable {", output)
    self.assertIn("TODO", output)
    self.assertNotIn("param[", output)


class BasecodeSharedMechanismRegressionTests(unittest.TestCase):
  def _basecode_multiple(self, mods: str) -> str:
    return mods + "\nDefineMultiple(feature=GLOBAL_VAR, first_id=15, count=2, props={'basecost':[0,0]})"

  def test_basecode_without_modify_sprites(self) -> None:
    output = _convert("DefineMultiple(feature=GLOBAL_VAR, first_id=15, count=2, props={'basecost':[0,0]})")
    self.assertIn("PR_BUILD_VEHICLE_TRAIN: 0;", output)
    self.assertIn("PR_BUILD_VEHICLE_WAGON: 0;", output)
    self.assertNotIn("param[", output)

  def test_basecode_with_modify_sprites(self) -> None:
    output = _convert(
      self._basecode_multiple(
        "ModifySprites([{'num': 126, 'size': 1, 'offset': 8}, {'num': 125, 'size': 1, 'offset': 9}])"
      )
    )
    self.assertIn("PR_BUILD_VEHICLE_TRAIN: param[0x7D];", output)
    self.assertIn("PR_BUILD_VEHICLE_WAGON: param[0x7C];", output)

  def test_basecode_two_byte_range_covers_both_entries(self) -> None:
    output = _convert(self._basecode_multiple("ModifySprites([{'num': 126, 'size': 2, 'offset': 8}])"))
    self.assertIn("PR_BUILD_VEHICLE_TRAIN: param[0x7D];", output)
    self.assertIn("PR_BUILD_VEHICLE_WAGON: param[0x7D];", output)

  def test_basecode_out_of_range_keeps_original(self) -> None:
    output = _convert(self._basecode_multiple("ModifySprites([{'num': 126, 'size': 1, 'offset': 7}])"))
    self.assertIn("PR_BUILD_VEHICLE_TRAIN: 0;", output)
    self.assertIn("PR_BUILD_VEHICLE_WAGON: 0;", output)

  def test_basecode_single_define_with_modify_sprites(self) -> None:
    output = _convert(
      "ModifySprites([{'num': 126, 'size': 1, 'offset': 8}])\nDefine(feature=GLOBAL_VAR, id=15, props={'basecost': 0})"
    )
    self.assertIn("PR_BUILD_VEHICLE_TRAIN: param[0x7D];", output)


if __name__ == "__main__":
  unittest.main()
