"""Synthetic smoke check for FEAT_RAILTYPES Define and DefineMultiple output."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from grf2nml.converter import convert


SOURCE = """\
from grf2nml import Define, DefineMultiple

Define(
    feature="RAILTYPE",
    id=0,
    props={
        "label": "SHIN",
        "name": "STR_EL_RAIL",
        "compatible_railtype_list": ["RAIL", "ELRL"],
        "railtype_flags": 0,
        "introduction_date": 0,
        "sort_order": 7,
        "badges": ["speed/high"],
    },
)

DefineMultiple(
    feature="RAILTYPE",
    first_id=3,
    count=2,
    props={
        "label": ["ELRL", "MONO"],
        "name": ["STR_EL_RAIL", "STR_EL_RAIL2"],
        "railtype_flags": [0, 1 << 1],
        "introduction_date": [0, 100],
        "sort_order": [0, 1],
    },
)
"""


def main() -> int:
  with tempfile.TemporaryDirectory() as directory:
    input_path = Path(directory) / "railtype.py"
    output_path = Path(directory) / "output.nml"
    input_path.write_text(SOURCE, encoding="utf-8")
    convert(str(input_path), str(output_path))
    output = output_path.read_text(encoding="utf-8")

  checks = [
    "item(FEAT_RAILTYPES, railtype_0, 0) {",
    'label: "SHIN";',
    'compatible_railtype_list: ["RAIL", "ELRL"];',
    "railtype_flags: 0;",
    "introduction_date: date(0,1,1);",
    "item(FEAT_RAILTYPES, railtype_3, 3) {",
    "item(FEAT_RAILTYPES, railtype_4, 4) {",
    'label: "ELRL";',
    'label: "MONO";',
    "railtype_flags: bitmask(RAILTYPE_FLAG_NO_LEVEL_CROSSING);",
    "introduction_date: date(0,4,10);",
  ]
  missing = [check for check in checks if check not in output]
  if missing or "// TODO" in output:
    print("FAIL")
    print("\n".join(missing))
    print(output)
    return 1
  print("OK: FEAT_RAILTYPES Define/DefineMultiple synthetic output")
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
