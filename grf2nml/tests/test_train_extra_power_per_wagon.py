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


class TrainExtraPowerPerWagonTests(unittest.TestCase):
  def test_extra_power_per_wagon(self) -> None:
    for raw in (0, 1, 250, 65000):
      source = f"Define(feature=TRAIN, id=1, props={{'extra_power_per_wagon': {raw}}})\n"
      output = convert_source(source)
      self.assertIn(f"extra_power_per_wagon: {raw};", output, msg=f"value {raw}")


if __name__ == "__main__":
  unittest.main()
