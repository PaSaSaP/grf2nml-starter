import re, pathlib

# cargo_define.py
p = pathlib.Path("grf2nml/generator/cargo_define.py")
s = p.read_text(encoding="utf-8")
old = """        default_node = next(
            (
                keyword.value
                for keyword in candidate.call.keywords
                if keyword.arg == "default"
            ),
            None,
        )"""
new = """        default_node = NodeArguments(candidate).raw.get("default")"""
assert old in s, "cargo_define pattern not found"
s = s.replace(old, new)
# Add import
s = s.replace("from ..parser import Node, get_arguments", "from ..parser import Node, NodeArguments")
p.write_text(s, encoding="utf-8")
print("Updated cargo_define.py")

# references.py
p = pathlib.Path("grf2nml/generator/references.py")
s = p.read_text(encoding="utf-8")
old1 = """def node_ref_id(node: Node) -> int | None:
    for keyword in node.call.keywords:
        if keyword.arg == "ref_id":
            return _ast_integer(keyword.value)
    return None"""
new1 = """def node_ref_id(node: Node) -> int | None:
    value = NodeArguments(node).raw.get("ref_id")
    if value is None:
        return None
    return _ast_integer(value)"""
assert old1 in s, "references.py node_ref_id pattern not found"
s = s.replace(old1, new1)

old2 = """def node_action2_ref_id(node: Node) -> int | None:
    if not is_action2_node(node):
        return None
    for keyword in node.call.keywords:
        if keyword.arg == "ref_id":
            return _ast_integer(keyword.value)
    return None"""
new2 = """def node_action2_ref_id(node: Node) -> int | None:
    if not is_action2_node(node):
        return None
    value = NodeArguments(node).raw.get("ref_id")
    if value is None:
        return None
    return _ast_integer(value)"""
assert old2 in s, "references.py node_action2_ref_id pattern not found"
s = s.replace(old2, new2)
# Add import
s = s.replace("from ..parser import Node", "from ..parser import Node, NodeArguments")
p.write_text(s, encoding="utf-8")
print("Updated references.py")

print("Done")
