import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.converter import convert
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


def convert_source(source: str) -> str:
    with TemporaryDirectory() as directory:
        input_path = Path(directory) / "input.py"
        output_path = Path(directory) / "output.nml"
        input_path.write_text(source, encoding="utf-8")
        convert(str(input_path), str(output_path))
        return output_path.read_text(encoding="utf-8")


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


class UnsupportedConstructTODOTests(unittest.TestCase):
    """Każda nieobsługiwana konstrukcja musi generować komentarz TODO."""

    def test_compute_parameters_generates_todo(self) -> None:
        """ComputeParameters(...) nieobsługiwane -> TODO w wyjściu."""
        output = convert_source("ComputeParameters(param1=1, param2=2)")
        construct_todos = [line for line in output.splitlines()
                           if "TODO:" in line and "Review every" not in line]
        self.assertEqual(len(construct_todos), 1)
        self.assertIn("ComputeParameters", construct_todos[0])

    def test_unsupported_construct_with_arguments(self) -> None:
        """Nieobsługiwana konstrukcja z argumentami generuje TODO."""
        output = convert_source("FooBarConstruct(arg1='test', arg2=42)")
        construct_todos = [line for line in output.splitlines()
                           if "TODO:" in line and "Review every" not in line]
        self.assertEqual(len(construct_todos), 1)
        self.assertIn("FooBarConstruct", construct_todos[0])

    def test_multiple_unsupported_constructs(self) -> None:
        """Wiele nieobsługiwanych konstrukcji w jednym wejściu."""
        output = convert_source(
            "ComputeParameters(x=1)\n"
            "BarBaz(y=2)\n"
            "QuxQux(z=3)"
        )
        self.assertIn("ComputeParameters", output)
        self.assertIn("BarBaz", output)
        self.assertIn("QuxQux", output)
        # Każda nieobsługiwana konstrukcja generuje swój propre TODO
        todo_lines = [line for line in output.splitlines()
                      if "TODO:" in line and "Review every" not in line]
        self.assertEqual(len(todo_lines), 3)

    def test_supported_construct_no_todo(self) -> None:
        """Poprawnie obsługiwana konstrukcja nie generuje construct-specific TODO."""
        output = convert_source(
            "Switch(feature=INDUSTRY, ref_id=1, related_scope=False, "
            "code='1', ranges={0: 1}, default=1)"
        )
        # Nagłówek zawiera "TODO", ale nie powinien być TODO dla konstrukcji
        construct_todos = [line for line in output.splitlines()
                           if "TODO:" in line and "Review every" not in line]
        self.assertEqual(len(construct_todos), 0)

    def test_parser_yields_unsupported_as_node(self) -> None:
        """Parser zwraca nieobsługiwane konstrukcje jako węzły (nie pomija ich)."""
        source = (
            "ComputeParameters(x=1)\n"
            "Switch(feature=INDUSTRY, ref_id=1, related_scope=False, "
            "code='1', ranges={0: 1}, default=1)"
        )
        with TemporaryDirectory() as directory:
            input_path = Path(directory) / "input.py"
            input_path.write_text(source, encoding="utf-8")
            nodes = list(parse_file(str(input_path)))
        kinds = [node.kind for node in nodes]
        self.assertIn("ComputeParameters", kinds)
        self.assertIn("Switch", kinds)
