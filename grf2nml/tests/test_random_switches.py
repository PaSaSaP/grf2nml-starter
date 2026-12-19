import ast
import unittest

from grf2nml.parser import Node

from grf2nml.generator import generate_random_switch


def make_random_switch_node(source: str, line: int = 1) -> Node:
    statement = ast.parse(source).body[0]
    if isinstance(statement, ast.Assign):
        name = statement.targets[0].id
        call = statement.value
    else:
        name = None
        call = statement.value
    return Node(call.func.id, name, call, line, source)


class GenerateRandomSwitchTests(unittest.TestCase):

    def test_basic_random_switch_with_feature_and_groups(self) -> None:
        node = make_random_switch_node(
            "rs = RandomSwitch(feature='TRAIN', groups=[ref_1, ref_2])"
        )
        output = generate_random_switch(node)
        self.assertIn("random_switch(FEAT_TRAINS, SELF, rs) {", output)
        self.assertIn("    1: ref_1;", output)
        self.assertIn("    1: ref_2;", output)
        self.assertIn("}", output)

    def test_random_switch_defaults_to_unknown_feature(self) -> None:
        node = make_random_switch_node("rs = RandomSwitch(groups=[ref_1])")
        output = generate_random_switch(node)
        self.assertIn("random_switch(UNKNOWN, SELF, rs) {", output)

    def test_random_switch_with_parent_scope(self) -> None:
        node = make_random_switch_node(
            "rs = RandomSwitch(feature='RV', scope='parent', groups=[ref_1])"
        )
        output = generate_random_switch(node)
        self.assertIn("random_switch(FEAT_ROADVEHS, PARENT, rs) {", output)

    def test_random_switch_with_triggers(self) -> None:
        node = make_random_switch_node(
            "rs = RandomSwitch(feature='SHIP', triggers=0x03, groups=[ref_1])"
        )
        output = generate_random_switch(node)
        self.assertIn("bitmask(0x3)", output)

    def test_random_switch_with_cmp_all_triggers(self) -> None:
        node = make_random_switch_node(
            "rs = RandomSwitch(feature='AIRCRAFT', triggers=0x0F, cmp_all=True, groups=[ref_1])"
        )
        output = generate_random_switch(node)
        self.assertIn("bitmask(TRIGGER_ALL_NEEDED, 0xF)", output)

    def test_random_switch_return_value_name(self) -> None:
        node = make_random_switch_node(
            "rs = RandomSwitch(feature='TRAIN', groups=[my_group])"
        )
        output = generate_random_switch(node)
        self.assertIn("    1: my_group;", output)

    def test_random_switch_return_value_int_constant(self) -> None:
        node = make_random_switch_node(
            "rs = RandomSwitch(feature='TRAIN', groups=[42])"
        )
        output = generate_random_switch(node)
        self.assertIn("    1: return 42;", output)

    def test_random_switch_return_value_string_constant(self) -> None:
        node = make_random_switch_node(
            'rs = RandomSwitch(feature="TRAIN", groups=["hello"])'
        )
        output = generate_random_switch(node)
        self.assertIn('    1: return "hello";', output)

    def test_random_switch_return_value_ref_call(self) -> None:
        node = make_random_switch_node(
            "rs = RandomSwitch(feature='TRAIN', groups=[Ref(5)])"
        )
        output = generate_random_switch(node)
        self.assertIn("ref_5_XX", output)
        self.assertIn("// TODO:", output)

    def test_random_switch_empty_groups(self) -> None:
        node = make_random_switch_node("rs = RandomSwitch(feature='TRAIN')")
        output = generate_random_switch(node)
        self.assertIn("random_switch(FEAT_TRAINS, SELF, rs) {", output)
        self.assertIn("}", output)

    def test_random_switch_with_named_switch(self) -> None:
        node = make_random_switch_node(
            "my_rs = RandomSwitch(feature='STATION', groups=[ref_1])"
        )
        output = generate_random_switch(node)
        self.assertIn("random_switch(FEAT_STATIONS, SELF, my_rs) {", output)
