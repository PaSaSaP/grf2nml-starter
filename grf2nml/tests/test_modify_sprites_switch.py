"""Regression tests for ModifySprites immediately before Switch/RandomSwitch.

The conversions go through the public convert() API and assert the generated
NML expressions, including offset-based field mapping, size/add handling,
rejected entries, and preserved branches.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.converter import convert


def _convert(source: str, cargo_labels: dict[int, str] | None = None) -> str:
  with TemporaryDirectory() as directory:
    input_path = Path(directory) / "input.py"
    output_path = Path(directory) / "output.nml"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path), cargo_labels=cargo_labels)
    return output_path.read_text(encoding="utf-8")


def _modify_sprites(entries: list[dict[str, int]]) -> str:
  lines = ["ModifySprites(["]
  for entry in entries:
    lines.append(f"    {{'num': {entry['num']}, 'size': {entry['size']}, 'offset': {entry['offset']}}},")
  lines.append("])")
  return "\n".join(lines)


def _switch_one_range_body() -> str:
  return """Switch(
    feature=TRAIN,
    ref_id=247,
    related_scope=False,
    code="1",
    ranges={(1, 0): CB(0)},
    default=CB(0),
)"""


def _switch_one_range_body_with_code(code: str) -> str:
  return _switch_one_range_body().replace('code="1"', f"code={code!r}")


def _switch_two_ranges_default_body() -> str:
  return """Switch(
    feature=TRAIN,
    ref_id=247,
    related_scope=False,
    code="1",
    ranges={1: CB(0), 2: CB(0)},
    default=CB(0),
)"""


def _random_body(group_count: int = 2) -> str:
  groups = ", ".join(["CB(0)"] * group_count)
  return f"RandomSwitch(\n    feature=TRAIN,\n    groups=[{groups}],\n)"


def _random_exact_body() -> str:
  return """RandomSwitch(
    feature=TRAIN,
    ref_id=253,
    scope='self',
    count=None,
    triggers=1,
    cmp_all=False,
    lowest_bit=0,
    groups=[CB(0), CB(0), CB(0)],
)"""


def _switch_one_range_default(offset: int, num: int = 128, size: int = 2) -> str:
  return _modify_sprites([{"num": num, "size": size, "offset": offset}]) + "\n\n" + _switch_one_range_body()


class ModifySpritesSwitchTests(unittest.TestCase):
  def test_exact_example_maps_default_by_offset(self) -> None:
    output = _convert(_switch_one_range_default(21, 128))
    self.assertIn("1 .. 0: return 0;", output)
    self.assertIn("param[0x80];", output)
    self.assertNotIn("1 .. 0: param", output)
    self.assertNotIn("ModifySprites entry not applied", output)

  def test_offset_11_maps_first_range(self) -> None:
    output = _convert(_switch_one_range_default(11, 128))
    self.assertIn("1 .. 0: param[0x80];", output)
    self.assertIn("return 0;", output)
    self.assertEqual(output.count("param[0x80];"), 1)

  def test_offset_31_is_rejected_for_one_range(self) -> None:
    output = _convert(_switch_one_range_default(31, 128))
    self.assertNotIn("param[", output)
    self.assertIn("ModifySprites entry not applied", output)
    self.assertIn("offset 31", output)
    self.assertIn("Valid result offsets: 11, 21", output)
    self.assertEqual(output.count("return 0;"), 2)

  def test_invalid_offsets_do_not_replace_anything(self) -> None:
    for offset in (0, 10, 12, 19, 20, 22, 30, 31, 41):
      with self.subTest(offset=offset):
        output = _convert(_switch_one_range_default(offset, 128))
        self.assertNotIn("param[", output)
        self.assertIn("ModifySprites entry not applied", output)
        self.assertIn(f"offset {offset}", output)
        self.assertIn("Valid result offsets: 11, 21", output)

  def test_valid_and_invalid_entries_do_not_shift_mapping(self) -> None:
    source = (
      _modify_sprites(
        [
          {"num": 126, "size": 2, "offset": 11},
          {"num": 125, "size": 2, "offset": 99},
          {"num": 124, "size": 2, "offset": 21},
        ]
      )
      + "\n\n"
      + _switch_one_range_body()
    )
    output = _convert(source)
    self.assertIn("1 .. 0: param[0x7E];", output)
    self.assertIn("param[0x7C];", output)
    self.assertNotIn("param[0x7D]", output)
    self.assertIn("offset 99", output)
    self.assertIn("Valid result offsets: 11, 21", output)

  def test_wrong_size_is_rejected(self) -> None:
    for size in (0, 1, 3, 129, 131):
      with self.subTest(size=size):
        output = _convert(_switch_one_range_default(21, 128, size))
        self.assertNotIn("param[", output)
        self.assertIn("size must be 2 or 0x82", output)
        self.assertIn(f"got {size}", output)
        self.assertIn("Valid result offsets: 11, 21", output)

  def test_wrong_size_is_rejected_but_valid_entry_still_applies(self) -> None:
    source = (
      _modify_sprites(
        [
          {"num": 126, "size": 1, "offset": 11},
          {"num": 125, "size": 2, "offset": 21},
        ]
      )
      + "\n\n"
      + _switch_one_range_body()
    )
    output = _convert(source)
    self.assertIn("1 .. 0: return 0;", output)
    self.assertIn("param[0x7D];", output)
    self.assertNotIn("param[0x7E]", output)
    self.assertIn("size must be 2 or 0x82", output)

  def test_size_130_adds_parameter_for_switch(self) -> None:
    source = (
      _modify_sprites(
        [
          {"num": 126, "size": 130, "offset": 11},
          {"num": 125, "size": 130, "offset": 21},
          {"num": 124, "size": 130, "offset": 31},
        ]
      )
      + "\n\n"
      + _switch_two_ranges_default_body()
    )
    output = _convert(source)
    self.assertIn("1: 0 + param[0x7E];", output)
    self.assertIn("2: 0 + param[0x7D];", output)
    self.assertIn("0 + param[0x7C];", output)
    self.assertNotIn("ModifySprites entry not applied", output)

  def test_switch_optimization_still_applies_without_modify_sprites(self) -> None:
    source = """
Switch(
    feature=INDUSTRY,
    ref_id=1,
    related_scope=False,
    code='cmpu(a, b)',
    ranges={0: ref_same, 1: ref_same},
    default=ref_other,
)

ref_same = Switch(feature=INDUSTRY, ref_id=2, related_scope=False, code='1', ranges={}, default=CB(7))
ref_other = Switch(feature=INDUSTRY, ref_id=3, related_scope=False, code='1', ranges={}, default=CB(8))
"""
    output = _convert(source)
    self.assertIn("(a <= b)", output)
    self.assertIn("1: ref_same;", output)
    self.assertNotIn("0: ref_same;", output)
    self.assertNotIn("param[", output)

  def test_switch_keeps_all_branches_when_modifications_require_them(self) -> None:
    source = (
      _modify_sprites(
        [
          {"num": 126, "size": 2, "offset": 11},
          {"num": 125, "size": 2, "offset": 21},
          {"num": 124, "size": 2, "offset": 31},
        ]
      )
      + """
ref_255_1 = Switch(
    feature=TRAIN,
    ref_id=255,
    related_scope=False,
    code='cmpu(a, b)',
    ranges={0: CB(1), 1: CB(1)},
    default=CB(1),
)
"""
    )
    output = _convert(source)
    self.assertIn("0: param[0x7E];", output)
    self.assertIn("1: param[0x7D];", output)
    self.assertIn("param[0x7C];", output)
    self.assertNotIn("ModifySprites entry not applied", output)

  def test_switch_offset_6_replaces_code(self) -> None:
    cases = {
      1: "getbits(param[0x7F], 0, 8)",
      2: "getbits(param[0x7F], 0, 16)",
      3: "getbits(param[0x7F], 0, 24)",
      4: "param[0x7F]",
    }
    for size, expected_code in cases.items():
      with self.subTest(size=size):
        source = _modify_sprites([{"num": 127, "size": size, "offset": 6}])
        output = _convert(source + "\n\n" + _switch_one_range_body_with_code("1"))
        signature = next(line for line in output.splitlines() if line.startswith("switch("))
        self.assertIn(expected_code, signature)
        self.assertNotRegex(signature, r", 1\) \{")
        self.assertNotIn("ModifySprites entry not applied", output)

  def test_switch_offset_6_add_flag(self) -> None:
    cases = {
      0x81: "1 + getbits(param[0x7F], 0, 8)",
      0x82: "1 + getbits(param[0x7F], 0, 16)",
      0x83: "1 + getbits(param[0x7F], 0, 24)",
      0x84: "1 + param[0x7F]",
    }
    for size, expected_code in cases.items():
      with self.subTest(size=size):
        source = _modify_sprites([{"num": 127, "size": size, "offset": 6}])
        output = _convert(source + "\n\n" + _switch_one_range_body_with_code("1"))
        signature = next(line for line in output.splitlines() if line.startswith("switch("))
        self.assertIn(expected_code, signature)
        self.assertNotIn("ModifySprites entry not applied", output)

  def test_switch_offset_6_replaces_non_numeric_code(self) -> None:
    source = _modify_sprites([{"num": 127, "size": 4, "offset": 6}])
    output = _convert(source + "\n\n" + _switch_one_range_body_with_code("cmpu(a, b)"))
    signature = next(line for line in output.splitlines() if line.startswith("switch("))
    self.assertIn("param[0x7F]", signature)
    self.assertNotIn("cmpu", signature)
    self.assertNotIn("ModifySprites entry not applied", output)

  def test_switch_offset_6_updates_ast_used_for_cargo_range_mapping(self) -> None:
    source = _modify_sprites([{"num": 127, "size": 4, "offset": 6}]) + """
Switch(
    feature=TRAIN,
    ref_id=247,
    related_scope=False,
    code='cargo_type_in_veh',
    ranges={1: CB(0)},
    default=CB(0),
)
"""

    output = _convert(source, cargo_labels={1: "COAL"})

    switch_start = output.index("switch(")
    switch_end = output.index("\n}", switch_start) + 2
    self.assertEqual(
      output[switch_start:switch_end],
      """switch(FEAT_TRAINS, SELF, switch_feat_trains_4, param[0x7F]) {
    1: return 0;
    return 0;
}""",
    )

  def test_switch_offset_6_mixed_with_result_modifications(self) -> None:
    source = _modify_sprites(
      [
        {"num": 128, "size": 4, "offset": 6},
        {"num": 127, "size": 2, "offset": 11},
        {"num": 126, "size": 2, "offset": 21},
        {"num": 125, "size": 2, "offset": 31},
      ]
    )
    output = _convert(source + "\n\n" + _switch_two_ranges_default_body())
    self.assertIn("param[0x80]", output)
    self.assertIn("1: param[0x7F];", output)
    self.assertIn("2: param[0x7E];", output)
    self.assertIn("param[0x7D];", output)
    self.assertNotIn("ModifySprites entry not applied", output)

  def test_switch_invalid_code_size_does_not_block_result_modification(self) -> None:
    source = _modify_sprites(
      [
        {"num": 127, "size": 0, "offset": 6},
        {"num": 126, "size": 2, "offset": 11},
      ]
    )
    output = _convert(source + "\n\n" + _switch_one_range_body())
    signature = next(line for line in output.splitlines() if line.startswith("switch("))
    self.assertNotIn("param[", signature)
    self.assertIn("1 .. 0: param[0x7E];", output)
    self.assertIn("Switch code", output)
    self.assertIn("got 0", output)

  def test_switch_offset_6_invalid_size_with_add_flag(self) -> None:
    for size in (0, 5, 0x80, 0x85):
      with self.subTest(size=size):
        source = _modify_sprites([{"num": 127, "size": size, "offset": 6}])
        output = _convert(source + "\n\n" + _switch_one_range_body())
        signature = next(line for line in output.splitlines() if line.startswith("switch("))
        self.assertNotIn("param[", signature)
        self.assertIn("Switch code", output)
        self.assertIn(f"got {size}", output)

  def test_random_switch_exact_example(self) -> None:
    source = (
      _modify_sprites(
        [
          {"num": 126, "size": 2, "offset": 7},
          {"num": 126, "size": 2, "offset": 9},
          {"num": 125, "size": 2, "offset": 11},
        ]
      )
      + "\n\n"
      + _random_exact_body()
    )
    output = _convert(source)
    self.assertIn("bitmask(0x1)", output)
    self.assertEqual(output.count("1: param[0x7E];"), 2)
    self.assertIn("1: param[0x7D];", output)
    self.assertNotIn("ModifySprites entry not applied", output)

  def test_random_switch_maps_groups_by_offsets(self) -> None:
    source = (
      _modify_sprites(
        [
          {"num": 126, "size": 2, "offset": 7},
          {"num": 125, "size": 2, "offset": 9},
          {"num": 124, "size": 2, "offset": 11},
        ]
      )
      + "\n\n"
      + _random_body(3)
    )
    output = _convert(source)
    self.assertIn("1: param[0x7E];", output)
    self.assertIn("1: param[0x7D];", output)
    self.assertIn("1: param[0x7C];", output)
    positions = [output.index(value) for value in ("param[0x7E]", "param[0x7D]", "param[0x7C]")]
    self.assertEqual(positions, sorted(positions))
    self.assertNotIn("ModifySprites entry not applied", output)

  def test_random_switch_offsets_continue_for_later_groups(self) -> None:
    source = (
      _modify_sprites(
        [
          {"num": 126, "size": 2, "offset": 7},
          {"num": 125, "size": 2, "offset": 9},
          {"num": 124, "size": 2, "offset": 11},
          {"num": 123, "size": 2, "offset": 13},
          {"num": 122, "size": 2, "offset": 15},
          {"num": 121, "size": 2, "offset": 17},
        ]
      )
      + "\n\n"
      + _random_body(6)
    )
    output = _convert(source)
    expected = [
      "param[0x7E]",
      "param[0x7D]",
      "param[0x7C]",
      "param[0x7B]",
      "param[0x7A]",
      "param[0x79]",
    ]
    positions = [output.index(value) for value in expected]
    self.assertEqual(positions, sorted(positions))
    self.assertNotIn("ModifySprites entry not applied", output)

  def test_random_switch_rejects_invalid_offsets(self) -> None:
    for offset in (0, 1, 5, 6, 8, 10, 12, 13, 100):
      with self.subTest(offset=offset):
        output = _convert(_modify_sprites([{"num": 128, "size": 2, "offset": offset}]) + "\n\n" + _random_body(3))
        self.assertNotIn("param[", output)
        self.assertIn("ModifySprites entry not applied", output)
        self.assertIn(f"offset {offset}", output)
        self.assertIn("Valid result offsets: 7, 9, 11", output)

  def test_random_switch_rejects_wrong_size(self) -> None:
    for size in (0, 1, 3, 129, 131):
      with self.subTest(size=size):
        output = _convert(_modify_sprites([{"num": 128, "size": size, "offset": 7}]) + "\n\n" + _random_body(3))
        self.assertNotIn("param[", output)
        self.assertIn("size must be 2 or 0x82", output)
        self.assertIn(f"got {size}", output)
        self.assertIn("Valid result offsets: 7, 9, 11", output)

  def test_random_switch_size_130_adds_parameter(self) -> None:
    source = (
      _modify_sprites(
        [
          {"num": 126, "size": 130, "offset": 7},
          {"num": 125, "size": 130, "offset": 9},
          {"num": 124, "size": 130, "offset": 11},
        ]
      )
      + "\n\n"
      + _random_body(3)
    )
    output = _convert(source)
    self.assertIn("1: 0 + param[0x7E];", output)
    self.assertIn("1: 0 + param[0x7D];", output)
    self.assertIn("1: 0 + param[0x7C];", output)
    self.assertNotIn("ModifySprites entry not applied", output)

  def test_random_switch_valid_and_invalid_entries_do_not_shift_mapping(self) -> None:
    source = (
      _modify_sprites(
        [
          {"num": 126, "size": 2, "offset": 7},
          {"num": 125, "size": 2, "offset": 99},
          {"num": 124, "size": 2, "offset": 11},
        ]
      )
      + "\n\n"
      + _random_body(3)
    )
    output = _convert(source)
    self.assertIn("1: param[0x7E];", output)
    self.assertIn("1: param[0x7C];", output)
    self.assertNotIn("param[0x7D]", output)
    self.assertIn("offset 99", output)
    self.assertIn("Valid result offsets: 7, 9, 11", output)

  def test_random_switch_wrong_size_does_not_block_valid_entry(self) -> None:
    source = (
      _modify_sprites(
        [
          {"num": 126, "size": 1, "offset": 7},
          {"num": 125, "size": 2, "offset": 9},
        ]
      )
      + "\n\n"
      + _random_body(3)
    )
    output = _convert(source)
    self.assertIn("1: return 0;", output)
    self.assertIn("1: param[0x7D];", output)
    self.assertNotIn("param[0x7E]", output)
    self.assertIn("size must be 2 or 0x82", output)

  def test_random_switch_without_modify_sprites_keeps_groups(self) -> None:
    source = """RandomSwitch(
    feature=TRAIN,
    triggers=1,
    groups=[CB(0), CB(1), CB(2)],
)"""
    output = _convert(source)
    self.assertIn("bitmask(0x1)", output)
    self.assertIn("1: return 0;", output)
    self.assertIn("1: return 1;", output)
    self.assertIn("1: return 2;", output)
    self.assertNotIn("param[", output)
    self.assertNotIn("ModifySprites entry not applied", output)


if __name__ == "__main__":
  unittest.main()
