import argparse

from .converter import convert
from .parser import ParseError


def main():
    parser = argparse.ArgumentParser(
        description="Partial converter from decompiler GRF output to NML"
    )
    parser.add_argument("input", help="decompiler output .txt/.py file")
    parser.add_argument("-o", "--output", default="output.nml")
    args = parser.parse_args()

    try:
        convert(args.input, args.output)
    except ParseError as exc:
        raise SystemExit(str(exc))


if __name__ == "__main__":
    main()
