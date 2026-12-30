import re
import sys

input_file = sys.argv[1] if len(sys.argv) > 1 else "_pyright_final.txt"

with open(input_file, encoding="utf-16") as f:
  content = f.read()

errors = re.findall("- error:", content)
print(f"Total errors: {len(errors)}")

rules = {}
for m in re.finditer(r"(report\w+)\)", content):
  rule = m.group(1)
  rules[rule] = rules.get(rule, 0) + 1

print()
for rule, count in sorted(rules.items(), key=lambda x: -x[1]):
  print(f"{rule}: {count}")
