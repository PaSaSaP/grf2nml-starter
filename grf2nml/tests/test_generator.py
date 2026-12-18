import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.generator import (
    ACTION2_VARIABLE_TABLES,
    INDUSTRY_VARIABLE_ALIASES,
    VA2_VARIABLE_TABLES,
    _format_switch_expression,
    generate_define,
    generate_industry_production_callback,
    generate_node,
    generate_switch,
)
from grf2nml.parser import Node, parse_file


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

    def test_parses_symbolic_properties_and_keeps_todo_in_place(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=12, props={"
            "'land_shape_flags': LSF_CANNOT_LOWER_NW_EDGE | "
            "LSF_CANNOT_LOWER_NE_EDGE, 'unmapped_prop': 7, "
            "'substitute_type': 3})"
        )

        self.assertEqual(
            generate_define(node),
            "\n".join(
                [
                    "item(FEAT_INDUSTRYTILES, industry_tile_12, 12) {",
                    "    property {",
                    "        substitute: 3;",
                    "        land_shape_flags: "
                    "bitmask(LSF_CANNOT_LOWER_NW_EDGE, "
                    "LSF_CANNOT_LOWER_NE_EDGE);",
                    "        /// TODO: Unsupported property 'unmapped_prop': 7",
                    "    }",
                    "}",
                ]
            ),
        )

    def test_converts_numeric_land_shape_flags_to_named_constants(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=13, props={"
            "'land_shape_flags': 32 | 16 | 2 | 0x40, 'substitute_type': 2})"
        )

        output = generate_define(node)

        self.assertIn("substitute: 2;", output)
        self.assertIn(
            "land_shape_flags: bitmask(LSF_CANNOT_LOWER_NE_EDGE, "
            "LSF_ONLY_ON_FLAT_LAND, LSF_ALLOW_ON_WATER) | 0x40;",
            output,
        )
        self.assertIn("TODO: Unmapped land_shape_flags bits: 0x40", output)
        self.assertLess(output.index("substitute:"), output.index("land_shape_flags:"))

    def test_decodes_land_shape_flags_as_bitmasks(self) -> None:
        mask_names = (
            (0b000001, "LSF_CANNOT_LOWER_NW_EDGE"),
            (0b000010, "LSF_CANNOT_LOWER_NE_EDGE"),
            (0b000100, "LSF_CANNOT_LOWER_SW_EDGE"),
            (0b001000, "LSF_CANNOT_LOWER_SE_EDGE"),
            (0b010000, "LSF_ONLY_ON_FLAT_LAND"),
            (0b100000, "LSF_ALLOW_ON_WATER"),
        )
        for mask, name in mask_names:
            with self.subTest(mask=mask):
                node = make_define(
                    "Define(feature='INDUSTRY_TILE', id=13, props={"
                    f"'land_shape_flags': {mask}}})"
                )
                output = generate_define(node)
                self.assertIn(f"land_shape_flags: bitmask({name});", output)

    def test_keeps_numeric_switch_ranges_for_bitmask_variables(self) -> None:
        switch = make_node(
            "Switch(feature=INDUSTRY_TILE, ref_id=15, "
            "related_scope=False, code='land_shape_flags', "
            "ranges={4: ref_15_1, 5: ref_15_2}, "
            "default=ref_15_3)"
        )

        output = generate_switch(switch)

        self.assertIn("4: ref_15_1;", output)
        self.assertIn("5: ref_15_2;", output)
        self.assertNotIn("LSF_", output)

    def test_wraps_symbolic_industry_tile_flags_in_nml_bitmask(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=18, props={"
            "'land_shape_flags': LSF_ONLY_ON_FLAT_LAND | LSF_ALLOW_ON_WATER, "
            "'flags': INDTILE_FLAG_RANDOM_ANIMATION | INDTILE_FLAG_ACCEPT_ALL, "
            "'cb25_triggers': ANIM_TRIGGER_INDTILE_TILE_LOOP | "
            "ANIM_TRIGGER_INDTILE_RECEIVED_CARGO})"
        )

        output = generate_define(node)

        self.assertIn(
            "land_shape_flags: bitmask(LSF_ONLY_ON_FLAT_LAND, "
            "LSF_ALLOW_ON_WATER);",
            output,
        )
        self.assertIn(
            "special_flags: bitmask(INDTILE_FLAG_RANDOM_ANIMATION, "
            "INDTILE_FLAG_ACCEPT_ALL);",
            output,
        )
        self.assertIn(
            "animation_triggers: bitmask(ANIM_TRIGGER_INDTILE_TILE_LOOP, "
            "ANIM_TRIGGER_INDTILE_RECEIVED_CARGO);",
            output,
        )

    def test_wraps_symbolic_industry_spec_flags_in_nml_bitmask(self) -> None:
        node = make_define(
            "Define(feature=INDUSTRY, id=31, props={"
            "'special_flags': IND_FLAG_CUT_TREES | IND_FLAG_BUILT_ON_WATER})"
        )

        output = generate_define(node)

        self.assertIn(
            "spec_flags: bitmask(IND_FLAG_CUT_TREES, "
            "IND_FLAG_BUILT_ON_WATER);",
            output,
        )

    def test_maps_cargos_animation_and_modern_flags(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=14, props={"
            "'tile_acceptance_1': 0x0801, "
            "'tile_acceptance_2': 0x0402, "
            "'tile_acceptance_3': UNKNOWN_CARGO, "
            "'anim_info': 0x0102, "
            "'flags': 3, "
            "'cb25_triggers': 0x11, "
            "'cb_flags': 1})"
        )

        output = generate_define(node)

        self.assertIn("accepted_cargos: [[1, 8], [2, 4]];", output)
        self.assertIn(
            "TODO: Cannot decode tile_acceptance_3 as cargo acceptance",
            output,
        )
        self.assertIn(
            "animation_info: [ANIMATION_LOOPING, 3];",
            output,
        )
        self.assertIn(
            "special_flags: bitmask(INDTILE_FLAG_RANDOM_ANIMATION, "
            "INDTILE_FLAG_ACCEPT_ALL);",
            output,
        )
        self.assertIn(
            "animation_triggers: bitmask("
            "ANIM_TRIGGER_INDTILE_CONSTRUCTION_STATE, "
            "ANIM_TRIGGER_INDTILE_DISTRIBUTES_CARGO);",
            output,
        )
        self.assertIn("Legacy callback flags are handled", output)
        self.assertNotIn("callback_flags:", output)

    def test_keeps_256_frame_animation_and_warns(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=15, props={'anim_info': 511})"
        )

        output = generate_define(node)

        self.assertIn("animation_info: [ANIMATION_LOOPING, 253];", output)
        self.assertIn(
            "WARNING: animation_info frame count clamped from 256 to 253",
            output,
        )

    def test_combines_industry_cargo_matrix_into_cargo_types(self) -> None:
        node = make_define(
            "Define(feature=INDUSTRY, id=30, props={"
            "'production_cargo': 3076, "
            "'acceptance_cargo': 4294967052, "
            "'production_multipliers': (8, 4), "
            "'input_mult1': 0x01000100})"
        )

        output = generate_define(node)

        self.assertIn("produce_cargo(CARGO_0x04, 8)", output)
        self.assertIn("produce_cargo(CARGO_0x0C, 4)", output)
        self.assertIn(
            "accept_cargo(CARGO_0x0C, "
            "produce_cargo(CARGO_0x04, 1), "
            "produce_cargo(CARGO_0x0C, 1))",
            output,
        )

    def test_maps_industry_tile_modern_list_and_flags(self) -> None:
        node = make_define(
            "Define(feature='INDUSTRY_TILE', id=16, props={"
            "'tile_acceptance_list': (1, 8, 2, 4), "
            "'cb25_triggers': 3, "
            "'cb_flags': 0x50})"
        )

        output = generate_define(node)

        self.assertIn(
            "accepted_cargos: [[CARGO_0x01, 8], [CARGO_0x02, 4]];",
            output,
        )
        self.assertIn(
            "ANIM_TRIGGER_INDTILE_CONSTRUCTION_STATE",
            output,
        )
        self.assertIn("INDTILE_CBF_SLOPE_IS_SUITABLE", output)
        self.assertIn("INDTILE_CBF_AUTOSLOPE", output)

    def test_maps_industry_define_properties(self) -> None:
        node = make_define(
            "Define(feature=INDUSTRY, id=29, props={"
            "'substitute_type': 5, "
            "'production_flags': 2, "
            "'closure_message': 18482, "
            "'production_increase_message': 18485, "
            "'production_decrease_message': 18489, "
            "'fund_cost': 255, "
            "'production_cargo': 3076, "
            "'acceptance_cargo': 4294967052, "
            "'produciton_multipliers': 0, "
            "'acceptance_multipliers': 0, "
            "'minimal_distributed': 5, "
            "'random_sound': b'49DH', "
            "'conflicting_indtypes': (24, 255, 255), "
            "'mapgen_probability': 4, "
            "'ingame_probability': 3, "
            "'map_colour': 192, "
            "'special_flags': 32772, "
            "'text_id': 18477, "
            "'input_mult1': 0, "
            "'input_mult2': 0, "
            "'input_mult3': 0, "
            "'name': 56437, "
            "'prospecting_chance': 3221225471, "
            "'cb_flags': 252, "
            "'extra_cb_flags': 13, "
            "'station_text': 56438})"
        )

        output = generate_define(node)

        self.assertIn("item(FEAT_INDUSTRIES, industry_29, 29)", output)
        self.assertIn("life_type: IND_LIFE_TYPE_ORGANIC;", output)
        self.assertIn(
            "closure_msg: TTD_STR_NEWS_INDUSTRY_CLOSURE_GENERAL;",
            output,
        )
        self.assertIn(
            "prod_increase_msg: "
            "TTD_STR_NEWS_INDUSTRY_PRODUCTION_INCREASE_GENERAL;",
            output,
        )
        self.assertIn(
            "prod_decrease_msg: "
            "TTD_STR_NEWS_INDUSTRY_PRODUCTION_DECREASE_GENERAL;",
            output,
        )
        self.assertIn(
            "new_ind_msg: TTD_STR_NEWS_INDUSTRY_CONSTRUCTION;",
            output,
        )
        self.assertIn("fund_cost_multiplier: 255;", output)
        self.assertIn("cargo_types: [", output)
        self.assertIn("produce_cargo(CARGO_0x04, 0)", output)
        self.assertIn("produce_cargo(CARGO_0x0C, 0)", output)
        self.assertIn("accept_cargo(CARGO_0x0C)", output)
        self.assertIn(
            "random_sound_effects: [SOUND_ARCTIC_SNOW_1, "
            "SOUND_ARCTIC_SNOW_2, SOUND_RAINFOREST_3, SOUND_RAINFOREST_4];",
            output,
        )
        self.assertIn(
            "conflicting_ind_types: [INDUSTRYTYPE_TROPICAL_FARM];",
            output,
        )
        self.assertIn(
            "spec_flags: bitmask(IND_FLAG_BUILT_ON_WATER, "
            "IND_FLAG_RANDOM_BITS_IN_PRODUCTION_CALLBACK);",
            output,
        )
        self.assertIn("name: string(STR_INDUSTRY_29_0xDC75);", output)
        self.assertIn("prospect_chance: 0.75;", output)
        self.assertIn("nearby_station_name: string(STR_INDUSTRY_29_0xDC76);", output)
        self.assertIn("Legacy callback flags:", output)
        self.assertIn("IND_CBF_PROD_CB_256_TICKS", output)
        self.assertIn("Legacy extra callback flags:", output)
        self.assertIn("IND_CBF_EXTRA_TEXT_INDUSTRY", output)

    def test_maps_industry_layouts(self) -> None:
        node = make_define(
            "Define(feature=INDUSTRY, id=29, props={'layouts': "
            "[[IndustryLayout.OldTile(xofs=241, yofs=254, id=24), "
            "IndustryLayout.NewTile(xofs=0, yofs=0, id=175), "
            "IndustryLayout.NewTile(xofs=1, yofs=0, id=175), "
            "IndustryLayout.Clear(xofs=127, yofs=128)]]})"
        )

        output = generate_define(node)

        self.assertIn("tilelayout industry_layout_29_0 {", output)
        self.assertIn("-15, -2: 24;", output)
        self.assertIn("0, 0: industry_tile_175;", output)
        self.assertIn("127, -128: clear;", output)
        self.assertIn("layouts: [industry_layout_29_0];", output)

    def test_maps_zero_industry_production_callback(self) -> None:
        call = ast.parse(
            "IndustryProductionCallback(version=0, inputs=[0, 0, 0], "
            "outputs=[0, 0], do_again=0)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            None,
            call,
            1402,
            "IndustryProductionCallback(...)",
        )

        output = generate_industry_production_callback(node)

        self.assertIn(
            "produce(industry_production_callback_1402, [], [])",
            output,
        )
        self.assertNotIn("[]);", output)

    def test_maps_version_two_industry_production_callback(self) -> None:
        call = ast.parse(
            "IndustryProductionCallback(version=2, "
            "inputs=[(1, 3)], outputs=[(2, 4)], do_again=5)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            "industry_prod_cb",
            call,
            1403,
            "IndustryProductionCallback(...)",
        )

        output = generate_industry_production_callback(node)

        self.assertIn("produce(industry_prod_cb,", output)
        self.assertIn("CARGO_0x01: LOAD_TEMP(3);", output)
        self.assertIn("CARGO_0x02: LOAD_TEMP(4);", output)
        self.assertIn("LOAD_TEMP(5)", output)

    def test_maps_version_one_industry_production_callback_register_stubs(self) -> None:
        call = ast.parse(
            "IndustryProductionCallback(version=1, "
            "inputs=[0, 1, 2], outputs=[3, 4], do_again=5)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            "industry_prod_cb",
            call,
            1404,
            "IndustryProductionCallback(...)",
        )

        output = generate_industry_production_callback(node)

        self.assertIn(
            "CARGO_INPUT_1: LOAD_TEMP(0x0);",
            output,
        )
        self.assertIn(
            "CARGO_INPUT_2: LOAD_TEMP(0x1);",
            output,
        )
        self.assertIn(
            "CARGO_INPUT_3: LOAD_TEMP(0x2);",
            output,
        )
        self.assertIn(
            "CARGO_OUTPUT_1: LOAD_TEMP(0x3);",
            output,
        )
        self.assertIn(
            "CARGO_OUTPUT_2: LOAD_TEMP(0x4);",
            output,
        )
        self.assertIn("LOAD_TEMP(0x5)", output)
        self.assertIn("Replace CARGO_INPUT_*", output)

    def test_maps_switch_assignments_registers_and_ranges(self) -> None:
        source = (
            "Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
            "code='TEMP[0x05] = TEMP[0x02] = TEMP[0x01] = 0', "
            "ranges={0: Ref(1)}, default=Ref(1))"
        )
        call = ast.parse(source).body[0].value
        node = Node("Switch", "ref_7_1", call, 1, source)

        output = generate_switch(node)

        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, ref_7_1, "
            "[STORE_TEMP(0, 0x05), STORE_TEMP(0, 0x02), "
            "STORE_TEMP(0, 0x01)])",
            output,
        )
        self.assertIn(
            "0: ref_1_XX; // TODO: Manually find the matching switch "
            "with ref_id=1 and replace ref_1_XX.",
            output,
        )
        self.assertIn(
            "ref_1_XX; // TODO: Manually find the matching switch "
            "with ref_id=1 and replace ref_1_XX.",
            output,
        )

    def test_uses_contextual_constants_for_switch_ranges_and_comparisons(self) -> None:
        game_modes = (
            (0, "GAMEMODE_MENU"),
            (1, "GAMEMODE_GAME"),
            (2, "GAMEMODE_EDITOR"),
        )
        for value, constant in game_modes:
            with self.subTest(value=value):
                switch = make_node(
                    "Switch(feature=INDUSTRY, ref_id=4, related_scope=False, "
                    "code='game_mode', "
                    f"ranges={{{value}: ref_4_1}}, default=ref_4_2)"
                )
                output = generate_switch(switch)
                self.assertIn(f"{constant}: ref_4_1;", output)

        comparison = make_node(
            "Switch(feature=INDUSTRY, ref_id=5, related_scope=False, "
            "code='game_mode == 2', "
            "ranges={1: ref_5_1}, default=ref_5_2)"
        )
        output = generate_switch(comparison)

        self.assertIn("game_mode == GAMEMODE_EDITOR", output)

        getbits_comparison = make_node(
            "Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
            "code='getbits(game_mode, 0, 8) == 2', "
            "ranges={1: ref_8_1}, default=ref_8_2)"
        )
        output = generate_switch(getbits_comparison)

        self.assertIn("getbits(game_mode, 0, 8) == GAMEMODE_EDITOR", output)

    def test_preserves_numeric_switch_values_without_unambiguous_context(self) -> None:
        switch = make_node(
            "Switch(feature=INDUSTRY, ref_id=6, related_scope=False, "
            "code='unknown_value', "
            "ranges={2: ref_6_1}, default=ref_6_2)"
        )

        output = generate_switch(switch)

        self.assertIn("2: ref_6_1;", output)

    def test_prefers_canonical_constant_when_context_has_aliases(self) -> None:
        switch = make_node(
            "Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
            "code='climate', "
            "ranges={2: ref_7_1}, default=ref_7_2)"
        )

        output = generate_switch(switch)

        self.assertIn("CLIMATE_TROPIC: ref_7_1;", output)
        self.assertNotIn("CLIMATE_TROPICAL:", output)

    def test_keeps_multiline_switch_instructions_as_separate_expressions(self) -> None:
        source = (
            "Switch(feature=INDUSTRY, ref_id=111, related_scope=False, "
            "code='''\n"
            "    TEMP[0x100] = 56324\n"
            "    var(0x7c, param=(0), shift=3, and=0x1f)\n"
            "''', ranges={(24, 31): CB(256), 12: ref_111_2}, "
            "default=ref_113_3)"
        )
        node = make_node(source)

        output = generate_switch(node)

        self.assertIn(
            "[STORE_TEMP(56324, 0x100), getbits(LOAD_PERM(0x0), 3, 5)]",
            output,
        )
        self.assertIn("0x18 .. 0x1F: return 256;", output)
        self.assertIn("0xC: ref_111_2;", output)
        self.assertNotIn("56324 var[", output)

    def test_removes_cb_wrapper_from_switch_results(self) -> None:
        source = (
            "Switch(feature=INDUSTRY, ref_id=35, related_scope=False, "
            "code='production_level', ranges={0: CB(142)}, default=CB(0))"
        )
        node = make_node(source)

        output = generate_switch(node)

        self.assertIn("0: return 142;", output)
        self.assertIn("return 0;", output)
        self.assertNotIn("CB(", output)

    def test_expands_industry_action3_dispatcher_into_graphics_callbacks(self) -> None:
        dispatcher = make_node(
            "ref_255_2 = Switch(feature=INDUSTRY, ref_id=255, "
            "related_scope=False, code='current_callback', "
            "ranges={40: ref_241_1, 41: CB(0), 56: CB(226), 330: CB(12)}, "
            "default=ref_255_1)",
            1,
        )
        ref_target = make_node(
            "ref_241_1 = Switch(feature=INDUSTRY, ref_id=241, "
            "related_scope=False, code='1', ranges={}, default=CB(1))",
            2,
        )
        default_target = make_node(
            "ref_255_1 = Switch(feature=INDUSTRY, ref_id=255, "
            "related_scope=False, code='1', ranges={}, default=CB(0))",
            3,
        )
        action3 = make_node(
            "Action3(feature=INDUSTRY, wagon_override=False, ids=[29], "
            "maps={}, default=ref_255_2)",
            4,
        )

        output = generate_node(
            action3,
            [dispatcher, ref_target, default_target, action3],
        )

        self.assertIn(
            "item(FEAT_INDUSTRIES, industry_29, 29) {",
            output,
        )
        self.assertIn(
            "location_check: ref_241_1;",
            output,
        )
        self.assertIn(
            "random_prod_change: return 0;",
            output,
        )
        self.assertIn(
            "extra_text_fund: return 226;",
            output,
        )
        self.assertIn("colour: return 12;", output)
        self.assertIn("default: ref_255_1;", output)
        self.assertIn("expanded from Action2 dispatcher ref_255_2", output)
        self.assertIn(
            "/// This item maps callback bindings from the original Action3.",
            output,
        )
        self.assertIn(
            "/// Callback entries expanded from Action2 dispatcher ref_255_2.",
            output,
        )
        self.assertNotIn("CB(", output)
        self.assertNotIn("TODO: Action3", output)

    def test_maps_industry_tile_action3_default_graphics(self) -> None:
        switch = make_node(
            "ref_255_8 = Switch(feature=INDUSTRY_TILE, ref_id=255, "
            "related_scope=False, code='1', ranges={}, default=CB(1))",
            1,
        )
        action3 = make_node(
            "Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[175], "
            "maps={}, default=ref_255_8)",
            2,
        )

        output = generate_node(action3, [switch, action3])

        self.assertIn(
            "item(FEAT_INDUSTRYTILES, industry_tile_175, 175) {",
            output,
        )
        self.assertIn("default: ref_255_8;", output)
        self.assertNotIn("TODO", output)

    def test_expands_industry_tile_action3_callback_dispatcher(self) -> None:
        dispatcher = make_node(
            "ref_255_8 = Switch(feature=INDUSTRY_TILE, ref_id=255, "
            "related_scope=False, code='getbits(current_callback, 0, 8)', "
            "ranges={0x26: ref_240_1, 0x2B: ref_242_1}, "
            "default=ref_255_7)",
            1,
        )
        callback_target = make_node(
            "ref_240_1 = Switch(feature=INDUSTRY_TILE, ref_id=240, "
            "related_scope=False, code='1', ranges={}, default=CB(1))",
            2,
        )
        cargo_target = make_node(
            "ref_242_1 = Switch(feature=INDUSTRY_TILE, ref_id=242, "
            "related_scope=False, code='1', ranges={}, default=CB(2))",
            3,
        )
        default_target = make_node(
            "ref_255_7 = Switch(feature=INDUSTRY_TILE, ref_id=255, "
            "related_scope=False, code='1', ranges={}, default=CB(0))",
            4,
        )
        action3 = make_node(
            "Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[175], "
            "maps={}, default=ref_255_8)",
            5,
        )

        output = generate_node(
            action3,
            [
                dispatcher,
                callback_target,
                cargo_target,
                default_target,
                action3,
            ],
        )

        self.assertIn("anim_next_frame: ref_240_1;", output)
        self.assertIn("cargo_amount_accept: ref_242_1;", output)
        self.assertIn("default: ref_255_7;", output)
        self.assertNotIn("default: ref_255_8;", output)

    def test_expands_action3_callback_dispatchers_for_other_features(self) -> None:
        examples = (
            ("TRAIN", 0x01, "random_trigger"),
            ("RV", 0x01, "random_trigger"),
            ("SHIP", 0x01, "random_trigger"),
            ("AIRCRAFT", 0x01, "random_trigger"),
            ("STATION", 0x13, "availability"),
            ("CANAL", 0x147, "sprite_offset"),
            ("HOUSE", 0x17, "construction_check"),
            ("CARGO", 0x39, "profit"),
            ("AIRPORT", 0x155, "additional_text"),
            ("OBJECT", 0x157, "tile_check"),
            ("AIRPORT_TILE", 0x150, "foundations"),
            ("ROAD_STOP", 0x13, "availability"),
        )
        for feature, callback_id, callback_name in examples:
            with self.subTest(feature=feature):
                dispatcher = make_node(
                    f"ref_240_1 = Switch(feature={feature}, ref_id=240, "
                    "related_scope=False, code='current_callback', "
                    f"ranges={{{callback_id}: CB(1)}}, default=CB(0))",
                    1,
                )
                action3 = make_node(
                    f"Action3(feature={feature}, wagon_override=False, "
                    "ids=[1], maps={}, default=ref_240_1)",
                    2,
                )

                output = generate_node(action3, [dispatcher, action3])

                self.assertIn(f"{callback_name}: return 1;", output)
                self.assertIn("default: return 0;", output)

    def test_keeps_cargo_mapped_action3_features_unsupported(self) -> None:
        action3 = make_node(
            "Action3(feature=RAILTYPE, wagon_override=False, ids=[1], "
            "maps={}, default=ref_240_1)",
            1,
        )

        output = generate_node(action3, [action3])

        self.assertIn("TODO: Action3", output)

    def test_maps_switch_expression_register_division_and_loads(self) -> None:
        source = (
            "Switch(feature=INDUSTRY, ref_id=16, related_scope=False, "
            "code='TEMP[0x03] = TEMP[3] u/ 2', "
            "ranges={0: ref_7_2}, default=ref_7_2)"
        )
        call = ast.parse(source).body[0].value
        node = Node("Switch", "ref_16_2", call, 2, source)

        output = generate_switch(node)

        self.assertIn(
            "STORE_TEMP(LOAD_TEMP(0x3) / 2, 0x03)",
            output,
        )
        self.assertIn("0: ref_7_2;", output)
        self.assertIn("ref_7_2;", output)

    def test_maps_switch_var_getbits_expression(self) -> None:
        source = (
            "Switch(feature=INDUSTRY, ref_id=12, related_scope=True, "
            "code='TEMP[0x00] = TEMP[0] - "
            "var(0x7c, param=(1), shift=24, and=0xff) + TEMP[4]', "
            "ranges={}, default=Ref(1))"
        )
        call = ast.parse(source).body[0].value
        node = Node("Switch", "ref_12_1", call, 3, source)

        output = generate_switch(node)

        self.assertIn("switch(FEAT_INDUSTRIES, PARENT, ref_12_1", output)
        self.assertIn("LOAD_TEMP(0x0)", output)
        self.assertIn("getbits(LOAD_PERM(0x1), 24, 8)", output)
        self.assertIn("LOAD_TEMP(0x4)", output)
        self.assertIn("STORE_TEMP(", output)

    def test_reads_persistent_storage_register_and_bitfields(self) -> None:
        examples = (
            (
                "var(0x7C, param=(0))",
                "LOAD_PERM(0x0)",
            ),
            (
                "var(0x7C, param=(3), shift=8, and=0xFF)",
                "getbits(LOAD_PERM(0x3), 8, 8)",
            ),
            (
                "var(0x7C, param=(5), shift=8, and=0x55)",
                "(getbits(LOAD_PERM(0x5), 8, 7) & 0x55)",
            ),
            (
                "var(0x7C, param=(7), shift=24, and=0x80)",
                "(getbits(LOAD_PERM(0x7), 24, 8) & 0x80)",
            ),
            (
                "var(0x7C, param=(255), shift=0, and=0xFFFFFFFF)",
                "LOAD_PERM(0xFF)",
            ),
            (
                "var(0x7C, param=(6), shift=0, and=0)",
                "0",
            ),
        )
        for expression, expected in examples:
            with self.subTest(expression=expression):
                node = make_node(
                    "Switch(feature=INDUSTRY, ref_id=16, "
                    "related_scope=False, "
                    f"code='{expression}', ranges={{}}, default=CB(0))"
                )
                output = generate_switch(node)
                self.assertIn(expected, output)

    def test_reads_temp_storage_register_and_bitfields(self) -> None:
        examples = (
            ("var[0x7D, 0, 0xFFFFFFFF, 3]", "LOAD_TEMP(0x3)"),
            (
                "var[0x7D, 8, 0xFF, 5]",
                "getbits(LOAD_TEMP(0x5), 8, 8)",
            ),
            (
                "var(0x7D, param=(127), shift=24, and=0x80)",
                "(getbits(LOAD_TEMP(0x7F), 24, 8) & 0x80)",
            ),
        )
        for expression, expected in examples:
            with self.subTest(expression=expression):
                node = make_node(
                    "Switch(feature=INDUSTRY, ref_id=16, "
                    "related_scope=False, "
                    f"code={expression!r}, ranges={{}}, default=CB(0))"
                )
                output = generate_switch(node)
                self.assertIn(expected, output)

    def test_keeps_unsupported_temp_storage_reads_raw(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=16, related_scope=False, "
            "code='var[0x7D, 0, 0xFFFFFFFF, 128]', "
            "ranges={}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn("var[0x7D", output)
        self.assertIn("TODO: Temporary Storage access", output)

    def test_reads_grf_parameters_through_var_7f(self) -> None:
        examples = (
            ("var[0x7F, 0, 0xFF, 10]", "getbits(param[0x0A], 0, 8)"),
            ("var[0x7F, 3, 0x1, 0]", "getbits(param[0x00], 3, 1)"),
            ("var(0x7F, param=(2))", "param[0x02]"),
            (
                "var[0x7F, 8, 0x55, 3]",
                "(getbits(param[0x03], 8, 7) & 0x55)",
            ),
            (
                "var[0x7F, 31, 0x1, 255]",
                "getbits(param[0xFF], 31, 1)",
            ),
            ("var[0x7F, 0, 0, 1]", "0"),
        )
        for expression, expected in examples:
            with self.subTest(expression=expression):
                node = make_node(
                    "Switch(feature=INDUSTRY, ref_id=16, "
                    "related_scope=False, "
                    f"code={expression!r}, ranges={{}}, default=CB(0))"
                )
                output = generate_switch(node)
                self.assertIn(expected, output)

    def test_keeps_dynamic_var_7f_parameter_access_raw(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=16, related_scope=False, "
            "code='var[0x7F, 3, 0x1, TEMP[0]]', "
            "ranges={}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn("var[0x7F", output)
        self.assertIn("TODO: GRF parameter access", output)

    def test_simplifies_full_width_getbits_and_safe_bit_arithmetic(self) -> None:
        examples = (
            (
                "PSTO(getbits(LOAD_PERM(0), 0, 32), 0)",
                "STORE_PERM(LOAD_PERM(0), 0x0)",
            ),
            (
                "PSTO(((LOAD_PERM(0) & 0xFF) << 8) + "
                "(LOAD_PERM(0) & 0xFFFF00FF), 0)",
                "STORE_PERM(((LOAD_PERM(0) & 0xFF) << 8) | "
                "(LOAD_PERM(0) & 0xFFFF00FF), 0x0)",
            ),
            (
                "PSTO(((LOAD_PERM(0) & 0xFF) << 8) + "
                "(LOAD_PERM(0) & 0xFF00), 0)",
                "STORE_PERM(((LOAD_PERM(0) & 0xFF) << 8) + "
                "(LOAD_PERM(0) & 0xFF00), 0x0)",
            ),
            (
                "PSTO((getbits(LOAD_PERM(0), 8, 8) - 1) * 256 + "
                "(getbits(LOAD_PERM(0), 0, 32) & 0xFFFF00FF), 0)",
                "STORE_PERM(((getbits(LOAD_PERM(0), 8, 8) - 1) << 8) + "
                "(LOAD_PERM(0) & 0xFFFF00FF), 0x0)",
            ),
        )
        for expression, expected in examples:
            with self.subTest(expression=expression):
                node = make_node(
                    "Switch(feature=INDUSTRY, ref_id=16, "
                    "related_scope=False, "
                    f"code={expression!r}, ranges={{}}, default=CB(0))"
                )
                output = generate_switch(node)
                self.assertIn(expected, output)

    def test_keeps_unsupported_persistent_storage_reads_raw(self) -> None:
        examples = (
            "var(0x7C, shift=8, and=0xFF)",
            "var(0x7C, param=(TEMP[0]), shift=8, and=0xFF)",
            "var(0x7C, param=(256), shift=8, and=0xFF)",
            "var(0x7C, param=(-1), shift=8, and=0xFF)",
            "var(0x7C, param=(0), shift=32, and=0xFF)",
            "var(0x7C, param=(0), shift=8, and=0x100000000)",
        )
        for expression in examples:
            with self.subTest(expression=expression):
                node = make_node(
                    "Switch(feature=INDUSTRY, ref_id=16, "
                    "related_scope=False, "
                    f"code='{expression}', ranges={{}}, default=CB(0))"
                )
                output = generate_switch(node)
                self.assertIn("var[0x7C", output)
                self.assertIn("TODO: Persistent Storage access", output)

    def test_keeps_grfid_overridden_persistent_storage_reads_raw(self) -> None:
        examples = (
            "var(0x7C, param=(3), shift=8, and=0xFF)",
            "TEMP[0x100] = 0x41424344\n"
            "var(0x7C, param=(3), shift=8, and=0xFF)",
            "STORE_TEMP(0x41424344, 0x100); "
            "var(0x7C, param=(3), shift=8, and=0xFF)",
        )
        for expression in examples:
            with self.subTest(expression=expression):
                node = make_node(
                    "Switch(feature=TOWN, ref_id=16, "
                    "related_scope=False, "
                    f"code={expression!r}, ranges={{}}, default=CB(0))"
                )
                output = generate_switch(node)
                self.assertIn("var[0x7C", output)
                self.assertIn("may use a GRFID from TEMP[0x100]", output)

    def test_stores_persistent_storage_values_without_dropping_other_bits(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=16, related_scope=False, "
            "code='PSTO((var(0x7C, param=(3)) & 0xFFFF00FF) | "
            "((var(0x7C, param=(3), shift=8, and=0xFF) + 1) << 8), 3)', "
            "ranges={}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn(
            "STORE_PERM((LOAD_PERM(0x3) & 0xFFFF00FF) | "
            "((getbits(LOAD_PERM(0x3), 8, 8) + 1) << 8), 0x3)",
            output,
        )

    def test_stores_full_persistent_storage_registers_with_psto(self) -> None:
        examples = (
            ("PSTO(0x12345678, 0)", "STORE_PERM(0x12345678, 0x0)"),
            ("PSTO(42, 255)", "STORE_PERM(42, 0xFF)"),
        )
        for expression, expected in examples:
            with self.subTest(expression=expression):
                node = make_node(
                    "Switch(feature=INDUSTRY, ref_id=16, "
                    "related_scope=False, "
                    f"code='{expression}', ranges={{}}, default=CB(0))"
                )
                output = generate_switch(node)
                self.assertIn(expected, output)

    def test_modernizes_industry_variable_aliases(self) -> None:
        examples = {
            "transported_last_month_pct_1":
                "transported_last_month_pct(CARGO_OUTPUT_1)",
            "waiting_cargo_2":
                "incoming_cargo_waiting(CARGO_INPUT_2)",
            "production_rate_1":
                "production_rate(CARGO_OUTPUT_1)",
            "produced_this_month_2":
                "this_month_production(CARGO_OUTPUT_2)",
        }

        for old_name, modern_expression in examples.items():
            source = (
                "Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                f"code='{old_name}', ranges={{}}, default=Ref(1))"
            )
            call = ast.parse(source).body[0].value
            node = Node("Switch", "industry_alias_test", call, 1, source)

            output = generate_switch(node)

            self.assertIn(modern_expression, output)

    def test_maps_action2_variables_to_named_industry_variables(self) -> None:
        examples = {
            "var(0x93)": "production_level",
            "var(0x62, param=(1), shift=10, and=0x7)": "nearby_tile_terrain_type(1, 0)",
            "var(0x71, param=(1))": "transported_last_month_pct(CARGO_0x01)",
            "var(0x45, shift=24, and=0xf)": "founder_colour1",
        }

        for expression, modern_name in examples.items():
            source = (
                "Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                f"code='{expression}', ranges={{}}, default=Ref(1))"
            )
            call = ast.parse(source).body[0].value
            node = Node("Switch", "industry_var_test", call, 1, source)

            output = generate_switch(node)

            self.assertIn(modern_name, output)
            self.assertNotIn("var(0x", output)

    def test_selects_narrow_named_variable_when_switch_ranges_fit(self) -> None:
        examples = (
            ("{1: CB(1)}", "build_type"),
            ("{3: CB(1)}", "build_type"),
            ("{(0, 3): CB(1)}", "build_type"),
        )
        for ranges, expected in examples:
            with self.subTest(ranges=ranges):
                node = make_node(
                    "Switch(feature=INDUSTRY, ref_id=15, "
                    "related_scope=False, "
                    "code='var(0xb3, shift=0, and=0xff)', "
                    f"ranges={ranges}, default=CB(0))"
                )

                output = generate_switch(node)

                self.assertIn(f", {expected}) {{", output)
                self.assertNotIn("var[0xB3", output)

    def test_maps_industry_build_type_switch_from_action2_byte_var(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=15, related_scope=False, "
            "code='var(0xb3, shift=0, and=0xff)', "
            "ranges={1: ref_14_2}, default=ref_15_1)"
        )

        output = generate_switch(node)

        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, switch_feat_industries_1, build_type) {",
            output,
        )
        self.assertIn("BUILDTYPE_GAMEPLAY: ref_14_2;", output)
        self.assertIn("ref_15_1;", output)

    def test_keeps_raw_variable_when_switch_range_exceeds_named_width(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=15, related_scope=False, "
            "code='var(0xb3, shift=0, and=0xff)', "
            "ranges={4: CB(1)}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn("var[0xB3, 0, 0xFF]", output)
        self.assertIn("based on VA2 variable build_type", output)
        self.assertIn("4: return 1;", output)
        self.assertNotIn("BUILDTYPE_", output)

    def test_does_not_use_switch_ranges_for_transformed_variable_expressions(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=15, related_scope=False, "
            "code='var(0xb3, shift=0, and=0xff) + 1', "
            "ranges={1: CB(1)}, default=CB(0))"
        )

        output = generate_switch(node)

        self.assertIn("var[0xB3, 0, 0xFF]", output)
        self.assertNotIn(", build_type)", output)

    def test_narrow_named_variables_respect_switch_domain(self) -> None:
        checked = set()
        for feature, variables in ACTION2_VARIABLE_TABLES.items():
            for entry in variables.values():
                size = int(entry.get("size", 32))
                start = int(entry.get("start", 0))
                key = (feature, entry.get("var"), start, size)
                if (
                    size >= 8
                    or key in checked
                    or entry.get("param_function")
                    or entry.get("replaced_by")
                    or entry.get("value_function")
                ):
                    continue
                checked.add(key)
                maximum = (1 << size) - 1
                node = make_node(
                    f"Switch(feature={feature}, ref_id=1, "
                    "related_scope=False, "
                    f"code='var(0x{int(entry['var']):X}, "
                    f"shift={start}, and=0xff)', "
                    f"ranges={{{maximum}: CB(1)}}, default=CB(0))"
                )

                output = generate_switch(node)

                self.assertNotIn(
                    f"var[0x{int(entry['var']):X}",
                    output,
                    f"{feature} var 0x{int(entry['var']):X} "
                    f"shift {start} ({size} bits)",
                )

    def test_maps_va2_variables_using_exact_bitfields(self) -> None:
        examples = (
            ("var(0x10)", "FEAT_INDUSTRYTILES", "extra_callback_info1"),
            (
                "var(0x10, and=0xFF)",
                "FEAT_INDUSTRYTILES",
                "getbits(extra_callback_info1, 0, 8)",
            ),
            (
                "var(0x10, shift=8, and=0xFF)",
                "FEAT_INDUSTRYTILES",
                "getbits(extra_callback_info1, 8, 8)",
            ),
            (
                "var(0x0C, and=0xFF)",
                "FEAT_INDUSTRYTILES",
                "getbits(current_callback, 0, 8)",
            ),
            (
                "var(0x10, and=0xF)",
                "FEAT_INDUSTRYTILES",
                "getbits(extra_callback_info1, 0, 4)",
            ),
            (
                "var(0x5F, shift=8, and=0xFF)",
                "FEAT_TRAINS",
                "getbits(random_bits, 0, 8)",
            ),
            (
                "var(0x40, shift=24, and=0xF)",
                "FEAT_STATIONS",
                "getbits(tile_type, 0, 4)",
            ),
            (
                "var(0x45, shift=24, and=0xFF)",
                "FEAT_INDUSTRIES",
                "var[0x45, 24, 0xFF] /* based on VA2 variable founder_colour1 */",
            ),
            (
                "var(0x10, and=0xA)",
                "FEAT_INDUSTRYTILES",
                "(getbits(extra_callback_info1, 0, 4) & 0xA)",
            ),
            (
                "var(0x9C, shift=0, and=0x1)",
                "FEAT_INDUSTRIES",
                "var[0x9C, 0, 0x1] /* based on VA2 variable transported_last_month_pct_1; NML variable transported_last_month_pct */",
            ),
        )

        for expression, feature, expected in examples:
            with self.subTest(expression=expression):
                formatted, todo = _format_switch_expression(
                    expression, feature
                )
                self.assertEqual(formatted, expected)
                self.assertIsNone(todo)

    def test_rewrites_bare_va2_variables_and_preserves_surrounding_operations(self) -> None:
        examples = (
            (
                "extra_callback_info1_byte",
                "FEAT_INDUSTRYTILES",
                "getbits(extra_callback_info1, 0, 8)",
            ),
            (
                "extra_callback_info1_byte_2",
                "FEAT_INDUSTRYTILES",
                "getbits(extra_callback_info1, 8, 8)",
            ),
            (
                "extra_callback_info1_byte & 0xF",
                "FEAT_INDUSTRYTILES",
                "getbits(extra_callback_info1, 0, 8) & 0xF",
            ),
            (
                '"extra_callback_info1_byte"',
                "FEAT_INDUSTRYTILES",
                '"extra_callback_info1_byte"',
            ),
        )

        for expression, feature, expected in examples:
            with self.subTest(expression=expression):
                formatted, todo = _format_switch_expression(expression, feature)
                self.assertEqual(formatted, expected)
                self.assertIsNone(todo)

    def test_generates_nml_for_bare_va2_variable_names(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY_TILE, ref_id=5, related_scope=False, "
            "code='extra_callback_info1_byte & 0xF', ranges={}, default=Ref(1))"
        )

        output = generate_switch(node)

        self.assertIn(
            "getbits(extra_callback_info1, 0, 8) & 0xF",
            output,
        )
        self.assertNotIn("extra_callback_info1_byte", output)

    def test_va2_scalar_variables_map_through_action2_ranges(self) -> None:
        for feature, variables in VA2_VARIABLE_TABLES.items():
            for name, entry in variables.items():
                with self.subTest(feature=feature, name=name):
                    if entry.get("param_function"):
                        continue

                    formatted, todo = _format_switch_expression(
                        name, feature
                    )

                    self.assertIsNone(todo)
                    if feature == "FEAT_INDUSTRIES" and name in INDUSTRY_VARIABLE_ALIASES:
                        self.assertEqual(formatted, INDUSTRY_VARIABLE_ALIASES[name])
                        continue

                    source_start = int(entry["start"])
                    source_end = source_start + int(entry["size"])
                    source_transform = (
                        entry.get("value_function"),
                        entry.get("value_function_args"),
                        entry.get("param_function"),
                        entry.get("param_function_args"),
                    )
                    candidates = []
                    for target_name, target in ACTION2_VARIABLE_TABLES.get(
                        feature, {}
                    ).items():
                        if target.get("var") != entry.get("var"):
                            continue
                        target_start = int(target.get("start", 0))
                        target_end = target_start + int(target.get("size", 32))
                        if not (
                            target_start <= source_start
                            and source_end <= target_end
                        ):
                            continue
                        if target.get("param_function") or target.get("replaced_by"):
                            continue
                        target_transform = (
                            target.get("value_function"),
                            target.get("value_function_args"),
                            target.get("param_function"),
                            target.get("param_function_args"),
                        )
                        exact = (target_start, target_end) == (
                            source_start,
                            source_end,
                        )
                        if exact and target_transform == source_transform:
                            candidates.append((target_name, target, target_start, target_end))
                        elif source_transform == (None, None, None, None) and target_transform == (
                            None,
                            None,
                            None,
                            None,
                        ):
                            candidates.append((target_name, target, target_start, target_end))

                    if not candidates:
                        self.assertTrue(
                            formatted.startswith("var["),
                            f"{name} has no safe Action2 equivalent: {formatted!r}",
                        )
                        self.assertIn(f"based on VA2 variable {name}", formatted)
                        continue

                    target_name, _, target_start, target_end = min(
                        candidates,
                        key=lambda candidate: (
                            candidate[3] - candidate[2],
                            candidate[2] != source_start,
                            candidate[0],
                        ),
                    )
                    expected = (
                        target_name
                        if (target_start, target_end) == (source_start, source_end)
                        else (
                            f"getbits({target_name}, "
                            f"{source_start - target_start}, "
                            f"{source_end - source_start})"
                        )
                    )
                    self.assertEqual(formatted, expected)

    def test_normalizes_va2_feature_names_before_variable_mapping(self) -> None:
        node = make_node(
            "Switch(feature=TRAIN, ref_id=4, related_scope=False, "
            "code='var(0x5F, shift=8, and=0xFF)', ranges={}, default=Ref(1))"
        )

        output = generate_switch(node)

        self.assertIn("switch(FEAT_TRAINS,", output)
        self.assertIn("random_bits", output)

    def test_decodes_action2_variable_parameters(self) -> None:
        examples = (
            (
                "nearby_tile_animation_frame(240)",
                "FEAT_INDUSTRYTILES",
                "nearby_tile_animation_frame(0, -1)",
            ),
            (
                "nearby_tile_animation_frame(240)",
                "FEAT_INDUSTRIES",
                "nearby_tile_animation_frame(0, 15)",
            ),
            (
                "var(0x61, param=(240))",
                "FEAT_INDUSTRYTILES",
                "nearby_tile_animation_frame(0, -1)",
            ),
            (
                "var(0x63, param=(240))",
                "FEAT_INDUSTRIES",
                "nearby_tile_animation_frame(0, 15)",
            ),
            (
                "other_veh_x_offset(0xF0)",
                "FEAT_TRAINS",
                "other_veh_x_offset(-16)",
            ),
            (
                "var(0x62, param=(240), shift=8)",
                "FEAT_TRAINS",
                "other_veh_x_offset(-16)",
            ),
            (
                "nearest_house_matching_criterion(0x81)",
                "FEAT_HOUSES",
                "nearest_house_matching_criterion(1, SEARCH_HOUSE_BY_GRFID)",
            ),
            (
                "platform_count(0x40)",
                "FEAT_STATIONS",
                "platform_count(PLATFORM_SAME_STATION)",
            ),
            (
                "tile_is_railtype(0x4C524C45)",
                "FEAT_TRAINS",
                "tile_is_railtype(ELRL)",
            ),
            (
                "var(0x63, param=(0x4C524C45), shift=3, and=0x1)",
                "FEAT_TRAINS",
                "tile_is_railtype(ELRL)",
            ),
            (
                "cargo_accepted_nearby_ever(1)",
                "FEAT_HOUSES",
                "cargo_accepted_nearby_ever(CARGO_0x01)",
            ),
            (
                "cargo_accepted_nearby_ever(1, -1, 2)",
                "FEAT_HOUSES",
                "cargo_accepted_nearby_ever(CARGO_0x01, -1, 2)",
            ),
            (
                "var(0x64, param=(1))",
                "FEAT_HOUSES",
                "cargo_accepted_nearby_ever(CARGO_0x01)",
            ),
            (
                "var(0x67, param=(1), shift=16, and=0xFF)",
                "FEAT_INDUSTRIES",
                "var[0x67, 16, 0xFF, 1] /* based on NML variable industry_count */",
            ),
        )

        for expression, feature, expected in examples:
            with self.subTest(expression=expression, feature=feature):
                formatted, todo = _format_switch_expression(expression, feature)
                self.assertEqual(formatted, expected)
                self.assertIsNone(todo)

    def test_action2_parameter_function_categories(self) -> None:
        examples = (
            (
                "nearby_tile_animation_frame(240)",
                "FEAT_INDUSTRYTILES",
                "nearby_tile_animation_frame(0, -1)",
            ),
            (
                "nearby_tile_animation_frame(240)",
                "FEAT_INDUSTRIES",
                "nearby_tile_animation_frame(0, 15)",
            ),
            (
                "other_veh_x_offset(0xF0)",
                "FEAT_TRAINS",
                "other_veh_x_offset(-16)",
            ),
            (
                "nearest_house_matching_criterion(0x81)",
                "FEAT_HOUSES",
                "nearest_house_matching_criterion(1, SEARCH_HOUSE_BY_GRFID)",
            ),
            (
                "platform_count(0x40)",
                "FEAT_STATIONS",
                "platform_count(PLATFORM_SAME_STATION)",
            ),
            (
                "tile_is_railtype(0x4C524C45)",
                "FEAT_TRAINS",
                "tile_is_railtype(ELRL)",
            ),
            (
                "has_badge(0x4C42414C)",
                "FEAT_INDUSTRYTILES",
                "has_badge(LABL)",
            ),
            (
                "production_rate(1)",
                "FEAT_INDUSTRIES",
                "production_rate(CARGO_0x01)",
            ),
            (
                "cargo_accepted_nearby_ever(1)",
                "FEAT_HOUSES",
                "cargo_accepted_nearby_ever(CARGO_0x01)",
            ),
            (
                "industry_layout_count(1, 2)",
                "FEAT_INDUSTRIES",
                "industry_layout_count(1, 2)",
            ),
        )

        for expression, feature, expected in examples:
            with self.subTest(expression=expression, feature=feature):
                formatted, todo = _format_switch_expression(expression, feature)
                self.assertEqual(formatted, expected)
                self.assertIsNone(todo)

    def test_uses_direct_nml_var_syntax_for_unnamed_variables(self) -> None:
        examples = {
            "var(0x02)": "current_month",
            "var(0x02, shift=8, and=0x1F)": "current_day_of_month",
            "var(0x7C, param=(1), shift=24, and=0xFF)":
                "getbits(LOAD_PERM(0x1), 24, 8)",
        }

        for expression, expected in examples.items():
            source = (
                "Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
                f"code='{expression}', ranges={{}}, default=Ref(1))"
            )
            call = ast.parse(source).body[0].value
            node = Node("Switch", "direct_var_test", call, 1, source)

            output = generate_switch(node)

            self.assertIn(expected, output)

    def test_maps_cmpu_and_decompiler_pseudo_operators(self) -> None:
        examples = {
            "cmpu(incoming_cargo_waiting(\"FISH\"), var[0x7C, 0, 0xFFFF, 4])":
                "(incoming_cargo_waiting(\"FISH\") < getbits(LOAD_PERM(0x4), 0, 16))",
            "minu(4, 5)": "min(4, 5)",
            "maxs(4, 5)": "max(4, 5)",
            "divu(10, 3)": "(10 / 3)",
            "modu(10, 3)": "(10 % 3)",
            "rotu(0x1234, 4)": "((0x1234 >> 4) | (0x1234 << (32 - (4))))",
            "hasbit(TEMP[0], 3)": "hasbit(LOAD_TEMP(0x0), 3)",
            "nhasbit(TEMP[0], 3)": "!hasbit(LOAD_TEMP(0x0), 3)",
        }

        for expression, expected in examples.items():
            source = (
                "Switch(feature=INDUSTRY, ref_id=112, related_scope=False, "
                f"code='{expression}', ranges={{}}, default=Ref(1))"
            )
            call = ast.parse(source).body[0].value
            node = Node("Switch", "pseudo_operator_test", call, 1, source)

            output = generate_switch(node)

            self.assertIn(expected, output)
            self.assertNotIn("cmpu(", output)
            if expression.startswith("minu") or expression.startswith("maxs"):
                self.assertNotIn("minu(", output)
                self.assertNotIn("maxs(", output)

    def test_optimizes_cmpu_used_results(self) -> None:
        cases = [
            ("{0: ref_less}", "less", "a < b", "1: ref_less;", "ref_other;"),
            ("{1: ref_equal}", "equal", "a == b", "1: ref_equal;", "ref_other;"),
            ("{2: ref_greater}", "greater", "a > b", "1: ref_greater;", "ref_other;"),
            ("{0: ref_less_equal, 1: ref_less_equal}", "le", "a <= b", "1: ref_less_equal;", "ref_other;"),
            ("{1: ref_greater_equal, 2: ref_greater_equal}", "ge", "a >= b", "1: ref_greater_equal;", "ref_other;"),
        ]

        for ranges_text, label, expression, optimized_range, default_text in cases:
            source = (
                "Switch(feature=INDUSTRY, ref_id=112, related_scope=False, "
                f"code='cmpu(a, b)', ranges={ranges_text}, default=ref_other)"
            )
            call = ast.parse(source).body[0].value
            node = Node("Switch", f"cmpu_{label}", call, 1, source)

            output = generate_switch(node)

            self.assertIn(expression, output)
            self.assertIn(optimized_range, output)
            self.assertIn(default_text, output)
            self.assertNotIn("? 0 :", output)

    def test_keeps_ternary_for_0_and_2_or_all_results(self) -> None:
        for ranges_text in (
            "{0: ref_less, 1: ref_equal, 2: ref_greater}",
        ):
            source = (
                "Switch(feature=INDUSTRY, ref_id=112, related_scope=False, "
                f"code='cmpu(a, b)', ranges={ranges_text}, default=ref_other)"
            )
            call = ast.parse(source).body[0].value
            node = Node("Switch", "cmpu_ternary", call, 1, source)

            output = generate_switch(node)

            self.assertIn("? 0 :", output)
            self.assertIn("? 1 :", output)
            self.assertIn("0: ", output)

    def test_uses_extended_contextual_constants_for_known_variables(self) -> None:
        cases = (
            ("INDUSTRY", "terrain_type", 4, "TILETYPE_SNOW"),
            ("INDUSTRY", "nearby_tile_terrain_type(1, 0)", 2, "TILETYPE_RAIN_FOREST"),
            ("INDUSTRY", "nearby_tile_class(0, 1)", 8, "TILE_CLASS_INDUSTRY"),
            ("INDUSTRY", "nearby_tile_water_class(1, 1)", 3, "WATER_CLASS_RIVER"),
            ("INDUSTRY", "nearby_tile_slope(0, 0)", 0, "SLOPE_FLAT"),
            ("OBJECT", "tile_slope", 12, "SLOPE_NE"),
            ("TRAIN", "company_type", 1, "PLAYERTYPE_AI"),
            ("INDUSTRY", "founder_type", 0, "PLAYERTYPE_HUMAN"),
            ("INDUSTRY", "colour", 4, "COLOUR_RED"),
            ("TRAIN", "company_colour1", 15, "COLOUR_WHITE"),
            ("TRAIN", "company_colour2", 8, "COLOUR_BLUE"),
            ("INDUSTRY", "founder_colour1", 6, "COLOUR_GREEN"),
            ("INDUSTRY", "founder_colour2", 3, "COLOUR_YELLOW"),
            ("ROAD_STOP", "stop_type", 1, "RST_TYPE_TRUCK"),
            ("ROAD_STOP", "nearby_tile_stop_type(0, 1)", 0, "RST_TYPE_BUS"),
            ("RAILTYPE", "level_crossing_status", 0, "LEVEL_CROSSING_OPEN"),
            ("RAILTYPE", "level_crossing_status", 1, "LEVEL_CROSSING_CLOSED"),
            ("AIRPORT_TILE", "town_radius_group", 4, "TOWNZONE_CENTRE"),
            ("INDUSTRY", "getbits(nearby_tile_terrain_type(1, 0), 0, 3)", 1, "TILETYPE_DESERT"),
            ("INDUSTRY", "var[0xB3, 0, 0xFF]", 1, "BUILDTYPE_GAMEPLAY"),
            ("INDUSTRY", "var(0x62, param=(1), shift=10, and=0x7)", 4, "TILETYPE_SNOW"),
            ("INDUSTRY", "TEMP[0x100] = 5\\nbuild_type", 2, "BUILDTYPE_GENERATION"),
        )
        for feature, code, value, expected in cases:
            with self.subTest(feature=feature, code=code, value=value):
                node = make_node(
                    f"Switch(feature={feature}, ref_id=10, related_scope=False, "
                    f"code='{code}', ranges={{{value}: ref_ok}}, default=ref_no)"
                )
                output = generate_switch(node)
                self.assertIn(f"{expected}: ref_ok;", output)

    def test_uses_extended_contextual_constants_in_comparisons(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=11, related_scope=False, "
            "code='nearby_tile_terrain_type(1, 0) == 4', "
            "ranges={1: ref_snow}, default=ref_other)"
        )
        output = generate_switch(node)
        self.assertIn("nearby_tile_terrain_type(1, 0) == TILETYPE_SNOW", output)

    def test_keeps_station_tile_type_switch_ranges_numeric(self) -> None:
        node = make_node(
            "Switch(feature=STATION, ref_id=12, related_scope=False, "
            "code='tile_type', ranges={1: ref_layout_1, 2: ref_layout_2}, "
            "default=ref_default)"
        )
        output = generate_switch(node)
        self.assertIn("1: ref_layout_1;", output)
        self.assertIn("2: ref_layout_2;", output)
        self.assertNotIn("TILETYPE_", output)

    def test_maps_extra_callback_info_from_action3_callbacks(self) -> None:
        source = "\n".join(
            [
                "ref_loc_child = Switch(feature=INDUSTRY, ref_id=20, "
                "related_scope=False, code='extra_callback_info2', "
                "ranges={0: CB(42), 1: ref_rand, 2: ref_fund, 3: ref_prosp}, "
                "default=CB(0))",
                "ref_loc = Switch(feature=INDUSTRY, ref_id=21, "
                "related_scope=False, code='build_type', "
                "ranges={1: ref_loc_child}, default=CB(0))",
                "ref_cb = Switch(feature=INDUSTRY, ref_id=22, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: ref_loc}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[1], default=ref_cb)",
                "ref_snd = Switch(feature=TRAIN, ref_id=30, "
                "related_scope=False, code='getbits(extra_callback_info1, 0, 8)', "
                "ranges={1: CB(5), 2: CB(42)}, default=CB(0))",
                "ref_snd_cb = Switch(feature=TRAIN, ref_id=31, "
                "related_scope=False, code='current_callback', "
                "ranges={0x33: ref_snd}, default=CB(0))",
                "Action3(feature=TRAIN, ids=[2], default=ref_snd_cb)",
                "ref_shared = Switch(feature=INDUSTRY, ref_id=40, "
                "related_scope=False, code='extra_callback_info2', "
                "ranges={0: ref_a}, default=ref_b)",
                "ref_shared_cb = Switch(feature=INDUSTRY, ref_id=41, "
                "related_scope=False, code='current_callback', "
                "ranges={0x28: ref_shared, 0x2F: ref_shared}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[3], default=ref_shared_cb)",
            ]
        )
        with TemporaryDirectory() as directory:
            input_path = Path(directory) / "callbacks.py"
            input_path.write_text(source, encoding="utf-8")
            nodes = list(parse_file(str(input_path)))

        loc_output = generate_node(nodes[0], nodes)
        self.assertIn("IND_CREATION_GENERATION: return 42;", loc_output)
        self.assertIn("IND_CREATION_RANDOM: ref_rand;", loc_output)
        self.assertIn("IND_CREATION_FUND: ref_fund;", loc_output)
        self.assertIn("IND_CREATION_PROSPECT: ref_prosp;", loc_output)

        snd_output = generate_node(nodes[4], nodes)
        self.assertIn("SOUND_EVENT_START: return 5;", snd_output)
        self.assertIn("SOUND_EVENT_TUNNEL: return 42;", snd_output)

        shared_output = generate_node(nodes[7], nodes)
        self.assertIn("0: ref_a;", shared_output)
        self.assertNotIn("IND_CREATION_", shared_output)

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

    def test_rewrites_industry_var_64_to_count_or_distance(self) -> None:
        count_masked = make_node(
            "ref_111_5 = Switch(feature=INDUSTRY, ref_id=111, "
            "related_scope=False, code='var[0x64, 0, 0xFFFF, 157]', "
            "ranges={0xFFFF: ref_96_4}, default=ref_111_4)"
        )
        output = generate_switch(count_masked)
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, ref_111_5, industry_count(29)) {",
            output,
        )
        self.assertIn("0: ref_96_4;", output)
        self.assertIn("ref_111_4;", output)
        self.assertIn("NOTE: Converted var[0x64] == 0xFFFF", output)

        count_full = make_node(
            "ref_111_6 = Switch(feature=INDUSTRY, ref_id=111, "
            "related_scope=False, code='var(0x64, param=(157))', "
            "ranges={0xFFFFFFFF: ref_96_4}, default=ref_111_4)"
        )
        output = generate_switch(count_full)
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, ref_111_6, industry_count(29)) {",
            output,
        )
        self.assertIn("0: ref_96_4;", output)

        count_default_ttd = make_node(
            "ref_111_7 = Switch(feature=INDUSTRY, ref_id=111, "
            "related_scope=False, code='var[0x64, 0, 0xFFFF, 24]', "
            "ranges={0xFFFF: ref_none}, default=ref_exists)"
        )
        output = generate_switch(count_default_ttd)
        self.assertIn("industry_count(24, 0)", output)
        self.assertIn("0: ref_none;", output)

        distance_masked = make_node(
            "ref_112_1 = Switch(feature=INDUSTRY, ref_id=112, "
            "related_scope=False, code='var[0x64, 0, 0xFFFF, 157]', "
            "ranges={(0, 10): ref_near, 0xFFFF: ref_none}, default=ref_far)"
        )
        output = generate_switch(distance_masked)
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, ref_112_1, industry_distance(29)) {",
            output,
        )
        self.assertIn("0 .. 0xA: ref_near;", output)
        self.assertIn("0xFFFF: ref_none;", output)
        self.assertNotIn("industry_count", output)

        distance_full_default = make_node(
            "ref_112_2 = Switch(feature=INDUSTRY, ref_id=112, "
            "related_scope=False, code='var(0x64, param=(24))', "
            "ranges={(0, 10): ref_near, 0xFFFFFFFF: ref_none}, default=ref_far)"
        )
        output = generate_switch(distance_full_default)
        self.assertIn("industry_distance(24, 0)", output)
        self.assertIn("0xFFFF: ref_none;", output)

        multiline = make_node(
            "ref_112_3 = Switch(feature=INDUSTRY, ref_id=112, "
            "related_scope=False, code='TEMP[0x100] = 1\\nvar[0x64, 0, 0xFFFF, 157]', "
            "ranges={0xFFFF: ref_none}, default=ref_exists)"
        )
        output = generate_switch(multiline)
        self.assertIn("[STORE_TEMP(1, 0x100), industry_count(29)]", output)
        self.assertIn("0: ref_none;", output)

    def test_scales_raw_transported_last_month_pct_ranges_to_percent(self) -> None:
        cases = (
            ("transported_last_month_pct_1", "transported_last_month_pct(CARGO_OUTPUT_1)"),
            ("transported_last_month_pct_2", "transported_last_month_pct(CARGO_OUTPUT_2)"),
            ("var(0x9C)", "transported_last_month_pct(CARGO_OUTPUT_1)"),
            ("var(0x9D)", "transported_last_month_pct(CARGO_OUTPUT_2)"),
            ("var(0x71, param=(1))", "transported_last_month_pct(CARGO_0x01)"),
            (
                "transported_last_month_pct(CARGO_OUTPUT_1)",
                "transported_last_month_pct(CARGO_OUTPUT_1)",
            ),
        )
        for code, expected_expr in cases:
            with self.subTest(code=code):
                node = make_node(
                    "ref_113_3 = Switch(feature=INDUSTRY, ref_id=113, "
                    f"related_scope=False, code='{code}', "
                    "ranges={(0, 0x7F): ref_96_3, (0xA0, 0xFF): ref_97_3}, "
                    "default=ref_113_2)"
                )
                output = generate_switch(node)
                self.assertIn(expected_expr, output)
                self.assertIn("0 .. 50: ref_96_3;", output)
                self.assertIn("63 .. 100: ref_97_3;", output)
                self.assertNotIn("0x7F", output)
                self.assertNotIn("0xA0", output)
                self.assertNotIn("Overlapping percentage ranges", output)

        already_pct = make_node(
            "ref_113_4 = Switch(feature=INDUSTRY, ref_id=113, "
            "related_scope=False, code='transported_last_month_pct(CARGO_OUTPUT_1)', "
            "ranges={(0, 50): ref_low, (63, 100): ref_high}, default=ref_mid)"
        )
        output = generate_switch(already_pct)
        self.assertIn("0 .. 0x32: ref_low;", output)
        self.assertIn("0x3F .. 0x64: ref_high;", output)

        overlapping = make_node(
            "ref_113_5 = Switch(feature=INDUSTRY, ref_id=113, "
            "related_scope=False, code='transported_last_month_pct_1', "
            "ranges={(0, 0x7F): ref_low, (0x80, 0xFF): ref_high}, default=ref_mid)"
        )
        output = generate_switch(overlapping)
        self.assertIn("0 .. 50: ref_low;", output)
        self.assertIn("50 .. 100: ref_high;", output)
        self.assertIn("Overlapping percentage ranges", output)

    def test_omits_item_id_on_subsequent_blocks_for_same_item(self) -> None:
        from grf2nml.main import convert

        source = "\n".join(
            [
                "Define(feature=INDUSTRY, id=29, props={'substitute_type': 5})",
                "ref_255_1 = Switch(feature=INDUSTRY, ref_id=255, "
                "related_scope=False, code='1', ranges={}, default=CB(0))",
                "Action3(feature=INDUSTRY, wagon_override=False, ids=[29], "
                "maps={}, default=ref_255_1)",
                "Define(feature=INDUSTRY_TILE, id=29, props={'substitute_type': 1})",
                "Define(feature=INDUSTRY_TILE, id=29, props={'anim_speed': 2})",
                "ref_255_2 = Switch(feature=INDUSTRY_TILE, ref_id=255, "
                "related_scope=False, code='1', ranges={}, default=CB(0))",
                "Action3(feature=INDUSTRY_TILE, wagon_override=False, ids=[29, 29], "
                "maps={}, default=ref_255_2)",
            ]
        )
        with TemporaryDirectory() as directory:
            input_path = Path(directory) / "items.py"
            output_path = Path(directory) / "items.nml"
            input_path.write_text(source, encoding="utf-8")
            convert(str(input_path), str(output_path))
            output = output_path.read_text(encoding="utf-8")

        self.assertEqual(
            output.count("item(FEAT_INDUSTRIES, industry_29, 29) {"), 1
        )
        self.assertEqual(
            output.count("item(FEAT_INDUSTRIES, industry_29) {"), 1
        )
        self.assertEqual(
            output.count("item(FEAT_INDUSTRYTILES, industry_tile_29, 29) {"), 1
        )
        self.assertEqual(
            output.count("item(FEAT_INDUSTRYTILES, industry_tile_29) {"), 3
        )

        # Also verify standalone generate_node(node, all_nodes) without declared_items
        with TemporaryDirectory() as directory:
            input_path = Path(directory) / "standalone.py"
            input_path.write_text(source, encoding="utf-8")
            nodes = list(parse_file(str(input_path)))
        ind_def_out = generate_node(nodes[0], nodes)
        ind_a3_out = generate_node(nodes[2], nodes)
        self.assertIn("item(FEAT_INDUSTRIES, industry_29, 29) {", ind_def_out)
        self.assertIn("item(FEAT_INDUSTRIES, industry_29) {", ind_a3_out)
        self.assertNotIn("item(FEAT_INDUSTRIES, industry_29, 29) {", ind_a3_out)

    def test_formats_extra_callback_info1_getbits_without_false_constants(self) -> None:
        node = make_node(
            "Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
            "code='var(0x10, shift=0, and=0x3)', "
            "ranges={0: CB(42), 1: ref_7_1}, default=ref_7_2)"
        )
        output = generate_switch(node)
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, switch_feat_industries_1, "
            "getbits(extra_callback_info1, 0, 2)) {",
            output,
        )
        self.assertIn("0: return 42;", output)
        self.assertIn("1: ref_7_1;", output)
        self.assertNotIn("SOUND_EVENT_", output)
        self.assertNotIn("IND_CREATION_", output)


if __name__ == "__main__":
    unittest.main()
