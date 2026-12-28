import ast
import tempfile
import unittest
from pathlib import Path

from grf2nml.parser import Node, parse_file
from grf2nml.converter import convert
from grf2nml.generator.action79 import (
    build_label_sprite_map,
    build_sprite_index,
    format_condition,
    generate_if_action,
    generate_label_action,
    next_sprite_after,
    sorted_sprite_numbers,
    sprite_n_positions_after,
    CONDITION_GREATER_THAN,
    OPENTTD_VERSION_VAR,
)
from grf2nml.generator.core import generate_node


def make_node(
    source: str,
    kind: str,
    sprite_number: int | None = None,
    name: str | None = None,
    line: int = 1,
) -> Node:
    statement = ast.parse(source).body[0]
    call = statement.value
    return Node(kind, name, call, line, source, sprite_number=sprite_number)


def make_if(
    sprite_number: int,
    variable: int = 161,
    varsize: int = 4,
    condition: int = 5,
    value: int = 0,
    skip: int = 1,
    is_static: object = None,
) -> Node:
    kwargs = f"is_static={is_static}" if is_static is not None else ""
    suffix = f", {kwargs}" if kwargs else ""
    return make_node(
        f"If(variable={variable}, varsize={varsize}, condition={condition}, "
        f"value={value}, skip={skip}{suffix})",
        "If",
        sprite_number=sprite_number,
    )


def make_label(
    sprite_number: int, label_num: int, comment: str | None = None,
    positional: bool = False,
) -> Node:
    if positional:
        text = f", {comment!r}" if comment is not None else ", b''"
        return make_node(
            f"Label({label_num}{text})",
            "Label",
            sprite_number=sprite_number,
        )
    text = f", comment={comment!r}" if comment is not None else ""
    return make_node(
        f"Label(label={label_num}{text})",
        "Label",
        sprite_number=sprite_number,
    )


def make_error_message(
    sprite_number: int,
    severity: int = 3,
    message: int = 255,
    text_param: object = b"Test",
    params: list | None = None,
    text: object | None = None,
) -> Node:
    if params is None:
        params = []
    if text is not None:
        text_param = text
    return make_node(
        f"ErrorMessage(severity={severity}, lang=127, message={message}, "
        f"text_param={text_param!r}, params={params})",
        "ErrorMessage",
        sprite_number=sprite_number,
    )


def make_file_sprite(sprite_number: int) -> Node:
    return make_node(
        "FileSprite()",
        "FileSprite",
        sprite_number=sprite_number,
    )


def make_image_file(sprite_number: int | None = None) -> Node:
    return make_node(
        "ImageFile('resources/image.png')",
        "ImageFile",
        sprite_number=sprite_number,
    )


def parse_source(source: str) -> list[Node]:
    with tempfile.TemporaryDirectory() as tmp:
        input_path = Path(tmp) / "input.py"
        input_path.write_text(source, encoding="utf-8")
        return list(parse_file(str(input_path)))


def source_with_sprites(*entries: tuple[int, str]) -> str:
    """Build decompiler-style source with explicit sprite numbers."""
    lines: list[str] = []
    for sprite_num, src in entries:
        lines.append(f"# {sprite_num}: Sprite(5, ff)")
        lines.append(src)
    return "\n".join(lines)


def _convert(source: str) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        input_path = Path(tmp) / "input.py"
        output_path = Path(tmp) / "output.nml"
        input_path.write_text(source, encoding="utf-8")
        convert(str(input_path), str(output_path))
        return output_path.read_text(encoding="utf-8")


def _generate_if(nodes: list[Node], index: int = 0) -> str:
    """Run generate_if_action on nodes[index] with fresh maps."""
    node = nodes[index]
    sprite_index = build_sprite_index(nodes)
    sorted_sprites = sorted_sprite_numbers(nodes)
    label_map = build_label_sprite_map(nodes)
    consumed: set[int] = set()
    return generate_if_action(
        node, nodes, sprite_index, sorted_sprites, label_map, consumed,
        node.sprite_number,
    )


def _indent_of(output: str, marker: str) -> int:
    for line in output.splitlines():
        if marker in line:
            return len(line) - len(line.lstrip())
    return -1


class SpriteNumberingTests(unittest.TestCase):

    def test_consecutive_sprites_get_sequential_numbers(self):
        source = "\n".join(
            [
                "# 100: Sprite(5, ff)",
                "ReplaceOldSprites(sets=[(2, 1)])",
                "",
                "# 101: Sprite(5, ff)",
                "ReplaceOldSprites(sets=[(0, 1)])",
                "",
                "# 102: Sprite(5, ff)",
                "ModifySprites([{'num': 1, 'size': 10, 'offset': 3}])",
            ]
        )
        nodes = parse_source(source)
        sprite_nodes = [n for n in nodes if n.sprite_number is not None]
        self.assertEqual(
            [n.sprite_number for n in sprite_nodes], [100, 101, 102]
        )

    def test_comment_nodes_have_no_sprite_number(self):
        source = "\n".join(
            [
                "# 100: Sprite(5, ff)",
                "ReplaceOldSprites(sets=[(2, 1)])",
            ]
        )
        nodes = parse_source(source)
        comment_nodes = [n for n in nodes if n.kind == "Comment"]
        for n in comment_nodes:
            self.assertIsNone(n.sprite_number)

    def test_image_file_has_no_sprite_number(self):
        source = "\n".join(
            [
                "# 100: Sprite(5, ff)",
                "action_a_png = ImageFile('resources/a.png')",
                "g.add(FileSprite())",
            ]
        )
        nodes = parse_source(source)
        image_nodes = [n for n in nodes if n.kind == "ImageFile"]
        for n in image_nodes:
            self.assertIsNone(n.sprite_number)

    def test_image_file_and_file_sprite_share_number(self):
        source = "\n".join(
            [
                "# 100: Sprite(5, ff)",
                "action_a_png = ImageFile('resources/a.png')",
                "g.add(FileSprite())",
            ]
        )
        nodes = parse_source(source)
        file_sprites = [n for n in nodes if n.kind == "FileSprite"]
        self.assertEqual(len(file_sprites), 1)
        self.assertEqual(file_sprites[0].sprite_number, 100)

    def test_multiple_image_files_each_associated_with_sprite(self):
        source = "\n".join(
            [
                "# 100: Sprite(5, ff)",
                "a_png = ImageFile('resources/a.png')",
                "g.add(FileSprite())",
                "",
                "# 101: Sprite(5, ff)",
                "b_png = ImageFile('resources/b.png')",
                "g.add(FileSprite())",
            ]
        )
        nodes = parse_source(source)
        file_sprites = [n for n in nodes if n.kind == "FileSprite"]
        self.assertEqual(
            [n.sprite_number for n in file_sprites], [100, 101]
        )
        image_nodes = [n for n in nodes if n.kind == "ImageFile"]
        for n in image_nodes:
            self.assertIsNone(n.sprite_number)

    def test_elements_without_comments_get_auto_numbers(self):
        source = "\n".join(
            [
                "ReplaceOldSprites(sets=[(2, 1)])",
                "ReplaceOldSprites(sets=[(0, 1)])",
            ]
        )
        nodes = parse_source(source)
        sprite_nodes = [n for n in nodes if n.sprite_number is not None]
        self.assertEqual(
            [n.sprite_number for n in sprite_nodes], [1, 2]
        )

    def test_mixed_comments_and_auto_numbers(self):
        source = "\n".join(
            [
                "# 50: Sprite(5, ff)",
                "ReplaceOldSprites(sets=[(2, 1)])",
                "ReplaceOldSprites(sets=[(0, 1)])",
            ]
        )
        nodes = parse_source(source)
        sprite_nodes = [n for n in nodes if n.sprite_number is not None]
        self.assertEqual(
            [n.sprite_number for n in sprite_nodes], [50, 51]
        )

    def test_unsupported_nodes_still_get_sprite_numbers(self):
        source = "\n".join(
            [
                "# 100: Sprite(5, ff)",
                "QuxQux(param=1)",
            ]
        )
        nodes = parse_source(source)
        qux_nodes = [n for n in nodes if n.kind == "QuxQux"]
        self.assertEqual(len(qux_nodes), 1)
        self.assertEqual(qux_nodes[0].sprite_number, 100)

    def test_replace_old_sprites_gets_sprite_number(self):
        source = "\n".join(
            [
                "# 1362: Sprite(5, ff) <0a>",
                "ReplaceOldSprites(sets=[(2, 1)])",
            ]
        )
        nodes = parse_source(source)
        ros_nodes = [n for n in nodes if n.kind == "ReplaceOldSprites"]
        self.assertEqual(len(ros_nodes), 1)
        self.assertEqual(ros_nodes[0].sprite_number, 1362)

    def test_if_gets_sprite_number(self):
        source = "\n".join(
            [
                "# 1362: Sprite(5, ff) <0a>",
                "If(variable=161, varsize=4, condition=5, value=0, skip=1)",
            ]
        )
        nodes = parse_source(source)
        if_nodes = [n for n in nodes if n.kind == "If"]
        self.assertEqual(len(if_nodes), 1)
        self.assertEqual(if_nodes[0].sprite_number, 1362)

    def test_error_message_gets_sprite_number(self):
        source = "\n".join(
            [
                "# 1363: Sprite(5, ff) <0b>",
                "ErrorMessage(severity=3, lang=127, message=255, text_param=None, params=[])",
            ]
        )
        nodes = parse_source(source)
        em_nodes = [n for n in nodes if n.kind == "ErrorMessage"]
        self.assertEqual(len(em_nodes), 1)
        self.assertEqual(em_nodes[0].sprite_number, 1363)


class SpriteIndexTests(unittest.TestCase):

    def test_build_sprite_index(self):
        nodes = [
            make_file_sprite(100),
            make_image_file(None),
            make_file_sprite(101),
            make_file_sprite(99),
        ]
        sprites = sorted_sprite_numbers(nodes)
        self.assertEqual(sprites, [99, 100, 101])

    def test_build_label_sprite_map(self):
        nodes = [
            make_label(100, 42),
            make_file_sprite(101),
            make_label(102, 42),
        ]
        label_map = build_label_sprite_map(nodes)
        self.assertEqual(label_map, {42: 100})

    def test_next_sprite_after(self):
        sprites = [100, 101, 102, 105]
        self.assertEqual(next_sprite_after(sprites, 100), 101)
        self.assertEqual(next_sprite_after(sprites, 102), 105)
        self.assertIsNone(next_sprite_after(sprites, 105))

    def test_sprite_n_positions_after(self):
        sprites = [100, 101, 102, 103, 104]
        self.assertEqual(sprite_n_positions_after(sprites, 100, 1), 101)
        self.assertEqual(sprite_n_positions_after(sprites, 100, 3), 103)
        self.assertIsNone(sprite_n_positions_after(sprites, 100, 5))
        self.assertIsNone(sprite_n_positions_after(sprites, 104, 1))


class IfGenerationTests(unittest.TestCase):

    def test_skip_zero_generates_independent_block(self):
        nodes = [make_if(sprite_number=100, skip=0)]
        output = _generate_if(nodes)
        self.assertEqual(
            output, 'if (openttd_version > 0) { /* skip=0 */ }\n'
        )

    def test_skip_zero_with_bit_condition(self):
        nodes = [make_if(sprite_number=100, condition=0, value=3, skip=0)]
        output = _generate_if(nodes)
        self.assertEqual(
            output,
            'if (hasbit(openttd_version, 3)) { /* skip=0 */ }\n',
        )

    def test_skip_one_no_label(self):
        nodes = [make_if(sprite_number=100, skip=1)]
        output = _generate_if(nodes)
        self.assertEqual(
            output, 'if (openttd_version > 0) { /* skip=1 sprites */ }\n'
        )

    def test_skip_224_no_label(self):
        nodes = [make_if(sprite_number=100, skip=224)]
        output = _generate_if(nodes)
        self.assertEqual(
            output, 'if (openttd_version > 0) { /* skip=224 sprites */ }\n'
        )

    def test_skip_with_label_below(self):
        nodes = [
            make_if(sprite_number=100, skip=7),
            make_error_message(sprite_number=101, text=b"Inside"),
            make_label(102, 7),
        ]
        output = _generate_if(nodes, 0)
        self.assertEqual(
            output,
            'if (openttd_version > 0) { /* skip=7, existing label below */ }\n',
        )

    def test_skip_with_label_above(self):
        nodes = [
            make_label(99, 7),
            make_if(sprite_number=100, skip=7),
            make_error_message(sprite_number=101, text=b"After"),
        ]
        output = _generate_if(nodes, 1)
        self.assertEqual(
            output,
            'if (openttd_version > 0) { /* skip=7, existing label above */ }\n',
        )

    def test_skip_without_label_is_sprite_count(self):
        nodes = [make_if(sprite_number=100, skip=42)]
        output = _generate_if(nodes)
        self.assertEqual(
            output, 'if (openttd_version > 0) { /* skip=42 sprites */ }\n'
        )

    def test_adjacent_ifs_are_independent(self):
        meo = chr(0x91)  # GRFID label byte from value 2439996749
        nodes = [
            make_if(sprite_number=100, variable=136, varsize=4,
                    condition=8, value=2439996749, skip=1),
            make_if(sprite_number=101, variable=131, varsize=1,
                    condition=3, value=4, skip=224),
        ]
        first = _generate_if(nodes, 0)
        second = _generate_if(nodes, 1)
        self.assertEqual(
            first,
            f'if (!grf_current_status("Meo{meo}") && '
            f'grf_future_status("Meo{meo}")) {{ /* skip=1 sprites */ }}\n',
        )
        # Variable 131 resolves to "climate" in this project's variable map.
        self.assertEqual(
            second, f'if (climate != 4) {{ /* skip=224 sprites */ }}\n',
        )

    def test_adjacent_ifs_in_convert(self):
        meo = chr(0x91)
        source = source_with_sprites(
            (100, f"If(variable=136, varsize=4, condition=8, value=2439996749, skip=1)"),
            (101, "If(variable=131, varsize=1, condition=3, value=4, skip=224)"),
        )
        output = _convert(source)
        self.assertIn(
            f'if (!grf_current_status("Meo{meo}") && '
            f'grf_future_status("Meo{meo}")) {{ /* skip=1 sprites */ }}',
            output,
        )
        self.assertIn('if (climate != 4) { /* skip=224 sprites */ }', output)
        # Two independent blocks, neither nested in the other.
        self.assertLess(
            output.index(f'if (!grf_current_status'),
            output.index('if (climate != 4)'),
        )

    def test_condition_types_are_preserved(self):
        # Numeric !=
        out = _generate_if([make_if(sprite_number=100, variable=100,
                                    condition=3, value=1, skip=1)])
        self.assertEqual(
            out,
            'if ((param[100] & 0xFFFFFFFF) != 1) { /* skip=1 sprites */ }\n'
        )
        # Numeric ==
        out = _generate_if([make_if(sprite_number=100, variable=100,
                                    condition=2, value=7, skip=1)])
        self.assertEqual(
            out,
            'if ((param[100] & 0xFFFFFFFF) == 7) { /* skip=1 sprites */ }\n'
        )
        # Numeric <
        out = _generate_if([make_if(sprite_number=100, variable=100,
                                    condition=4, value=7, skip=1)])
        self.assertEqual(
            out,
            'if ((param[100] & 0xFFFFFFFF) < 7) { /* skip=1 sprites */ }\n'
        )
        # Numeric >
        out = _generate_if([make_if(sprite_number=100, variable=100,
                                    condition=5, value=7, skip=1)])
        self.assertEqual(
            out,
            'if ((param[100] & 0xFFFFFFFF) > 7) { /* skip=1 sprites */ }\n'
        )

    def test_condition_0x08_variable_136(self):
        meo = chr(0x91)
        out = _generate_if([make_if(sprite_number=100, variable=136,
                                    varsize=4, condition=8,
                                    value=2439996749, skip=1)])
        self.assertEqual(
            out,
            f'if (!grf_current_status("Meo{meo}") && '
            f'grf_future_status("Meo{meo}")) {{ /* skip=1 sprites */ }}\n',
        )

    def test_condition_0x08_variable_88(self):
        meo = chr(0x91)
        out = _generate_if([make_if(sprite_number=100, variable=88,
                                    varsize=4, condition=8,
                                    value=2439996749, skip=1)])
        self.assertEqual(
            out,
            f'if (!grf_current_status("Meo{meo}") && '
            f'grf_future_status("Meo{meo}")) {{ /* skip=1 sprites */ }}\n',
        )

    def test_unsupported_condition_stub(self):
        nodes = [make_if(sprite_number=100, condition=0xFF, skip=1)]
        output = _generate_if(nodes)
        self.assertIn("Unsupported condition type 0xFF", output)
        self.assertIn("skip 1", output)

    def test_openttd_version_just_before_stable_greater_than(self):
        """0x1057FFFF (just before stable 1.0.5) with '>' → '>= version_openttd(1, 0, 5)'."""
        nodes = [make_if(sprite_number=100, condition=5, value=274202623)]
        output = _generate_if(nodes)
        self.assertEqual(
            output,
            'if (openttd_version >= version_openttd(1, 0, 5)) { /* skip=1 sprites */ }\n',
        )

    def test_openttd_version_just_before_stable_less_than(self):
        """0x1057FFFF with '<' → '< version_openttd(1, 0, 5)'."""
        nodes = [make_if(sprite_number=100, condition=4, value=274202623)]
        output = _generate_if(nodes)
        self.assertEqual(
            output,
            'if (openttd_version < version_openttd(1, 0, 5)) { /* skip=1 sprites */ }\n',
        )

    def test_openttd_version_just_before_stable_ge_not_convertible(self):
        """0x1057FFFF with '>=' is not convertible (would include the unstable build)."""
        nodes = [make_if(sprite_number=100, condition=3, value=274202623)]
        output = _generate_if(nodes)
        self.assertIn("openttd_version != 274202623", output)

    def test_openttd_version_stable_release(self):
        """0x10580000 (stable 1.0.5) keeps operator with version_openttd()."""
        nodes = [make_if(sprite_number=100, condition=5, value=0x10580000)]
        output = _generate_if(nodes)
        self.assertEqual(
            output,
            'if (openttd_version > version_openttd(1, 0, 5)) { /* skip=1 sprites */ }\n',
        )

    def test_openttd_version_stable_release_equal(self):
        """0x10580000 (stable 1.0.5) with '==' → '== version_openttd(1, 0, 5)'."""
        nodes = [make_if(sprite_number=100, condition=2, value=0x10580000)]
        output = _generate_if(nodes)
        self.assertEqual(
            output,
            'if (openttd_version == version_openttd(1, 0, 5)) { /* skip=1 sprites */ }\n',
        )

    def test_openttd_version_stable_release_less_than(self):
        """0x10580000 with '<' → '< version_openttd(1, 0, 5)'."""
        nodes = [make_if(sprite_number=100, condition=4, value=0x10580000)]
        output = _generate_if(nodes)
        self.assertEqual(
            output,
            'if (openttd_version < version_openttd(1, 0, 5)) { /* skip=1 sprites */ }\n',
        )

    def test_openttd_version_0_6_0_release(self):
        """0x06080000 (stable 0.6.0) → version_openttd(0, 6, 0)."""
        nodes = [make_if(sprite_number=100, condition=5, value=0x06080000)]
        output = _generate_if(nodes)
        self.assertEqual(
            output,
            'if (openttd_version > version_openttd(0, 6, 0)) { /* skip=1 sprites */ }\n',
        )

    def test_openttd_version_nightly_not_convertible(self):
        """0x06002C42 (0.6.0 nightly r11330) stays numeric."""
        nodes = [make_if(sprite_number=100, condition=5, value=0x06002C42)]
        output = _generate_if(nodes)
        self.assertIn("openttd_version > 100674626", output)

    def test_openttd_version_just_before_stable_build_not_max(self):
        """0x1057FFFE (build != 0xFFFF) stays numeric."""
        nodes = [make_if(sprite_number=100, condition=5, value=0x1057FFFE)]
        output = _generate_if(nodes)
        self.assertIn("openttd_version > 274202622", output)

    def test_openttd_version_value_zero_stays_numeric(self):
        """Value 0 stays numeric (not a valid version encoding)."""
        nodes = [make_if(sprite_number=100, condition=5, value=0)]
        output = _generate_if(nodes)
        self.assertEqual(
            output, 'if (openttd_version > 0) { /* skip=1 sprites */ }\n'
        )


class ActionTypeTests(unittest.TestCase):

    def test_is_static_false_is_action_7(self):
        out = _generate_if([make_if(sprite_number=100, skip=1, is_static=False)])
        self.assertEqual(
            out, 'if (openttd_version > 0) { /* skip=1 sprites */ }\n'
        )

    def test_is_static_true_is_action_9(self):
        out = _generate_if([make_if(sprite_number=100, skip=1, is_static=True)])
        self.assertEqual(
            out, 'if (openttd_version > 0) { /* skip=1 sprites */ }\n'
        )

    def test_is_static_absent_is_action_7_9(self):
        out = _generate_if([make_if(sprite_number=100, skip=1)])
        self.assertEqual(
            out, 'if (openttd_version > 0) { /* skip=1 sprites */ }\n'
        )

    def test_action_type_not_inferred_from_parameters(self):
        # Even with Action-9-like parameters, absent is_static is not inferred.
        # Variable 157 resolves to "ttd_platform" in this project's map.
        # Value 1 maps to PLATFORM_OPENTTD for ttd_platform.
        out = _generate_if([make_if(sprite_number=100, variable=157,
                                    varsize=4, condition=2, value=1,
                                    skip=1)])
        self.assertEqual(
            out, 'if (ttd_platform == PLATFORM_OPENTTD) { /* skip=1 sprites */ }\n'
        )

    def test_nested_ifs_each_independent(self):
        outer = make_if(sprite_number=100, skip=1, is_static=False)
        inner = make_if(sprite_number=101, skip=224, is_static=True)
        nodes = [outer, inner]
        first = _generate_if(nodes, 0)
        second = _generate_if(nodes, 1)
        self.assertEqual(
            first, 'if (openttd_version > 0) { /* skip=1 sprites */ }\n'
        )
        self.assertEqual(
            second, 'if (openttd_version > 0) { /* skip=224 sprites */ }\n'
        )


class LabelGenerationTests(unittest.TestCase):

    def test_label_empty_text(self):
        node = make_label(100, 42)
        self.assertEqual(generate_label_action(node), '/// Label 42: ""\n')

    def test_label_with_text(self):
        node = make_node(
            'Label(label=7, comment="spawn patch")', "Label", sprite_number=101
        )
        self.assertEqual(
            generate_label_action(node), '/// Label 7: "spawn patch"\n'
        )

    def test_label_escapes_special_characters(self):
        node = make_node(
            'Label(label=9, comment="a \\"quoted\\" \\\\ back\\n")',
            "Label",
            sprite_number=102,
        )
        self.assertEqual(
            generate_label_action(node),
            '/// Label 9: "a \\"quoted\\" \\\\ back\\n"\n',
        )

    def test_label_in_convert_preserves_position(self):
        source = "\n".join(
            [
                "# 100: Sprite(5, ff) <10>",
                "Label(label=42)",
                "# 101: Sprite(5, ff) <07>",
                "If(variable=100, varsize=1, condition=3, value=1, skip=42)",
                "# 102: Sprite(5, ff)",
                "ErrorMessage(severity=3, lang=127, message=255, "
                "text_param=b'After', params=[])",
            ]
        )
        output = _convert(source)
        self.assertIn('/// Label 42: ""', output)
        self.assertIn('if ((param[100] & 0xFF) != 1) { /* skip=42, existing label above */ }', output)
        # Label stays at its original position (before the If).
        self.assertLess(
            output.index('/// Label 42:'),
            output.index('if ((param[100] & 0xFF) != 1)'),
        )


class LabelInSkipRangeTests(unittest.TestCase):

    def test_label_inside_skip_range_still_emitted(self):
        source = "\n".join(
            [
                "# 100: Sprite(5, ff) <07>",
                "If(variable=100, varsize=1, condition=3, value=1, skip=3)",
                "# 101: Sprite(5, ff)",
                "ErrorMessage(severity=3, lang=127, message=255, "
                "text_param=b'Inside', params=[])",
                "# 102: Sprite(5, ff) <10>",
                "Label(label=3)",
            ]
        )
        output = _convert(source)
        # skip=3 matches the Label below, so the comment reports the label.
        self.assertIn(
            'if ((param[100] & 0xFF) != 1) { /* skip=3, existing label below */ }', output
        )
        # The Label inside the skip range is still emitted as a comment.
        self.assertIn('/// Label 3: ""', output)
        self.assertEqual(_indent_of(output, "/// Label 3:"), 0)


class UnsupportedInstructionInSkipRangeTests(unittest.TestCase):

    def test_unsupported_instruction_counted_as_sprite(self):
        # An unsupported instruction in a skip range is still counted as one
        # sprite; the skip comment reports the sprite count regardless.
        nodes = [
            make_if(sprite_number=100, skip=2),
            make_node("QuxQux(value=1)", "QuxQux", sprite_number=101),
            make_error_message(sprite_number=102, text=b"After"),
        ]
        output = _generate_if(nodes, 0)
        self.assertEqual(
            output,
            'if (openttd_version > 0) { /* skip=2 sprites */ }\n',
        )


class ImageFileNotCountedTests(unittest.TestCase):

    def test_image_file_not_counted_in_skip(self):
        source = source_with_sprites(
            (100, "If(variable=100, varsize=1, condition=3, value=1, skip=2)"),
            (101, "x_png = ImageFile('resources/x.png')\n"
                  "g.add(FileSprite())"),
            (102, "ErrorMessage(severity=3, lang=127, message=255, "
                  "text_param=b'Counted1', params=[])"),
            (103, "ErrorMessage(severity=3, lang=127, message=255, "
                  "text_param=b'Counted2', params=[])"),
        )
        output = _convert(source)
        # ImageFile is not a sprite; FileSprite counts as one.  skip=2 covers
        # the FileSprite (101) and Counted1 (102); Counted2 (103) is outside.
        self.assertIn(
            'if ((param[100] & 0xFF) != 1) { /* skip=2 sprites */ }', output
        )


class LabelPositionalArgsTests(unittest.TestCase):
    """Label numbers and text read from positional args (grf-py style)."""

    def test_label_positional_empty_text_generates_comment(self):
        node = make_label(100, 224, comment=b"", positional=True)
        self.assertEqual(generate_label_action(node), '/// Label 224: ""\n')

    def test_label_positional_with_text_generates_comment(self):
        node = make_label(101, 224, comment=b"example", positional=True)
        self.assertEqual(
            generate_label_action(node), '/// Label 224: "example"\n'
        )

    def test_label_positional_escapes_special_characters(self):
        node = make_label(102, 9, comment='a "quoted" \\ back\n', positional=True)
        self.assertEqual(
            generate_label_action(node),
            '/// Label 9: "a \\"quoted\\" \\\\ back\\n"\n',
        )

    def test_label_positional_in_convert(self):
        source = "\n".join(
            [
                "# 100: Sprite(5, ff) <07>",
                "If(variable=100, varsize=1, condition=3, value=1, skip=224)",
                "# 101: Sprite(5, ff) <10>",
                "Label(224, b'')",
            ]
        )
        output = _convert(source)
        self.assertIn('/// Label 224: ""', output)
        self.assertIn(
            'if ((param[100] & 0xFF) != 1) { /* skip=224, existing label below */ }', output
        )
        # Label comment appears exactly once.
        self.assertEqual(output.count('/// Label 224: ""'), 1)


class LabelLookupPriorityTests(unittest.TestCase):
    """If finds the first Label below it; falls back to nearest above."""

    def test_if_finds_label_below(self):
        nodes = [
            make_if(sprite_number=100, skip=7),
            make_error_message(sprite_number=101, text=b"Inside"),
            make_label(102, 7),
        ]
        output = _generate_if(nodes, 0)
        self.assertEqual(
            output,
            'if (openttd_version > 0) { /* skip=7, existing label below */ }\n',
        )

    def test_if_finds_label_above_when_none_below(self):
        nodes = [
            make_label(99, 7),
            make_if(sprite_number=100, skip=7),
            make_error_message(sprite_number=101, text=b"After"),
        ]
        output = _generate_if(nodes, 1)
        self.assertEqual(
            output,
            'if (openttd_version > 0) { /* skip=7, existing label above */ }\n',
        )

    def test_repeating_ids_first_label_below_wins(self):
        nodes = [
            make_label(99, 224, comment="first"),
            make_if(sprite_number=100, skip=224),
            make_error_message(sprite_number=101, text=b"Between"),
            make_label(102, 224, comment=""),
            make_label(103, 224, comment="last"),
        ]
        output = _generate_if(nodes, 1)
        # First Label below the If wins, not the one above.
        self.assertEqual(
            output,
            'if (openttd_version > 0) { /* skip=224, existing label below */ }\n',
        )

    def test_earlier_label_above_not_priority_over_later_below(self):
        nodes = [
            make_label(99, 224, comment="above"),
            make_if(sprite_number=100, skip=224),
            make_error_message(sprite_number=101, text=b"Between"),
            make_label(102, 224, comment="below"),
        ]
        output = _generate_if(nodes, 1)
        self.assertEqual(
            output,
            'if (openttd_version > 0) { /* skip=224, existing label below */ }\n',
        )

    def test_no_label_generates_sprite_count(self):
        nodes = [make_if(sprite_number=100, skip=42)]
        output = _generate_if(nodes)
        self.assertEqual(
            output, 'if (openttd_version > 0) { /* skip=42 sprites */ }\n'
        )

    def test_all_labels_emitted_in_order(self):
        source = "\n".join(
            [
                "# 100: Sprite(5, ff) <10>",
                "Label(224, b'first')",
                "# 101: Sprite(5, ff) <07>",
                "If(variable=100, varsize=1, condition=3, value=1, skip=224)",
                "# 102: Sprite(5, ff) <10>",
                "Label(224, b'')",
                "# 103: Sprite(5, ff) <10>",
                "Label(224, b'last')",
            ]
        )
        output = _convert(source)
        # All three Labels generate comments in original order.
        label_comments = [
            line for line in output.splitlines()
            if line.strip().startswith("/// Label 224:")
        ]
        self.assertEqual(
            label_comments,
            [
                '/// Label 224: "first"',
                '/// Label 224: ""',
                '/// Label 224: "last"',
            ],
        )
        # If finds the first Label below it (the empty one).
        self.assertIn(
            'if ((param[100] & 0xFF) != 1) { /* skip=224, existing label below */ }', output
        )


class SymbolicConstantTests(unittest.TestCase):
    """If conditions use symbolic constants for unambiguous variable values."""

    def test_loading_stage_1025_uses_constant(self):
        # 1025 = 0x0401 = LOADING_STAGE_TEST
        out = format_condition(0x84, 4, 2, 1025)
        self.assertEqual(out, '(loading_stage == LOADING_STAGE_TEST)')

    def test_loading_stage_not_equal_uses_constant(self):
        out = format_condition(0x84, 4, 3, 1025)
        self.assertEqual(out, '(loading_stage != LOADING_STAGE_TEST)')

    def test_loading_stage_less_than_uses_constant(self):
        out = format_condition(0x84, 4, 4, 1025)
        self.assertEqual(out, '(loading_stage < LOADING_STAGE_TEST)')

    def test_loading_stage_greater_than_uses_constant(self):
        out = format_condition(0x84, 4, 5, 1025)
        self.assertEqual(out, '(loading_stage > LOADING_STAGE_TEST)')

    def test_loading_stage_without_constant_keeps_number(self):
        # 999 has no loading_stage constant
        out = format_condition(0x84, 4, 2, 999)
        self.assertEqual(out, '(loading_stage == 999)')

    def test_climate_ambiguous_value_uses_deterministic_constant(self):
        # Value 2 maps to CLIMATE_TROPIC / CLIMATE_TROPICAL; CLIMATE_TROPIC
        # wins because it is listed first in the priority list.
        out = format_condition(0x83, 1, 2, 2)
        self.assertEqual(out, '(climate == CLIMATE_TROPIC)')

    def test_climate_unambiguous_value_uses_constant(self):
        out = format_condition(0x83, 1, 2, 1)
        self.assertEqual(out, '(climate == CLIMATE_ARCTIC)')

    def test_game_mode_uses_constant(self):
        out = format_condition(0x92, 1, 2, 1)
        self.assertEqual(out, '(game_mode == GAMEMODE_GAME)')

    def test_difficulty_level_uses_constant(self):
        out = format_condition(0xA2, 1, 2, 2)
        self.assertEqual(out, '(difficulty_level == DIFFICULTY_HARD)')

    def test_unknown_variable_keeps_number(self):
        out = format_condition(0x99, 1, 2, 42)
        self.assertEqual(out, '(0x99 == 42)')

    def test_value_for_different_variable_not_applied(self):
        # LOADING_STAGE_TEST = 1025 but climate has no constant for 1025
        out = format_condition(0x83, 1, 2, 1025)
        self.assertEqual(out, '(climate == 1025)')

    def test_current_palette_ambiguous_value_uses_deterministic_constant(self):
        # Value 0 maps to PALETTE_DOS / PALETTE_DEFAULT; PALETTE_DEFAULT wins.
        out = format_condition(0x8D, 0, 2, 0)
        self.assertEqual(out, '(current_palette == PALETTE_DEFAULT)')

        # Value 1 maps to PALETTE_WIN / PALETTE_LEGACY; PALETTE_WIN wins.
        out = format_condition(0x8D, 0, 2, 1)
        self.assertEqual(out, '(current_palette == PALETTE_WIN)')

    def test_if_generates_constant_with_skip_and_label(self):
        nodes = [
            make_if(sprite_number=100, variable=0x84, varsize=4,
                    condition=2, value=1025, skip=224),
            make_error_message(sprite_number=101, text=b"Inside"),
            make_label(102, 224),
        ]
        output = _generate_if(nodes, 0)
        self.assertEqual(
            output,
            'if (loading_stage == LOADING_STAGE_TEST) '
            '{ /* skip=224, existing label below */ }\n',
        )

    def test_if_generates_constant_with_skip_above_label(self):
        nodes = [
            make_label(99, 224),
            make_if(sprite_number=100, variable=0x84, varsize=4,
                    condition=2, value=1025, skip=224),
            make_error_message(sprite_number=101, text=b"After"),
        ]
        output = _generate_if(nodes, 1)
        self.assertEqual(
            output,
            'if (loading_stage == LOADING_STAGE_TEST) '
            '{ /* skip=224, existing label above */ }\n',
        )


class StaticLoadingStageTests(unittest.TestCase):
    """Static (Action 9) conditions on variable 0 map to param[0] like any
    other GRF parameter; no special loading_stage remapping is applied."""

    def test_static_variable_0_eq_preserved(self):
        # is_static=True, variable=0, condition=2 (==), value=1, varsize=1.
        # Variable 0 is GRF parameter 0, masked to one byte; operator == preserved.
        out = format_condition(0, 1, 2, 1, is_static=True)
        self.assertEqual(out, '((param[0] & 0xFF) == 1)')

    def test_static_variable_0_ne_preserved(self):
        out = format_condition(0, 1, 3, 1, is_static=True)
        self.assertEqual(out, '((param[0] & 0xFF) != 1)')

    def test_static_variable_0_lt_preserved(self):
        out = format_condition(0, 1, 4, 1, is_static=True)
        self.assertEqual(out, '((param[0] & 0xFF) < 1)')

    def test_static_variable_0_gt_preserved(self):
        out = format_condition(0, 1, 5, 1, is_static=True)
        self.assertEqual(out, '((param[0] & 0xFF) > 1)')

    def test_static_variable_0_exact_4byte_value(self):
        # 257 with varsize=4: param[0] masked to 4 bytes, numeric value.
        out = format_condition(0, 4, 2, 257, is_static=True)
        self.assertEqual(out, '((param[0] & 0xFFFFFFFF) == 257)')

    def test_static_explicit_loading_stage_preserved_operator(self):
        # Explicit 0x84 with is_static keeps the operator (no inversion).
        out = format_condition(0x84, 4, 2, 1025, is_static=True)
        self.assertEqual(out, '(loading_stage == LOADING_STAGE_TEST)')

    def test_dynamic_variable_0_not_remapped(self):
        # is_static=False must not apply the static variable-0 special case;
        # variable 0 is GRF parameter 0, masked to its declared size.
        out = format_condition(0, 1, 2, 1, is_static=False)
        self.assertEqual(out, '((param[0] & 0xFF) == 1)')

    def test_dynamic_loading_stage_does_not_truncate(self):
        # Dynamic loading_stage with a value that only matches via low-byte
        # truncation must stay numeric: the truncation is static-only.
        out = format_condition(0x84, 1, 2, 1, is_static=False)
        self.assertEqual(out, '(loading_stage == 1)')

    def test_convert_static_variable_0_eq(self):
        source = source_with_sprites(
            (100, "If(is_static=True, variable=0, varsize=1, condition=2, "
                  "value=1, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if ((param[0] & 0xFF) == 1) { /* skip=1 sprites */ }",
            output,
        )

    def test_convert_static_variable_0_ne(self):
        source = source_with_sprites(
            (100, "If(is_static=True, variable=0, varsize=1, condition=3, "
                  "value=1, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if ((param[0] & 0xFF) != 1) { /* skip=1 sprites */ }",
            output,
        )

    def test_convert_static_variable_0_lt(self):
        source = source_with_sprites(
            (100, "If(is_static=True, variable=0, varsize=1, condition=4, "
                  "value=1, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if ((param[0] & 0xFF) < 1) { /* skip=1 sprites */ }",
            output,
        )

    def test_convert_static_variable_0_gt(self):
        source = source_with_sprites(
            (100, "If(is_static=True, variable=0, varsize=1, condition=5, "
                  "value=1, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if ((param[0] & 0xFF) > 1) { /* skip=1 sprites */ }",
            output,
        )

    def test_convert_dynamic_variable_0_keeps_number(self):
        source = source_with_sprites(
            (100, "If(is_static=False, variable=0, varsize=1, condition=2, "
                  "value=1, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if ((param[0] & 0xFF) == 1) { /* skip=1 sprites */ }", output
        )


class StaticClimateTests(unittest.TestCase):
    """Static (Action 9) conditions on climate variable (0x83) map to native
    NML climate with its constants and preserved comparison operators."""

    def test_convert_static_climate_eq_tropic(self):
        source = source_with_sprites(
            (100, "If(is_static=True, variable=131, varsize=1, "
                  "condition=2, value=2, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if (climate == CLIMATE_TROPIC) { /* skip=1 sprites */ }",
            output,
        )

    def test_convert_static_climate_all_values(self):
        expected = {
            0: "CLIMATE_TEMPERATE",
            1: "CLIMATE_ARCTIC",
            2: "CLIMATE_TROPIC",
            3: "CLIMATE_TOYLAND",
        }
        for value, constant in expected.items():
            with self.subTest(value=value):
                source = source_with_sprites(
                    (100, f"If(is_static=True, variable=131, varsize=1, "
                          f"condition=2, value={value}, skip=1)")
                )
                output = _convert(source)
                self.assertIn(
                    f"if (climate == {constant}) {{ /* skip=1 sprites */ }}",
                    output,
                )

    def test_convert_static_climate_operators(self):
        operators = {2: "==", 3: "!=", 4: "<", 5: ">"}
        for condition, op in operators.items():
            with self.subTest(condition=condition):
                source = source_with_sprites(
                    (100, f"If(is_static=True, variable=131, varsize=1, "
                          f"condition={condition}, value=2, skip=1)")
                )
                output = _convert(source)
                self.assertIn(
                    f"if (climate {op} CLIMATE_TROPIC) {{ /* skip=1 sprites */ }}",
                    output,
                )

    def test_convert_static_climate_unknown_value_stays_number(self):
        source = source_with_sprites(
            (100, "If(is_static=True, variable=131, varsize=1, "
                  "condition=2, value=5, skip=1)")
        )
        output = _convert(source)
        self.assertIn("if (climate == 5) { /* skip=1 sprites */ }", output)

    def test_convert_static_other_global_variable_unchanged(self):
        source = source_with_sprites(
            (100, "If(is_static=True, variable=0, varsize=1, "
                  "condition=2, value=1, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if ((param[0] & 0xFF) == 1) { /* skip=1 sprites */ }",
            output,
        )

    def test_convert_dynamic_climate_not_action9(self):
        # Climate in Action 7/9/D space is 0x83; variable 3 is GRF param 3.
        source = source_with_sprites(
            (100, "If(is_static=False, variable=131, varsize=1, "
                  "condition=2, value=2, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if (climate == CLIMATE_TROPIC) { /* skip=1 sprites */ }",
            output,
        )

    def test_convert_switch_climate_not_regressed(self):
        source = source_with_sprites(
            (100, "ref_1 = Switch(feature=HOUSE, ref_id=1, "
                  "related_scope=False, code='var(0x03, shift=0, and=0xf)', "
                  "ranges={2: 10, 0: 20}, default=30)")
        )
        output = _convert(source)
        self.assertIn("switch(FEAT_HOUSES, SELF, ref_1, climate) {", output)
        self.assertIn("CLIMATE_TROPIC: return 10;", output)
        self.assertIn("CLIMATE_TEMPERATE: return 20;", output)
        self.assertIn("return 30;", output)


class StaticGrfParamTests(unittest.TestCase):
    """Static (Action 9) conditions on GRF parameters (0x00-0x7F) map to
    NML param[N] with the appropriate varsize mask, while global variables
    (0x80-0xBF) are unaffected."""

    def test_convert_static_param_0_eq(self):
        source = source_with_sprites(
            (100, "If(is_static=False, variable=0, varsize=1, condition=2, "
                  "value=1, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if ((param[0] & 0xFF) == 1) { /* skip=1 sprites */ }",
            output,
        )

    def test_convert_static_param_1_eq(self):
        source = source_with_sprites(
            (100, "If(is_static=True, variable=1, varsize=1, condition=2, "
                  "value=1, skip=3)")
        )
        output = _convert(source)
        self.assertIn(
            "if ((param[1] & 0xFF) == 1) { /* skip=3 sprites */ }",
            output,
        )

    def test_convert_static_param_127_eq(self):
        source = source_with_sprites(
            (100, "If(is_static=True, variable=127, varsize=1, condition=2, "
                  "value=255, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if ((param[127] & 0xFF) == 255) { /* skip=1 sprites */ }",
            output,
        )

    def test_convert_static_param_varsize_1_2_4(self):
        for varsize, mask in ((1, 0xFF), (2, 0xFFFF), (4, 0xFFFFFFFF)):
            with self.subTest(varsize=varsize):
                source = source_with_sprites(
                    (100, f"If(is_static=True, variable=1, varsize={varsize}, "
                          f"condition=2, value=1, skip=1)")
                )
                output = _convert(source)
                self.assertIn(
                    f"if ((param[1] & 0x{mask:X}) == 1) {{ /* skip=1 sprites */ }}",
                    output,
                )

    def test_convert_static_param_all_operators(self):
        operators = {2: "==", 3: "!=", 4: "<", 5: ">"}
        for condition, op in operators.items():
            with self.subTest(condition=condition):
                source = source_with_sprites(
                    (100, f"If(is_static=True, variable=1, varsize=1, "
                          f"condition={condition}, value=1, skip=1)")
                )
                output = _convert(source)
                self.assertIn(
                    f"if ((param[1] & 0xFF) {op} 1) {{ /* skip=1 sprites */ }}",
                    output,
                )

    def test_convert_static_param_bit_conditions(self):
        source = source_with_sprites(
            (100, "If(is_static=True, variable=1, varsize=1, condition=0, "
                  "value=3, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if (hasbit((param[1] & 0xFF), 3)) { /* skip=1 sprites */ }",
            output,
        )

        source = source_with_sprites(
            (100, "If(is_static=True, variable=1, varsize=1, condition=1, "
                  "value=3, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if (!hasbit((param[1] & 0xFF), 3)) { /* skip=1 sprites */ }",
            output,
        )

    def test_convert_static_param_mask_not_omitted(self):
        # Mask is applied even when the comparison value fits in one byte.
        source = source_with_sprites(
            (100, "If(is_static=True, variable=1, varsize=2, condition=2, "
                  "value=1, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if ((param[1] & 0xFFFF) == 1) { /* skip=1 sprites */ }",
            output,
        )
        self.assertNotIn("if ((param[1] == 1)", output)

    def test_convert_static_global_variable_not_param(self):
        # Climate (0x83) is a global variable, not GRF parameter 131.
        source = source_with_sprites(
            (100, "If(is_static=True, variable=131, varsize=1, condition=2, "
                  "value=2, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if (climate == CLIMATE_TROPIC) { /* skip=1 sprites */ }",
            output,
        )
        self.assertNotIn("param[131]", output)

    def test_convert_static_param_0_eq_with_is_static(self):
        # Variable 0 with is_static=True maps to param[0], same as dynamic.
        source = source_with_sprites(
            (100, "If(is_static=True, variable=0, varsize=1, condition=2, "
                  "value=1, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if ((param[0] & 0xFF) == 1) { /* skip=1 sprites */ }",
            output,
        )
        self.assertNotIn("loading_stage", output)

    def test_convert_dynamic_param_1_eq(self):
        source = source_with_sprites(
            (100, "If(is_static=False, variable=1, varsize=1, condition=2, "
                  "value=1, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if ((param[1] & 0xFF) == 1) { /* skip=1 sprites */ }",
            output,
        )


class Variable0StaticRegressionTests(unittest.TestCase):
    """Regression tests for Action 9 (is_static=True) with variable=0.

    Variable 0 must always map to param[0], never to loading_stage,
    regardless of the is_static flag.
    """

    def test_static_variable_0_eq_generates_param0(self):
        # If(is_static=True, variable=0, varsize=1, condition=2, value=1,
        # skip=1) must generate (param[0] & 0xFF) == 1, not loading_stage.
        out = format_condition(0, 1, 2, 1, is_static=True)
        self.assertEqual(out, '((param[0] & 0xFF) == 1)')

    def test_convert_static_variable_0_eq_full_block(self):
        source = source_with_sprites(
            (100, "If(is_static=True, variable=0, varsize=1, condition=2, "
                  "value=1, skip=1)")
        )
        output = _convert(source)
        self.assertIn(
            "if ((param[0] & 0xFF) == 1) { /* skip=1 sprites */ }",
            output,
        )
        self.assertNotIn("loading_stage", output)

    def test_static_and_dynamic_variable_0_identical(self):
        # Static and dynamic must produce the same result for variable 0.
        static = format_condition(0, 1, 2, 1, is_static=True)
        dynamic = format_condition(0, 1, 2, 1, is_static=False)
        self.assertEqual(static, dynamic)


if __name__ == "__main__":
    unittest.main()
