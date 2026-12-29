
import sys
import glob
import shutil
import re
from pathlib import Path
from PIL import Image


# Official OpenTTD _palmap_w2d: Windows TTD -> DOS TTD.
PALETTE_MAP = [
    0, 1, 2, 3, 4, 5, 6, 7,
    8, 9, 10, 11, 12, 13, 14, 15,
    16, 17, 18, 19, 20, 21, 22, 23,
    24, 25, 26, 27, 28, 29, 30, 31,
    6, 7, 34, 35, 36, 37, 38, 39,
    8, 41, 42, 43, 44, 45, 46, 47,
    48, 49, 50, 51, 52, 53, 54, 55,
    56, 57, 58, 59, 60, 61, 62, 63,
    64, 65, 66, 67, 68, 69, 70, 71,
    72, 73, 74, 75, 76, 77, 78, 79,
    80, 81, 82, 83, 84, 85, 86, 87,
    4, 89, 90, 91, 92, 93, 94, 95,
    96, 97, 98, 99, 100, 101, 102, 103,
    104, 105, 5, 107, 108, 109, 110, 111,
    112, 113, 114, 115, 116, 117, 118, 119,
    120, 121, 122, 123, 124, 125, 126, 127,
    128, 129, 130, 131, 132, 133, 134, 135,
    3, 137, 138, 139, 140, 141, 142, 143,
    144, 145, 146, 147, 148, 149, 150, 151,
    152, 153, 154, 155, 156, 157, 158, 159,
    160, 161, 162, 163, 164, 165, 166, 167,
    168, 169, 170, 171, 172, 173, 174, 175,
    176, 177, 178, 179, 180, 181, 182, 183,
    184, 185, 186, 187, 188, 189, 190, 191,
    192, 193, 194, 195, 196, 197, 198, 199,
    200, 201, 202, 203, 204, 205, 206, 207,
    208, 209, 210, 211, 212, 213, 214, 1,
    2, 245, 246, 247, 248, 249, 250, 251,
    252, 253, 254, 227, 228, 229, 230, 231,
    232, 233, 234, 235, 236, 237, 238, 239,
    240, 241, 242, 243, 244, 9, 218, 219,
    220, 221, 222, 223, 224, 225, 226, 255,
]


def load_gpl_palette(filename):
    colors = []

    with open(filename, encoding="utf-8") as file:
        for line in file:
            match = re.match(
                r"^\s*(\d+)\s+(\d+)\s+(\d+)(?:\s|$)",
                line
            )
            if match:
                rgb = tuple(map(int, match.groups()))

                if any(c > 255 for c in rgb):
                    raise ValueError(f"Invalid RGB value: {rgb}")

                colors.append(rgb)

    if len(colors) != 256:
        raise ValueError(
            f"Expected 256 palette entries, got {len(colors)}"
        )

    return [component for color in colors for component in color]


def convert_image(filename, dos_palette):
    filename = Path(filename)
    backup = Path(str(filename) + ".bak")

    try:
        # Always use the original image when a backup exists.
        if backup.exists():
            source = backup
        else:
            shutil.copy2(filename, backup)
            source = filename

        with Image.open(source) as img:
            if img.mode != "P":
                raise ValueError(
                    f"Expected indexed PNG (P), got {img.mode}"
                )

            if len(PALETTE_MAP) != 256:
                raise ValueError("Invalid palette mapping")

            # Convert Windows palette indices to DOS indices.
            pixels = bytes(
                PALETTE_MAP[index]
                for index in img.getdata()
            )

            converted = Image.frombytes("P", img.size, pixels)

            # Install the actual DOS RGB palette.
            converted.putpalette(dos_palette)

            save_options = {}

            if "transparency" in img.info:
                save_options["transparency"] = img.info["transparency"]

            if "dpi" in img.info:
                save_options["dpi"] = img.info["dpi"]

            if "icc_profile" in img.info:
                save_options["icc_profile"] = img.info["icc_profile"]

            converted.save(filename, **save_options)

        print(f"OK: {filename}")

    except Exception as error:
        print(f"ERROR: {filename}: {error}")


def main():
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <file1> [file2 ...]")
        sys.exit(1)

    palette_file = Path(__file__).with_name("ttd-newgrf-dos.gpl")

    if not palette_file.exists():
        print(f"Missing DOS palette: {palette_file}")
        sys.exit(1)

    try:
        dos_palette = load_gpl_palette(palette_file)
    except Exception as error:
        print(f"Palette error: {error}")
        sys.exit(1)

    files = []
    for arg in sys.argv[1:]:
        matches = glob.glob(arg)
        files.extend(matches if matches else [arg])

    files = list(dict.fromkeys(files))

    for filename in files:
        convert_image(filename, dos_palette)


if __name__ == "__main__":
    main()
