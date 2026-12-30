import re, pathlib

# Fix next((kw.value for kw in X.call.keywords if kw.arg == "Y"), None) patterns
files = [
  "grf2nml/callback_graph.py",
  "grf2nml/split_engine.py",
  "grf2nml/generator/action3_analysis.py",
  "grf2nml/generator/define_core.py",
]
for f in files:
  p = pathlib.Path(f)
  s = p.read_text(encoding="utf-8")
  # Pattern: next((kw.value for kw in VAR.call.keywords if kw.arg == "X"), None)
  # or next((keyword.value for keyword in VAR.call.keywords if keyword.arg == "X"), None)
  pattern = re.compile(
    r'next\(\s*\(\s*(?:kw|keyword)\.value\s+for (?:kw|keyword) in (\w+)\.call\.keywords\s+if (?:kw|keyword)\.arg == "([^"]+)"\s*\),\s*None,\s*\)',
    re.MULTILINE | re.DOTALL,
  )
  s = pattern.sub(lambda m: "NodeArguments(%s).raw.get('%s')" % (m.group(1), m.group(2)), s)
  p.write_text(s, encoding="utf-8")
  print(f"Updated {f}")
print("Done")
