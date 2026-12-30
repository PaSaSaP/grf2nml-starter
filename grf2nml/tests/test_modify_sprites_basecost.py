"""Testy regresyjne dla ModifySprites -> DefineMultiple(GLOBAL_VAR, basecost).

ModifySprites modyfikuje bajty globalnych zmiennych. Kolejność offsetów:
offset 8 -> basecost[0] (PR_BUILD_VEHICLE_TRAIN), offset 9 -> basecost[1]
(PR_BUILD_VEHICLE_WAGON), ogólnie index = offset - 8. Modyfikacja ustawia
wartość na param[0x{num - 1:02X}].

Testy przechodzą przez publiczny interfejs konwertera (convert) i
sprawdzają wygenerowane wyrażenia NML.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.converter import convert


def _convert(source: str) -> str:
  with TemporaryDirectory() as directory:
    input_path = Path(directory) / "basecost.py"
    output_path = Path(directory) / "output.nml"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path))
    return output_path.read_text(encoding="utf-8")


def _basecost_block(*mods: str) -> str:
  lines = list(mods)
  lines.append("DefineMultiple(feature=GLOBAL_VAR, first_id=15, count=2, props={'basecost':[0,0]})")
  return "\n".join(lines)


class ModifySpritesBasecostTests(unittest.TestCase):
  """Modyfikacje ModifySprites wiążą się z DefineMultiple(GLOBAL_VAR) basecost."""

  def test_example_offsets_8_9_use_param(self) -> None:
    output = _convert(
      _basecost_block(
        "ModifySprites([{'num': 126, 'size': 1, 'offset': 8}, {'num': 125, 'size': 1, 'offset': 9}])",
      )
    )
    self.assertIn("PR_BUILD_VEHICLE_TRAIN: param[0x7D];", output)
    self.assertIn("PR_BUILD_VEHICLE_WAGON: param[0x7C];", output)
    # oryginalne wartości nie mogą się pojawić
    self.assertNotIn("PR_BUILD_VEHICLE_TRAIN: 0;", output)
    self.assertNotIn("PR_BUILD_VEHICLE_WAGON: 0;", output)

  def test_single_modification(self) -> None:
    output = _convert(
      _basecost_block("ModifySprites([{'num': 126, 'size': 1, 'offset': 8}])")
    )
    self.assertIn("PR_BUILD_VEHICLE_TRAIN: param[0x7D];", output)
    self.assertIn("PR_BUILD_VEHICLE_WAGON: 0;", output)

  def test_no_modify_sprites_unchanged(self) -> None:
    output = _convert(
      "DefineMultiple(feature=GLOBAL_VAR, first_id=15, count=2, props={'basecost':[0,0]})"
    )
    self.assertIn("PR_BUILD_VEHICLE_TRAIN: 0;", output)
    self.assertIn("PR_BUILD_VEHICLE_WAGON: 0;", output)
    self.assertNotIn("param[", output)

  def test_non_matching_offset_keeps_original(self) -> None:
    output = _convert(
      _basecost_block("ModifySprites([{'num': 126, 'size': 1, 'offset': 7}])")
    )
    self.assertIn("PR_BUILD_VEHICLE_TRAIN: 0;", output)
    self.assertIn("PR_BUILD_VEHICLE_WAGON: 0;", output)

  def test_invalid_size_keeps_original(self) -> None:
    output = _convert(
      _basecost_block("ModifySprites([{'num': 126, 'size': 0, 'offset': 8}])")
    )
    self.assertIn("PR_BUILD_VEHICLE_TRAIN: 0;", output)
    self.assertIn("PR_BUILD_VEHICLE_WAGON: 0;", output)

  def test_size_two_covers_both_entries(self) -> None:
    output = _convert(
      _basecost_block("ModifySprites([{'num': 126, 'size': 2, 'offset': 8}])")
    )
    self.assertIn("PR_BUILD_VEHICLE_TRAIN: param[0x7D];", output)
    self.assertIn("PR_BUILD_VEHICLE_WAGON: param[0x7D];", output)

  def test_differing_nums(self) -> None:
    output = _convert(
      _basecost_block_with(
        "ModifySprites([{'num': 126, 'size': 1, 'offset': 8}, {'num': 200, 'size': 1, 'offset': 9}])"
      )
    )
    self.assertIn("PR_BUILD_VEHICLE_TRAIN: param[0x7D];", output)
    self.assertIn("PR_BUILD_VEHICLE_WAGON: param[0xC7];", output)

  def test_only_one_entry_modified(self) -> None:
    output = _convert(
      _basecost_block("ModifySprites([{'num': 126, 'size': 1, 'offset': 9}])")
    )
    self.assertIn("PR_BUILD_VEHICLE_TRAIN: 0;", output)
    self.assertIn("PR_BUILD_VEHICLE_WAGON: param[0x7D];", output)


def _basecost_block_with(mod_line: str) -> str:
  lines = [mod_line, "DefineMultiple(feature=GLOBAL_VAR, first_id=15, count=2, props={'basecost':[0,0]})"]
  return "\n".join(lines)


if __name__ == "__main__":
  unittest.main()