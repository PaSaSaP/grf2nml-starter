"""Porównuje wygenerowane wyniki konwertera z zapisem baseline.

Uruchamiać z katalogu głównego repozytorium:

    python scripts/compare_corpus.py

Tryb zapisu baseline (tylko Etap 0, bez zmian w konwerterze):

    python scripts/compare_corpus.py --write-baseline

Skrypt nie modyfikuje kodu konwertera ani istniejących testów. Tymczasowe
pliki trafiają do katalogu systemowego (tempfile.TemporaryDirectory), nie do
repozytorium.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

CORPUS_DIR = REPO_ROOT / "grf2nml" / "tests" / "corpus"
BASELINE_PATH = CORPUS_DIR / "baseline.json"

from grf2nml.converter import convert  # noqa: E402


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def load_baseline(path: Path = BASELINE_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def run_case(tmp: Path, case: dict) -> dict:
    """Uruchamia convert() dla jednego przypadku i zwraca hash'e wyników."""
    input_path = CORPUS_DIR / case["input"]
    output_path = tmp / "output.nml"
    options = case.get("options", {}) or {}

    kwargs = {}
    if "cargotable" in options:
        kwargs["cargotable"] = str(REPO_ROOT / options["cargotable"])
    if "size_config" in options:
        kwargs["size_config"] = str(REPO_ROOT / options["size_config"])

    convert(str(input_path), str(output_path), **kwargs)
    standard_bytes = output_path.read_bytes()
    result: dict = {"standard_sha256": sha256_bytes(standard_bytes)}

    if options.get("split"):
        split_dir = tmp / "split"
        split_dir.mkdir(parents=True, exist_ok=True)
        convert(str(input_path), str(output_path), split_dir=str(split_dir), **kwargs)
        result["split_files"] = {
            f.name: sha256_file(f) for f in sorted(split_dir.iterdir())
        }
        # Standardowe wyjście musi być byte-identyczne z/bez --split.
        result["standard_with_split_sha256"] = sha256_bytes(output_path.read_bytes())

    return result


def write_baseline(baseline_path: Path = BASELINE_PATH) -> None:
    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    cases = sorted(
        p for p in CORPUS_DIR.glob("*.py") if p.name != "baseline.json"
    )
    payload: dict = {
        "commit": "c9edc21b6c15d35f8d4ab817314717a421b40650",
        "python": sys.version.split()[0],
        "created_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat().replace("+00:00", "Z"),
        "notes": (
            "Baseline Etapu 0. Konwersja wykonywana przez publiczne API "
            "grf2nml.converter.convert(). Każdy case to plik .py w tym katalogu;"
            " opcje (np. --split, --cargotable, --size-config) w polu options."
        ),
        "cases": {},
    }
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for case_path in cases:
            case = {"input": case_path.name, "description": "", "options": {}}
            result = run_case(tmp_path, case)
            payload["cases"][case_path.name] = {
                "description": case.get("description", ""),
                "input": case["input"],
                "options": case.get("options", {}),
                "standard_sha256": result["standard_sha256"],
                "split_files": result.get("split_files"),
            }
    baseline_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"Baseline zapisany: {baseline_path} ({len(payload['cases'])} case'ów)")


def compare(baseline_path: Path = BASELINE_PATH, verbose: bool = False) -> int:
    baseline = load_baseline(baseline_path)
    failures = 0
    checked = 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for case_name, expected in sorted(baseline["cases"].items()):
            case = {
                "input": case_name,
                "description": expected.get("description", ""),
                "options": expected.get("options", {}) or {},
            }
            actual = run_case(tmp_path, case)
            checked += 1
            diffs: list[str] = []

            if actual["standard_sha256"] != expected["standard_sha256"]:
                diffs.append(f"  standard NML: baseline {expected['standard_sha256']} != actual {actual['standard_sha256']}")
            if "split_files" in expected:
                expected_split = expected["split_files"] or {}
                actual_split = actual.get("split_files") or {}
                all_names = sorted(set(expected_split) | set(actual_split))
                for name in all_names:
                    eh = expected_split.get(name)
                    ah = actual_split.get(name)
                    if eh != ah:
                        diffs.append(f"  split plik {name}: baseline {eh} != actual {ah}")
            if "standard_with_split_sha256" in expected:
                if actual.get("standard_with_split_sha256") != expected["standard_with_split_sha256"]:
                    diffs.append("  standard NML z --split różni się od standardowego bez --split")

            if diffs:
                failures += 1
                print(f"ROŻNICA: {case_name}")
                for d in diffs:
                    print(d)
            elif verbose:
                print(f"OK: {case_name}")

    print(f"Sprawdzone case'y: {checked}, różnice: {failures}")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Porównanie wyników konwertera z baseline Etapu 0."
    )
    parser.add_argument(
        "--write-baseline",
        action="store_true",
        help="zapisz nowy baseline (tylko do odtworzenia punktu odniesienia)",
    )
    parser.add_argument(
        "--baseline",
        default=str(BASELINE_PATH),
        help="ścieżka do pliku baseline.json",
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="wypisz OK dla każdego case'u",
    )
    args = parser.parse_args(argv)

    baseline_path = Path(args.baseline)
    if not baseline_path.is_absolute():
        baseline_path = REPO_ROOT / baseline_path

    if args.write_baseline:
        write_baseline(baseline_path)
        return 0

    if not baseline_path.exists():
        print(f"Brak baseline: {baseline_path}. Uruchom z --write-baseline.", file=sys.stderr)
        return 2

    return compare(baseline_path, verbose=args.verbose)


if __name__ == "__main__":
    raise SystemExit(main())
