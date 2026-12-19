import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.parser import Node, parse_file

from grf2nml.generator import (
    generate_node,
    generate_stub,
)


def make_node(source: str, line: int = 1) -> Node:
    statement = ast.parse(source).body[0]
    if isinstance(statement, ast.Assign):
        name = statement.targets[0].id
        call = statement.value
    else:
        name = None
        call = statement.value
    return Node(call.func.id, name, call, line, source)


class GenerateIndustryTileDefineTests(unittest.TestCase):

    def test_stub_includes_kind_name_and_line(self) -> None:
        call = ast.parse("UnknownKind(ref_id=1)").body[0].value
        node = Node("UnknownKind", "ref_99", call, 42, "UnknownKind(ref_id=1)")

        output = generate_stub(node)

        self.assertIn("UnknownKind", output)
        self.assertIn("line 42", output)
        self.assertIn("source name: ref_99", output)
        self.assertIn("TODO", output)

    def test_stub_includes_reason_when_provided(self) -> None:
        call = ast.parse("SomeUnsupportedKind()").body[0].value
        node = Node("SomeUnsupportedKind", None, call, 7, "SomeUnsupportedKind()")

        output = generate_stub(
            node, reason="no generator for kind 'SomeUnsupportedKind'"
        )

        self.assertIn("no generator for kind 'SomeUnsupportedKind'", output)
        self.assertIn("line 7", output)

    def test_stub_mentions_not_supported(self) -> None:
        call = ast.parse("FooBar()").body[0].value
        node = Node("FooBar", None, call, 3, "FooBar()")

        output = generate_stub(node)

        self.assertIn("not supported by the generator yet", output)

    def test_generate_node_uses_stub_for_unimplemented_kind(self) -> None:
        call = ast.parse("FooBarAction(ref_id=1)").body[0].value
        node = Node("FooBarAction", "ref_1", call, 5, "FooBarAction(...)")
        all_nodes = [node]

        output = generate_node(node, all_nodes)

        self.assertIn("TODO", output)
        self.assertIn("line 5", output)
        self.assertIn("ref_1", output)
        self.assertIn("no generator for kind 'FooBarAction'", output)

    def test_stub_for_node_without_name(self) -> None:
        call = ast.parse("Action3()").body[0].value
        node = Node("Action3", None, call, 10, "Action3()")

        output = generate_stub(node, reason="missing name")

        self.assertIn("line 10", output)
        self.assertNotIn("source name:", output)
        self.assertIn("missing name", output)
