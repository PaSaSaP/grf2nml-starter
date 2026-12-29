"""
Unit tests for .lng output handling in grftolng.py:

- update_lng (create/update/replace, CRLF preservation, header handling)
- postprocess_string_parameters (Hungarian grammatical cases, {SKIP} sync)
- postprocess_string_parameters_1 (legacy {SKIP} marking)
- main() edge cases (no entries, language fallback, 0x7F -> English, stdin)

Run with:
    python -m pytest scripts/test_grftolng_output.py -v
"""

import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from grftolng import (  # noqa: E402
    main,
    postprocess_string_parameters,
    postprocess_string_parameters_1,
    update_lng,
)


def _write(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8", newline="")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", newline="")


def _norm(text: str) -> str:
    return text.replace("\r\n", "\n")


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


# ===========================================================================
# update_lng
# ===========================================================================

class TestUpdateLng:
    def test_creates_file_with_header(self, tmp_path):
        target = tmp_path / "english.lng"
        update_lng(target, 0x00, {"STR_A": "alpha"})
        assert _read(target) == "##grflangid 0x00\nSTR_A:alpha\n"

    def test_replaces_and_appends(self, tmp_path):
        target = tmp_path / "english.lng"
        _write(target, "##grflangid 0x00\nSTR_A:old\nSTR_B:bee\n")
        update_lng(target, 0x00, {"STR_A": "new", "STR_C": "sea"})
        assert _read(target) == "##grflangid 0x00\nSTR_A:new\nSTR_B:bee\nSTR_C:sea\n"

    def test_preserves_crlf(self, tmp_path):
        target = tmp_path / "english.lng"
        _write(target, "##grflangid 0x00\r\nSTR_A:old\r\n")
        update_lng(target, 0x00, {"STR_A": "new", "STR_C": "sea"})
        assert _read(target) == "##grflangid 0x00\r\nSTR_A:new\r\nSTR_C:sea\r\n"

    def test_prepends_header_when_missing(self, tmp_path):
        target = tmp_path / "english.lng"
        _write(target, "STR_A:old\n")
        update_lng(target, 0x00, {"STR_A": "new"})
        assert _read(target) == "##grflangid 0x00\nSTR_A:new\n"

    def test_wrong_header_warns_and_keeps_header(self, tmp_path, capsys):
        target = tmp_path / "english.lng"
        _write(target, "##grflangid 0x2E\nSTR_A:old\n")
        update_lng(target, 0x00, {"STR_A": "new"})
        captured = capsys.readouterr()
        assert "WARNING: Unexpected language header" in captured.out
        assert _read(target) == "##grflangid 0x2E\nSTR_A:new\n"

    def test_idempotent(self, tmp_path, capsys):
        target = tmp_path / "english.lng"
        entries = {"STR_A": "alpha"}
        update_lng(target, 0x00, entries)
        update_lng(target, 0x00, entries)
        captured = capsys.readouterr()
        assert "0 added" in captured.out
        assert _read(target) == "##grflangid 0x00\nSTR_A:alpha\n"


# ===========================================================================
# postprocess_string_parameters
# ===========================================================================

class TestPostprocessStringParameters:
    def _setup(self, base: Path, english: str, *others):
        _write(base / "english.lng", english)
        for name, content in others:
            _write(base / name, content)

    def test_hungarian_case_conversion(self, workdir):
        self._setup(
            workdir,
            "##grflangid 0x00\nSTR_GREET:{STRING} hello\n",
            (
                "hungarian.lng",
                "##grflangid 0x24\n"
                "##case NOMINATIVE GENITIVE\n"
                "STR_GREET:[[CASE_BEGIN]][[CASE_VALUE:01]]alma {STRING}"
                "[[CASE_VALUE:02]]korte {STRING}"
                "[[CASE_DEFAULT]]szilva {STRING}[[CASE_END]]\n",
            ),
        )
        postprocess_string_parameters(
            [Path("english.lng"), Path("hungarian.lng")]
        )
        assert _norm(_read(workdir / "hungarian.lng")) == (
            "##grflangid 0x24\n"
            "##case NOMINATIVE GENITIVE\n"
            "STR_GREET:szilva {STRING}\n"
            "STR_GREET.NOMINATIVE:alma {STRING}\n"
            "STR_GREET.GENITIVE:korte {STRING}\n"
        )

    def test_hungarian_missing_default_warns(self, workdir, capsys):
        self._setup(
            workdir,
            "##grflangid 0x00\nSTR_GREET:{STRING} hello\n",
            (
                "hungarian.lng",
                "##grflangid 0x24\n"
                "##case NOMINATIVE GENITIVE\n"
                "STR_GREET:[[CASE_BEGIN]][[CASE_VALUE:01]]alma {STRING}[[CASE_END]]\n",
            ),
        )
        postprocess_string_parameters(
            [Path("english.lng"), Path("hungarian.lng")]
        )
        assert "missing default grammatical form" in capsys.readouterr().out
        assert "[[CASE_BEGIN]]" in _read(workdir / "hungarian.lng")

    def test_hungarian_unknown_case_index_warns(self, workdir, capsys):
        self._setup(
            workdir,
            "##grflangid 0x00\nSTR_GREET:{STRING} hello\n",
            (
                "hungarian.lng",
                "##grflangid 0x24\n"
                "##case NOMINATIVE GENITIVE\n"
                "STR_GREET:[[CASE_BEGIN]][[CASE_VALUE:09]]alma {STRING}"
                "[[CASE_DEFAULT]]szilva {STRING}[[CASE_END]]\n",
            ),
        )
        postprocess_string_parameters(
            [Path("english.lng"), Path("hungarian.lng")]
        )
        assert "unknown case index 09" in capsys.readouterr().out
        assert "[[CASE_BEGIN]]" in _read(workdir / "hungarian.lng")

    def test_non_hungarian_not_case_converted(self, workdir):
        self._setup(
            workdir,
            "##grflangid 0x00\nSTR_GREET:{STRING} hello\n",
            (
                "german.lng",
                "##grflangid 0x21\n"
                "STR_GREET:[[CASE_BEGIN]][[CASE_VALUE:01]]alma {STRING}"
                "[[CASE_DEFAULT]]szilva {STRING}[[CASE_END]]\n",
            ),
        )
        postprocess_string_parameters(
            [Path("english.lng"), Path("german.lng")]
        )
        content = _read(workdir / "german.lng")
        assert "[[CASE_BEGIN]]" in content
        assert "STR_GREET.NOMINATIVE" not in content

    def test_missing_string_parameter_gets_skip(self, workdir):
        self._setup(
            workdir,
            "##grflangid 0x00\nSTR_GREET:{STRING} hello\nSTR_OK:plain\n",
            (
                "german.lng",
                "##grflangid 0x21\nSTR_GREET:hallo\nSTR_OK:ok\n",
            ),
        )
        postprocess_string_parameters(
            [Path("english.lng"), Path("german.lng")]
        )
        assert _norm(_read(workdir / "german.lng")) == (
            "##grflangid 0x21\nSTR_GREET:{SKIP}hallo\nSTR_OK:ok\n"
        )

    def test_english_not_modified(self, workdir):
        self._setup(
            workdir,
            "##grflangid 0x00\nSTR_GREET:{STRING} hello\n",
            ("german.lng", "##grflangid 0x21\nSTR_GREET:hallo\n"),
        )
        postprocess_string_parameters(
            [Path("english.lng"), Path("german.lng")]
        )
        assert _read(workdir / "english.lng") == (
            "##grflangid 0x00\nSTR_GREET:{STRING} hello\n"
        )


# ===========================================================================
# postprocess_string_parameters_1 (legacy)
# ===========================================================================

class TestPostprocessStringParametersLegacy:
    def test_adds_skip_markers(self, workdir, capsys):
        _write(workdir / "english.lng", "##grflangid 0x00\nSTR_GREET:{STRING} hello\n")
        _write(workdir / "german.lng", "##grflangid 0x21\nSTR_GREET:hallo\nSTR_OK:ok\n")
        postprocess_string_parameters_1(
            [Path("english.lng"), Path("german.lng")]
        )
        assert "added {SKIP} markers" in capsys.readouterr().out
        assert _norm(_read(workdir / "german.lng")) == (
            "##grflangid 0x21\nSTR_GREET:{SKIP}hallo\nSTR_OK:ok\n"
        )


# ===========================================================================
# main() edge cases
# ===========================================================================

class TestMainEdgeCases:
    def _run(self, monkeypatch, tmp_path, source: str, *, stdin: bool = False):
        (tmp_path / "input.py").write_text(source, encoding="utf-8")
        monkeypatch.chdir(tmp_path)
        if stdin:
            monkeypatch.setattr(sys, "stdin", io.StringIO(source))
            monkeypatch.setattr(sys, "argv", ["grftolng.py"])
        else:
            monkeypatch.setattr(sys, "argv", ["grftolng.py", str(tmp_path / "input.py")])
        main()

    def test_no_entries_prints_message(self, tmp_path, monkeypatch, capsys):
        self._run(monkeypatch, tmp_path, "x = 1\n")
        assert "No DefineStrings or SetProperties found." in capsys.readouterr().out
        assert not (tmp_path / "english.lng").exists()

    def test_unknown_language_falls_back(self, tmp_path, monkeypatch):
        self._run(
            monkeypatch,
            tmp_path,
            "DefineStrings(feature='TRAIN', lang=0x51, offset=0, strings=[b'hi'])\n",
        )
        assert (tmp_path / "lang_51.lng").exists()
        assert not (tmp_path / "english.lng").exists()

    def test_0x7f_mapped_to_english(self, tmp_path, monkeypatch):
        self._run(
            monkeypatch,
            tmp_path,
            "DefineStrings(feature='TRAIN', lang=0x7F, offset=0, strings=[b'hi'])\n",
        )
        assert _read(tmp_path / "english.lng") == (
            "##grflangid 0x00\nSTR_TRAIN_0000:hi\n"
        )

    def test_stdin_input(self, tmp_path, monkeypatch):
        self._run(
            monkeypatch,
            tmp_path,
            "DefineStrings(feature='TRAIN', lang=0x00, offset=0, strings=[b'from stdin'])\n",
            stdin=True,
        )
        assert _read(tmp_path / "english.lng") == (
            "##grflangid 0x00\nSTR_TRAIN_0000:from stdin\n"
        )