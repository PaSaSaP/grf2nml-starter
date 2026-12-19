import argparse

parser = argparse.ArgumentParser()
parser.add_argument("-i", required=True, help="Input file")
parser.add_argument("-o", required=True, help="Output file")
parser.add_argument("-1", type=int, required=True, help="First line (1-based)")
parser.add_argument("-2", type=int, required=True, help="Last line (inclusive)")

args = parser.parse_args()

if args.__dict__["1"] < 1 or args.__dict__["2"] < args.__dict__["1"]:
    parser.error("Invalid line range")

with open(args.i, "r", encoding="utf-8") as f:
    lines = f.readlines()

start = args.__dict__["1"] - 1
end = args.__dict__["2"]

with open(args.o, "w", encoding="utf-8", newline="") as f:
    f.writelines(lines[start:end])
    f.write("\n")
