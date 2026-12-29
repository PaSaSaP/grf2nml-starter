import sys
import glob
from PIL import Image


def inspect_image(filename):
    print(f"\n{'=' * 80}")
    print(f"FILE: {filename}")
    print('=' * 80)

    try:
        with Image.open(filename) as img:
            print(f"Format: {img.format}")
            print(f"Size: {img.size}")
            print(f"Mode: {img.mode}")
            print(f"Info: {img.info}")

            palette = img.getpalette()

            if palette is not None:
                colors = [
                    tuple(palette[i:i + 3])
                    for i in range(0, len(palette), 3)
                ]

                print(f"\nPalette ({len(colors)} entries):")
                for i in range(0, len(colors), 8):
                    entries = [
                        f"{colors[j]}"
                        for j in range(i, min(i + 8, len(colors)))
                    ]
                    print(",".join(entries))
            else:
                print("\nNo indexed color palette.")
                
    except Exception as e:
        print(f"ERROR: {e}")


if len(sys.argv) < 2:
    print(f"Usage: {sys.argv[0]} <file1> [file2 ...]")
    sys.exit(1)

files = []
for arg in sys.argv[1:]:
    matches = glob.glob(arg)
    files.extend(matches if matches else [arg])

for filename in files:
    inspect_image(filename)
    