import re, pathlib

files = [
  "grf2nml/generator/action3.py",
  "grf2nml/converter.py",
]
for f in files:
  p = pathlib.Path(f)
  s = p.read_text(encoding="utf-8")
  # Pattern: next(\n    (keyword.value for keyword in node.call.keywords if keyword.arg == "X"),\n    None,\n)
  pattern = re.compile(
    r'next\(\s*\(\s*keyword\.value\s+for keyword in node\.call\.keywords\s+if keyword\.arg == "([^"]+)"\s*\),\s*None,\s*\)',
    re.MULTILINE | re.DOTALL,
  )
  s = pattern.sub(lambda m: "NodeArguments(node).raw.get('%s')" % m.group(1), s)
  p.write_text(s, encoding="utf-8")
  print(f"Updated {f}")
print("Done")
