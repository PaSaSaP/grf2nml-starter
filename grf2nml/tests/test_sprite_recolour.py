"""Regression tests for PaletteRemap-driven recolour in ReplaceOldSprites.

All cases go through the public convert() API and assert the generated NML.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert


def palette_source(changes: dict[int, int]) -> str:
  values = list(range(256))
  for index, value in changes.items():
    values[index] = value
  return "bytes(" + ",".join(str(value) for value in values) + ")"


def convert_source(source: str) -> str:
  with TemporaryDirectory() as directory:
    input_path = Path(directory) / "input.py"
    output_path = Path(directory) / "output.nml"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path))
    return output_path.read_text(encoding="utf-8")


class ReplaceOldSpritesRecolourTests(unittest.TestCase):
  def test_single_recolour_block(self) -> None:
    source = "\n".join(
      [
        "ReplaceOldSprites(sets=[(4626, 1)])",
        "g.add(PaletteRemap.from_buffer(" + palette_source({0xC6: 0x28, 0xC7: 0xF5}) + "))",
      ]
    )
    output = convert_source(source)
    self.assertIn(
      "replace(4626) {\n    recolour_sprite {\n        0xC6: 0x28;\n        0xC7: 0xF5;\n    }\n}",
      output,
    )

  def test_identity_palette_emits_no_entries(self) -> None:
    source = "\n".join(
      [
        "ReplaceOldSprites(sets=[(4626, 1)])",
        "g.add(PaletteRemap.from_buffer(" + palette_source({}) + "))",
      ]
    )
    output = convert_source(source)
    self.assertIn("replace(4626) {", output)
    self.assertIn("recolour_sprite {\n    }", output)

  def test_multiple_sets_share_palette(self) -> None:
    source = "\n".join(
      [
        "ReplaceOldSprites(sets=[(4626, 1), (4630, 1)])",
        "g.add(PaletteRemap.from_buffer(" + palette_source({0xC6: 0x28}) + "))",
      ]
    )
    output = convert_source(source)
    self.assertIn("replace(4626) {", output)
    self.assertIn("replace(4630) {", output)
    self.assertEqual(output.count("0xC6: 0x28;"), 2)

  def test_mixed_palette_and_base_sprite_slots(self) -> None:
    source = "\n".join(
      [
        "ReplaceOldSprites(sets=[(4626, 2)])",
        "g.add(PaletteRemap.from_buffer(" + palette_source({0xC6: 0x28}) + "))",
        "sheet = ImageFile('resources/sprites.png')",
        "g.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_NORMAL))",
      ]
    )
    output = convert_source(source)
    self.assertIn("replace(4626) {", output)
    self.assertIn("recolour_sprite {\n        0xC6: 0x28;\n    }", output)
    self.assertIn("[0, 0, 16, 16, 0, 0]", output)

  def test_pair_modify_sprites_with_recolour(self) -> None:
    source = "\n".join(
      [
        "ModifySprites(",
        "    [{'num': 17, 'size': 130, 'offset': 3}]",
        ")",
        "ReplaceOldSprites(sets=[(0, 1)])",
        "sheet = ImageFile('resources/action_a_2.png')",
        "g.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_NORMAL))",
        "g.add(PaletteRemap.from_buffer(" + palette_source({0xC6: 0x28}) + "))",
      ]
    )
    output = convert_source(source)
    self.assertIn(
      'replace old_sprites_4_0(param[0x11], "resources/action_a_2.png") {',
      output,
    )
    self.assertIn("recolour_sprite {\n        0xC6: 0x28;\n    }", output)
    self.assertNotIn("no generator for kind 'PaletteRemap'", output)

  def test_pair_palette_remap_zero_id_named_replace(self) -> None:
    source = "\n".join(
      [
        "ModifySprites(",
        "    [{'num': 10, 'size': 2, 'offset': 3}]",
        ")",
        "ReplaceOldSprites(sets=[(0, 1)])",
        "g.add(PaletteRemap.from_buffer(" + palette_source({0xC6: 0x28}) + "))",
      ]
    )
    output = convert_source(source)
    self.assertIn("replace old_sprites_4_0(param[0x0A]) {", output)
    self.assertIn("recolour_sprite {\n        0xC6: 0x28;\n    }", output)
    self.assertNotIn("param[0x9]", output)
    self.assertNotIn("/// TODO:", output)

  def test_standalone_zero_id_with_recolour(self) -> None:
    source = "\n".join(
      [
        "ReplaceOldSprites(sets=[(0, 1)])",
        "g.add(PaletteRemap.from_buffer(" + palette_source({0xC6: 0x28}) + "))",
      ]
    )
    output = convert_source(source)
    self.assertIn("replace(0) {", output)
    self.assertIn("recolour_sprite {\n        0xC6: 0x28;\n    }", output)
    self.assertNotIn("/// TODO:", output)

  def test_pair_multiple_sets_with_recolour(self) -> None:
    source = "\n".join(
      [
        "ModifySprites(",
        "    [{'num': 17, 'size': 130, 'offset': 3}]",
        ")",
        "ReplaceOldSprites(sets=[(0, 1), (10, 1)])",
        "sheet = ImageFile('resources/action_a_2.png')",
        "g.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_NORMAL))",
        "g.add(FileSprite(sheet, 16, 0, 16, 16, zoom=ZOOM_NORMAL))",
        "g.add(PaletteRemap.from_buffer(" + palette_source({0xC6: 0x28}) + "))",
      ]
    )
    output = convert_source(source)
    self.assertIn("replace old_sprites_", output)
    self.assertIn("(param[0x11]", output)
    self.assertIn("(10,", output)
    self.assertEqual(output.count("0xC6: 0x28;"), 2)
    self.assertNotIn("no generator for kind 'PaletteRemap'", output)

  def test_pair_without_recolour_keeps_previous_output(self) -> None:
    source = "\n".join(
      [
        "ModifySprites(",
        "    [{'num': 17, 'size': 130, 'offset': 3}]",
        ")",
        "ReplaceOldSprites(sets=[(0, 1)])",
        "sheet = ImageFile('resources/action_a_2.png')",
        "g.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_NORMAL))",
      ]
    )
    output = convert_source(source)
    self.assertIn(
      'replace old_sprites_4_0(param[0x11], "resources/action_a_2.png") {',
      output,
    )
    self.assertNotIn("recolour_sprite", output)

  def test_plain_replace_old_sprites_without_recolour(self) -> None:
    source = "\n".join(
      [
        "ReplaceOldSprites(sets=[(1, 1)])",
        "sheet = ImageFile('resources/action_a_2.png')",
        "g.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_NORMAL))",
      ]
    )
    output = convert_source(source)
    self.assertIn('replace old_sprites_1_0(1, "resources/action_a_2.png") {', output)
    self.assertNotIn("recolour_sprite", output)

  def test_plain_palette_remap_call(self) -> None:
    source = "\n".join(
      [
        "ReplaceOldSprites(sets=[(1, 1)])",
        "PaletteRemap(" + palette_source({0xC6: 0x28}) + ")",
      ]
    )
    output = convert_source(source)
    self.assertIn("replace(1) {", output)
    self.assertIn("recolour_sprite {\n        0xC6: 0x28;\n    }", output)

  def test_palette_after_base_sprite_is_consumed(self) -> None:
    source = "\n".join(
      [
        "ReplaceOldSprites(sets=[(1, 1)])",
        "sheet = ImageFile('resources/action_a_2.png')",
        "g.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_NORMAL))",
        "g.add(PaletteRemap.from_buffer(" + palette_source({0xC6: 0x28}) + "))",
      ]
    )
    output = convert_source(source)
    self.assertIn("replace(1) {", output)
    self.assertIn("recolour_sprite {\n        0xC6: 0x28;\n    }", output)
    self.assertNotIn("no generator for kind 'PaletteRemap'", output)


if __name__ == "__main__":
  unittest.main()
