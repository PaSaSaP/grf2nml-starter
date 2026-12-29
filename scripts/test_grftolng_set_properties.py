"""
Tests for the SetProperties extraction in grftolng.py.

Key design rule: every test that checks extraction behaviour uses source code
produced by ``grf.SetProperties(...).py(None)`` (via textwrap.dedent/strip),
exactly as grftopy's generate_python() produces it.  Manually-crafted source
strings are only used for structural tests (find_set_properties, _le4_to_int).

Run with:  python -m pytest scripts/test_grftolng_set_properties.py -v
"""

import ast
import sys
import textwrap
from pathlib import Path

# ---------------------------------------------------------------------------
# Make the scripts/ package importable regardless of cwd.
# ---------------------------------------------------------------------------
sys.path.insert(0, str(Path(__file__).parent))

try:
    import grf as _grf_module
    _HAS_GRF = True
except ImportError:
    _HAS_GRF = False

import pytest

from grftolng import (
    _le4_to_int,
    find_set_properties,
    parse_set_properties,
    find_define_strings,
    parse_define_strings,
    decode_grf,
)


# ---------------------------------------------------------------------------
# Helper: generate source exactly as grftopy generate_python() does it
# ---------------------------------------------------------------------------

def _grftopy_source(sp_obj) -> str:
    """
    Return the source string that grftopy's generate_python() would produce
    for a single SetProperties object:
        textwrap.dedent(sp.py(None)).strip()
    """
    return textwrap.dedent(sp_obj.py(None)).strip()


def _results_as_dict(triples):
    """Group (lang, string_id, text) triples into {lang: {string_id: text}}."""
    out = {}
    for lang, sid, text in triples:
        out.setdefault(lang, {})[sid] = text
    return out


# ===========================================================================
# _le4_to_int
# ===========================================================================

class TestLe4ToInt:
    def test_zero(self):
        assert _le4_to_int(b"\x00\x00\x00\x00") == 0

    def test_one(self):
        assert _le4_to_int(b"\x01\x00\x00\x00") == 1

    def test_two(self):
        assert _le4_to_int(b"\x02\x00\x00\x00") == 2

    def test_large(self):
        assert _le4_to_int(b"\xFF\x00\x00\x00") == 255

    def test_multibyte(self):
        assert _le4_to_int(b"\x00\x01\x00\x00") == 256

    def test_wrong_length_raises(self):
        with pytest.raises(ValueError):
            _le4_to_int(b"\x00\x00")


# ===========================================================================
# find_set_properties — structural tests only (no grftopy dependency)
# ===========================================================================

class TestFindSetProperties:
    def test_finds_single_call(self):
        src = "SetProperties(props={b'PARA': {}})"
        assert len(list(find_set_properties(src))) == 1

    def test_finds_multiple_calls(self):
        src = "SetProperties(props={b'PARA': {}})\nSetProperties(props={b'PARA': {}})"
        assert len(list(find_set_properties(src))) == 2

    def test_ignores_other_calls(self):
        src = "DefineStrings(feature='TRAIN', lang=0, offset=0, strings=[])"
        assert list(find_set_properties(src)) == []

    def test_empty_source(self):
        assert list(find_set_properties("")) == []


# ===========================================================================
# Full example from the task — using REAL grftopy output
# ===========================================================================

@pytest.mark.skipif(not _HAS_GRF, reason="grf-py not installed")
class TestFullExampleRealOutput:
    """
    Uses grf.SetProperties(...).py(None) — exactly the format produced by
    grftopy.  This is the primary regression test for the reported bug.
    """

    @pytest.fixture(autouse=True)
    def setup(self):
        import grf
        sp = grf.SetProperties(
            props={
                b'INFO': {},
                b'PARA': {
                    b'\x00\x00\x00\x00': {
                        b'NAME': [(127, b'Original TTD Houses'), (46, b'Ursprungliga TTD hus')],
                        b'TYPE': [b'\x01'],
                    },
                    b'\x01\x00\x00\x00': {
                        b'NAME': [(127, b'Roadside trees style'), (46, b'Trotoar-tr\xe4d stil')],
                        b'TYPE': [b'\x00'],
                        b'LIMI': [b'\x00\x00\x00\x00\x01\x00\x00\x00'],
                        b'VALU': {
                            b'\x00\x00\x00\x00': [(127, b'Swedish houses'), (46, b'Svenska hus')],
                            b'\x01\x00\x00\x00': [(127, b'Original TTD'), (46, b'Original TTD')],
                        },
                    },
                    b'\x02\x00\x00\x00': {
                        b'NAME': [(127, b'Flags'), (46, b'Flaggor')],
                        b'TYPE': [b'\x00'],
                        b'LIMI': [b'\x00\x00\x00\x00\x01\x00\x00\x00'],
                        b'VALU': {
                            b'\x00\x00\x00\x00': [(127, b'Swedish flags'), (46, b'Svenska flaggor')],
                            b'\x01\x00\x00\x00': [(127, b'No flags'), (46, b'Inga flaggor')],
                        },
                    },
                },
            }
        )
        # This is the real grftopy output format.
        source = _grftopy_source(sp)
        nodes = list(find_set_properties(source))
        assert len(nodes) == 1, f"Expected 1 node, got {len(nodes)}; source:\n{source}"
        self.triples = parse_set_properties(nodes[0])
        self.by_lang = _results_as_dict(self.triples)

    # --- English (lang 127) ------------------------------------------------

    def test_en_param0_name(self):
        assert self.by_lang[127]["STR_PARAM_0_NAME"] == "Original TTD Houses"

    def test_en_param1_name(self):
        assert self.by_lang[127]["STR_PARAM_1_NAME"] == "Roadside trees style"

    def test_en_param1_pname0(self):
        assert self.by_lang[127]["STR_PARAM_1_PNAME_0"] == "Swedish houses"

    def test_en_param1_pname1(self):
        assert self.by_lang[127]["STR_PARAM_1_PNAME_1"] == "Original TTD"

    def test_en_param2_name(self):
        assert self.by_lang[127]["STR_PARAM_2_NAME"] == "Flags"

    def test_en_param2_pname0(self):
        assert self.by_lang[127]["STR_PARAM_2_PNAME_0"] == "Swedish flags"

    def test_en_param2_pname1(self):
        assert self.by_lang[127]["STR_PARAM_2_PNAME_1"] == "No flags"

    # --- Swedish (lang 46) -------------------------------------------------

    def test_sv_param0_name(self):
        assert self.by_lang[46]["STR_PARAM_0_NAME"] == "Ursprungliga TTD hus"

    def test_sv_param1_name(self):
        # \xe4 (latin-1) → ä
        assert self.by_lang[46]["STR_PARAM_1_NAME"] == "Trotoar-träd stil"

    def test_sv_param1_pname0(self):
        assert self.by_lang[46]["STR_PARAM_1_PNAME_0"] == "Svenska hus"

    def test_sv_param1_pname1(self):
        assert self.by_lang[46]["STR_PARAM_1_PNAME_1"] == "Original TTD"

    def test_sv_param2_name(self):
        assert self.by_lang[46]["STR_PARAM_2_NAME"] == "Flaggor"

    def test_sv_param2_pname0(self):
        assert self.by_lang[46]["STR_PARAM_2_PNAME_0"] == "Svenska flaggor"

    def test_sv_param2_pname1(self):
        assert self.by_lang[46]["STR_PARAM_2_PNAME_1"] == "Inga flaggor"

    # --- Side-effect checks ------------------------------------------------

    def test_info_not_extracted(self):
        all_sids = {sid for _, sid, _ in self.triples}
        assert not any("INFO" in s for s in all_sids)

    def test_type_limi_not_extracted(self):
        all_sids = {sid for _, sid, _ in self.triples}
        assert not any("TYPE" in s or "LIMI" in s for s in all_sids)

    def test_total_triple_count(self):
        # 3 params × 2 langs × NAME = 6
        # params 1 & 2 have 2 values × 2 langs each = 8
        # total = 14
        assert len(self.triples) == 14


# ===========================================================================
# Parameter without VALU — real grftopy output
# ===========================================================================

@pytest.mark.skipif(not _HAS_GRF, reason="grf-py not installed")
class TestParamWithoutValuReal:
    @pytest.fixture(autouse=True)
    def setup(self):
        import grf
        sp = grf.SetProperties(
            props={
                b'PARA': {
                    b'\x00\x00\x00\x00': {
                        b'NAME': [(127, b'Only a name')],
                        b'TYPE': [b'\x01'],
                    }
                }
            }
        )
        source = _grftopy_source(sp)
        nodes = list(find_set_properties(source))
        self.triples = parse_set_properties(nodes[0])

    def test_name_extracted(self):
        by_lang = _results_as_dict(self.triples)
        assert by_lang[127]["STR_PARAM_0_NAME"] == "Only a name"

    def test_no_pname_entries(self):
        assert all("PNAME" not in sid for _, sid, _ in self.triples)

    def test_exactly_one_triple(self):
        assert len(self.triples) == 1


# ===========================================================================
# Multiple VALU entries — real grftopy output
# ===========================================================================

@pytest.mark.skipif(not _HAS_GRF, reason="grf-py not installed")
class TestMultipleValueEntriesReal:
    @pytest.fixture(autouse=True)
    def setup(self):
        import grf
        sp = grf.SetProperties(
            props={
                b'PARA': {
                    b'\x00\x00\x00\x00': {
                        b'NAME': [(127, b'Setting')],
                        b'VALU': {
                            b'\x00\x00\x00\x00': [(127, b'Off')],
                            b'\x01\x00\x00\x00': [(127, b'Low')],
                            b'\x02\x00\x00\x00': [(127, b'High')],
                        },
                    }
                }
            }
        )
        source = _grftopy_source(sp)
        nodes = list(find_set_properties(source))
        self.triples = parse_set_properties(nodes[0])

    def test_all_values_extracted(self):
        by_lang = _results_as_dict(self.triples)
        assert by_lang[127]["STR_PARAM_0_PNAME_0"] == "Off"
        assert by_lang[127]["STR_PARAM_0_PNAME_1"] == "Low"
        assert by_lang[127]["STR_PARAM_0_PNAME_2"] == "High"

    def test_value_order_deterministic(self):
        sids = [sid for _, sid, _ in self.triples if "PNAME" in sid]
        assert sids == [
            "STR_PARAM_0_PNAME_0",
            "STR_PARAM_0_PNAME_1",
            "STR_PARAM_0_PNAME_2",
        ]


# ===========================================================================
# Multiple languages — real grftopy output
# ===========================================================================

@pytest.mark.skipif(not _HAS_GRF, reason="grf-py not installed")
class TestMultipleLanguagesReal:
    @pytest.fixture(autouse=True)
    def setup(self):
        import grf
        # 0x03 = French (lang 3), bytes \xc3\xa7 is UTF-8 'ç' but we use latin-1 here
        sp = grf.SetProperties(
            props={
                b'PARA': {
                    b'\x00\x00\x00\x00': {
                        b'NAME': [(0, b'English'), (3, b'Fran\xe7ais')],
                        b'VALU': {
                            b'\x00\x00\x00\x00': [(0, b'Yes'), (3, b'Oui')],
                        },
                    }
                }
            }
        )
        source = _grftopy_source(sp)
        nodes = list(find_set_properties(source))
        self.triples = parse_set_properties(nodes[0])
        self.by_lang = _results_as_dict(self.triples)

    def test_english_name(self):
        assert self.by_lang[0]["STR_PARAM_0_NAME"] == "English"

    def test_french_name(self):
        assert self.by_lang[3]["STR_PARAM_0_NAME"] == "Français"

    def test_english_pname(self):
        assert self.by_lang[0]["STR_PARAM_0_PNAME_0"] == "Yes"

    def test_french_pname(self):
        assert self.by_lang[3]["STR_PARAM_0_PNAME_0"] == "Oui"

    def test_distinct_lang_ids(self):
        langs = {lid for lid, _, _ in self.triples}
        assert langs == {0, 3}


# ===========================================================================
# Missing NAME (param has only TYPE/LIMI) — real grftopy output
# ===========================================================================

@pytest.mark.skipif(not _HAS_GRF, reason="grf-py not installed")
class TestParamWithoutName:
    def test_no_name_no_crash(self):
        import grf
        sp = grf.SetProperties(
            props={
                b'PARA': {
                    b'\x00\x00\x00\x00': {
                        b'TYPE': [b'\x01'],
                        b'LIMI': [b'\x00\x00\x00\x00\x05\x00\x00\x00'],
                    }
                }
            }
        )
        source = _grftopy_source(sp)
        nodes = list(find_set_properties(source))
        triples = parse_set_properties(nodes[0])
        assert triples == []


# ===========================================================================
# Missing PARA — real grftopy output
# ===========================================================================

@pytest.mark.skipif(not _HAS_GRF, reason="grf-py not installed")
class TestMissingParaReal:
    def test_no_para_no_crash(self):
        import grf
        sp = grf.SetProperties(props={b'INFO': {}})
        source = _grftopy_source(sp)
        nodes = list(find_set_properties(source))
        triples = parse_set_properties(nodes[0])
        assert triples == []


# ===========================================================================
# Full file context (with grf imports and g.bind) — real grftopy output
# ===========================================================================

@pytest.mark.skipif(not _HAS_GRF, reason="grf-py not installed")
class TestFullFileContext:
    """
    SetProperties inside a full generate.py file (with imports, g.bind, etc.)
    must still be recognised and parsed correctly.
    """

    def test_found_in_full_file(self):
        import grf
        sp = grf.SetProperties(
            props={
                b'PARA': {
                    b'\x00\x00\x00\x00': {
                        b'NAME': [(127, b'Test param')],
                    }
                }
            }
        )
        sp_code = _grftopy_source(sp)
        full_file = (
            "# This file is generated by grftopy.\n"
            "import grf\n"
            "from grf import HOUSE\n"
            "g = grf.BaseNewGRF()\n"
            "SetProperties = g.bind(grf.SetProperties)\n"
            "\n"
            + sp_code + "\n"
            "\ng.write('test.grf')\n"
        )
        nodes = list(find_set_properties(full_file))
        # The g.bind(...) line contains 'SetProperties' as a Name, not a Call.
        # find_set_properties must yield exactly the actual Call node.
        assert len(nodes) == 1
        triples = parse_set_properties(nodes[0])
        by_lang = _results_as_dict(triples)
        assert by_lang[127]["STR_PARAM_0_NAME"] == "Test param"


# ===========================================================================
# DefineStrings + SetProperties in same input — real grftopy output
# ===========================================================================

@pytest.mark.skipif(not _HAS_GRF, reason="grf-py not installed")
class TestBothInSameInput:
    """
    Both DefineStrings and SetProperties in one file must both be extracted.
    """

    def test_both_extracted(self):
        import grf
        ds = grf.DefineStrings(
            feature=grf.HOUSE,
            lang=0x00,
            offset=0x0100,
            is_generic_offset=True,
            strings=[b'Town name'],
        )
        sp = grf.SetProperties(
            props={
                b'PARA': {
                    b'\x00\x00\x00\x00': {
                        b'NAME': [(0x00, b'Enable something')],
                    }
                }
            }
        )
        ds_code = textwrap.dedent(ds.py(None)).strip()
        sp_code = _grftopy_source(sp)
        combined = ds_code + "\n\n" + sp_code

        # DefineStrings part
        ds_nodes = list(find_define_strings(combined))
        assert len(ds_nodes) == 1
        feature, lang, offset, strings = parse_define_strings(ds_nodes[0])
        assert strings == [b'Town name']

        # SetProperties part
        sp_nodes = list(find_set_properties(combined))
        assert len(sp_nodes) == 1
        triples = parse_set_properties(sp_nodes[0])
        by_lang = _results_as_dict(triples)
        assert by_lang[0x00]["STR_PARAM_0_NAME"] == "Enable something"


# ===========================================================================
# DefineStrings is unaffected — no grftopy dependency needed
# ===========================================================================

class TestDefineStringsUnaffected:
    SOURCE = textwrap.dedent("""\
        DefineStrings(
            feature='TOWN',
            lang=0x00,
            offset=0x0100,
            is_generic_offset=True,
            strings=[b'Hello world']
        )
    """)

    def test_find_still_works(self):
        nodes = list(find_define_strings(self.SOURCE))
        assert len(nodes) == 1

    def test_set_properties_does_not_match_define_strings(self):
        assert list(find_set_properties(self.SOURCE)) == []

    def test_define_strings_does_not_match_set_properties(self):
        src = "SetProperties(props={b'PARA': {}})"
        assert list(find_define_strings(src)) == []


# ===========================================================================
# parse_define_strings — bad input
# ===========================================================================

class TestParseDefineStringsErrors:
    def _call(self, source: str) -> ast.Call:
        return ast.parse(source).body[0].value

    def test_missing_strings_argument_raises(self):
        call = self._call("DefineStrings(feature='TRAIN', lang=0, offset=0)")
        with pytest.raises(ValueError, match="Missing argument: strings"):
            parse_define_strings(call)

    def test_missing_props_argument_raises(self):
        call = self._call("SetProperties()")
        with pytest.raises(ValueError, match="Missing argument: props"):
            parse_set_properties(call)

    def test_strings_not_a_list_raises(self):
        call = self._call(
            "DefineStrings(feature='TRAIN', lang=0, offset=0, strings='nope')"
        )
        with pytest.raises(ValueError, match="strings must be a list or tuple"):
            parse_define_strings(call)

    def test_non_bytes_string_raises(self):
        call = self._call(
            "DefineStrings(feature='TRAIN', lang=0, offset=0, strings=[b'ok', 'bad'])"
        )
        with pytest.raises(ValueError, match="Every string must be bytes"):
            parse_define_strings(call)

    def test_feature_attribute_cannot_be_literal_evaluated(self):
        call = self._call(
            "DefineStrings(feature=MODULE.FEATURE, lang=0, offset=0, strings=[b'ok'])"
        )
        with pytest.raises(ValueError):
            parse_define_strings(call)


# ===========================================================================
# parse_set_properties — structural edge cases (no grftopy dependency)
# ===========================================================================

class TestParseSetPropertiesEdges:
    def _parse(self, props_source: str):
        call = ast.parse(f"SetProperties(props={props_source})").body[0].value
        return parse_set_properties(call)

    def test_non_dict_param_skipped(self):
        triples = self._parse(
            "{b'PARA': {b'\\x00\\x00\\x00\\x00': b'not a dict'}}"
        )
        assert triples == []

    def test_non_list_name_skipped(self):
        triples = self._parse(
            "{b'PARA': {b'\\x00\\x00\\x00\\x00': {b'NAME': b'not a list'}}}"
        )
        assert triples == []

    def test_non_dict_valu_skipped(self):
        triples = self._parse(
            "{b'PARA': {b'\\x00\\x00\\x00\\x00': {b'NAME': [(0, b'ok')], "
            "b'VALU': b'not a dict'}}}"
        )
        assert triples == [(0, "STR_PARAM_0_NAME", "ok")]

    def test_non_list_valu_entry_skipped(self):
        triples = self._parse(
            "{b'PARA': {b'\\x00\\x00\\x00\\x00': {b'NAME': [(0, b'ok')], "
            "b'VALU': {b'\\x00\\x00\\x00\\x00': b'not a list'}}}}"
        )
        assert triples == [(0, "STR_PARAM_0_NAME", "ok")]

    def test_para_inside_info_found(self):
        # Regression: PARA nested one level inside INFO must be found.
        triples = self._parse(
            "{b'INFO': {b'PARA': {b'\\x00\\x00\\x00\\x00': {b'NAME': [(0, b'nested')]}}}, "
            "b'OTHER': {b'NAME': [(0, b'ignored')]}}"
        )
        assert triples == [(0, "STR_PARAM_0_NAME", "nested")]

    def test_para_two_levels_deep_not_found(self):
        # _find_para searches only one level deep (documented behavior).
        triples = self._parse(
            "{b'A': {b'B': {b'PARA': {b'\\x00\\x00\\x00\\x00': "
            "{b'NAME': [(0, b'deep')]}}}}}"
        )
        assert triples == []


# ===========================================================================
# find_set_properties — bad input
# ===========================================================================

class TestFindSetPropertiesBadInput:
    def test_invalid_syntax_raises(self):
        with pytest.raises(SyntaxError):
            list(find_set_properties("SetProperties("))
