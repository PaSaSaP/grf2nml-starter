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


class TrainShortenByTests(unittest.TestCase):
  def test_shorten_by_to_length(self) -> None:
    for raw, expected in [(0, 8), (1, 7), (3, 5), (7, 1)]:
      source = f"Define(feature=TRAIN, id=1, props={{'shorten_by': {raw}}})\n"
      output = convert_source(source)
      self.assertIn(f"length: {expected};", output, msg=f"value {raw}")


if __name__ == "__main__":
  unittest.main()
