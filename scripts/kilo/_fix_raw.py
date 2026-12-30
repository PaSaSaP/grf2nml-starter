import re, pathlib

# switches.py: replace the args_node/args loop
p = pathlib.Path("grf2nml/generator/switches.py")
s = p.read_text(encoding="utf-8")
old = """    args_node: dict[str, ast.AST] = {}
    args: dict[str, object] = {}
    for keyword in node.call.keywords:
        if keyword.arg is None:
            continue
        args_node[keyword.arg] = keyword.value
        args[keyword.arg] = _literal(keyword.value) or ast.unparse(keyword.value)"""
new = """    node_arguments = NodeArguments(node)
    args_node = node_arguments.raw
    args = node_arguments.normalized"""
assert old in s, "switches.py pattern not found"
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("Updated switches.py")

# random_switches.py: replace args_node comprehension
p = pathlib.Path("grf2nml/generator/random_switches.py")
s = p.read_text(encoding="utf-8")
old = "    args_node = {keyword.arg: keyword.value for keyword in node.call.keywords}\n    args = NodeArguments(node).normalized"
new = (
  "    node_arguments = NodeArguments(node)\n    args_node = node_arguments.raw\n    args = node_arguments.normalized"
)
assert old in s, "random_switches.py pattern not found"
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("Updated random_switches.py")

# action3_analysis.py: replace args_node comprehension
p = pathlib.Path("grf2nml/generator/action3_analysis.py")
s = p.read_text(encoding="utf-8")
old = "        args_node = {kw.arg: kw.value for kw in node.call.keywords}"
new = "        args_node = NodeArguments(node).raw"
assert old in s, "action3_analysis.py pattern not found"
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("Updated action3_analysis.py")

print("Done")
