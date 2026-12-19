import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.parser import Node, parse_file

from grf2nml.generator import (
    generate_node
)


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
        source = "\n".join(
            [
                "Action1(feature=INDUSTRY_TILE, set_count=7, sprite_count=1, "
                "first_set=None)",
                "industry_tile_0_png = ImageFile('resources/industry_tile_0.png')",
                "g.add(FileSprite(industry_tile_0_png, 5, 5, 96, 47, "
                "xofs=0, yofs=0, zoom=ZOOM_NORMAL))",
                "g.add(FileSprite(industry_tile_0_png, 111, 5, 96, 47, "
                "xofs=0, yofs=0, zoom=ZOOM_NORMAL))",
                "g.add(FileSprite(industry_tile_0_png, 217, 5, 96, 47, "
                "xofs=0, yofs=0, zoom=ZOOM_NORMAL))",
                "g.add(FileSprite(industry_tile_0_png, 323, 5, 44, 31, "
                "xofs=-11, yofs=-10, zoom=ZOOM_NORMAL))",
                "g.add(FileSprite(industry_tile_0_png, 377, 5, 44, 44, "
                "xofs=-11, yofs=-23, zoom=ZOOM_NORMAL))",
                "g.add(FileSprite(industry_tile_0_png, 431, 5, 44, 41, "
                "xofs=-11, yofs=-20, zoom=ZOOM_NORMAL))",
                "g.add(FileSprite(industry_tile_0_png, 485, 5, 96, 47, "
                "xofs=-63, yofs=0, zoom=ZOOM_NORMAL))",
                "ref_143_1 = BasicSpriteLayout(feature=INDUSTRY_TILE, "
                "ref_id=143, ground={'sprite': SpriteRef(id=4061, pal=0, "
                "is_global=True, use_recolour=False, always_transparent=False, "
                "no_transparent=False)}, building={'sprite': "
                "SpriteRef(id=0, pal=0, is_global=True, use_recolour=False, "
                "always_transparent=False, no_transparent=False), "
                "'offset': (0, 0, 0), 'extent': (0, 0, 0)})",
                "ref_112_7 = ExtendedSpriteLayout(feature=INDUSTRY_TILE, "
                "ref_id=112, ground={'sprite': SpriteRef(id=4061, pal=0, "
                "is_global=True, use_recolour=False, always_transparent=False, "
                "no_transparent=False)}, buildings=["
                "{'sprite': SpriteRef(id=6, pal=0, is_global=False, "
                "use_recolour=False, always_transparent=False, "
                "no_transparent=True), 'offset': (241, 0, 241), "
                "'extent': (32, 16, 1)}, "
                "{'sprite': SpriteRef(id=0, pal=0, is_global=False, "
                "use_recolour=False, always_transparent=False, "
                "no_transparent=True), 'pixel_offset': (241, 254)}, "
                "{'sprite': SpriteRef(id=3, pal=0, is_global=False, "
                "use_recolour=True, always_transparent=False, "
                "no_transparent=False), 'offset': (254, 0, 241), "
                "'extent': (6, 16, 20)}])",
            ]
        )
        with TemporaryDirectory() as directory:
            input_path = Path(directory) / "layouts.py"
            input_path.write_text(source, encoding="utf-8")
            nodes = list(parse_file(str(input_path)))

        basic_output = generate_node(nodes[-2], nodes)
        extended_output = generate_node(nodes[-1], nodes)

        self.assertEqual(
            basic_output,
            "\n".join(
                [
                    "spritelayout ref_143_1 {",
                    "    ground {",
                    "        sprite: GROUNDSPRITE_WATER;",
                    "    }",
                    "}",
                ]
            ),
        )
        self.assertEqual(
            extended_output,
            "\n".join(
                [
                    "spritelayout ref_112_7 {",
                    "    ground {",
                    "        sprite: GROUNDSPRITE_WATER;",
                    "    }",
                    "    building {",
                    "        sprite: industry_tile_0_sprites(6);",
                    "        xoffset: -15;",
                    "        yoffset: 0;",
                    "        zoffset: 241;",
                    "        xextent: 32;",
                    "        yextent: 16;",
                    "        zextent: 1;",
                    "        always_draw: 1;",
                    "    }",
                    "    childsprite {",
                    "        sprite: industry_tile_0_sprites(0);",
                    "        xoffset: 241;",
                    "        yoffset: 254;",
                    "        always_draw: 1;",
                    "    }",
                    "    building {",
                    "        sprite: industry_tile_0_sprites(3);",
                    "        xoffset: -2;",
                    "        yoffset: 0;",
                    "        zoffset: 241;",
                    "        xextent: 6;",
                    "        yextent: 16;",
                    "        zextent: 20;",
                    "        recolour_mode: RECOLOUR_REMAP;",
                    "        palette: PALETTE_USE_DEFAULT;",
                    "    }",
                    "}",
                ]
            ),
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
        source = "\n".join(
            [
                "Action1(feature=INDUSTRY_TILE, set_count=1, sprite_count=2, "
                "first_set=None)",
                "sheet = ImageFile('industry_stage.png')",
                "g.add(FileSprite(sheet, 0, 0, 16, 16))",
                "g.add(FileSprite(sheet, 16, 0, 16, 16))",
                "layout = BasicSpriteLayout(feature=INDUSTRY_TILE, ref_id=1, "
                "ground={'sprite': SpriteRef(id=4061, pal=0, is_global=True, "
                "use_recolour=False, always_transparent=False, no_transparent=False)}, "
                "building={'sprite': SpriteRef(id=0, pal=0, is_global=False, "
                "use_recolour=False, always_transparent=False, no_transparent=False), "
                "'offset': (0, 0, 0), 'extent': (16, 16, 8)})",
            ]
        )
        with TemporaryDirectory() as directory:
            input_path = Path(directory) / "stages.py"
            input_path.write_text(source, encoding="utf-8")
            nodes = list(parse_file(str(input_path)))

        output = generate_node(nodes[-1], nodes)

        self.assertIn(
            "sprite: industry_stage_sprites("
            "0 + (construction_state == 3 ? 1 : 0));",
            output,
        )

    def test_generates_spriteset_from_action1_file_sprites(self) -> None:
        source = "\n".join(
            [
                "Action1(feature=INDUSTRY_TILE, set_count=7, sprite_count=1, "
                "first_set=None)",
                "industry_tile_0_png = ImageFile('resources/industry_tile_0.png')",
                "g.add(FileSprite(industry_tile_0_png, 5, 5, 96, 47, "
                "xofs=0, yofs=0, zoom=ZOOM_NORMAL))",
                "g.add(FileSprite(industry_tile_0_png, 111, 5, 96, 47, "
                "xofs=0, yofs=0, zoom=ZOOM_NORMAL))",
                "g.add(FileSprite(industry_tile_0_png, 217, 5, 96, 47, "
                "xofs=0, yofs=0, zoom=ZOOM_NORMAL))",
                "g.add(FileSprite(industry_tile_0_png, 323, 5, 44, 31, "
                "xofs=-11, yofs=-10, zoom=ZOOM_NORMAL))",
                "g.add(FileSprite(industry_tile_0_png, 377, 5, 44, 44, "
                "xofs=-11, yofs=-23, zoom=ZOOM_NORMAL))",
                "g.add(FileSprite(industry_tile_0_png, 431, 5, 44, 41, "
                "xofs=-11, yofs=-20, zoom=ZOOM_NORMAL))",
                "g.add(FileSprite(industry_tile_0_png, 485, 5, 96, 47, "
                "xofs=-63, yofs=0, zoom=ZOOM_NORMAL))",
            ]
        )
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
            "\n".join(
                [
                    'spriteset(industry_tile_0_sprites, '
                    '"resources/industry_tile_0.png") {',
                    "    [5,   5, 96, 47,   0,   0]",
                    "    [111, 5, 96, 47,   0,   0]",
                    "    [217, 5, 96, 47,   0,   0]",
                    "    [323, 5, 44, 31, -11, -10]",
                    "    [377, 5, 44, 44, -11, -23]",
                    "    [431, 5, 44, 41, -11, -20]",
                    "    [485, 5, 96, 47, -63,   0]",
                    "}",
                ]
            ),
        )

    def test_parses_action_a_and_external_file_sprite(self) -> None:
        source = "\n".join(
            [
                "ReplaceOldSprites(sets=[(1, 2)])",
                "action_a_3_png = ImageFile('resources/action_a_3.png')",
                "g.add(FileSprite(action_a_3_png, 5, 5, 540, 1, "
                "xofs=0, yofs=0, zoom=ZOOM_NORMAL))",
            ]
        )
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
        source = "\n".join(
            [
                "ReplaceOldSprites(sets=[(10, 1), (20, 2)])",
                "sheet = ImageFile('sprites.png')",
                "g.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_NORMAL))",
                "g.add(FileSprite(sheet, 16, 0, 16, 16, zoom=ZOOM_NORMAL))",
                "g.add(FileSprite(sheet, 32, 0, 16, 16, zoom=ZOOM_NORMAL))",
                "g.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_OUT_2X))",
                "g.add(FileSprite(sheet, 16, 0, 16, 16, zoom=ZOOM_OUT_2X))",
                "g.add(FileSprite(sheet, 32, 0, 16, 16, zoom=ZOOM_OUT_2X))",
            ]
        )
        with TemporaryDirectory() as directory:
            input_path = Path(directory) / "sprites.py"
            input_path.write_text(source, encoding="utf-8")
            nodes = list(parse_file(str(input_path)))

        output = generate_node(nodes[0], nodes)

        self.assertIn('replace old_sprites_1_0(10, "sprites.png") {', output)
        self.assertIn('replace old_sprites_1_1(20, "sprites.png") {', output)
        self.assertIn(
            'alternative_sprites(old_sprites_1_0, ZOOM_LEVEL_OUT_2X, '
            'BIT_DEPTH_8BPP, "sprites.png") {',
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
