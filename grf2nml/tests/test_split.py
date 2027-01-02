"""Tests for --split PNML per-object output."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from grf2nml.converter import convert


def _run_convert_with_split(source: str, split_dir: str | None = None) -> str:
  """Run convert on source and return standard output text.

  If split_dir is given, also generates split files in that directory.
  """
  with tempfile.TemporaryDirectory() as tmp:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "output.nml"
    input_path.write_text(source, encoding="utf-8")
    split_path = Path(tmp) / split_dir if split_dir else None
    convert(str(input_path), str(output_path), split_dir=str(split_path) if split_path else None)
    return output_path.read_text(encoding="utf-8")


def _read_split_file(split_dir: str, fname: str, tmp_base: str) -> str:
  path = Path(tmp_base) / split_dir / fname
  return path.read_text(encoding="utf-8")


def _switch(
  name: str,
  default: str | None,
  ranges: dict[int, str] | None = None,
  feature: str = "HOUSE",
) -> str:
  range_text = "" if ranges is None else f", ranges={ranges}"
  default_text = "" if default is None else f", default={default}"
  return (
    f"{name} = Switch(feature={feature}, ref_id=240, related_scope=False, "
    f"code='current_callback'{range_text}{default_text})"
  )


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
  lines = []
  lines.append("DefineMultiple(feature=HOUSE, first_id=" + str(first_id) + ", count=" + str(count) + ", props={")
  for key, value in props.items():
    lines.append(f"    '{key}': {value},")
  lines.append("})")
  return "\n".join(lines)


def _define_house(item_id: int, substitute: int) -> str:
  return f"Define(feature=HOUSE, id={item_id}, props={{'substitute': {substitute}, 'population': 140}})"


def _define_industry(industry_id: int) -> str:
  return f"Define(feature=INDUSTRY, id={industry_id}, props={{'special_flags': 0, 'production_flags': 1}})"


def _define_industry_tile(tile_id: int) -> str:
  return f"Define(feature=INDUSTRY_TILE, id={tile_id}, props={{'flags': 0}})"


def _action3(ids: list[int], default: str, feature: str = "HOUSE") -> str:
  return f"Action3(feature={feature}, ids={ids}, default={default})"


def _define_train(item_id: int, speed: int = 80) -> str:
  return f"Define(feature=TRAIN, id={item_id}, props={{'speed': {speed}}})"


def _define_train_multiple(first_id: int, speeds: list[int]) -> str:
  speed_list = ", ".join(str(speed) for speed in speeds)
  return f"DefineMultiple(feature=TRAIN, first_id={first_id}, count={len(speeds)}, props={{'speed': [{speed_list}]}})"


def _switch_train(name: str, default: str = "CB(10)") -> str:
  return (
    f"{name} = Switch(feature=TRAIN, ref_id=240, related_scope=False, "
    f"code='current_callback', ranges={{}}, default={default})"
  )


def _action3_train(ids: list[int], default: str) -> str:
  return f"Action3(feature=TRAIN, ids={ids}, default={default})"


class SplitCLITests(unittest.TestCase):
  """Tests for --split flag and directory handling."""

  def test_without_split_unchanged(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _switch("ref_master", "CB(10)"),
        _action3([8], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      input_path = Path(tmp) / "input.py"
      output_path = Path(tmp) / "output.nml"
      input_path.write_text(source, encoding="utf-8")
      convert(str(input_path), str(output_path))
      without_split = output_path.read_bytes()

      output_path2 = Path(tmp) / "output2.nml"
      convert(str(input_path), str(output_path2), split_dir=str(Path(tmp) / "split"))
      with_split = output_path2.read_bytes()

    self.assertEqual(without_split, with_split)

  def test_split_creates_directory(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _switch("ref_master", "CB(10)"),
        _action3([8], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      input_path = Path(tmp) / "input.py"
      output_path = Path(tmp) / "output.nml"
      split_dir = Path(tmp) / "new_split_dir"
      input_path.write_text(source, encoding="utf-8")
      convert(str(input_path), str(output_path), split_dir=str(split_dir))
      self.assertTrue(split_dir.is_dir())

  def test_split_existing_directory(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _switch("ref_master", "CB(10)"),
        _action3([8], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      input_path = Path(tmp) / "input.py"
      output_path = Path(tmp) / "output.nml"
      split_dir = Path(tmp) / "split"
      split_dir.mkdir()
      (split_dir / "unrelated.txt").write_text("keep me", encoding="utf-8")
      input_path.write_text(source, encoding="utf-8")
      convert(str(input_path), str(output_path), split_dir=str(split_dir))
      self.assertTrue((split_dir / "unrelated.txt").exists())
      self.assertEqual((split_dir / "unrelated.txt").read_text(encoding="utf-8"), "keep me")

  def test_split_generates_all_pnml(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _switch("ref_master", "CB(10)"),
        _action3([8], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      input_path = Path(tmp) / "input.py"
      output_path = Path(tmp) / "output.nml"
      split_dir = Path(tmp) / "split"
      input_path.write_text(source, encoding="utf-8")
      convert(str(input_path), str(output_path), split_dir=str(split_dir))
      self.assertTrue((split_dir / "all.pnml").exists())


class SplitHouseTests(unittest.TestCase):
  """Tests for house splitting."""

  def _run(self, source: str, tmp: str) -> dict[str, str]:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "output.nml"
    split_dir = Path(tmp) / "split"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path), split_dir=str(split_dir))
    files = {}
    for f in split_dir.iterdir():
      if f.name.startswith("."):
        continue
      files[f.name] = f.read_text(encoding="utf-8")
    return files

  def test_single_house_in_own_file(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _switch("ref_master", "CB(10)"),
        _action3([8], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("house_8.pnml", files)
      content = files["house_8.pnml"]
      self.assertIn("item(FEAT_HOUSES, house_8", content)
      self.assertIn("default: return 10;", content)
      self.assertIn("switch(FEAT_HOUSES", content)

  def test_house_properties_and_graphics_in_one_file(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _switch("ref_master", "CB(10)"),
        _action3([8], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      content = files["house_8.pnml"]
      self.assertIn("substitute: 0;", content)
      self.assertIn("population: 140;", content)
      self.assertIn("graphics {", content)
      self.assertIn("default: return 10;", content)

  def test_multi_tile_house_one_file(self) -> None:
    source = "\n".join(
      [
        _switch("ref_master", "CB(10)"),
        _switch("ref_slave", "CB(20)"),
        _define_multiple(8, [74, 75]),
        _action3([8], "ref_master"),
        _action3([9], "ref_slave"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("house_8.pnml", files)
      self.assertNotIn("house_9.pnml", files)
      content = files["house_8.pnml"]
      self.assertIn("graphics_west: return 20;", content)
      self.assertIn("substitute: 74;", content)

  def test_slave_no_separate_file(self) -> None:
    source = "\n".join(
      [
        _switch("ref_master", "CB(10)"),
        _switch("ref_slave", "CB(20)"),
        _define_multiple(8, [7, 8]),
        _action3([8], "ref_master"),
        _action3([9], "ref_slave"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertNotIn("house_9.pnml", files)
      self.assertIn("house_8.pnml", files)

  def test_multiple_houses_separate_files(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _define_house(9, 7),
        _switch("ref_master_8", "CB(10)"),
        _switch("ref_master_9", "CB(20)"),
        _action3([8], "ref_master_8"),
        _action3([9], "ref_master_9"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("house_8.pnml", files)
      self.assertIn("house_9.pnml", files)
      self.assertIn("default: return 10;", files["house_8.pnml"])
      self.assertIn("default: return 20;", files["house_9.pnml"])


class SplitIndustryTests(unittest.TestCase):
  """Tests for industry splitting."""

  def _run(self, source: str, tmp: str) -> dict[str, str]:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "output.nml"
    split_dir = Path(tmp) / "split"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path), split_dir=str(split_dir))
    files = {}
    for f in split_dir.iterdir():
      if f.name.startswith("."):
        continue
      files[f.name] = f.read_text(encoding="utf-8")
    return files

  def test_single_industry_in_own_file(self) -> None:
    source = "\n".join(
      [
        _define_industry(5),
        _switch("ref_ind", "CB(1)", feature="INDUSTRY"),
        _action3([5], "ref_ind", feature="INDUSTRY"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("industry_5.pnml", files)
      content = files["industry_5.pnml"]
      self.assertIn("item(FEAT_INDUSTRIES, industry_5", content)

  def test_multiple_industries_separate_files(self) -> None:
    source = "\n".join(
      [
        _define_industry(5),
        _define_industry(6),
        _switch("ref_ind_5", "CB(1)", feature="INDUSTRY"),
        _switch("ref_ind_6", "CB(2)", feature="INDUSTRY"),
        _action3([5], "ref_ind_5", feature="INDUSTRY"),
        _action3([6], "ref_ind_6", feature="INDUSTRY"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("industry_5.pnml", files)
      self.assertIn("industry_6.pnml", files)


class SplitIndustryTileTests(unittest.TestCase):
  """Tests for industry tile splitting."""

  def _run(self, source: str, tmp: str) -> dict[str, str]:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "output.nml"
    split_dir = Path(tmp) / "split"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path), split_dir=str(split_dir))
    files = {}
    for f in split_dir.iterdir():
      if f.name.startswith("."):
        continue
      files[f.name] = f.read_text(encoding="utf-8")
    return files

  def test_single_industry_tile_in_own_file(self) -> None:
    source = "\n".join(
      [
        _define_industry_tile(3),
        _switch("ref_tile", "CB(1)", feature="INDUSTRY_TILE"),
        _action3([3], "ref_tile", feature="INDUSTRY_TILE"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("industry_tile_3.pnml", files)
      content = files["industry_tile_3.pnml"]
      self.assertIn("item(FEAT_INDUSTRYTILES, industry_tile_3", content)

  def test_multiple_industry_tiles_separate_files(self) -> None:
    source = "\n".join(
      [
        _define_industry_tile(3),
        _define_industry_tile(4),
        _switch("ref_tile_3", "CB(1)", feature="INDUSTRY_TILE"),
        _switch("ref_tile_4", "CB(2)", feature="INDUSTRY_TILE"),
        _action3([3], "ref_tile_3", feature="INDUSTRY_TILE"),
        _action3([4], "ref_tile_4", feature="INDUSTRY_TILE"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("industry_tile_3.pnml", files)
      self.assertIn("industry_tile_4.pnml", files)


class SplitTrainTests(unittest.TestCase):
  """Tests for train splitting."""

  def _run(self, source: str, tmp: str) -> dict[str, str]:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "output.nml"
    split_dir = Path(tmp) / "split"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path), split_dir=str(split_dir))
    files = {}
    for f in split_dir.iterdir():
      if f.name.startswith("."):
        continue
      files[f.name] = f.read_text(encoding="utf-8")
    return files

  def test_single_train_in_own_file(self) -> None:
    source = "\n".join(
      [
        _define_train(5, 80),
        _switch_train("ref_train_5"),
        _action3_train([5], "ref_train_5"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("train_5.pnml", files)
      content = files["train_5.pnml"]
      self.assertIn("item(FEAT_TRAINS, train_5, 5)", content)
      self.assertIn("speed: 80 km/h;", content)
      self.assertIn("switch(FEAT_TRAINS, SELF, ref_train_5", content)
      self.assertIn("item(FEAT_TRAINS, item_5)", content)
      self.assertNotIn("shared_train.pnml", files)
      self.assertIn('#include "train_5.pnml"', files["all.pnml"])

  def test_train_define_multiple_range_in_first_file(self) -> None:
    source = "\n".join(
      [
        _switch_train("ref_train_5"),
        _define_train_multiple(5, [80, 90]),
        _action3_train([5, 6], "ref_train_5"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("train_5.pnml", files)
      self.assertNotIn("train_6.pnml", files)
      content = files["train_5.pnml"]
      self.assertIn("item(FEAT_TRAINS, train_5, 5)", content)
      self.assertIn("item(FEAT_TRAINS, train_6, 6)", content)
      self.assertIn("speed: 80 km/h;", content)
      self.assertIn("speed: 90 km/h;", content)
      self.assertIn("item(FEAT_TRAINS, item_5)", content)
      self.assertIn("item(FEAT_TRAINS, item_6)", content)
      self.assertEqual(files["all.pnml"].count('#include "train_5.pnml"'), 1)

  def test_train_action3_outside_range_gets_own_file(self) -> None:
    source = "\n".join(
      [
        _switch_train("ref_train_5"),
        _define_train_multiple(5, [80, 90]),
        _action3_train([5, 7], "ref_train_5"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("train_5.pnml", files)
      self.assertIn("train_7.pnml", files)
      self.assertIn("shared_group_train_1.pnml", files)
      self.assertNotIn("shared_train.pnml", files)
      train5 = files["train_5.pnml"]
      train7 = files["train_7.pnml"]
      shared = files["shared_group_train_1.pnml"]
      self.assertIn("item(FEAT_TRAINS, train_5, 5)", train5)
      self.assertIn("item(FEAT_TRAINS, train_6, 6)", train5)
      self.assertIn("item(FEAT_TRAINS, item_5)", train5)
      self.assertNotIn("item(FEAT_TRAINS, item_7)", train5)
      self.assertIn("item(FEAT_TRAINS, item_7, 7)", train7)
      self.assertNotIn("item(FEAT_TRAINS, train_", train7)
      self.assertIn("switch(FEAT_TRAINS, SELF, ref_train_5", shared)
      self.assertNotIn("switch(FEAT_TRAINS, SELF, ref_train_5", train5)
      self.assertNotIn("switch(FEAT_TRAINS, SELF, ref_train_5", train7)
      all_content = files["all.pnml"]
      self.assertLess(
        all_content.index('#include "shared_group_train_1.pnml"'),
        all_content.index('#include "train_5.pnml"'),
      )
      self.assertLess(
        all_content.index('#include "train_5.pnml"'),
        all_content.index('#include "train_7.pnml"'),
      )

  def test_two_trains_shared_switch_gets_train_group_file(self) -> None:
    source = "\n".join(
      [
        _define_train(5, 80),
        _define_train(6, 90),
        _switch_train("ref_shared"),
        _action3_train([5], "ref_shared"),
        _action3_train([6], "ref_shared"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("shared_group_train_1.pnml", files)
      self.assertNotIn("shared_train.pnml", files)
      self.assertIn("switch(FEAT_TRAINS, SELF, ref_shared", files["shared_group_train_1.pnml"])
      self.assertIn("item(FEAT_TRAINS, train_5, 5)", files["train_5.pnml"])
      self.assertIn("item(FEAT_TRAINS, train_6, 6)", files["train_6.pnml"])
      self.assertNotIn("switch(FEAT_TRAINS, SELF, ref_shared", files["train_5.pnml"])
      self.assertNotIn("switch(FEAT_TRAINS, SELF, ref_shared", files["train_6.pnml"])
      all_content = files["all.pnml"]
      self.assertEqual(all_content.count('#include "shared_group_train_1.pnml"'), 1)
      self.assertLess(
        all_content.index('#include "shared_group_train_1.pnml"'),
        all_content.index('#include "train_5.pnml"'),
      )
      self.assertLess(
        all_content.index('#include "train_5.pnml"'),
        all_content.index('#include "train_6.pnml"'),
      )

  def test_purchase_map_callback_and_dependencies_follow_train_owner(self) -> None:
    source = "\n".join(
      [
        _define_train(8),
        (
          "ref_240_8 = Switch(feature=TRAIN, ref_id=240, related_scope=False, "
          "code='current_callback', ranges={}, default=CB(0))"
        ),
        (
          "ref_54_8 = Switch(feature=TRAIN, ref_id=54, related_scope=False, "
          "code='1', ranges={0: ref_55_8}, default=CB(4))"
        ),
        "ref_55_8 = Switch(feature=TRAIN, ref_id=55, related_scope=False, code='1', ranges={}, default=CB(5))",
        "Action3(feature=TRAIN, ids=[8], maps={0xFF: ref_54_8}, default=ref_240_8)",
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)

    train_content = files["train_8.pnml"]
    shared_content = files.get("shared.pnml", "")
    self.assertIn("purchase: cb_purchase_switch_veh_ref_54_8;", train_content)
    self.assertIn("switch(FEAT_TRAINS, SELF, cb_purchase_switch_veh_ref_54_8, 1)", train_content)
    self.assertIn("switch(FEAT_TRAINS, SELF, cb_purchase_switch_veh_ref_55_8, 1)", train_content)
    self.assertNotIn("cb_purchase_switch_veh_ref_54_8", shared_content)
    self.assertNotIn("cb_purchase_switch_veh_ref_55_8", shared_content)

  def test_switch_ref_call_uses_weak_source_context_and_train_file(self) -> None:
    source = "\n".join(
      [
        _define_train(44),
        (
          "ref_0_44 = Switch(feature=TRAIN, ref_id=0, related_scope=False, "
          "code='ref_57_3()', ranges={0xFFFF: ref_30_2}, default=ref_60_7)"
        ),
        (
          "ref_1_44 = Switch(feature=TRAIN, ref_id=1, related_scope=False, code='ref_57_3()', ranges={}, default=CB(0))"
        ),
        "ref_57_3 = Switch(feature=TRAIN, ref_id=57, related_scope=False, code='1', ranges={}, default=CB(4))",
        "ref_30_2 = Switch(feature=TRAIN, ref_id=30, related_scope=False, code='1', ranges={}, default=CB(5))",
        "ref_60_7 = Switch(feature=TRAIN, ref_id=60, related_scope=False, code='1', ranges={}, default=CB(6))",
        (
          "sub = Switch(feature=TRAIN, ref_id=1, related_scope=False, "
          "code='getbits(extra_callback_info1, 0, 8)', ranges={0x21: ref_0_44, 0x09: ref_1_44}, default=CB(0))"
        ),
        (
          "disp = Switch(feature=TRAIN, ref_id=3, related_scope=False, "
          "code='current_callback', ranges={0x36: sub, 0x16: ref_57_3}, default=CB(0))"
        ),
        _action3_train([44], "disp"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)

    train_content = files["train_44.pnml"]
    shared_content = files.get("shared.pnml", "")
    self.assertIn("cb_length_switch_veh_ref_0_44", train_content)
    self.assertIn("cb_speed_switch_veh_ref_1_44", train_content)
    self.assertIn("switch(FEAT_TRAINS, SELF, cb_articulated_part_switch_veh_ref_57_3, 1)", train_content)
    self.assertNotIn("ref_57_3", shared_content)
    self.assertNotIn("cb_articulated_part_switch_veh_ref_57_3", shared_content)

  def test_switch_ref_call_weak_only_in_speed_context(self) -> None:
    source = "\n".join(
      [
        _define_train(44),
        "ref_57_3 = Switch(feature=TRAIN, ref_id=57, related_scope=False, code='1', ranges={}, default=CB(4))",
        (
          "ref_0_44 = Switch(feature=TRAIN, ref_id=0, related_scope=False, code='ref_57_3()', ranges={}, default=CB(0))"
        ),
        (
          "sub = Switch(feature=TRAIN, ref_id=1, related_scope=False, "
          "code='getbits(extra_callback_info1, 0, 8)', ranges={0x09: ref_0_44}, default=CB(0))"
        ),
        "disp = Switch(feature=TRAIN, ref_id=3, related_scope=False, code='current_callback', ranges={0x36: sub}, default=CB(0))",
        _action3_train([44], "disp"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)

    train_content = files["train_44.pnml"]
    self.assertIn("cb_speed_switch_veh_ref_57_3", train_content)
    self.assertNotIn("ambiguous callback contexts", train_content)
    self.assertNotIn("ref_57_3", files.get("shared.pnml", ""))

  def test_switch_ref_call_weak_default_does_not_override_strong_callback(self) -> None:
    source = "\n".join(
      [
        _define_train(44),
        "ref_58_3 = Switch(feature=TRAIN, ref_id=58, related_scope=False, code='1', ranges={}, default=CB(5))",
        ("ref_0_44 = Switch(feature=TRAIN, ref_id=0, related_scope=False, code='1', ranges={}, default=ref_58_3())"),
        (
          "sub = Switch(feature=TRAIN, ref_id=1, related_scope=False, "
          "code='getbits(extra_callback_info1, 0, 8)', ranges={0x21: ref_0_44}, default=CB(0))"
        ),
        (
          "disp = Switch(feature=TRAIN, ref_id=3, related_scope=False, "
          "code='current_callback', ranges={0x36: sub, 0x16: ref_58_3}, default=CB(0))"
        ),
        _action3_train([44], "disp"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)

    train_content = files["train_44.pnml"]
    self.assertIn("cb_articulated_part_switch_veh_ref_58_3", train_content)
    self.assertNotIn("ambiguous callback contexts", train_content)

  def test_switch_ref_call_weak_range_value_does_not_override_strong_callback(self) -> None:
    source = "\n".join(
      [
        _define_train(44),
        "ref_59_3 = Switch(feature=TRAIN, ref_id=59, related_scope=False, code='1', ranges={}, default=CB(6))",
        (
          "ref_0_44 = Switch(feature=TRAIN, ref_id=0, related_scope=False, "
          "code='1', ranges={0: ref_59_3()}, default=CB(0))"
        ),
        (
          "sub = Switch(feature=TRAIN, ref_id=1, related_scope=False, "
          "code='getbits(extra_callback_info1, 0, 8)', ranges={0x21: ref_0_44}, default=CB(0))"
        ),
        (
          "disp = Switch(feature=TRAIN, ref_id=3, related_scope=False, "
          "code='current_callback', ranges={0x36: sub, 0x16: ref_59_3}, default=CB(0))"
        ),
        _action3_train([44], "disp"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)

    train_content = files["train_44.pnml"]
    self.assertIn("cb_articulated_part_switch_veh_ref_59_3", train_content)
    self.assertNotIn("ambiguous callback contexts", train_content)

  def test_switch_numeric_call_resolves_weak_source_context(self) -> None:
    source = """ref_4_5 = Switch(feature=TRAIN, ref_id=4, related_scope=False, code='1', ranges={}, default=CB(40))
ref_3_5 = Switch(feature=TRAIN, ref_id=3, related_scope=False, code='call(4)', ranges={}, default=CB(30))
ref_2_5 = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='current_callback', ranges={}, default=ref_3_5)
Action3(feature=TRAIN, wagon_override=False, ids=[2], maps={}, default=ref_2_5)"""
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)

    train_content = files["train_2.pnml"]
    self.assertIn("cb_default_switch_veh_ref_4_5", train_content)
    self.assertIn("cb_default_switch_veh_ref_3_5", train_content)
    self.assertIn("ref_4_5()", train_content)
    self.assertNotIn("Switch ref_4_5: no callback name", train_content)
    self.assertNotIn("shared.pnml", files)

  def test_generic_sprite_layouts_have_independent_owners(self) -> None:
    source = """Action1(feature=TRAIN, set_count=2, sprite_count=1, first_set=None)
train_165_png = ImageFile('resources/train_165.png')
g.add(FileSprite(train_165_png, 5, 5, 8, 17, xofs=-3, yofs=-12, zoom=ZOOM_NORMAL))
g.add(FileSprite(train_165_png, 23, 5, 15, 14, xofs=-8, yofs=-9, zoom=ZOOM_NORMAL))

ref_50_4 = GenericSpriteLayout(feature=TRAIN, ref_id=50, ent1=(0,), ent2=(0,))
ref_51_4 = GenericSpriteLayout(feature=TRAIN, ref_id=51, ent1=(1,), ent2=(1,))
ref_52_4 = GenericSpriteLayout(feature=TRAIN, ref_id=52, ent1=(1,), ent2=(1,))

ref_50_5 = Switch(feature=TRAIN, ref_id=50, related_scope=False, code='1',
                  ranges={(1, 0): CB(0)}, default=ref_50_4)
Action3(feature=TRAIN, wagon_override=False, ids=[723], maps={}, default=ref_50_5)

ref_51_5 = Switch(feature=TRAIN, ref_id=51, related_scope=False, code='1',
                  ranges={(1, 0): CB(0)}, default=ref_51_4)
Action3(feature=TRAIN, wagon_override=False, ids=[724], maps={}, default=ref_51_5)
Action3(feature=TRAIN, wagon_override=False, ids=[725], maps={}, default=ref_51_5)"""
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)

    self.assertIn("train_723.pnml", files)
    self.assertIn("shared_group_train_2.pnml", files)
    self.assertIn("spritegroup ref_50_4", files["train_723.pnml"])
    self.assertIn("spritegroup ref_51_4", files["shared_group_train_2.pnml"])
    self.assertNotIn("spritegroup ref_50_4", files.get("shared_group_train_2.pnml", ""))
    self.assertNotIn("spritegroup ref_51_4", files.get("train_723.pnml", ""))
    self.assertIn("train_165_0_sprites", files["train_723.pnml"])
    self.assertIn("train_165_1_sprites", files["shared_group_train_2.pnml"])
    self.assertNotIn("train_165_0_sprites", files.get("shared_group_train_2.pnml", ""))
    self.assertNotIn("train_165_1_sprites", files.get("train_723.pnml", ""))
    self.assertNotIn("train_165_0_sprites", files.get("shared_group_train_1.pnml", ""))

  def test_nested_dependencies_are_grouped_by_exact_train_owners(self) -> None:
    source = "\n".join(
      [
        *(_define_train(train_id, 80 + train_id) for train_id in range(5, 9)),
        "shared_leaf_56 = Switch(feature=TRAIN, ref_id=105, related_scope=False, code='1', ranges={}, default=CB(1))",
        (
          "shared_root_56 = Switch(feature=TRAIN, ref_id=104, related_scope=False, "
          "code='1', ranges={1: shared_leaf_56}, default=CB(0))"
        ),
        (
          "middle_5 = Switch(feature=TRAIN, ref_id=103, related_scope=False, "
          "code='1', ranges={1: shared_root_56}, default=CB(0))"
        ),
        (
          "outer_5 = Switch(feature=TRAIN, ref_id=102, related_scope=False, "
          "code='1', ranges={1: middle_5}, default=CB(0))"
        ),
        "shared_leaf_78 = Switch(feature=TRAIN, ref_id=108, related_scope=False, code='1', ranges={}, default=CB(1))",
        (
          "shared_root_78 = Switch(feature=TRAIN, ref_id=107, related_scope=False, "
          "code='1', ranges={1: shared_leaf_78}, default=CB(0))"
        ),
        _action3_train([5], "outer_5"),
        _action3_train([6], "shared_root_56"),
        _action3_train([7], "shared_root_78"),
        _action3_train([8], "shared_root_78"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)

    first_group = files["shared_group_train_1.pnml"]
    second_group = files["shared_group_train_2.pnml"]
    self.assertIn("shared_root_56", first_group)
    self.assertIn("shared_leaf_56", first_group)
    self.assertIn("shared_root_78", second_group)
    self.assertIn("shared_leaf_78", second_group)
    self.assertNotIn("middle_5", first_group)
    self.assertNotIn("outer_5", first_group)
    self.assertNotIn("shared_train.pnml", files)
    self.assertNotIn("shared.pnml", files)
    all_content = files["all.pnml"]
    self.assertLess(
      all_content.index('#include "shared_group_train_1.pnml"'),
      all_content.index('#include "shared_group_train_2.pnml"'),
    )
    self.assertLess(
      all_content.index('#include "shared_group_train_2.pnml"'),
      all_content.index('#include "train_5.pnml"'),
    )

  def test_train_no_climate_define_multiple_all_disabled_in_range_file(self) -> None:
    source = "\n".join(
      [
        _switch_train("ref_train_5"),
        (
          "DefineMultiple(feature=TRAIN, first_id=5, count=2, props={"
          "'climates_available': [grf.NO_CLIMATE, grf.NO_CLIMATE]})"
        ),
        _action3_train([5, 6], "ref_train_5"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("train_5.pnml", files)
      self.assertNotIn("train_6.pnml", files)
      content = files["train_5.pnml"]
      self.assertIn("disable_item(FEAT_TRAINS, 5, 6);", content)
      self.assertNotIn("item(FEAT_TRAINS, train_", content)
      self.assertIn("item(FEAT_TRAINS, item_5", content)
      self.assertIn("item(FEAT_TRAINS, item_6", content)

  def test_train_mixed_define_multiple_keeps_items_in_range_file(self) -> None:
    source = "\n".join(
      [
        _switch_train("ref_train_5"),
        (
          "DefineMultiple(feature=TRAIN, first_id=5, count=2, props={"
          "'climates_available': [grf.NO_CLIMATE, 0x0F], "
          "'cargo_capacity': [20, 30]})"
        ),
        _action3_train([5, 6], "ref_train_5"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      content = files["train_5.pnml"]
      self.assertIn("item(FEAT_TRAINS, train_5, 5)", content)
      self.assertIn("item(FEAT_TRAINS, train_6, 6)", content)
      self.assertIn("climates_available: NO_CLIMATE;", content)
      self.assertIn(
        "climates_available: bitmask(CLIMATE_TEMPERATE, CLIMATE_ARCTIC, CLIMATE_TROPIC, CLIMATE_TOYLAND);",
        content,
      )
      self.assertIn("cargo_capacity: 20;", content)
      self.assertIn("cargo_capacity: 30;", content)
      self.assertNotIn("disable_item(FEAT_TRAINS", content)

  def test_train_standard_output_unchanged_with_split(self) -> None:
    source = "\n".join(
      [
        _define_train(5, 80),
        _define_train(6, 90),
        _switch_train("ref_shared"),
        _action3_train([5], "ref_shared"),
        _action3_train([6], "ref_shared"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      input_path = Path(tmp) / "input.py"
      output_path = Path(tmp) / "output.nml"
      input_path.write_text(source, encoding="utf-8")
      convert(str(input_path), str(output_path))
      without_split = output_path.read_bytes()

      output_path2 = Path(tmp) / "output2.nml"
      convert(str(input_path), str(output_path2), split_dir=str(Path(tmp) / "split"))
      with_split = output_path2.read_bytes()

    self.assertEqual(without_split, with_split)


class SplitSharedTests(unittest.TestCase):
  """Tests for shared dependencies."""

  def _run(self, source: str, tmp: str) -> dict[str, str]:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "output.nml"
    split_dir = Path(tmp) / "split"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path), split_dir=str(split_dir))
    files = {}
    for f in split_dir.iterdir():
      if f.name.startswith("."):
        continue
      files[f.name] = f.read_text(encoding="utf-8")
    return files

  def test_two_houses_shared_switch_shared_house(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _define_house(9, 7),
        _switch("ref_shared", "CB(10)"),
        _action3([8], "ref_shared"),
        _action3([9], "ref_shared"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("shared_house.pnml", files)
      self.assertIn("switch(FEAT_HOUSES", files["shared_house.pnml"])
      self.assertIn("house_8.pnml", files)
      self.assertIn("house_9.pnml", files)
      self.assertNotIn("switch(FEAT_HOUSES", files["house_8.pnml"])
      self.assertNotIn("switch(FEAT_HOUSES", files["house_9.pnml"])

  def test_two_houses_shared_layout_shared_house(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _define_house(9, 7),
        "ref_layout = ExtendedSpriteLayout(feature=HOUSE, ground={0: sprite(0)})",
        _action3([8], "ref_layout"),
        _action3([9], "ref_layout"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("shared_house.pnml", files)

  def test_two_industries_shared_switch_shared_industry(self) -> None:
    source = "\n".join(
      [
        _define_industry(5),
        _define_industry(6),
        _switch("ref_shared", "CB(1)", feature="INDUSTRY"),
        _action3([5], "ref_shared", feature="INDUSTRY"),
        _action3([6], "ref_shared", feature="INDUSTRY"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("shared_industry.pnml", files)
      self.assertIn("switch(FEAT_INDUSTRIES", files["shared_industry.pnml"])

  def test_two_industry_tiles_shared_switch_shared_industry_tile(self) -> None:
    source = "\n".join(
      [
        _define_industry_tile(3),
        _define_industry_tile(4),
        _switch("ref_shared", "CB(1)", feature="INDUSTRY_TILE"),
        _action3([3], "ref_shared", feature="INDUSTRY_TILE"),
        _action3([4], "ref_shared", feature="INDUSTRY_TILE"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("shared_industry_tile.pnml", files)
      self.assertIn("switch(FEAT_INDUSTRYTILES", files["shared_industry_tile.pnml"])

  def test_house_industry_shared_switch_shared(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _define_industry(5),
        _switch("ref_shared", "CB(10)"),
        _action3([8], "ref_shared"),
        _action3([5], "ref_shared", feature="INDUSTRY"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("shared.pnml", files)
      self.assertIn("switch(FEAT_HOUSES", files["shared.pnml"])
      self.assertNotIn("switch(FEAT_HOUSES", files.get("shared_house.pnml", ""))
      self.assertNotIn("switch(FEAT_HOUSES", files.get("shared_industry.pnml", ""))

  def test_house_industry_tile_shared_switch_shared(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _define_industry_tile(3),
        _switch("ref_shared", "CB(10)"),
        _action3([8], "ref_shared"),
        _action3([3], "ref_shared", feature="INDUSTRY_TILE"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("shared.pnml", files)
      self.assertIn("switch(FEAT_HOUSES", files["shared.pnml"])

  def test_industry_industry_tile_shared_switch_shared(self) -> None:
    source = "\n".join(
      [
        _define_industry(5),
        _define_industry_tile(3),
        _switch("ref_shared", "CB(1)", feature="INDUSTRY"),
        _action3([5], "ref_shared", feature="INDUSTRY"),
        _action3([3], "ref_shared", feature="INDUSTRY_TILE"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("shared.pnml", files)
      self.assertIn("switch(FEAT_INDUSTRIES", files["shared.pnml"])

  def test_all_three_categories_shared_switch_shared(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _define_industry(5),
        _define_industry_tile(3),
        _switch("ref_shared", "CB(10)"),
        _action3([8], "ref_shared"),
        _action3([5], "ref_shared", feature="INDUSTRY"),
        _action3([3], "ref_shared", feature="INDUSTRY_TILE"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("shared.pnml", files)
      content = files["shared.pnml"]
      self.assertIn("switch(FEAT_HOUSES", content)


class SplitIndirectTests(unittest.TestCase):
  """Tests for indirect dependencies."""

  def _run(self, source: str, tmp: str) -> dict[str, str]:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "output.nml"
    split_dir = Path(tmp) / "split"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path), split_dir=str(split_dir))
    files = {}
    for f in split_dir.iterdir():
      if f.name.startswith("."):
        continue
      files[f.name] = f.read_text(encoding="utf-8")
    return files

  def test_indirect_deps_shared_house(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _define_house(9, 7),
        _switch("ref_a", "ref_c", feature="HOUSE"),
        _switch("ref_b", "ref_c", feature="HOUSE"),
        _switch("ref_c", "CB(10)", feature="HOUSE"),
        _action3([8], "ref_a"),
        _action3([9], "ref_b"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("shared_house.pnml", files)
      content = files["shared_house.pnml"]
      self.assertIn("switch(FEAT_HOUSES", content)
      self.assertIn("return 10;", content)
      self.assertIn("switch(FEAT_HOUSES, SELF, ref_a", files["house_8.pnml"])
      self.assertIn("switch(FEAT_HOUSES, SELF, ref_b", files["house_9.pnml"])

  def test_indirect_deps_industry_moves_to_shared(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _define_house(9, 7),
        _define_industry(5),
        _switch("ref_a", "ref_c", feature="HOUSE"),
        _switch("ref_b", "ref_c", feature="HOUSE"),
        _switch("ref_c", "CB(10)", feature="HOUSE"),
        _switch("ref_ind", "ref_c", feature="INDUSTRY"),
        _action3([8], "ref_a"),
        _action3([9], "ref_b"),
        _action3([5], "ref_ind", feature="INDUSTRY"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("shared.pnml", files)
      self.assertIn("switch(FEAT_HOUSES", files["shared.pnml"])


class SplitGlobalTests(unittest.TestCase):
  """Tests for global elements without object owner."""

  def _run(self, source: str, tmp: str) -> dict[str, str]:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "output.nml"
    split_dir = Path(tmp) / "split"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path), split_dir=str(split_dir))
    files = {}
    for f in split_dir.iterdir():
      if f.name.startswith("."):
        continue
      files[f.name] = f.read_text(encoding="utf-8")
    return files

  def test_global_element_in_shared_pnml(self) -> None:
    source = "\n".join(
      [
        _switch("ref_global", "CB(10)"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("shared.pnml", files)
      self.assertIn("switch(FEAT_HOUSES", files["shared.pnml"])


class SplitNoDuplicatesTests(unittest.TestCase):
  """Tests for no duplicates and no lost elements."""

  def _run(self, source: str, tmp: str) -> dict[str, str]:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "output.nml"
    split_dir = Path(tmp) / "split"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path), split_dir=str(split_dir))
    files = {}
    for f in split_dir.iterdir():
      if f.name.startswith("."):
        continue
      files[f.name] = f.read_text(encoding="utf-8")
    return files

  def test_each_element_once(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _switch("ref_master", "CB(10)"),
        _action3([8], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      all_content = "\n".join(files.values())
      # The switch definition should appear exactly once
      switch_count = all_content.count("switch(FEAT_HOUSES, SELF, ref_master")
      self.assertEqual(switch_count, 1)

  def test_all_references_resolvable(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _switch("ref_master", "CB(10)"),
        _action3([8], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      house_content = files["house_8.pnml"]
      # The graphics block references ref_master which should be in the same file
      self.assertIn("ref_master", house_content)
      self.assertIn("switch(FEAT_HOUSES", house_content)


class SplitCycleTests(unittest.TestCase):
  """Tests for dependency cycles."""

  def _run(self, source: str, tmp: str) -> dict[str, str]:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "output.nml"
    split_dir = Path(tmp) / "split"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path), split_dir=str(split_dir))
    files = {}
    for f in split_dir.iterdir():
      if f.name.startswith("."):
        continue
      files[f.name] = f.read_text(encoding="utf-8")
    return files

  def test_cycle_completes_without_hang(self) -> None:
    # A self-referencing switch (cycle) should not cause infinite loop
    source = "\n".join(
      [
        _define_house(8, 0),
        (
          "ref_cycle = Switch(feature=HOUSE, ref_id=240, related_scope=False, "
          "code='current_callback', ranges={0: ref_cycle}, default=CB(10))"
        ),
        _action3([8], "ref_cycle"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("house_8.pnml", files)


class SplitAllPnmlTests(unittest.TestCase):
  """Tests for all.pnml include ordering."""

  def _run(self, source: str, tmp: str) -> dict[str, str]:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "output.nml"
    split_dir = Path(tmp) / "split"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path), split_dir=str(split_dir))
    files = {}
    for f in split_dir.iterdir():
      if f.name.startswith("."):
        continue
      files[f.name] = f.read_text(encoding="utf-8")
    return files

  def test_all_pnml_include_order(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _switch("ref_master", "CB(10)"),
        _action3([8], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      all_content = files["all.pnml"]
      lines = [l for l in all_content.splitlines() if l.startswith("#include")]
      # shared.pnml first (may be empty but still included if present)
      # Object files after shared files
      object_includes = [l for l in lines if "house_" in l]
      self.assertTrue(len(object_includes) > 0)
      self.assertIn('#include "house_8.pnml"', all_content)

  def test_all_pnml_no_duplicates(self) -> None:
    source = "\n".join(
      [
        _define_house(8, 0),
        _switch("ref_master", "CB(10)"),
        _action3([8], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      all_content = files["all.pnml"]
      # Each include appears exactly once
      for fname in files:
        if fname != "all.pnml":
          count = all_content.count(f'#include "{fname}"')
          self.assertEqual(count, 1)


class SplitManifestTests(unittest.TestCase):
  """Tests for stale file cleanup based on manifest."""

  def test_stale_files_removed_on_rerun(self) -> None:
    source1 = "\n".join(
      [
        _define_house(8, 0),
        _switch("ref_master", "CB(10)"),
        _action3([8], "ref_master"),
      ]
    )
    source2 = "\n".join(
      [
        _define_house(9, 7),
        _switch("ref_master2", "CB(20)"),
        _action3([9], "ref_master2"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      input_path = Path(tmp) / "input.py"
      output_path = Path(tmp) / "output.nml"
      split_dir = Path(tmp) / "split"

      input_path.write_text(source1, encoding="utf-8")
      convert(str(input_path), str(output_path), split_dir=str(split_dir))
      self.assertTrue((split_dir / "house_8.pnml").exists())

      input_path.write_text(source2, encoding="utf-8")
      convert(str(input_path), str(output_path), split_dir=str(split_dir))
      # house_8.pnml from previous run should be removed (not in new manifest)
      self.assertFalse((split_dir / "house_8.pnml").exists())
      self.assertTrue((split_dir / "house_9.pnml").exists())


class SplitChunkReuseTests(unittest.TestCase):
  """Tests for chunk reuse from standard generation in split files."""

  def _run(self, source: str, tmp: str, line_numbers: bool = False) -> dict[str, str]:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "output.nml"
    split_dir = Path(tmp) / "split"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path), split_dir=str(split_dir), line_numbers=line_numbers)
    files = {}
    for f in split_dir.iterdir():
      if f.name.startswith("."):
        continue
      files[f.name] = f.read_text(encoding="utf-8")
    return files

  def test_switch_chunk_reused_from_standard_generation(self) -> None:
    """Switch content in split files matches standard generation output."""
    source = "\n".join(
      [
        _define_house(8, 0),
        _switch("ref_master", "CB(10)"),
        _action3([8], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      # The switch appears in house_8.pnml (single owner -> own file)
      house_content = files["house_8.pnml"]
      self.assertIn("switch(FEAT_HOUSES, SELF, ref_master", house_content)
      self.assertIn("return 10;", house_content)

  def test_switch_in_shared_file_reused(self) -> None:
    """A switch shared by multiple houses is reused in shared_house.pnml."""
    source = "\n".join(
      [
        _define_house(8, 0),
        _define_house(9, 7),
        _switch("ref_shared", "CB(10)"),
        _action3([8], "ref_shared"),
        _action3([9], "ref_shared"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("shared_house.pnml", files)
      shared = files["shared_house.pnml"]
      self.assertIn("switch(FEAT_HOUSES, SELF, ref_shared", shared)
      self.assertIn("return 10;", shared)

  def test_modify_sprites_switch_chunk_and_line_numbers_are_reused(self) -> None:
    source = "\n".join(
      [
        _define_train(5, 80),
        "ModifySprites([{'num': 126, 'size': 2, 'offset': 11}])",
        (
          "ref_train_5 = Switch(feature=TRAIN, ref_id=247, related_scope=False, "
          "code='1', ranges={(1, 0): CB(0)}, default=CB(0))"
        ),
        _action3_train([5], "ref_train_5"),
        _define_house(8, 0),
        _switch("ref_house_8", "CB(10)"),
        _action3([8], "ref_house_8"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp, line_numbers=True)
      standard = (Path(tmp) / "output.nml").read_text(encoding="utf-8")
      split = files["train_5.pnml"]
      house_split = files["house_8.pnml"]

    def switch_chunk(output: str) -> str:
      marker = "/// line: 3\n"
      start = output.index(marker)
      end = output.find("\n/// line: ", start + len(marker))
      return output[start : end if end >= 0 else None].strip()

    self.assertIn("/// line: 1", split)
    self.assertIn("/// line: 4", split)
    self.assertIn("/// line: 5", house_split)
    self.assertIn("/// line: 7", house_split)
    self.assertIn("param[0x7E]", standard)
    self.assertIn("param[0x7E]", split)
    self.assertEqual(switch_chunk(standard), switch_chunk(split))

  def test_no_node_chunks_fallback(self) -> None:
    """generate_split_files works without node_chunks (backward compat)."""
    import grf2nml.split as split_module
    from grf2nml.parser import Node, parse_file
    from grf2nml.generator.references import build_action2_maps
    from grf2nml.generator.action3 import (
      collect_switch_callback_names,
      collect_object_callback_names,
      build_object_new_names,
      collect_switch_naming_diagnostics,
      build_house_graphics_data,
    )

    source = "\n".join(
      [
        _define_house(8, 0),
        _switch("ref_master", "CB(10)"),
        _action3([8], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      input_path = Path(tmp) / "input.py"
      input_path.write_text(source, encoding="utf-8")
      tree_nodes = list(parse_file(str(input_path)))
      switch_callback_names = collect_switch_callback_names(tree_nodes)
      object_callback_names = collect_object_callback_names(tree_nodes)
      object_new_names = build_object_new_names(tree_nodes, object_callback_names)
      switch_naming_diagnostics = collect_switch_naming_diagnostics(tree_nodes, switch_callback_names, object_new_names)
      action2_nodes_by_name, action2_by_ref_id = build_action2_maps(tree_nodes)
      house_graphics_data = build_house_graphics_data(
        tree_nodes, action2_nodes_by_name, action2_by_ref_id, object_new_names
      )
      ctx = split_module.build_split_context(
        tree_nodes=tree_nodes,
        action2_nodes_by_name=action2_nodes_by_name,
        action2_by_ref_id=action2_by_ref_id,
        switch_callback_names=switch_callback_names,
        object_new_names=object_new_names,
        switch_naming_diagnostics=switch_naming_diagnostics,
        house_graphics_data=house_graphics_data,
        node_chunks=None,
      )
      file_contents = split_module.generate_split_files(tree_nodes, ctx)
      self.assertIn("house_8.pnml", file_contents)
      self.assertIn("switch(FEAT_HOUSES, SELF, ref_master", file_contents["house_8.pnml"])


class SplitDependencyAndInstructionTests(unittest.TestCase):
  def _run(self, source: str) -> dict[str, str]:
    files, _ = self._run_with_standard_output(source)
    return files

  def _run_with_standard_output(self, source: str) -> tuple[dict[str, str], str]:
    with tempfile.TemporaryDirectory() as tmp:
      input_path = Path(tmp) / "input.py"
      output_path = Path(tmp) / "output.nml"
      split_dir = Path(tmp) / "split"
      input_path.write_text(source, encoding="utf-8")
      convert(str(input_path), str(output_path), split_dir=str(split_dir))
      files = {
        path.name: path.read_text(encoding="utf-8") for path in split_dir.iterdir() if not path.name.startswith(".")
      }
      return files, output_path.read_text(encoding="utf-8")

  def _replace_block(self, output: str) -> str:
    start = output.index("replace")
    brace = output.index("{", start)
    depth = 0
    for index in range(brace, len(output)):
      if output[index] == "{":
        depth += 1
      elif output[index] == "}":
        depth -= 1
        if depth == 0:
          return output[start : index + 1]
    self.fail("replace block is not closed")

  def test_scalar_and_array_spritegroup_sets_share_train_file(self) -> None:
    source = "\n".join(
      [
        _define_train(5),
        "Action1(feature=TRAIN, set_count=1, sprite_count=1, first_set=0)",
        "train_0_png = ImageFile('resources/train_0.png')",
        "g.add(FileSprite(train_0_png, 0, 0, 8, 8, xofs=0, yofs=0, zoom=ZOOM_NORMAL))",
        "Action1(feature=TRAIN, set_count=1, sprite_count=1, first_set=1)",
        "train_1_png = ImageFile('resources/train_1.png')",
        "g.add(FileSprite(train_1_png, 0, 0, 8, 8, xofs=0, yofs=0, zoom=ZOOM_NORMAL))",
        "Action1(feature=TRAIN, set_count=1, sprite_count=1, first_set=2)",
        "train_2_png = ImageFile('resources/train_2.png')",
        "g.add(FileSprite(train_2_png, 0, 0, 8, 8, xofs=0, yofs=0, zoom=ZOOM_NORMAL))",
        "ref_group = GenericSpriteLayout(feature=TRAIN, ref_id=104, ent1=0, ent2=(1, 2))",
        "ref_master = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='1', ranges={}, default=ref_group)",
        _action3_train([5], "ref_master"),
      ]
    )
    files = self._run(source)
    train_file = files["train_5.pnml"]

    self.assertIn("spritegroup ref_group", train_file)
    self.assertIn("loaded: train_0_sprites;", train_file)
    self.assertIn("loading: [train_1_sprites, train_2_sprites];", train_file)
    self.assertIn("spriteset(train_0_sprites", train_file)
    self.assertIn("spriteset(train_1_sprites", train_file)
    self.assertIn("spriteset(train_2_sprites", train_file)
    self.assertNotIn("spriteset(", files.get("shared.pnml", ""))

  def test_modify_sprites_pair_is_reused_without_raw_stub(self) -> None:
    palette = list(range(256))
    palette[0xC6] = 0x28
    palette_source = "g.add(PaletteRemap.from_buffer(bytes(" + repr(palette) + ")))"
    source = (
      "ModifySprites(\n    [{'num': 17, 'size': 130, 'offset': 3}]\n)\n"
      "ReplaceOldSprites(sets=[(0, 1)])\n"
      "sheet = ImageFile('resources/action_a_2.png')\n"
      "g.add(FileSprite(sheet, 0, 0, 16, 16, zoom=ZOOM_NORMAL))\n" + palette_source
    )
    files, standard = self._run_with_standard_output(source)
    split = files["shared.pnml"]
    expected_block = self._replace_block(standard)

    all_split_output = "\n".join(files.values())
    self.assertNotIn("no generator for kind 'ModifySprites'", all_split_output)
    self.assertNotIn("no generator for kind 'PaletteRemap'", all_split_output)
    self.assertEqual(self._replace_block(split), expected_block)
    self.assertIn('replace old_sprites_4_0(param[0x11], "resources/action_a_2.png")', expected_block)
    self.assertIn("0xC6: 0x28;", expected_block)
    self.assertEqual(split.count(expected_block), 1)

  def test_palette_remap_is_reused_without_raw_stub(self) -> None:
    palette = list(range(256))
    palette[0xC6] = 0x28
    palette_source = "g.add(PaletteRemap.from_buffer(bytes(" + repr(palette) + ")))"
    source = f"ReplaceOldSprites(sets=[(0, 1)])\n{palette_source}"
    files, standard = self._run_with_standard_output(source)
    split = files["shared.pnml"]
    expected_block = self._replace_block(standard)

    all_split_output = "\n".join(files.values())
    self.assertNotIn("no generator for kind 'ModifySprites'", all_split_output)
    self.assertNotIn("no generator for kind 'PaletteRemap'", all_split_output)
    self.assertEqual(self._replace_block(split), expected_block)
    self.assertIn("0xC6: 0x28;", expected_block)
    self.assertEqual(split.count(expected_block), 1)

  def test_if_and_compute_parameters_follow_current_split_file(self) -> None:
    source = "\n".join(
      [
        _define_train(5),
        "If(variable=161, varsize=4, condition=5, value=0, skip=1)",
        _define_house(8, 0),
        "ComputeParameters(target=5, operation=0, source1=10, source2=3)",
      ]
    )
    files = self._run(source)
    train_file = files["train_5.pnml"]
    house_file = files["house_8.pnml"]

    self.assertIn("/// TODO: verify that instruction If\nif (", train_file)
    self.assertLess(train_file.index("item(FEAT_TRAINS"), train_file.index("instruction If"))
    self.assertNotIn("instruction ComputeParameters", train_file)
    self.assertIn("/// TODO: verify that instruction ComputeParameters\n", house_file)
    self.assertIn("param[0x05] = param[0x0A];", house_file)
    self.assertNotIn("instruction If", files.get("shared.pnml", ""))
    self.assertNotIn("instruction ComputeParameters", files.get("shared.pnml", ""))


class SplitSpritesetTests(unittest.TestCase):
  """Tests for spriteset classification in --split output."""

  def _run(self, source: str, tmp: str) -> dict[str, str]:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "output.nml"
    split_dir = Path(tmp) / "split"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path), split_dir=str(split_dir))
    files = {}
    for f in split_dir.iterdir():
      if f.name.startswith("."):
        continue
      files[f.name] = f.read_text(encoding="utf-8")
    return files

  def _spriteset(self, name: str, feature: str = "HOUSE") -> str:
    return f"{name} = Action1(feature={feature}, id=0, ground={{'sprite': SpriteRef(id=3981, pal=0, is_global=True)}})"

  def _layout_with_spriteset(self, name: str, spriteset_name: str) -> str:
    return f"{name} = BasicSpriteLayout(feature=HOUSE, ref_id=1, ground={{'sprite': {spriteset_name}(0)}})"

  def test_spriteset_single_house_own_file(self) -> None:
    """Spriteset used by layout of one house goes to house file."""
    source = "\n".join(
      [
        _define_house(0, 0),
        self._spriteset("house_0_sprites"),
        self._layout_with_spriteset("ref_layout", "house_0_sprites"),
        _switch("ref_master", "ref_layout"),
        _action3([0], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("house_0.pnml", files)
      self.assertIn("source name: house_0_sprites", files["house_0.pnml"])
      self.assertNotIn("shared_house.pnml", files)
      self.assertNotIn("shared.pnml", files)

  def test_same_spritegroup_spriteset_in_loaded_and_loading_is_one_user(self) -> None:
    source = "\n".join(
      [
        _define_train(173),
        "Action1(feature=TRAIN, set_count=1, sprite_count=1, first_set=0)",
        "train_0_png = ImageFile('resources/train_0.png')",
        "g.add(FileSprite(train_0_png, 0, 0, 8, 8, xofs=0, yofs=0, zoom=ZOOM_NORMAL))",
        "ref_group = GenericSpriteLayout(feature=TRAIN, ref_id=104, ent1=0, ent2=(0, 0))",
        ("ref_master = Switch(feature=TRAIN, ref_id=240, related_scope=False, code='1', ranges={}, default=ref_group)"),
        _action3_train([173], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)

    train_content = files["train_173.pnml"]
    self.assertNotIn("shared_group_train_", "\n".join(files))
    self.assertEqual(train_content.count("spriteset(train_0_sprites,"), 1)
    self.assertIn(
      "spritegroup ref_group {\n  loaded: train_0_sprites;\n  loading: [train_0_sprites, train_0_sprites];\n}",
      train_content,
    )
    self.assertNotIn("spriteset(train_0_sprites,", files.get("shared.pnml", ""))

  def test_spriteset_two_houses_shared_house(self) -> None:
    """Spriteset used by layouts of two houses goes to shared_house.pnml."""
    source = "\n".join(
      [
        _define_house(0, 0),
        _define_house(1, 7),
        self._spriteset("shared_sprites"),
        self._layout_with_spriteset("ref_layout_0", "shared_sprites"),
        self._layout_with_spriteset("ref_layout_1", "shared_sprites"),
        _switch("ref_master_0", "ref_layout_0"),
        _switch("ref_master_1", "ref_layout_1"),
        _action3([0], "ref_master_0"),
        _action3([1], "ref_master_1"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("shared_house.pnml", files)
      self.assertIn("source name: shared_sprites", files["shared_house.pnml"])
      # Spriteset must not appear in house files
      self.assertNotIn("source name: shared_sprites", files.get("house_0.pnml", ""))
      self.assertNotIn("source name: shared_sprites", files.get("house_1.pnml", ""))

  def test_spriteset_single_category_stays_in_object_file(self) -> None:
    """Spriteset used only by house stays in house file (not shared)."""
    source = "\n".join(
      [
        _define_house(0, 0),
        _define_industry(5),
        self._spriteset("mixed_sprites", feature="HOUSE"),
        self._layout_with_spriteset("ref_layout_house", "mixed_sprites"),
        _switch("ref_master_house", "ref_layout_house"),
        _action3([0], "ref_master_house"),
        # Industry Action3 with direct callback (no layout), so spriteset
        # has only house owner -> house_0.pnml, not shared.pnml.
        _switch("ref_master_ind", "CB(10)", feature="INDUSTRY"),
        _action3([5], "ref_master_ind", feature="INDUSTRY"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      # Spriteset used only by house -> house_0.pnml
      self.assertIn("house_0.pnml", files)
      self.assertIn("source name: mixed_sprites", files["house_0.pnml"])
      self.assertNotIn("shared.pnml", files)

  def test_spriteset_no_duplicate_in_same_file(self) -> None:
    """Spriteset used by several layouts of same house appears once."""
    source = "\n".join(
      [
        _define_house(0, 0),
        self._spriteset("house_0_sprites"),
        self._layout_with_spriteset("ref_layout_a", "house_0_sprites"),
        self._layout_with_spriteset("ref_layout_b", "house_0_sprites"),
        _switch("ref_master_a", "ref_layout_a"),
        _switch("ref_master_b", "ref_layout_b"),
        _action3([0], "ref_master_a"),
        _action3([0], "ref_master_b"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("house_0.pnml", files)
      content = files["house_0.pnml"]
      count = content.count("source name: house_0_sprites")
      self.assertEqual(count, 1)

  def test_spriteset_indirect_deps_through_switch(self) -> None:
    """Owner propagates through Action3 → Switch → Layout → Spriteset."""
    source = "\n".join(
      [
        _define_house(0, 0),
        self._spriteset("deep_sprites"),
        self._layout_with_spriteset("ref_layout", "deep_sprites"),
        _switch("ref_master", "ref_layout"),
        _action3([0], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      self.assertIn("house_0.pnml", files)
      self.assertIn("source name: deep_sprites", files["house_0.pnml"])
      self.assertIn("switch(FEAT_HOUSES, SELF, ref_master", files["house_0.pnml"])

  def test_spriteset_not_in_both_object_and_shared(self) -> None:
    """Spriteset appears in exactly one file, never both object and shared."""
    source = "\n".join(
      [
        _define_house(0, 0),
        self._spriteset("exclusive_sprites"),
        self._layout_with_spriteset("ref_layout", "exclusive_sprites"),
        _switch("ref_master", "ref_layout"),
        _action3([0], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
      all_files = list(files.keys())
      spriteset_file = None
      for fname in all_files:
        if "source name: exclusive_sprites" in files[fname]:
          spriteset_file = fname
      self.assertIsNotNone(spriteset_file)
      # Spriteset must not appear in any other file
      for fname in all_files:
        if fname != spriteset_file:
          self.assertNotIn("source name: exclusive_sprites", files[fname])

  def test_action1_following_deps_no_nameerror(self) -> None:
    """Action1 followed by ImageFile/FileSprite must not raise NameError
    in --split mode (compute_dependencies → _action1_following_deps)."""
    source = "sprite_a = Action1(feature=HOUSE, id=0, ground={'sprite': SpriteRef(id=100, pal=0, is_global=True)})\nimg_a = ImageFile('resources/a.png')\ng.add(FileSprite(img_a, 5, 5, 16, 16))"
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
    self.assertTrue(len(files) > 0)

  def test_action1_with_comment_between_no_nameerror(self) -> None:
    """Comment between Action1 and FileSprite must be skipped, not break."""
    source = "sprite_a = Action1(feature=HOUSE, id=0, ground={'sprite': SpriteRef(id=100, pal=0, is_global=True)})\n# comment between action1 and sprite\nimg_a = ImageFile('resources/a.png')\ng.add(FileSprite(img_a, 5, 5, 16, 16))"
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
    self.assertTrue(len(files) > 0)

  def test_action1_without_name_sprite_ref_deps(self) -> None:
    """Unnamed Action1 referenced by layout SpriteRef(is_global=False)
    must resolve via element node identity (else branch at line 461)."""
    source = "\n".join(
      [
        _define_house(0, 0),
        # Unnamed Action1 — no variable assignment
        "Action1(feature=HOUSE, id=0, ground={'sprite': SpriteRef(id=100, pal=0, is_global=True)})",
        (
          "ref_layout = BasicSpriteLayout(feature=HOUSE, ref_id=1, "
          "ground={'sprite': SpriteRef(id=0, pal=0, is_global=False)})"
        ),
        _switch("ref_master", "ref_layout"),
        _action3([0], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
    self.assertTrue(len(files) > 0)
    self.assertIn("all.pnml", files)

  def test_action1_with_name_sprite_ref_deps(self) -> None:
    """Named Action1 referenced by layout SpriteRef(is_global=False)
    must resolve via name (if branch at line 458)."""
    source = "\n".join(
      [
        _define_house(0, 0),
        self._spriteset("house_0_sprites"),
        (
          "ref_layout = BasicSpriteLayout(feature=HOUSE, ref_id=1, "
          "ground={'sprite': SpriteRef(id=0, pal=0, is_global=False)})"
        ),
        _switch("ref_master", "ref_layout"),
        _action3([0], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
    self.assertTrue(len(files) > 0)
    self.assertIn("all.pnml", files)

  def test_spriteset_only_in_childsprite_goes_to_house_file(self) -> None:
    """Spriteset used only in childsprite must land in house PNML."""
    source = "\n".join(
      [
        _define_house(0, 0),
        self._spriteset("child_sprites"),
        (
          "ref_layout = BasicSpriteLayout(feature=HOUSE, ref_id=1, "
          "ground={'sprite': 123}, "
          "childsprite={'sprite': child_sprites(0)})"
        ),
        _switch("ref_master", "ref_layout"),
        _action3([0], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
    self.assertIn("house_0.pnml", files)
    self.assertIn("source name: child_sprites", files["house_0.pnml"])
    self.assertNotIn("shared_house.pnml", files)
    self.assertNotIn("shared.pnml", files)

  def test_spriteset_only_in_building_goes_to_house_file(self) -> None:
    """Spriteset used only in building must land in house PNML."""
    source = "\n".join(
      [
        _define_house(0, 0),
        self._spriteset("building_sprites"),
        (
          "ref_layout = BasicSpriteLayout(feature=HOUSE, ref_id=1, "
          "ground={'sprite': 123}, "
          "building={'sprite': building_sprites(0)})"
        ),
        _switch("ref_master", "ref_layout"),
        _action3([0], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
    self.assertIn("house_0.pnml", files)
    self.assertIn("source name: building_sprites", files["house_0.pnml"])
    self.assertNotIn("shared_house.pnml", files)
    self.assertNotIn("shared.pnml", files)

  def test_spriteset_in_buildings_list_goes_to_house_file(self) -> None:
    """Spriteset used in buildings (ExtendedSpriteLayout) must land in house PNML."""
    source = "\n".join(
      [
        _define_house(0, 0),
        self._spriteset("ext_sprites"),
        (
          "ref_layout = ExtendedSpriteLayout(feature=HOUSE, ref_id=1, "
          "ground={'sprite': 123}, "
          "buildings=[{'sprite': ext_sprites(0), 'offset': (0, 0, 0), "
          "'extent': (1, 1, 1)}])"
        ),
        _switch("ref_master", "ref_layout"),
        _action3([0], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
    self.assertIn("house_0.pnml", files)
    self.assertIn("source name: ext_sprites", files["house_0.pnml"])
    self.assertNotIn("shared_house.pnml", files)
    self.assertNotIn("shared.pnml", files)

  def test_different_spritesets_in_different_elements(self) -> None:
    """Different spritesets in ground and childsprite both go to house file."""
    source = "\n".join(
      [
        _define_house(0, 0),
        self._spriteset("ground_sprites"),
        self._spriteset("child_sprites"),
        (
          "ref_layout = BasicSpriteLayout(feature=HOUSE, ref_id=1, "
          "ground={'sprite': ground_sprites(0)}, "
          "childsprite={'sprite': child_sprites(0)})"
        ),
        _switch("ref_master", "ref_layout"),
        _action3([0], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
    self.assertIn("house_0.pnml", files)
    content = files["house_0.pnml"]
    self.assertIn("source name: ground_sprites", content)
    self.assertIn("source name: child_sprites", content)

  def test_same_spriteset_in_multiple_elements_once(self) -> None:
    """Same spriteset used in ground and childsprite appears once."""
    source = "\n".join(
      [
        _define_house(0, 0),
        self._spriteset("shared_element_sprites"),
        (
          "ref_layout = BasicSpriteLayout(feature=HOUSE, ref_id=1, "
          "ground={'sprite': shared_element_sprites(0)}, "
          "childsprite={'sprite': shared_element_sprites(1)})"
        ),
        _switch("ref_master", "ref_layout"),
        _action3([0], "ref_master"),
      ]
    )
    with tempfile.TemporaryDirectory() as tmp:
      files = self._run(source, tmp)
    self.assertIn("house_0.pnml", files)
    content = files["house_0.pnml"]
    count = content.count("source name: shared_element_sprites")
    self.assertEqual(count, 1)


if __name__ == "__main__":
  unittest.main()
