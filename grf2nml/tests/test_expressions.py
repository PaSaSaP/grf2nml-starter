import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.parser import Node, parse_file

from grf2nml.generator import (
    generate_switch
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

    def test_maps_cmpu_and_decompiler_pseudo_operators(self) -> None:
        examples = {
            "cmpu(incoming_cargo_waiting(\"FISH\"), var[0x7C, 0, 0xFFFF, 4])":
                "(incoming_cargo_waiting(\"FISH\") < getbits(LOAD_PERM(0x4), 0, 16))",
            "minu(4, 5)": "min(4, 5)",
            "maxs(4, 5)": "max(4, 5)",
            "divu(10, 3)": "(10 / 3)",
            "modu(10, 3)": "(10 % 3)",
            "rotu(0x1234, 4)": "((0x1234 >> 4) | (0x1234 << (32 - (4))))",
            "hasbit(TEMP[0], 3)": "hasbit(LOAD_TEMP(0x0), 3)",
            "nhasbit(TEMP[0], 3)": "!hasbit(LOAD_TEMP(0x0), 3)",
        }

        for expression, expected in examples.items():
            source = (
                "Switch(feature=INDUSTRY, ref_id=112, related_scope=False, "
                f"code='{expression}', ranges={{}}, default=Ref(1))"
            )
            call = ast.parse(source).body[0].value
            node = Node("Switch", "pseudo_operator_test", call, 1, source)

            output = generate_switch(node)

            self.assertIn(expected, output)
            self.assertNotIn("cmpu(", output)
            if expression.startswith("minu") or expression.startswith("maxs"):
                self.assertNotIn("minu(", output)
                self.assertNotIn("maxs(", output)
