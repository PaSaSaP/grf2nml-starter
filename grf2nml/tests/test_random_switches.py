import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.parser import Node, parse_file

from grf2nml.generator import (
    generate_random_switch,
    generate_node,
)


def make_define(source: str) -> Node:
    call = ast.parse(source).body[0].value
    return Node("Define", None, call, 1, source)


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

    def test_generates_basic_random_switch_with_groups(self) -> None:
        source = (
            "RandomSwitch(feature=INDUSTRY_TILE, ref_id=208, "
            "scope='self', triggers=0, groups=[ref_193_3, ref_195_3])"
        )
        call = ast.parse(source).body[0].value
        node = Node("RandomSwitch", "ref_208_6", call, 1, source)

        output = generate_random_switch(node)

        self.assertIn(
            "random_switch(FEAT_INDUSTRYTILES, SELF, ref_208_6) {",
            output,
        )
        self.assertIn("    1: ref_193_3;", output)
        self.assertIn("    1: ref_195_3;", output)
        self.assertIn("}", output)

    def test_uses_parent_scope_when_scope_is_parent(self) -> None:
        source = (
            "RandomSwitch(feature=INDUSTRY_TILE, ref_id=1, "
            "scope='parent', groups=[ref_2])"
        )
        call = ast.parse(source).body[0].value
        node = Node("RandomSwitch", "ref_1", call, 1, source)

        output = generate_random_switch(node)

        self.assertIn(
            "random_switch(FEAT_INDUSTRYTILES, PARENT, ref_1) {",
            output,
        )

    def test_emits_triggers_bitmask_when_triggers_nonzero(self) -> None:
        source = (
            "RandomSwitch(feature=INDUSTRY_TILE, ref_id=1, "
            "scope='self', triggers=15, groups=[ref_2])"
        )
        call = ast.parse(source).body[0].value
        node = Node("RandomSwitch", "ref_1", call, 1, source)

        output = generate_random_switch(node)

        self.assertIn("bitmask(0xF)", output)

    def test_emits_trigger_all_needed_when_cmp_all_true(self) -> None:
        source = (
            "RandomSwitch(feature=INDUSTRY_TILE, ref_id=1, "
            "scope='self', triggers=15, cmp_all=True, groups=[ref_2])"
        )
        call = ast.parse(source).body[0].value
        node = Node("RandomSwitch", "ref_1", call, 1, source)

        output = generate_random_switch(node)

        self.assertIn("bitmask(TRIGGER_ALL_NEEDED, 0xF)", output)

    def test_generates_empty_random_switch_when_no_groups(self) -> None:
        source = (
            "RandomSwitch(feature=INDUSTRY, ref_id=1, "
            "scope='self', groups=[])"
        )
        call = ast.parse(source).body[0].value
        node = Node("RandomSwitch", "ref_1", call, 1, source)

        output = generate_random_switch(node)

        self.assertIn("random_switch(FEAT_INDUSTRIES, SELF, ref_1) {", output)
        self.assertIn("}", output)

    def test_resolves_ref_references_in_groups(self) -> None:
        source = (
            "RandomSwitch(feature=INDUSTRY_TILE, ref_id=1, "
            "scope='self', groups=[Ref(42)])"
        )
        call = ast.parse(source).body[0].value
        node = Node("RandomSwitch", "ref_1", call, 1, source)

        output = generate_random_switch(node)

        self.assertIn(
            "ref_42_XX; // TODO: Manually find the matching "
            "switch with ref_id=42 and replace ref_42_XX.",
            output,
        )

    def test_generates_node_dispatches_to_generate_random_switch(self) -> None:
        source = (
            "ref_1 = RandomSwitch(feature=INDUSTRY_TILE, ref_id=1, "
            "scope='self', groups=[ref_2])"
        )
        call = ast.parse(source).body[0].value
        node = Node("RandomSwitch", "ref_1", call, 1, source)
        all_nodes = [node]

        output = generate_node(node, all_nodes)

        self.assertIn(
            "random_switch(FEAT_INDUSTRYTILES, SELF, ref_1) {",
            output,
        )
        self.assertIn("    1: ref_2;", output)

    def test_uses_node_name_when_available(self) -> None:
        source = (
            "RandomSwitch(feature=INDUSTRY_TILE, ref_id=99, "
            "scope='self', groups=[ref_2])"
        )
        call = ast.parse(source).body[0].value
        node = Node("RandomSwitch", "my_random_switch", call, 1, source)

        output = generate_random_switch(node)

        self.assertIn("random_switch(FEAT_INDUSTRYTILES, SELF, my_random_switch) {", output)

    def test_generates_name_from_line_when_no_node_name(self) -> None:
        source = (
            "RandomSwitch(feature=INDUSTRY_TILE, ref_id=99, "
            "scope='self', groups=[ref_2])"
        )
        call = ast.parse(source).body[0].value
        node = Node("RandomSwitch", None, call, 42, source)

        output = generate_random_switch(node)

        self.assertIn(
            "random_switch(FEAT_INDUSTRYTILES, SELF, random_switch_feat_industrytiles_42) {",
            output,
        )
