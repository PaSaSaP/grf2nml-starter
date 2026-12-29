"""Tests for merging multi-tile house slave graphics into the master block."""

import os
import tempfile
import unittest

from grf2nml.converter import convert
from grf2nml.generator.action3 import (
    HouseGraphicsConflictError,
    _build_house_master_block,
)


def _run_convert(source: str) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        input_path = os.path.join(tmp, "input.py")
        output_path = os.path.join(tmp, "output.nml")
        with open(input_path, "w", encoding="utf-8") as handle:
            handle.write(source)
        convert(input_path, output_path)
        with open(output_path, encoding="utf-8") as handle:
            return handle.read()


def _define_multiple(first_id: int, substitutes: list[int]) -> str:
    count = len(substitutes)
    props = {
        "substitute": substitutes,
        "flags": [8 if index == 0 else 0 for index in range(count)],
        "population": [140] + [0] * (count - 1),
        "mail_mult": [22] + [0] * (count - 1),
        "name": [56328] * count,
        "min_life": [20] * count,
        "min_year": [1980] * count,
    }
    lines = [
        f"DefineMultiple(feature=HOUSE, first_id={first_id}, count={count}, props={{"
    ]
    for key, value in props.items():
        lines.append(f"    '{key}': {value},")
    lines.append("})")
    return "\n".join(lines)


def _action3(ids: list[int], default: str) -> str:
    return f"Action3(feature=HOUSE, ids={ids}, default={default})"


def _switch(
    name: str,
    default: str | None,
    ranges: dict[int, str] | None = None,
) -> str:
    range_text = "" if ranges is None else f", ranges={ranges}"
    default_text = "" if default is None else f", default={default}"
    return (
        f"{name} = Switch(feature=HOUSE, ref_id=240, related_scope=False, "
        f"code='current_callback'{range_text}{default_text})"
    )


def _extract_block(output: str, header_fragment: str) -> str:
    start = output.index(header_fragment)
    end = output.index("\n}\n", start) + 2
    return output[start:end]


def _master_graphics(
    output: str, size: str = "HOUSE_SIZE_1X1", house_id: int = 8
) -> str:
    header = f"item(FEAT_HOUSES, house_{house_id}, -1, {size}) {{"
    start = output.rindex(header) + len(header)
    graphics_start = output.index("    graphics {", start)
    block_start = output.rfind("\n", output.rindex(header), graphics_start) + 1
    brace_depth = 0
    index = graphics_start
    while index < len(output):
        char = output[index]
        if char == "{":
            brace_depth += 1
        elif char == "}":
            brace_depth -= 1
            if brace_depth == 0:
                return output[block_start:index + 1].rstrip("\n")
        index += 1
    raise ValueError("unterminated graphics block")


def _master_property(output: str, size: str) -> str:
    header = f"item(FEAT_HOUSES, house_8, -1, {size}) {{"
    start = output.index(header) + len(header)
    property_start = output.index("    property {", start)
    block_start = output.rfind("\n", output.index(header), property_start) + 1
    brace_depth = 0
    index = property_start
    while index < len(output):
        char = output[index]
        if char == "{":
            brace_depth += 1
        elif char == "}":
            brace_depth -= 1
            if brace_depth == 0:
                return output[block_start:index + 1].rstrip("\n")
        index += 1
    raise ValueError("unterminated property block")


class HouseGraphicsMergeTests(unittest.TestCase):
    def test_1x1_master_unchanged(self) -> None:
        source = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _define_multiple(8, [0]),
                _action3([8], "ref_master"),
            ]
        )
        output = _run_convert(source)
        graphics = _master_graphics(output)
        self.assertIn("default: return 10;", graphics)
        self.assertNotIn("graphics_south:", graphics)
        self.assertNotIn("graphics_east:", graphics)
        self.assertNotIn("graphics_west:", graphics)
        self.assertIn("substitute: 0;", _master_property(output, "HOUSE_SIZE_1X1"))

    def test_2x1_merges_slave_default_into_graphics_south(self) -> None:
        source = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _switch("ref_slave", "CB(20)"),
                _define_multiple(8, [74, 75]),
                _action3([8], "ref_master"),
                _action3([9], "ref_slave"),
            ]
        )
        output = _run_convert(source)
        graphics = _master_graphics(output, "HOUSE_SIZE_2X1")
        self.assertIn("default: return 10;", graphics)
        self.assertIn("graphics_south: return 20;", graphics)
        self.assertNotIn("graphics_east:", graphics)
        self.assertNotIn("graphics_west:", graphics)
        self.assertNotIn("item(FEAT_HOUSES, house_9", output)
        self.assertIn("substitute: 74;", _master_property(output, "HOUSE_SIZE_2X1"))

    def test_1x2_merges_slave_default_into_graphics_south(self) -> None:
        source = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _switch("ref_slave", "CB(20)"),
                _define_multiple(8, [7, 8]),
                _action3([8], "ref_master"),
                _action3([9], "ref_slave"),
            ]
        )
        output = _run_convert(source)
        graphics = _master_graphics(output, "HOUSE_SIZE_1X2")
        self.assertIn("default: return 10;", graphics)
        self.assertIn("graphics_south: return 20;", graphics)
        self.assertNotIn("item(FEAT_HOUSES, house_9", output)
        self.assertIn("substitute: 7;", _master_property(output, "HOUSE_SIZE_1X2"))

    def test_2x2_merges_all_slave_defaults_into_master_graphics(self) -> None:
        source = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _switch("ref_slave_1", "CB(20)"),
                _switch("ref_slave_2", "CB(30)"),
                _switch("ref_slave_3", "CB(40)"),
                _define_multiple(8, [20, 21, 22, 23]),
                _action3([8], "ref_master"),
                _action3([9], "ref_slave_1"),
                _action3([10], "ref_slave_2"),
                _action3([11], "ref_slave_3"),
            ]
        )
        output = _run_convert(source)
        graphics = _master_graphics(output, "HOUSE_SIZE_2X2")
        self.assertIn("default: return 10;", graphics)
        self.assertIn("graphics_east: return 20;", graphics)
        self.assertIn("graphics_west: return 30;", graphics)
        self.assertIn("graphics_south: return 40;", graphics)
        self.assertNotIn("item(FEAT_HOUSES, house_9", output)
        self.assertNotIn("item(FEAT_HOUSES, house_10", output)
        self.assertNotIn("item(FEAT_HOUSES, house_11", output)
        self.assertIn("substitute: 20;", _master_property(output, "HOUSE_SIZE_2X2"))

    def test_slave_without_default_does_not_create_graphics_slot(self) -> None:
        source = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _switch("ref_slave_dispatcher", None, {0x17: "CB(3)"}),
                _define_multiple(8, [74, 75]),
                _action3([8], "ref_master"),
                _action3([9], "ref_slave_dispatcher"),
            ]
        )
        output = _run_convert(source)
        graphics = _master_graphics(output, "HOUSE_SIZE_2X1")
        self.assertIn("default: return 10;", graphics)
        self.assertNotIn("graphics_south:", graphics)
        self.assertNotIn("item(FEAT_HOUSES, house_9", output)

    def test_all_slaves_without_default_do_not_create_graphics_slots(self) -> None:
        source = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _switch("ref_slave_1_dispatcher", None, {0x17: "CB(20)"}),
                _switch("ref_slave_2_dispatcher", None, {0x17: "CB(30)"}),
                _switch("ref_slave_3_dispatcher", None, {0x17: "CB(40)"}),
                _define_multiple(8, [20, 21, 22, 23]),
                _action3([8], "ref_master"),
                _action3([9], "ref_slave_1_dispatcher"),
                _action3([10], "ref_slave_2_dispatcher"),
                _action3([11], "ref_slave_3_dispatcher"),
            ]
        )
        output = _run_convert(source)
        graphics = _master_graphics(output, "HOUSE_SIZE_2X2")
        self.assertIn("default: return 10;", graphics)
        self.assertNotIn("graphics_east:", graphics)
        self.assertNotIn("graphics_west:", graphics)
        self.assertNotIn("graphics_south:", graphics)

    def test_master_define_multiple_then_action3_keeps_size_args(self) -> None:
        source = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _switch("ref_slave", "CB(20)"),
                _define_multiple(8, [74, 75]),
                _action3([8], "ref_master"),
                _action3([9], "ref_slave"),
            ]
        )
        output = _run_convert(source)
        self.assertIn(
            "item(FEAT_HOUSES, house_8, -1, HOUSE_SIZE_2X1) {", output
        )
        self.assertNotIn("item(FEAT_HOUSES, house_8) {", output)
        graphics = _master_graphics(output, "HOUSE_SIZE_2X1")
        self.assertIn("default: return 10;", graphics)
        self.assertIn("graphics_south: return 20;", graphics)

    def test_master_without_default_still_merges_slave_default(self) -> None:
        source = "\n".join(
            [
                _switch("ref_master_dispatcher", None, {0x17: "ref_master_cb"}),
                _switch("ref_master_cb", "CB(1)"),
                _switch("ref_slave", "CB(20)"),
                _define_multiple(8, [74, 75]),
                _action3([8], "ref_master_dispatcher"),
                _action3([9], "ref_slave"),
            ]
        )
        output = _run_convert(source)
        graphics = _master_graphics(output, "HOUSE_SIZE_2X1")
        self.assertIn("construction_check:", graphics)
        self.assertIn("graphics_south: return 20;", graphics)
        self.assertNotIn("default:", graphics)

    def test_slave_action3_before_master_property_keeps_full_property_header(self) -> None:
        source = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _switch("ref_slave", "CB(20)"),
                _action3([9], "ref_slave"),
                _define_multiple(8, [7, 8]),
                _action3([8], "ref_master"),
            ]
        )
        output = _run_convert(source)
        self.assertIn(
            "item(FEAT_HOUSES, house_8, -1, HOUSE_SIZE_1X2) {",
            output,
        )
        master_block = _extract_block(
            output, "item(FEAT_HOUSES, house_8, -1, HOUSE_SIZE_1X2) {"
        )
        self.assertIn("default: return 10;", master_block)
        self.assertIn("graphics_south: return 20;", master_block)
        self.assertNotIn("item(FEAT_HOUSES, house_9", output)

    def test_slave_non_graphic_callbacks_not_moved(self) -> None:
        source = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _switch(
                    "ref_slave_dispatcher",
                    "CB(20)",
                    {0x17: "ref_slave_cb"},
                ),
                _switch("ref_slave_cb", "CB(30)"),
                _define_multiple(8, [74, 75]),
                _action3([8], "ref_master"),
                _action3([9], "ref_slave_dispatcher"),
            ]
        )
        output = _run_convert(source)
        graphics = _master_graphics(output, "HOUSE_SIZE_2X1")
        self.assertIn("default: return 10;", graphics)
        self.assertIn("graphics_south: return 20;", graphics)
        self.assertNotIn("construction_check:", graphics)
        self.assertNotIn("return 30;", graphics)

    def test_master_properties_unchanged_when_slave_merged(self) -> None:
        base = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _define_multiple(8, [74, 75]),
                _action3([8], "ref_master"),
            ]
        )
        with_slave = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _switch("ref_slave", "CB(20)"),
                _define_multiple(8, [74, 75]),
                _action3([8], "ref_master"),
                _action3([9], "ref_slave"),
            ]
        )
        property_without_slave = _master_property(
            _run_convert(base), "HOUSE_SIZE_2X1"
        )
        property_with_slave = _master_property(
            _run_convert(with_slave), "HOUSE_SIZE_2X1"
        )
        self.assertEqual(property_without_slave, property_with_slave)

        graphics_without_slave = _master_graphics(
            _run_convert(base), "HOUSE_SIZE_2X1"
        )
        graphics_with_slave = _master_graphics(
            _run_convert(with_slave), "HOUSE_SIZE_2X1"
        )
        without_slave_line = [
            line
            for line in graphics_with_slave.splitlines()
            if not line.startswith("        graphics_south:")
        ]
        self.assertEqual("\n".join(without_slave_line), graphics_without_slave)

    def test_master_properties_unchanged_for_1x2_and_2x2(self) -> None:
        cases = (
            (
                [7, 8],
                "HOUSE_SIZE_1X2",
                ["ref_slave_1"],
                [[9]],
            ),
            (
                [20, 21, 22, 23],
                "HOUSE_SIZE_2X2",
                ["ref_slave_1", "ref_slave_2", "ref_slave_3"],
                [[9], [10], [11]],
            ),
        )
        for substitutes, size, slave_switches, slave_ids in cases:
            with self.subTest(size=size):
                master_lines = [
                    _switch("ref_master", "CB(10)"),
                    _define_multiple(8, substitutes),
                    _action3([8], "ref_master"),
                ]
                slave_lines = [
                    _switch(name, f"CB({20 + index * 10})")
                    for index, name in enumerate(slave_switches)
                ]
                slave_actions = [
                    _action3(ids, f"ref_slave_{index + 1}")
                    for index, ids in enumerate(slave_ids)
                ]
                with_slave = "\n".join(
                    master_lines[:2]
                    + slave_lines
                    + master_lines[2:]
                    + slave_actions
                )
                property_without = _master_property(
                    _run_convert("\n".join(master_lines)), size
                )
                property_with = _master_property(
                    _run_convert(with_slave), size
                )
                self.assertEqual(property_without, property_with)

    def test_2x2_only_slave_defaults_added_to_master_graphics(self) -> None:
        base = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _define_multiple(8, [20, 21, 22, 23]),
                _action3([8], "ref_master"),
            ]
        )
        with_slaves = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _switch("ref_slave_1", "CB(20)"),
                _switch("ref_slave_2", "CB(30)"),
                _switch("ref_slave_3", "CB(40)"),
                _define_multiple(8, [20, 21, 22, 23]),
                _action3([8], "ref_master"),
                _action3([9], "ref_slave_1"),
                _action3([10], "ref_slave_2"),
                _action3([11], "ref_slave_3"),
            ]
        )
        graphics_without_slaves = _master_graphics(
            _run_convert(base), "HOUSE_SIZE_2X2"
        )
        graphics_with_slaves = _master_graphics(
            _run_convert(with_slaves), "HOUSE_SIZE_2X2"
        )
        without_slave_lines = [
            line
            for line in graphics_with_slaves.splitlines()
            if not line.startswith(
                ("        graphics_east:", "        graphics_west:", "        graphics_south:")
            )
        ]
        self.assertEqual("\n".join(without_slave_lines), graphics_without_slaves)

    def test_unrecognized_substitute_is_not_treated_as_slave(self) -> None:
        source = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _switch("ref_second", "CB(20)"),
                _define_multiple(8, [7, 9]),
                _action3([8], "ref_master"),
                _action3([9], "ref_second"),
            ]
        )
        output = _run_convert(source)
        self.assertIn("item(FEAT_HOUSES, house_9", output)
        self.assertIn("default: return 20;", output)
        self.assertNotIn("graphics_south: return 20;", output)

    def test_slave_action3_before_master_action3(self) -> None:
        source = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _switch("ref_slave", "CB(20)"),
                _define_multiple(8, [7, 8]),
                _action3([9], "ref_slave"),
                _action3([8], "ref_master"),
            ]
        )
        output = _run_convert(source)
        graphics = _master_graphics(output, "HOUSE_SIZE_1X2")
        self.assertIn("default: return 10;", graphics)
        self.assertIn("graphics_south: return 20;", graphics)
        self.assertNotIn("item(FEAT_HOUSES, house_9", output)

    def test_same_action3_merges_slave_default(self) -> None:
        source = "\n".join(
            [
                _switch("ref_dispatcher", "CB(10)"),
                _define_multiple(8, [74, 75]),
                _action3([8, 9], "ref_dispatcher"),
            ]
        )
        output = _run_convert(source)
        graphics = _master_graphics(output, "HOUSE_SIZE_2X1")
        self.assertIn("default: return 10;", graphics)
        self.assertIn("graphics_south: return 10;", graphics)
        self.assertNotIn("item(FEAT_HOUSES, house_9", output)

    def test_2x2_same_action3_merges_all_slaves(self) -> None:
        source = "\n".join(
            [
                _switch("ref_dispatcher", "CB(10)"),
                _define_multiple(8, [20, 21, 22, 23]),
                _action3([8, 9, 10, 11], "ref_dispatcher"),
            ]
        )
        output = _run_convert(source)
        graphics = _master_graphics(output, "HOUSE_SIZE_2X2")
        self.assertIn("default: return 10;", graphics)
        self.assertIn("graphics_east: return 10;", graphics)
        self.assertIn("graphics_west: return 10;", graphics)
        self.assertIn("graphics_south: return 10;", graphics)
        self.assertNotIn("item(FEAT_HOUSES, house_9", output)
        self.assertNotIn("item(FEAT_HOUSES, house_10", output)
        self.assertNotIn("item(FEAT_HOUSES, house_11", output)

    def test_mixed_houses_in_one_action3(self) -> None:
        source = "\n".join(
            [
                _switch("ref_dispatcher", "CB(10)"),
                _define_multiple(8, [0, 74, 75]),
                _action3([8, 9, 10], "ref_dispatcher"),
            ]
        )
        output = _run_convert(source)
        self.assertIn("item(FEAT_HOUSES, house_8, -1, HOUSE_SIZE_1X1) {", output)
        self.assertIn(
            "item(FEAT_HOUSES, house_9, -1, HOUSE_SIZE_2X1) {", output
        )
        self.assertNotIn("item(FEAT_HOUSES, house_10", output)
        house_9_block = _master_graphics(
            output, "HOUSE_SIZE_2X1", house_id=9
        )
        self.assertIn("default: return 10;", house_9_block)
        self.assertIn("graphics_south: return 10;", house_9_block)
        self.assertNotIn("graphics_east:", house_9_block)
        self.assertNotIn("graphics_west:", house_9_block)

    def test_conflict_raises_for_duplicate_slave_slot(self) -> None:
        source = "\n".join(
            [
                _switch("ref_master", "CB(10)"),
                _switch("ref_slave_1", "CB(20)"),
                _switch("ref_slave_2", "CB(30)"),
                _switch("ref_slave_3", "CB(40)"),
                # Substitutes 21 are duplicated, so both slaves map to east.
                _define_multiple(8, [20, 21, 21, 22, 23]),
                _action3([8], "ref_master"),
                _action3([9], "ref_slave_1"),
                _action3([10], "ref_slave_2"),
                _action3([11], "ref_slave_3"),
            ]
        )
        with self.assertRaisesRegex(
            HouseGraphicsConflictError,
            r"house 8.*graphics_east.*house 10",
        ):
            _run_convert(source)

    def test_conflict_raises_with_master_id_and_slot(self) -> None:
        entries = {
            8: [
                ("construction_check", "return 1;"),
                ("default", "return 10;"),
                ("graphics_south", "return 99;"),
            ],
            9: [("default", "return 20;")],
        }
        slave_map = {9: (8, "graphics_south")}
        with self.assertRaisesRegex(
            HouseGraphicsConflictError,
            r"house 8.*graphics_south.*house 9",
        ):
            _build_house_master_block(8, entries, slave_map, None)


if __name__ == "__main__":
    unittest.main()