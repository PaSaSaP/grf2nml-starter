import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert


def convert_source(source: str) -> str:
  with TemporaryDirectory() as tmp:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "output.nml"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path))
    return output_path.read_text(encoding="utf-8")


def switch_line(
  name: str,
  ref_id: int,
  *,
  feature: str = "TRAIN",
  related_scope: bool = False,
  code: str = "call(144)",
  ranges: str = "{0xFFFF: CB(1)}",
  default: str = "CB(2)",
) -> str:
  return f"{name} = Switch(feature={feature}, ref_id={ref_id}, related_scope={str(related_scope).lower()}, code={code!r}, ranges={ranges}, default={default})"


def target_line(name: str, ref_id: int) -> str:
  code = "var(0x41, shift=0, and=0xff, add=0, mod=2)"
  return switch_line(name, ref_id, code=code, ranges="{1: CB(2)}", default="CB(8)")


def source_lines(*lines: str) -> str:
  return "\n".join(lines)


class SwitchCallReferenceTests(unittest.TestCase):
  def test_resolves_single_matching_earlier_switch(self) -> None:
    source = source_lines(
      target_line("ref_144_23", 144),
      target_line("ref_30_2", 30),
      target_line("ref_202_14", 202),
      switch_line("ref_0_33", 0, code="call(144)", ranges="{65535: ref_30_2}", default="ref_202_14"),
    )
    output = convert_source(source)
    self.assertIn("switch(FEAT_TRAINS, SELF, ref_0_33, ref_144_23()) {", output)
    self.assertIn("0xFFFF: ref_30_2;", output)
    self.assertIn("ref_202_14;", output)

  def test_prefers_nearest_earlier_switch_with_same_feature_and_ref_id(self) -> None:
    source = source_lines(
      target_line("ref_144_23", 144),
      target_line("ref_144_24", 144),
      target_line("ref_30_2", 30),
      target_line("ref_202_14", 202),
      switch_line("ref_0_33", 0, code="call(144)", ranges="{65535: ref_30_2}", default="ref_202_14"),
    )
    output = convert_source(source)
    self.assertIn("switch(FEAT_TRAINS, SELF, ref_0_33, ref_144_24()) {", output)
    self.assertNotIn("ref_144_23()", output)

  def test_ignores_earlier_switch_with_matching_ref_id_but_other_feature(self) -> None:
    source = source_lines(
      "ref_144_rail = Switch(feature=RAILTYPE, ref_id=144, related_scope=False, "
      "code='var(0x41, shift=0, and=0xff, add=0, mod=2)', ranges={1: CB(2)}, default=CB(8))",
      switch_line("ref_0_33", 0),
    )
    output = convert_source(source)
    self.assertIn("switch(FEAT_TRAINS, SELF, ref_0_33, call(144)) {", output)
    self.assertNotIn("ref_144_rail()", output)

  def test_ignores_matching_switch_that_appears_only_later(self) -> None:
    source = source_lines(
      switch_line("ref_0_33", 0),
      target_line("ref_144_23", 144),
    )
    output = convert_source(source)
    self.assertIn("switch(FEAT_TRAINS, SELF, ref_0_33, call(144)) {", output)

  def test_skips_wrong_feature_and_uses_nearest_matching_earlier_switch(self) -> None:
    source = source_lines(
      switch_line("ref_144_rail", 144, feature="RAILTYPE"),
      target_line("ref_144_23", 144),
      target_line("ref_30_2", 30),
      target_line("ref_202_14", 202),
      switch_line("ref_0_33", 0, code="call(144)", ranges="{65535: ref_30_2}", default="ref_202_14"),
    )
    output = convert_source(source)
    self.assertIn("switch(FEAT_TRAINS, SELF, ref_0_33, ref_144_23()) {", output)

  def test_does_not_resolve_call_to_current_switch(self) -> None:
    output = convert_source(source_lines(switch_line("ref_144_23", 144)))
    self.assertIn("switch(FEAT_TRAINS, SELF, ref_144_23, call(144)) {", output)

  def test_keeps_call_when_no_earlier_switch_matches(self) -> None:
    output = convert_source(source_lines(switch_line("ref_0_33", 0)))
    self.assertIn("switch(FEAT_TRAINS, SELF, ref_0_33, call(144)) {", output)

  def test_resolves_multiple_calls_with_different_ref_ids(self) -> None:
    source = source_lines(
      target_line("ref_144_23", 144),
      target_line("ref_145_24", 145),
      switch_line("ref_0_33", 0, code="call(144) + call(145)"),
    )
    output = convert_source(source)
    self.assertIn("switch(FEAT_TRAINS, SELF, ref_0_33, ref_144_23() + ref_145_24()) {", output)

  def test_uses_renamed_target_name_from_existing_naming_mechanism(self) -> None:
    source = source_lines(
      target_line("ref_144_23", 144),
      switch_line("disp", 7, code="current_callback", ranges="{1: ref_144_23}", default="CB(0)"),
      switch_line("ref_0_33", 0),
      "Action3(feature=TRAIN, ids=[10], default=disp)",
    )
    output = convert_source(source)
    self.assertIn("switch(FEAT_TRAINS, SELF, ref_0_33, cb_", output)
    self.assertIn("ref_144_23()", output)
    self.assertNotIn("call(144)", output)

  def test_keeps_renamed_current_switch_and_resolves_unrenamed_target(self) -> None:
    source = source_lines(
      target_line("ref_144_23", 144),
      target_line("ref_30_2", 30),
      target_line("ref_202_14", 202),
      switch_line("disp", 7, code="current_callback", ranges="{1: ref_0_33}", default="CB(0)"),
      switch_line("ref_0_33", 0, code="call(144)", ranges="{65535: ref_30_2}", default="ref_202_14"),
      "Action3(feature=TRAIN, ids=[10], default=disp)",
    )
    output = convert_source(source)
    self.assertIn("switch(FEAT_TRAINS, SELF, cb_", output)
    self.assertIn("ref_144_23()) {", output)
    self.assertNotIn("call(144)", output)

  def test_ignores_related_scope_when_matching_call_target(self) -> None:
    source = source_lines(
      switch_line("ref_144_23", 144, related_scope=True),
      switch_line("ref_0_33", 0),
    )
    output = convert_source(source)
    self.assertIn("switch(FEAT_TRAINS, SELF, ref_0_33, ref_144_23()) {", output)
