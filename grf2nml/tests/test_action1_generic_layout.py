import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert


def _convert(source: str) -> str:
  with TemporaryDirectory() as directory:
    input_path = Path(directory) / "input.py"
    output_path = Path(directory) / "output.nml"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path))
    return output_path.read_text(encoding="utf-8")


def _action1_source(
  set_count: int,
  sprite_count: int,
  first_set,
  sprites: list[tuple[int, int, int, int, int, int]],
  layouts: list[str],
) -> str:
  lines = [
    f"Action1(feature=TRAIN, set_count={set_count}, sprite_count={sprite_count}, first_set={first_set})",
    "",
    "train_0_png = ImageFile('resources/train_0.png')",
  ]
  for x, y, width, height, xofs, yofs in sprites:
    lines.append(
      f"g.add(FileSprite(train_0_png, {x}, {y}, {width}, {height}, xofs={xofs}, yofs={yofs}, zoom=ZOOM_NORMAL))"
    )
  lines.append("")
  lines.extend(layouts)
  return "\n".join(lines)


def _layout(name: str, ref_id: int, ent1, ent2) -> str:
  return f"{name} = GenericSpriteLayout(feature=TRAIN, ref_id={ref_id}, ent1={ent1}, ent2={ent2})"


class TestAction1GenericSpriteLayout(unittest.TestCase):
  def test_splits_vehicle_sets_and_resolves_layouts(self) -> None:
    source = _action1_source(
      2,
      4,
      None,
      [
        (5, 5, 1, 1, 0, 0),
        (16, 5, 1, 1, 0, 0),
        (27, 5, 19, 8, -2, -6),
        (56, 5, 1, 1, 0, 0),
        (67, 5, 1, 1, 0, 0),
        (78, 5, 1, 1, 0, 0),
        (89, 5, 1, 1, 0, 0),
        (100, 5, 1, 1, 0, 0),
      ],
      [
        _layout("ref_236_1", 236, "(0,)", "(0,)"),
        _layout("ref_235_1", 235, "(1,)", "(1,)"),
      ],
    )

    output = _convert(source)

    self.assertIn(
      'spriteset(train_0_0_sprites, "resources/train_0.png") {\n'
      "    [5,   5, 1, 1,  0,  0]\n"
      "    [16,  5, 1, 1,  0,  0]\n"
      "    [27,  5, 19, 8, -2, -6]\n"
      "    [56,  5, 1, 1,  0,  0]\n"
      "}",
      output,
    )
    self.assertIn(
      'spriteset(train_0_1_sprites, "resources/train_0.png") {\n'
      "    [67,  5, 1, 1,  0,  0]\n"
      "    [78,  5, 1, 1,  0,  0]\n"
      "    [89,  5, 1, 1,  0,  0]\n"
      "    [100, 5, 1, 1,  0,  0]\n"
      "}",
      output,
    )
    self.assertIn(
      "spritegroup ref_236_1 {\n  loaded: train_0_0_sprites;\n  loading: train_0_0_sprites;\n}",
      output,
    )
    self.assertIn(
      "spritegroup ref_235_1 {\n  loaded: train_0_1_sprites;\n  loading: train_0_1_sprites;\n}",
      output,
    )
    self.assertNotIn("// TODO", output)

  def test_uses_first_set_and_different_ent1_ent2(self) -> None:
    source = _action1_source(
      2,
      2,
      5,
      [
        (0, 0, 8, 8, 0, 0),
        (10, 0, 8, 8, 0, 0),
        (20, 0, 8, 8, 0, 0),
        (30, 0, 8, 8, 0, 0),
      ],
      [_layout("ref_first", 100, "(5,)", "(6,)")],
    )

    output = _convert(source)

    self.assertIn("spriteset(train_0_5_sprites", output)
    self.assertIn("spriteset(train_0_6_sprites", output)
    self.assertIn(
      "spritegroup ref_first {\n  loaded: train_0_5_sprites;\n  loading: train_0_6_sprites;\n}",
      output,
    )
    self.assertNotIn("// TODO", output)

  def test_multiple_set_ids_per_ent1_and_ent2(self) -> None:
    source = _action1_source(
      3,
      2,
      None,
      [
        (0, 0, 8, 8, 0, 0),
        (10, 0, 8, 8, 0, 0),
        (20, 0, 8, 8, 0, 0),
        (30, 0, 8, 8, 0, 0),
        (40, 0, 8, 8, 0, 0),
        (50, 0, 8, 8, 0, 0),
      ],
      [_layout("ref_multi", 101, "(0, 2)", "(1,)")],
    )

    output = _convert(source)

    self.assertIn(
      "spritegroup ref_multi {\n  loaded: [train_0_0_sprites, train_0_2_sprites];\n  loading: train_0_1_sprites;\n}",
      output,
    )
    self.assertNotIn("// TODO", output)

  def test_single_set_action1_keeps_previous_spriteset_name(self) -> None:
    source = _action1_source(
      1,
      2,
      None,
      [
        (0, 0, 8, 8, 0, 0),
        (10, 0, 8, 8, 0, 0),
      ],
      [_layout("ref_single", 7, "(0,)", "(0,)")],
    )

    output = _convert(source)

    self.assertIn(
      'spriteset(train_0_sprites, "resources/train_0.png") {\n    [0,  0, 8, 8, 0, 0]\n    [10, 0, 8, 8, 0, 0]\n}',
      output,
    )
    self.assertIn(
      "spritegroup ref_single {\n  loaded: train_0_sprites;\n  loading: train_0_sprites;\n}",
      output,
    )
    self.assertNotIn("// TODO", output)

  def test_multiple_action1_blocks_keep_their_sprites_associated(self) -> None:
    source = """Action1(feature=TRAIN, set_count=1, sprite_count=2, first_set=None)

a_png = ImageFile('resources/a.png')
g.add(FileSprite(a_png, 0, 0, 8, 8, xofs=0, yofs=0, zoom=ZOOM_NORMAL))
g.add(FileSprite(a_png, 10, 0, 8, 8, xofs=0, yofs=0, zoom=ZOOM_NORMAL))

Action1(feature=TRAIN, set_count=2, sprite_count=2, first_set=20)

b_png = ImageFile('resources/b.png')
g.add(FileSprite(b_png, 0, 0, 8, 8, xofs=0, yofs=0, zoom=ZOOM_NORMAL))
g.add(FileSprite(b_png, 10, 0, 8, 8, xofs=0, yofs=0, zoom=ZOOM_NORMAL))
g.add(FileSprite(b_png, 20, 0, 8, 8, xofs=0, yofs=0, zoom=ZOOM_NORMAL))
g.add(FileSprite(b_png, 30, 0, 8, 8, xofs=0, yofs=0, zoom=ZOOM_NORMAL))

ref_a = GenericSpriteLayout(feature=TRAIN, ref_id=104, ent1=(0,), ent2=(0,))
ref_b = GenericSpriteLayout(feature=TRAIN, ref_id=105, ent1=(20,), ent2=(21,))
"""
    output = _convert(source)

    self.assertIn('spriteset(a_sprites, "resources/a.png")', output)
    self.assertIn("spriteset(b_20_sprites", output)
    self.assertIn("spriteset(b_21_sprites", output)
    self.assertIn(
      "spritegroup ref_a {\n  loaded: a_sprites;\n  loading: a_sprites;\n}",
      output,
    )
    self.assertIn(
      "spritegroup ref_b {\n  loaded: b_20_sprites;\n  loading: b_21_sprites;\n}",
      output,
    )
    self.assertNotIn("// TODO", output)

  def test_incomplete_vehicle_action1_emits_todo(self) -> None:
    source = _action1_source(
      2,
      2,
      None,
      [
        (0, 0, 8, 8, 0, 0),
        (10, 0, 8, 8, 0, 0),
        (20, 0, 8, 8, 0, 0),
      ],
      [_layout("ref_incomplete", 102, "(0,)", "(1,)")],
    )

    output = _convert(source)

    self.assertIn("TODO", output)
    self.assertNotIn("spriteset(", output)
    self.assertNotIn("spritegroup ref_incomplete", output)

  def test_invalid_action1_counts_emit_todo(self) -> None:
    for set_count, sprite_count in ((0, 2), (2, 0)):
      with self.subTest(set_count=set_count, sprite_count=sprite_count):
        source = _action1_source(
          set_count,
          sprite_count,
          None,
          [
            (0, 0, 8, 8, 0, 0),
            (10, 0, 8, 8, 0, 0),
          ],
          [_layout("ref_invalid", 103, "(0,)", "(0,)")],
        )
        output = _convert(source)
        self.assertIn("TODO", output)
        self.assertNotIn("spriteset(", output)


if __name__ == "__main__":
  unittest.main()
