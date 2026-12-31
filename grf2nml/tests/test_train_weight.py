import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert


def convert_source(source: str) -> str:
  with TemporaryDirectory() as tmp:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "out.nml"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path))
    return output_path.read_text(encoding="utf-8")


class TrainWeightTests(unittest.TestCase):
  def test_weight_combination(self) -> None:
    cases = [
      ({"weight_low": 45, "weight_high": 0}, 45),
      ({"weight_low": 44, "weight_high": 1}, 300),
      ({"weight_low": 255, "weight_high": 255}, 65535),
      ({"weight_low": 7}, 7),
      ({"weight_high": 2}, 512),
    ]
    for props, expected in cases:
      source = f"Define(feature=TRAIN, id=1, props={props})\n"
      output = convert_source(source)
      self.assertIn(f"weight: {expected};", output, msg=str(props))
      self.assertNotIn("weight_low:", output)
      self.assertNotIn("weight_high:", output)


if __name__ == "__main__":
  unittest.main()
