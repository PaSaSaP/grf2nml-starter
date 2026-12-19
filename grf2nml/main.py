import argparse
import logging
import sys

from .converter import convert
from .logging import setup_logging
from .parser import ParseError


def main():
    parser = argparse.ArgumentParser(
        description="Partial converter from decompiler GRF output to NML"
    )
    parser.add_argument("input", help="decompiler output .txt/.py file")
    parser.add_argument("-o", "--output", default="output.nml")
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
    args = parser.parse_args()

    setup_logging(log_file=args.log_file, log_level=args.log_level)

    try:
        convert(args.input, args.output, log_file=args.log_file, log_level=args.log_level)
    except ParseError as exc:
        logging.getLogger("grf2nml").error(str(exc))
        raise SystemExit(str(exc))


if __name__ == "__main__":
    main()
