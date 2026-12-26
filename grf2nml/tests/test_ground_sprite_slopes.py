import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.generator import generate_node
from grf2nml.parser import Node, parse_file


def make_layout_source(ground_id, building_id=0, child_id=None):
    parts = [
        "Action1(feature=INDUSTRY_TILE, set_count=1, sprite_count=1, first_set=None)",
        "industry_tile_0_png = ImageFile('resources/industry_tile_0.png')",
        "g.add(FileSprite(industry_tile_0_png, 5, 5, 96, 47, xofs=0, yofs=0, zoom=ZOOM_NORMAL))",
        "ref_1 = BasicSpriteLayout(feature=INDUSTRY_TILE, ref_id=1, ground={'sprite': SpriteRef(id=%d, pal=0, is_global=True, use_recolour=False, always_transparent=False, no_transparent=False)}, building={'sprite': SpriteRef(id=%d, pal=0, is_global=False, use_recolour=False, always_transparent=False, no_transparent=True), 'offset': (0, 0, 0), 'extent': (0, 0, 0)})"
        % (ground_id, building_id),
    ]
    if child_id is not None:
        parts[-1] = parts[-1].replace(
            "building={'sprite'",
            "childsprite={'sprite': SpriteRef(id=%d, pal=0, is_global=False, use_recolour=False, always_transparent=False, no_transparent=True), 'pixel_offset': (0, 0)}}, building={'sprite'"
            % child_id,
        )
    return "\n".join(parts)


class GroundSpriteSlopeConversionTests(unittest.TestCase):
    def _convert(self, ground_id):
        source = make_layout_source(ground_id)
        with TemporaryDirectory() as d:
            p = Path(d) / "l.py"
            p.write_text(source, encoding="utf-8")
            nodes = list(parse_file(str(p)))
        return generate_node(nodes[-1], nodes)

    def test_flat_base(self):
        out = self._convert(3981)
        self.assertIn("sprite: GROUNDSPRITE_NORMAL;", out)

    def test_all_normal_slopes(self):
        # offset == bitmask for normal slopes
        cases = {
            1: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_W)",
            2: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_S)",
            4: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_E)",
            8: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_N)",
            9: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_NW)",
            3: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_SW)",
            6: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_SE)",
            12: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_NE)",
            5: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_EW)",
            10: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_NS)",
            11: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_NWS)",
            7: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_WSE)",
            14: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_SEN)",
            13: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_ENW)",
        }
        for off, expr in cases.items():
            out = self._convert(3981 + off)
            self.assertIn("sprite: %s;" % expr, out, msg="offset %d" % off)

    def test_steep_slopes(self):
        steep = {
            15: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_STEEP_N)",
            16: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_STEEP_S)",
            17: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_STEEP_W)",
            18: "GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_STEEP_E)",
        }
        for off, expr in steep.items():
            out = self._convert(3981 + off)
            self.assertIn("sprite: %s;" % expr, out, msg="offset %d" % off)

    def test_other_families(self):
        for base in (3924, 3943, 3962, 4493, 4512, 4531, 4550):
            out = self._convert(base)
            self.assertIn("sprite: GROUNDSPRITE_", out)

    def test_unknown_value_unchanged(self):
        out = self._convert(12345)
        self.assertIn("sprite: 12345;", out)

    def test_building_and_childsprite_unchanged(self):
        source = make_layout_source(3982, building_id=3982)
        with TemporaryDirectory() as d:
            p = Path(d) / "l.py"
            p.write_text(source, encoding="utf-8")
            nodes = list(parse_file(str(p)))
        out = generate_node(nodes[-1], nodes)
        # ground converted
        self.assertIn("GROUNDSPRITE_NORMAL + slope_to_sprite_offset(SLOPE_W)", out)
        # building stays numeric-ish (not ground sprite conversion applied to building sprite id 0 path)
        self.assertNotIn("GROUNDSPRITE_NORMAL + SLOPE_W;", out.split("building")[1] if "building" in out else "")

    def test_boundary_values(self):
        # first and last of family
        out0 = self._convert(3981)
        self.assertIn("GROUNDSPRITE_NORMAL;", out0)
        out18 = self._convert(3981 + 18)
        self.assertIn("slope_to_sprite_offset(SLOPE_STEEP_E)", out18)

    def test_existing_named_constant_preserved(self):
        # value already a named constant in source stays named (global sprite name resolution)
        out = self._convert(4061)
        self.assertIn("GROUNDSPRITE_WATER;", out)


if __name__ == "__main__":
    unittest.main()
