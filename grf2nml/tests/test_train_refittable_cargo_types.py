import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert
from grf2nml.cargotable import CargoTable

# Cargo labels (index -> label). Bits in 0x1D are keyed by cargo id.
LABELS = {0: "IRON", 1: "EOIL", 2: "FOOD", 3: "ZZZ"}
PIECE_GOODS = 0x0020
LIQUID = 0x0040


def convert_props(props: dict[str, object], labels: dict[int, str]) -> str:
  with TemporaryDirectory() as tmp:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "out.nml"
    input_path.write_text(f"Define(feature=TRAIN, id=1, props={props})\n", encoding="utf-8")
    convert(str(input_path), str(output_path), cargotable=CargoTable(labels))
    return output_path.read_text(encoding="utf-8")


class TrainRefittableCargoTypesTests(unittest.TestCase):
  def test_bit_allows_cargo_outside_base(self) -> None:
    out = convert_props(
      {"refittable_cargo_types": 0b0001, "refittable_cargo_classes": LIQUID, "non_refittable_cargo_classes": 0, "required_cargo_classes": 0},
      LABELS,
    )
    self.assertIn("cargo_allow_refit: [IRON]", out)

  def test_bit_disallows_cargo_in_base(self) -> None:
    out = convert_props(
      {"refittable_cargo_types": 0b0001, "refittable_cargo_classes": PIECE_GOODS, "non_refittable_cargo_classes": 0, "required_cargo_classes": 0},
      LABELS,
    )
    self.assertIn("cargo_disallow_refit: [IRON]", out)

  def test_zero_bit_no_exception(self) -> None:
    out = convert_props(
      {"refittable_cargo_types": 0, "refittable_cargo_classes": LIQUID, "non_refittable_cargo_classes": 0, "required_cargo_classes": 0},
      LABELS,
    )
    self.assertNotIn("cargo_allow_refit", out)
    self.assertNotIn("cargo_disallow_refit", out)

  def test_required_classes_present_disallows(self) -> None:
    out = convert_props(
      {
        "refittable_cargo_types": 0b0010,
        "refittable_cargo_classes": PIECE_GOODS,
        "non_refittable_cargo_classes": 0,
        "required_cargo_classes": LIQUID,
      },
      {1: "EOIL"},
    )
    self.assertIn("cargo_disallow_refit: [EOIL]", out)
    self.assertNotIn("cargo_allow_refit", out)

  def test_missing_required_class_allows(self) -> None:
    out = convert_props(
      {
        "refittable_cargo_types": 0b0001,
        "refittable_cargo_classes": PIECE_GOODS,
        "non_refittable_cargo_classes": 0,
        "required_cargo_classes": LIQUID,
      },
      {0: "IRON"},
    )
    self.assertIn("cargo_allow_refit: [IRON]", out)

  def test_non_refittable_class_allows(self) -> None:
    out = convert_props(
      {
        "refittable_cargo_types": 0b0010,
        "refittable_cargo_classes": PIECE_GOODS,
        "non_refittable_cargo_classes": LIQUID,
        "required_cargo_classes": 0,
      },
      {1: "EOIL"},
    )
    self.assertIn("cargo_allow_refit: [EOIL]", out)

  def test_all_required_classes(self) -> None:
    props = {
      "refittable_cargo_types": 0b0010,
      "refittable_cargo_classes": PIECE_GOODS,
      "non_refittable_cargo_classes": 0,
      "required_cargo_classes": PIECE_GOODS | LIQUID,
    }
    out = convert_props(props, {1: "EOIL"})
    self.assertIn("cargo_disallow_refit: [EOIL]", out)
    out = convert_props(props, {1: "IRON"})
    self.assertIn("cargo_allow_refit: [IRON]", out)

  def test_no_class_masks_legacy(self) -> None:
    out = convert_props(
      {"refittable_cargo_types": 0b1001, "refittable_cargo_classes": 0, "non_refittable_cargo_classes": 0, "required_cargo_classes": 0},
      LABELS,
    )
    # bits 0 and 3 set: IRON (mapped) -> allow; ZZZ (unmapped) skipped.
    self.assertIn("cargo_allow_refit: [IRON]", out)
    self.assertNotIn("ZZZ", out)
    self.assertNotIn("cargo_disallow_refit", out)

  def test_unknown_cargo_mapping_skipped(self) -> None:
    out = convert_props(
      {"refittable_cargo_types": 0b1001, "refittable_cargo_classes": 0, "non_refittable_cargo_classes": 0, "required_cargo_classes": 0},
      {0: "IRON", 3: "ZZZ"},
    )
    self.assertIn("cargo_allow_refit: [IRON]", out)
    self.assertNotIn("ZZZ", out)

  def test_multiple_cargo_no_duplicates(self) -> None:
    out = convert_props(
      {"refittable_cargo_types": 0b0111, "refittable_cargo_classes": PIECE_GOODS, "non_refittable_cargo_classes": 0, "required_cargo_classes": 0},
      LABELS,
    )
    allow = out.split("cargo_allow_refit: [", 1)[1].split("]", 1)[0] if "cargo_allow_refit" in out else ""
    disallow = out.split("cargo_disallow_refit: [", 1)[1].split("]", 1)[0] if "cargo_disallow_refit" in out else ""
    # bits 0,1,2 set; all three have PIECE_GOODS -> all disallowed.
    self.assertNotIn("IRON", allow)
    self.assertIn("IRON", disallow)
    self.assertIn("EOIL", disallow)
    self.assertIn("FOOD", disallow)
    self.assertNotIn("ZZZ", allow + disallow)
    overlap = set(part for part in allow.split(", ") if part) & set(part for part in disallow.split(", ") if part)
    self.assertEqual(overlap, set())


if __name__ == "__main__":
  unittest.main()
