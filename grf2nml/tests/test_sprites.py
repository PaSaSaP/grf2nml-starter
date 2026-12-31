import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.converter import convert
from grf2nml.parser import Node, parse_file

from grf2nml.generator import generate_node


def make_define(source: str) -> Node:
  call = ast.parse(source).body[0].value
  return Node("Define", None, call, 1, source)


def make_node(source: str, line: int = 1) -> Node:
  statement = ast.parse(source).body[0]
  if isinstance(statement, ast.Assign):
    name = statement.targets[0].id
    call = statement.value
  else:
    name = None
    call = statement.value
  return Node(call.func.id, name, call, line, source)


class GenerateIndustryTileDefineTests(unittest.TestCase):
  def test_generates_basic_and_extended_sprite_layouts(self) -> None:
    source = "Action1(feature=INDUSTRY_TILE, set_count=7, sprite_count=1, first_set=None)\nindustry_tile_0_png = ImageFile('resources/industry_tile_0.png')\ng.add(FileSprite(industry_tile_0_png, 5, 5, 96, 47, xofs=0, yofs=0, zoom=ZOOM_NORMAL))\ng.add(FileSprite(industry_tile_0_png, 111, 5, 96, 47, xofs=0, yofs=0, zoom=ZOOM_NORMAL))\ng.add(FileSprite(industry_tile_0_png, 217, 5, 96, 47, xofs=0, yofs=0, zoom=ZOOM_NORMAL))\ng.add(FileSprite(industry_tile_0_png, 323, 5, 44, 31, xofs=-11, yofs=-10, zoom=ZOOM_NORMAL))\ng.add(FileSprite(industry_tile_0_png, 377, 5, 44, 44, xofs=-11, yofs=-23, zoom=ZOOM_NORMAL))\ng.add(FileSprite(industry_tile_0_png, 431, 5, 44, 41, xofs=-11, yofs=-20, zoom=ZOOM_NORMAL))\ng.add(FileSprite(industry_tile_0_png, 485, 5, 96, 47, xofs=-63, yofs=0, zoom=ZOOM_NORMAL))\nref_143_1 = BasicSpriteLayout(feature=INDUSTRY_TILE, ref_id=143, ground={'sprite': SpriteRef(id=4061, pal=0, is_global=True, use_recolour=False, always_transparent=False, no_transparent=False)}, building={'sprite': SpriteRef(id=0, pal=0, is_global=True, use_recolour=False, always_transparent=False, no_transparent=False), 'offset': (0, 0, 0), 'extent': (0, 0, 0)})\nref_112_7 = ExtendedSpriteLayout(feature=INDUSTRY_TILE, ref_id=112, ground={'sprite': SpriteRef(id=4061, pal=0, is_global=True, use_recolour=False, always_transparent=False, no_transparent=False)}, buildings=[{'sprite': SpriteRef(id=6, pal=0, is_global=False, use_recolour=False, always_transparent=False, no_transparent=True), 'offset': (241, 0, 241), 'extent': (32, 16, 1)}, {'sprite': SpriteRef(id=0, pal=0, is_global=False, use_recolour=False, always_transparent=False, no_transparent=True), 'pixel_offset': (241, 254)}, {'sprite': SpriteRef(id=3, pal=0, is_global=False, use_recolour=True, always_transparent=False, no_transparent=False), 'offset': (254, 0, 241), 'extent': (6, 16, 20)}])"
    with TemporaryDirectory() as directory:
      input_path = Path(directory) / "layouts.py"
      input_path.write_text(source, encoding="utf-8")
      nodes = list(parse_file(str(input_path)))

    basic_output = generate_node(nodes[-2], nodes)
    extended_output = generate_node(nodes[-1], nodes)

    self.assertEqual(
      basic_output,
      "spritelayout ref_143_1 {\n    ground {\n        sprite: GROUNDSPRITE_WATER;\n    }\n}",
    )
    self.assertEqual(
      extended_output,
      "spritelayout ref_112_7 {\n    ground {\n        sprite: GROUNDSPRITE_WATER;\n    }\n    building {\n        sprite: industry_tile_0_sprites(6);\n        xoffset: -15;\n        yoffset: 0;\n        zoffset: 241;\n        xextent: 32;\n        yextent: 16;\n        zextent: 1;\n        always_draw: 1;\n    }\n    childsprite {\n        sprite: industry_tile_0_sprites(0);\n        xoffset: 241;\n        yoffset: 254;\n        always_draw: 1;\n    }\n    building {\n        sprite: industry_tile_0_sprites(3);\n        xoffset: -2;\n        yoffset: 0;\n        zoffset: 241;\n        xextent: 6;\n        yextent: 16;\n        zextent: 20;\n        recolour_mode: RECOLOUR_REMAP;\n        palette: PALETTE_USE_DEFAULT;\n    }\n}",
    )

  def test_preserves_named_palette_constants_in_sprite_refs(self) -> None:
    node = make_node(
      "layout = BasicSpriteLayout(feature=INDUSTRY_TILE, ref_id=12, "
      "ground={'sprite': SpriteRef(id=4061, pal=0, is_global=True, "
      "use_recolour=False, always_transparent=False, no_transparent=False)}, "
      "building={'sprite': SpriteRef(id=123, pal=PALETTE_CC_RED, "
      "is_global=True, use_recolour=True, always_transparent=False, "
      "no_transparent=False), 'offset': (1, 2, 3), "
      "'extent': (4, 5, 6)})"
    )

    output = generate_node(node, [node])

    self.assertIn("palette: PALETTE_CC_RED;", output)

  def test_does_not_emit_unresolved_custom_sprite_ids_as_base_sprites(self) -> None:
    node = make_node(
      "layout = BasicSpriteLayout(feature=INDUSTRY_TILE, ref_id=12, "
      "ground={'sprite': SpriteRef(id=99, pal=0, is_global=False, "
      "use_recolour=False, always_transparent=False, no_transparent=False)}, "
      "building=None)"
    )

    output = generate_node(node, [node])

    self.assertIn("TODO: Cannot resolve non-global SpriteRef id 99", output)
    self.assertNotIn("sprite: 99;", output)
    self.assertNotIn("spritelayout layout {", output)

  def test_selects_construction_sprite_within_an_action1_set(self) -> None:
    source = "Action1(feature=INDUSTRY_TILE, set_count=1, sprite_count=2, first_set=None)\nsheet = ImageFile('industry_stage.png')\ng.add(FileSprite(sheet, 0, 0, 16, 16))\ng.add(FileSprite(sheet, 16, 0, 16, 16))\nlayout = BasicSpriteLayout(feature=INDUSTRY_TILE, ref_id=1, ground={'sprite': SpriteRef(id=4061, pal=0, is_global=True, use_recolour=False, always_transparent=False, no_transparent=False)}, building={'sprite': SpriteRef(id=0, pal=0, is_global=False, use_recolour=False, always_transparent=False, no_transparent=False), 'offset': (0, 0, 0), 'extent': (16, 16, 8)})"
    with TemporaryDirectory() as directory:
      input_path = Path(directory) / "stages.py"
      input_path.write_text(source, encoding="utf-8")
      nodes = list(parse_file(str(input_path)))

    output = generate_node(nodes[-1], nodes)

    self.assertIn(
      "sprite: industry_stage_sprites(0 + (construction_state == 3 ? 1 : 0));",
      output,
    )

  def test_generates_spriteset_from_action1_file_sprites(self) -> None:
    source = "Action1(feature=INDUSTRY_TILE, set_count=7, sprite_count=1, first_set=None)\nindustry_tile_0_png = ImageFile('resources/industry_tile_0.png')\ng.add(FileSprite(industry_tile_0_png, 5, 5, 96, 47, xofs=0, yofs=0, zoom=ZOOM_NORMAL))\ng.add(FileSprite(industry_tile_0_png, 111, 5, 96, 47, xofs=0, yofs=0, zoom=ZOOM_NORMAL))\ng.add(FileSprite(industry_tile_0_png, 217, 5, 96, 47, xofs=0, yofs=0, zoom=ZOOM_NORMAL))\ng.add(FileSprite(industry_tile_0_png, 323, 5, 44, 31, xofs=-11, yofs=-10, zoom=ZOOM_NORMAL))\ng.add(FileSprite(industry_tile_0_png, 377, 5, 44, 44, xofs=-11, yofs=-23, zoom=ZOOM_NORMAL))\ng.add(FileSprite(industry_tile_0_png, 431, 5, 44, 41, xofs=-11, yofs=-20, zoom=ZOOM_NORMAL))\ng.add(FileSprite(industry_tile_0_png, 485, 5, 96, 47, xofs=-63, yofs=0, zoom=ZOOM_NORMAL))"
    with TemporaryDirectory() as directory:
      input_path = Path(directory) / "sprites.py"
      input_path.write_text(source, encoding="utf-8")
      nodes = list(parse_file(str(input_path)))

    chunks = []
    for node in nodes:
      chunk = generate_node(node, nodes)
      if chunk:
        chunks.append(chunk)
    output = "\n".join(chunks)

    self.assertEqual(
      output,
      'spriteset(industry_tile_0_sprites, "resources/industry_tile_0.png") {\n    [5,   5, 96, 47,   0,   0]\n    [111, 5, 96, 47,   0,   0]\n    [217, 5, 96, 47,   0,   0]\n    [323, 5, 44, 31, -11, -10]\n    [377, 5, 44, 44, -11, -23]\n    [431, 5, 44, 41, -11, -20]\n    [485, 5, 96, 47, -63,   0]\n}',
    )

  def test_parses_action_a_and_external_file_sprite(self) -> None:
    source = "ReplaceOldSprites(sets=[(1, 2)])\naction_a_3_png = ImageFile('resources/action_a_3.png')\ng.add(FileSprite(action_a_3_png, 5, 5, 540, 1, xofs=0, yofs=0, zoom=ZOOM_NORMAL))"
    with TemporaryDirectory() as directory:
      input_path = Path(directory) / "sprites.py"
      input_path.write_text(source, encoding="utf-8")
      nodes = list(parse_file(str(input_path)))

    self.assertEqual(
      [node.kind for node in nodes],
      ["ReplaceOldSprites", "ImageFile", "FileSprite"],
    )
    output = generate_node(nodes[0], nodes)

    self.assertIn('replace old_sprites_1_0(1, "resources/action_a_3.png") {', output)
    self.assertIn("[5, 5, 540, 1, 0, 0]", output)
    self.assertIn("Action A declares 2 sprites", output)
    self.assertIn("missing replacements were omitted", output)
    self.assertNotIn("    []", output)
    self.assertEqual(generate_node(nodes[1], nodes), "")
    self.assertEqual(generate_node(nodes[2], nodes), "")

  def test_maps_action_a_ranges_and_named_zoom_levels(self) -> None:
    source = "ReplaceOldSprites(sets=[(10, 1), (20, 2)])\nsheet = ImageFile('sprites.png')\ng.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_NORMAL))\ng.add(FileSprite(sheet, 16, 0, 16, 16, zoom=ZOOM_NORMAL))\ng.add(FileSprite(sheet, 32, 0, 16, 16, zoom=ZOOM_NORMAL))\ng.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_OUT_2X))\ng.add(FileSprite(sheet, 16, 0, 16, 16, zoom=ZOOM_OUT_2X))\ng.add(FileSprite(sheet, 32, 0, 16, 16, zoom=ZOOM_OUT_2X))"
    with TemporaryDirectory() as directory:
      input_path = Path(directory) / "sprites.py"
      input_path.write_text(source, encoding="utf-8")
      nodes = list(parse_file(str(input_path)))

    output = generate_node(nodes[0], nodes)

    self.assertIn('replace old_sprites_1_0(10, "sprites.png") {', output)
    self.assertIn('replace old_sprites_1_1(20, "sprites.png") {', output)
    self.assertIn(
      'alternative_sprites(old_sprites_1_0, ZOOM_LEVEL_OUT_2X, BIT_DEPTH_8BPP, "sprites.png") {',
      output,
    )
    self.assertNotIn("TODO", output)
    self.assertNotIn("ZOOM_NORMAL", output)

  def test_maps_normal_ground_sprite_constant(self) -> None:
    node = make_node(
      "ref_175_1 = BasicSpriteLayout(feature=INDUSTRY_TILE, ref_id=175, "
      "ground={'sprite': SpriteRef(id=3981, pal=0, is_global=True, "
      "use_recolour=False, always_transparent=False, no_transparent=False)}, "
      "building=None)"
    )
    output = generate_node(node, [node])
    self.assertIn("sprite: GROUNDSPRITE_NORMAL;", output)
    self.assertNotIn("sprite: 3981;", output)


class ModifySpritesReplaceOldSpritesTests(unittest.TestCase):
  """Obsługa ModifySprites + ReplaceOldSprites dla offset == 3."""

  def _convert(self, source: str) -> str:
    with TemporaryDirectory() as directory:
      input_path = Path(directory) / "sprites.py"
      output_path = Path(directory) / "output.nml"
      input_path.write_text(source, encoding="utf-8")
      convert(str(input_path), str(output_path))
      return output_path.read_text(encoding="utf-8")

  def test_offset_3_replaces_first_param_of_first_set(self) -> None:
    """offset==3 zastępuje pierwszy parametr pierwszego zestawu param[0x11]."""
    source = "ModifySprites(\n    [{'num': 17, 'size': 130, 'offset': 3}]\n)\nReplaceOldSprites(sets=[(1, 1)])\nsheet = ImageFile('resources/action_a_2.png')\ng.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_NORMAL))"
    output = self._convert(source)
    self.assertIn(
      'replace old_sprites_4_0(param[0x11], "resources/action_a_2.png") {',
      output,
    )
    self.assertIn("[0, 0, 16, 16, 0, 0]", output)

  def test_offset_3_preserves_remaining_parameters(self) -> None:
    """Pozostałe parametry i zawartość ReplaceOldSprites pozostają bez zmian."""
    source = "ModifySprites(\n    [{'num': 17, 'size': 130, 'offset': 3}]\n)\nReplaceOldSprites(sets=[(1, 3), (10, 2)])\nsheet = ImageFile('resources/action_a_2.png')\ng.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_NORMAL))\ng.add(FileSprite(sheet, 16, 0, 16, 16, zoom=ZOOM_NORMAL))\ng.add(FileSprite(sheet, 32, 0, 16, 16, zoom=ZOOM_NORMAL))\ng.add(FileSprite(sheet, 48, 0, 16, 16, zoom=ZOOM_NORMAL))\ng.add(FileSprite(sheet, 64, 0, 16, 16, zoom=ZOOM_NORMAL))"
    output = self._convert(source)
    self.assertIn(
      'replace old_sprites_4_0(param[0x11], "resources/action_a_2.png") {',
      output,
    )
    self.assertIn('replace old_sprites_4_1(10, "resources/action_a_2.png") {', output)

  def test_offset_not_3_generates_todo(self) -> None:
    """offset != 3 generuje TODO."""
    source = "ModifySprites(\n    [{'num': 17, 'size': 130, 'offset': 5}]\n)\nReplaceOldSprites(sets=[(1, 1)])\nsheet = ImageFile('resources/action_a_2.png')\ng.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_NORMAL))"
    output = self._convert(source)
    self.assertIn("TODO", output)
    self.assertIn("ModifySprites", output)

  def test_modify_sprites_switch_without_replace_old_sprites_maps_first_range(self) -> None:
    """ModifySprites przed Switch mapuje gałąź nawet bez ReplaceOldSprites."""
    source = "ModifySprites(\n    [{'num': 17, 'size': 2, 'offset': 11}]\n)\nSwitch(feature=INDUSTRY, ref_id=1, related_scope=False, code='1', ranges={0: 1}, default=1)"
    output = self._convert(source)
    self.assertNotIn("// TODO", output)
    self.assertIn("0: param[0x11];", output)
    self.assertIn("return 1;", output)

  def test_modify_sprites_before_action3_generates_todo(self) -> None:
    """ModifySprites przed niepopartym Action3 bez ReplaceOldSprites generuje TODO."""
    source = "ModifySprites(\n    [{'num': 17, 'size': 130, 'offset': 3}]\n)\nAction3(feature=INDUSTRY_TILE, ref_id=1, code='a', ranges={0: 1}, default=1)"
    output = self._convert(source)
    self.assertIn("// TODO", output)
    self.assertIn("ModifySprites", output)

  def test_unexpected_data_structure_generates_todo(self) -> None:
    """Nieoczekiwana struktura danych ModifySprites generuje TODO."""
    source = "ModifySprites(not_a_list)\nReplaceOldSprites(sets=[(1, 1)])\nsheet = ImageFile('resources/action_a_2.png')\ng.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_NORMAL))"
    output = self._convert(source)
    self.assertIn("TODO", output)
    self.assertIn("ModifySprites", output)

  def test_plain_replace_old_sprites_without_modify_sprites(self) -> None:
    """Zwykły ReplaceOldSprites bez ModifySprites działa jak dotychczas."""
    source = "ReplaceOldSprites(sets=[(1, 1)])\nsheet = ImageFile('resources/action_a_2.png')\ng.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_NORMAL))"
    output = self._convert(source)
    self.assertIn('replace old_sprites_1_0(1, "resources/action_a_2.png") {', output)
    self.assertNotIn("param[0x10]", output)

  def test_modify_sprites_offset_3_replaces_zero_first_param(self) -> None:
    """Regresja: ModifySprites offset=3 zastępuje (0, 18) na (param[0x11], 18)."""
    source = "ModifySprites(\n    [{'num': 17, 'size': 130, 'offset': 3}]\n)\nReplaceOldSprites(sets=[(0, 18)])\naction_a_2_png = ImageFile('resources/action_a_2.png')\ng.add(FileSprite(action_a_2_png, 5, 5, 24, 17, xofs=-11, yofs=-5, zoom=ZOOM_NORMAL))"
    output = self._convert(source)
    self.assertIn(
      'replace old_sprites_4_0(param[0x11], "resources/action_a_2.png") {',
      output,
    )
    self.assertNotIn("Invalid Action A sprite set", output)
    self.assertIn("[5, 5, 24, 17, -11, -5]", output)
