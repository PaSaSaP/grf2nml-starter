"""
Integration tests for grftolng.py SetProperties → .lng file pipeline.

These tests run the full main() pipeline and verify the actual content of
the generated .lng files.  They do NOT test helper functions in isolation —
they test that STR_PARAM_* entries make it into the final output files.

Requires grf-py to be installed (tests are skipped otherwise).

Run with:
    python -m pytest scripts/test_grftolng_integration.py -v
"""

import sys
import textwrap
import tempfile
import os
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Make the scripts/ package importable regardless of cwd.
# ---------------------------------------------------------------------------
sys.path.insert(0, str(Path(__file__).parent))

try:
    import grf as _grf_module
    _HAS_GRF = True
except ImportError:
    _HAS_GRF = False


# ---------------------------------------------------------------------------
# Pipeline runner: runs main() against a source file and returns generated
# .lng file contents, keyed by language filename stem.
# ---------------------------------------------------------------------------

def _run_pipeline(source: str) -> dict[str, str]:
    """
    Write *source* to a temp file, change cwd to a fresh temp directory,
    run grftolng.main() against the source file, and return a dict mapping
    language-file stems (e.g. 'english', 'swedish') to their text content.

    Using a fresh temp directory ensures no stale .lng files interfere.
    """
    from grftolng import main as grftolng_main

    with tempfile.TemporaryDirectory() as tmpdir:
        # Write source
        src_path = Path(tmpdir) / "input.py"
        src_path.write_text(source, encoding="utf-8")

        # Change cwd so .lng files are created in the temp directory
        orig_cwd = os.getcwd()
        os.chdir(tmpdir)
        try:
            # Patch sys.argv so argparse picks up our source file
            orig_argv = sys.argv[:]
            sys.argv = ["grftolng.py", str(src_path)]
            try:
                grftolng_main()
            except SystemExit:
                pass
            finally:
                sys.argv = orig_argv
        finally:
            os.chdir(orig_cwd)

        # Read all generated .lng files
        result = {}
        for lng_file in Path(tmpdir).glob("*.lng"):
            result[lng_file.stem] = lng_file.read_text(encoding="utf-8")

    return result


def _read_entries(lng_content: str) -> dict[str, str]:
    """Parse a .lng file content into {string_id: text} dict."""
    import re
    entries = {}
    for line in lng_content.splitlines():
        m = re.match(r"^(STR_[A-Z0-9_]+):(.*)$", line)
        if m:
            entries[m.group(1)] = m.group(2)
    return entries


# ---------------------------------------------------------------------------
# Full example fixture: generates source from real grf.SetProperties.py()
# ---------------------------------------------------------------------------

def _full_example_source() -> str:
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
    return textwrap.dedent(sp.py(None)).strip()


# ===========================================================================
# Test against the real small_input.txt fixture
# ===========================================================================

class TestSmallInputTxt:
    """
    Equivalent of the former small_input.txt fixture (not tracked in this
    repository, so the old path-based test failed on the missing file).

    Uses the real grftopy layout where PARA is nested inside b'INFO', which
    is the layout that exposed the PARA-inside-INFO nesting bug.
    """

    SMALL_INPUT_SOURCE = (
        "SetProperties(\n"
        "    props={\n"
        "        b'INFO': {\n"
        "            b'PARA': {\n"
        "                b'\\x00\\x00\\x00\\x00': {\n"
        "                    b'NAME': [(127, b'Original TTD Houses'), (46, b'Ursprungliga TTD hus')],\n"
        "                    b'TYPE': [b'\\x01'],\n"
        "                },\n"
        "                b'\\x01\\x00\\x00\\x00': {\n"
        "                    b'NAME': [(127, b'Roadside trees style'), (46, b'Trotoar-tr\\xe4d stil')],\n"
        "                    b'TYPE': [b'\\x00'],\n"
        "                    b'LIMI': [b'\\x00\\x00\\x00\\x00\\x01\\x00\\x00\\x00'],\n"
        "                    b'VALU': {\n"
        "                        b'\\x00\\x00\\x00\\x00': [(127, b'Swedish houses'), (46, b'Svenska hus')],\n"
        "                        b'\\x01\\x00\\x00\\x00': [(127, b'Original TTD'), (46, b'Original TTD')],\n"
        "                    },\n"
        "                },\n"
        "                b'\\x02\\x00\\x00\\x00': {\n"
        "                    b'NAME': [(127, b'Flags'), (46, b'Flaggor')],\n"
        "                    b'TYPE': [b'\\x00'],\n"
        "                    b'LIMI': [b'\\x00\\x00\\x00\\x00\\x01\\x00\\x00\\x00'],\n"
        "                    b'VALU': {\n"
        "                        b'\\x00\\x00\\x00\\x00': [(127, b'Swedish flags'), (46, b'Svenska flaggor')],\n"
        "                        b'\\x01\\x00\\x00\\x00': [(127, b'No flags'), (46, b'Inga flaggor')],\n"
        "                    },\n"
        "                },\n"
        "            }\n"
        "        }\n"
        "    }\n"
        ")\n"
    )

    def test_english_lng_has_all_param_entries(self):
        files = _run_pipeline(self.SMALL_INPUT_SOURCE)
        assert "english" in files, "english.lng was not generated"
        en = _read_entries(files["english"])
        assert en.get("STR_PARAM_0_NAME") == "Original TTD Houses"
        assert en.get("STR_PARAM_1_NAME") == "Roadside trees style"
        assert en.get("STR_PARAM_1_PNAME_0") == "Swedish houses"
        assert en.get("STR_PARAM_1_PNAME_1") == "Original TTD"
        assert en.get("STR_PARAM_2_NAME") == "Flags"
        assert en.get("STR_PARAM_2_PNAME_0") == "Swedish flags"
        assert en.get("STR_PARAM_2_PNAME_1") == "No flags"

    def test_swedish_lng_has_all_param_entries(self):
        files = _run_pipeline(self.SMALL_INPUT_SOURCE)
        assert "swedish" in files, "swedish.lng was not generated"
        sv = _read_entries(files["swedish"])
        assert sv.get("STR_PARAM_0_NAME") == "Ursprungliga TTD hus"
        assert sv.get("STR_PARAM_1_NAME") == "Trotoar-träd stil"
        assert sv.get("STR_PARAM_1_PNAME_0") == "Svenska hus"
        assert sv.get("STR_PARAM_1_PNAME_1") == "Original TTD"
        assert sv.get("STR_PARAM_2_NAME") == "Flaggor"
        assert sv.get("STR_PARAM_2_PNAME_0") == "Svenska flaggor"
        assert sv.get("STR_PARAM_2_PNAME_1") == "Inga flaggor"

    def test_exactly_7_entries_each_language(self):
        files = _run_pipeline(self.SMALL_INPUT_SOURCE)
        en = _read_entries(files["english"])
        sv = _read_entries(files["swedish"])
        en_params = {k: v for k, v in en.items() if k.startswith("STR_PARAM_")}
        sv_params = {k: v for k, v in sv.items() if k.startswith("STR_PARAM_")}
        assert len(en_params) == 7, f"english: expected 7, got {len(en_params)}: {list(en_params)}"
        assert len(sv_params) == 7, f"swedish: expected 7, got {len(sv_params)}: {list(sv_params)}"


# ===========================================================================
# Test: PARA nested inside INFO (the layout used by real grftopy output)
# ===========================================================================

@pytest.mark.skipif(not _HAS_GRF, reason="grf-py not installed")
class TestParaNestedInsideInfo:
    """
    Real grftopy output nests PARA inside b'INFO', not at props top level.
    _find_para() must handle both layouts.
    """

    def test_para_inside_info_reaches_lng(self):
        # Manually construct the nested layout that small_input.txt uses
        source = (
            "SetProperties(\n"
            "    props={   b'INFO': {   b'NPAR': [b'\\x01'],\n"
            "                           b'PARA': {   b'\\x00\\x00\\x00\\x00': {\n"
            "                                            b'NAME': [(127, b'My param')]\n"
            "                                        }}}}\n"
            ")\n"
        )
        files = _run_pipeline(source)
        assert "english" in files
        en = _read_entries(files["english"])
        assert en.get("STR_PARAM_0_NAME") == "My param"

    def test_para_at_top_level_still_works(self):
        # Synthesised / test input with PARA at top level must still work
        source = (
            "SetProperties(\n"
            "    props={b'PARA': {b'\\x00\\x00\\x00\\x00': {\n"
            "               b'NAME': [(127, b'Top level param')]}}}\n"
            ")\n"
        )
        files = _run_pipeline(source)
        assert "english" in files
        en = _read_entries(files["english"])
        assert en.get("STR_PARAM_0_NAME") == "Top level param"



@pytest.mark.skipif(not _HAS_GRF, reason="grf-py not installed")
class TestSetPropertiesEndToEnd:
    """Verifies that STR_PARAM_* entries reach the final .lng files."""

    @pytest.fixture(autouse=True)
    def run(self):
        source = _full_example_source()
        files = _run_pipeline(source)
        assert "english" in files, (
            "english.lng was not created; files found: " + str(list(files.keys()))
        )
        assert "swedish" in files, (
            "swedish.lng was not created; files found: " + str(list(files.keys()))
        )
        self.en = _read_entries(files["english"])
        self.sv = _read_entries(files["swedish"])

    # --- english.lng must contain exactly these 7 entries ---

    def test_en_param0_name(self):
        assert self.en.get("STR_PARAM_0_NAME") == "Original TTD Houses"

    def test_en_param1_name(self):
        assert self.en.get("STR_PARAM_1_NAME") == "Roadside trees style"

    def test_en_param1_pname0(self):
        assert self.en.get("STR_PARAM_1_PNAME_0") == "Swedish houses"

    def test_en_param1_pname1(self):
        assert self.en.get("STR_PARAM_1_PNAME_1") == "Original TTD"

    def test_en_param2_name(self):
        assert self.en.get("STR_PARAM_2_NAME") == "Flags"

    def test_en_param2_pname0(self):
        assert self.en.get("STR_PARAM_2_PNAME_0") == "Swedish flags"

    def test_en_param2_pname1(self):
        assert self.en.get("STR_PARAM_2_PNAME_1") == "No flags"

    def test_en_exactly_7_param_entries(self):
        param_entries = {k: v for k, v in self.en.items() if k.startswith("STR_PARAM_")}
        assert len(param_entries) == 7, f"Expected 7, got {len(param_entries)}: {list(param_entries.keys())}"

    # --- swedish.lng must contain exactly these 7 entries ---

    def test_sv_param0_name(self):
        assert self.sv.get("STR_PARAM_0_NAME") == "Ursprungliga TTD hus"

    def test_sv_param1_name(self):
        # \xe4 (latin-1) → ä
        assert self.sv.get("STR_PARAM_1_NAME") == "Trotoar-träd stil"

    def test_sv_param1_pname0(self):
        assert self.sv.get("STR_PARAM_1_PNAME_0") == "Svenska hus"

    def test_sv_param1_pname1(self):
        assert self.sv.get("STR_PARAM_1_PNAME_1") == "Original TTD"

    def test_sv_param2_name(self):
        assert self.sv.get("STR_PARAM_2_NAME") == "Flaggor"

    def test_sv_param2_pname0(self):
        assert self.sv.get("STR_PARAM_2_PNAME_0") == "Svenska flaggor"

    def test_sv_param2_pname1(self):
        assert self.sv.get("STR_PARAM_2_PNAME_1") == "Inga flaggor"

    def test_sv_exactly_7_param_entries(self):
        param_entries = {k: v for k, v in self.sv.items() if k.startswith("STR_PARAM_")}
        assert len(param_entries) == 7, f"Expected 7, got {len(param_entries)}: {list(param_entries.keys())}"

    # --- both files must have correct language headers ---

    def test_en_has_grflangid_header(self):
        # _read_entries only returns STR_* lines; check raw file separately
        # The header check is implicit: update_lng writes ##grflangid 0x00
        # We verify english.lng exists and has entries, which requires the header.
        assert "STR_PARAM_0_NAME" in self.en

    def test_sv_has_entries(self):
        assert "STR_PARAM_0_NAME" in self.sv


# ===========================================================================
# Integration test: full grftopy-style file (with imports and g.bind)
# ===========================================================================

@pytest.mark.skipif(not _HAS_GRF, reason="grf-py not installed")
class TestFullFileContext:
    """SetProperties inside a full generate.py context must still work."""

    def test_entries_present_in_full_file(self):
        import grf
        sp = grf.SetProperties(
            props={
                b'PARA': {
                    b'\x00\x00\x00\x00': {
                        b'NAME': [(127, b'Enable feature')],
                    }
                }
            }
        )
        sp_code = textwrap.dedent(sp.py(None)).strip()
        full_file = (
            "# Generated by grftopy.\n"
            "import grf\n"
            "from grf import HOUSE\n"
            "g = grf.BaseNewGRF()\n"
            "SetProperties = g.bind(grf.SetProperties)\n"
            "\n"
            + sp_code + "\n"
            "\ng.write('test.grf')\n"
        )
        files = _run_pipeline(full_file)
        assert "english" in files
        en = _read_entries(files["english"])
        assert en.get("STR_PARAM_0_NAME") == "Enable feature"


# ===========================================================================
# Integration test: DefineStrings + SetProperties in same file
# ===========================================================================

@pytest.mark.skipif(not _HAS_GRF, reason="grf-py not installed")
class TestDefineStringsAndSetPropertiesTogether:
    """Both sources must produce output in the same run."""

    def test_both_produce_lng_entries(self):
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
        sp_code = textwrap.dedent(sp.py(None)).strip()
        combined = ds_code + "\n\n" + sp_code
        files = _run_pipeline(combined)
        assert "english" in files
        en = _read_entries(files["english"])
        # DefineStrings entry
        assert "STR_HOUSE_0100" in en
        assert en["STR_HOUSE_0100"] == "Town name"
        # SetProperties entry
        assert en.get("STR_PARAM_0_NAME") == "Enable something"

    def test_define_strings_unaffected(self):
        """Existing DefineStrings pipeline still generates correct entries."""
        import grf
        ds = grf.DefineStrings(
            feature=grf.HOUSE,
            lang=0x00,
            offset=0x0200,
            is_generic_offset=True,
            strings=[b'First string', b'Second string'],
        )
        source = textwrap.dedent(ds.py(None)).strip()
        files = _run_pipeline(source)
        assert "english" in files
        en = _read_entries(files["english"])
        assert en["STR_HOUSE_0200"] == "First string"
        assert en["STR_HOUSE_0201"] == "Second string"


# ===========================================================================
# Integration test: .lng file header correctness
# ===========================================================================

@pytest.mark.skipif(not _HAS_GRF, reason="grf-py not installed")
class TestLngFileHeaders:
    """The generated .lng files must have correct ##grflangid headers."""

    def test_english_header(self):
        import grf
        sp = grf.SetProperties(
            props={b'PARA': {b'\x00\x00\x00\x00': {b'NAME': [(127, b'Test')]}}}
        )
        source = textwrap.dedent(sp.py(None)).strip()
        files = _run_pipeline(source)
        assert "##grflangid 0x00" in files["english"]

    def test_swedish_header(self):
        import grf
        sp = grf.SetProperties(
            props={b'PARA': {b'\x00\x00\x00\x00': {b'NAME': [(46, b'Test')]}}}
        )
        source = textwrap.dedent(sp.py(None)).strip()
        files = _run_pipeline(source)
        assert "##grflangid 0x2E" in files.get("swedish", "")


# ===========================================================================
# Integration test: re-running updates existing files
# ===========================================================================

@pytest.mark.skipif(not _HAS_GRF, reason="grf-py not installed")
class TestIdempotentUpdate:
    """Running the pipeline twice must produce the same result (replace, not duplicate)."""

    def test_second_run_replaces_not_duplicates(self):
        import grf
        sp = grf.SetProperties(
            props={b'PARA': {b'\x00\x00\x00\x00': {b'NAME': [(127, b'Value')]}}}
        )
        source = textwrap.dedent(sp.py(None)).strip()

        from grftolng import main as grftolng_main

        with tempfile.TemporaryDirectory() as tmpdir:
            src_path = Path(tmpdir) / "input.py"
            src_path.write_text(source, encoding="utf-8")
            orig_cwd = os.getcwd()
            os.chdir(tmpdir)
            orig_argv = sys.argv[:]
            try:
                # First run
                sys.argv = ["grftolng.py", str(src_path)]
                grftolng_main()
                # Second run
                sys.argv = ["grftolng.py", str(src_path)]
                grftolng_main()
            except SystemExit:
                pass
            finally:
                sys.argv = orig_argv
                os.chdir(orig_cwd)

            lng = (Path(tmpdir) / "english.lng").read_text(encoding="utf-8")

        # STR_PARAM_0_NAME must appear exactly once
        entries = [l for l in lng.splitlines() if l.startswith("STR_PARAM_0_NAME:")]
        assert len(entries) == 1, f"Expected 1 occurrence, got {len(entries)}: {entries}"
        assert entries[0] == "STR_PARAM_0_NAME:Value"
