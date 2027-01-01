import argparse
import logging
import sys

from .cargotable import CargoTableError
from .label_tables import RailtypeTableError
from .converter import convert
from .generator.variable_sizes import SizeOverrideError
from .project_logging import setup_logging
from .parser import ParseError


def main():
  parser = argparse.ArgumentParser(description="Partial converter from decompiler GRF output to NML")
  parser.add_argument("input", help="decompiler output .txt/.py file")
  parser.add_argument("-o", "--output", default="output.nml")
  parser.add_argument(
    "--cargotable",
    "--cargo-table",
    dest="cargotable",
    default=None,
    help="opcjonalny plik cargotable używany do zamiany ID cargo na etykiety",
  )
  parser.add_argument(
    "--railtyable-table",
    "--railtype-table",
    dest="railtyable_table",
    default=None,
    help="opcjonalny plik railtyable_table używany do zamiany indeksów railtype na etykiety",
  )
  parser.add_argument(
    "--log-file",
    default=None,
    help="ścieżka do pliku logu diagnostycznego (domyślnie brak pliku)",
  )
  parser.add_argument(
    "--log-level",
    default="INFO",
    choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    help="poziom szczegółowości dla pliku logu (domyślnie INFO)",
  )
  parser.add_argument(
    "--size-config",
    "--variable-size-config",
    dest="size_config",
    default=None,
    help="opcjonalny plik konfiguracji nadpisujący rozmiary zmiennych NML (format: nazwa = rozmiar, jedna na linię)",
  )
  parser.add_argument(
    "--split",
    default=None,
    help="opcjonalny katalog do zapisu podzielonego PNML (per-obiekt)",
  )
  parser.add_argument(
    "--line-numbers",
    action="store_true",
    default=False,
    help="dodaj komentarze z numerami linii źródłowych przed każdym obiektem",
  )
  args = parser.parse_args()

  setup_logging(log_file=args.log_file, log_level=args.log_level)

  try:
    convert(
      args.input,
      args.output,
      log_file=args.log_file,
      log_level=args.log_level,
      cargotable=args.cargotable,
      railtyable_table=args.railtyable_table,
      size_config=args.size_config,
      split_dir=args.split,
      line_numbers=args.line_numbers,
    )
  except RailtypeTableError as exc:
    logging.getLogger("grf2nml").error(str(exc))
    raise SystemExit(str(exc))
  except CargoTableError as exc:
    logging.getLogger("grf2nml").error(str(exc))
    raise SystemExit(str(exc))
  except SizeOverrideError as exc:
    logging.getLogger("grf2nml").error(str(exc))
    raise SystemExit(str(exc))
  except ParseError as exc:
    logging.getLogger("grf2nml").error(str(exc))
    raise SystemExit(str(exc))


if __name__ == "__main__":
  main()
