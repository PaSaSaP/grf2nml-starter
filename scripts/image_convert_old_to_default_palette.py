
import sys
import glob
import shutil
from pathlib import Path
from PIL import Image


# OpenTTD _palmap_w2d: Windows TTD -> DOS TTD.
W2D = [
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


# OpenTTD _palmap_d2w: DOS TTD -> Windows TTD.
D2W = [
    0, 215, 216, 136, 88, 106, 32, 33,
    40, 245, 10, 11, 12, 13, 14, 15,
    16, 17, 18, 19, 20, 21, 22, 23,
    24, 25, 26, 27, 28, 29, 30, 31,
    53, 54, 34, 35, 36, 37, 38, 39,
    178, 41, 42, 43, 44, 45, 46, 47,
    48, 49, 50, 51, 52, 53, 54, 55,
    56, 57, 58, 59, 60, 61, 62, 63,
    64, 65, 66, 67, 68, 69, 70, 71,
    72, 73, 74, 75, 76, 77, 78, 79,
    80, 81, 82, 83, 84, 85, 86, 87,
    96, 89, 90, 91, 92, 93, 94, 95,
    96, 97, 98, 99, 100, 101, 102, 103,
    104, 105, 53, 107, 108, 109, 110, 111,
    112, 113, 114, 115, 116, 117, 118, 119,
    120, 121, 122, 123, 124, 125, 126, 127,
    128, 129, 130, 131, 132, 133, 134, 135,
    170, 137, 138, 139, 140, 141, 142, 143,
    144, 145, 146, 147, 148, 149, 150, 151,
    152, 153, 154, 155, 156, 157, 158, 159,
    160, 161, 162, 163, 164, 165, 166, 167,
    168, 169, 170, 171, 172, 173, 174, 175,
    176, 177, 178, 179, 180, 181, 182, 183,
    184, 185, 186, 187, 188, 189, 190, 191,
    192, 193, 194, 195, 196, 197, 198, 199,
    200, 201, 202, 203, 204, 205, 206, 207,
    208, 209, 210, 211, 212, 213, 214, 215,
    216, 217, 246, 247, 248, 249, 250, 251,
    252, 253, 254, 227, 228, 229, 230, 231,
    232, 233, 234, 235, 236, 237, 238, 239,
    240, 241, 242, 243, 244, 217, 218, 219,
    220, 221, 222, 223, 224, 225, 226, 255,
]


def convert_image(filename):
    filename = Path(filename)
    backup = Path(str(filename) + ".bak")

    try:
        # Use the original image if a backup already exists.
        source = backup if backup.exists() else filename

        with Image.open(source) as img:
            if img.mode != "P":
                raise ValueError(f"Expected P mode, got {img.mode}")

            if len(W2D) != 256 or len(D2W) != 256:
                raise ValueError("Invalid palette mapping")

            windows_palette = img.getpalette()

            if windows_palette is None or len(windows_palette) < 768:
                raise ValueError("Missing or incomplete RGB palette")

            # Remap pixel indices.
            pixels = bytes(W2D[index] for index in img.getdata())

            # Build the DOS palette from the original Windows palette.
            dos_palette = [
                channel
                for dos_index in range(256)
                for channel in windows_palette[
                    D2W[dos_index] * 3:D2W[dos_index] * 3 + 3
                ]
            ]

            converted = Image.frombytes("P", img.size, pixels)
            converted.putpalette(dos_palette)

            save_options = {}

            for key in ("transparency", "dpi", "icc_profile"):
                if key in img.info:
                    save_options[key] = img.info[key]

            # Preserve the original before overwriting it.
            if not backup.exists():
                shutil.copy2(filename, backup)

            converted.save(filename, **save_options)

        print(f"OK: {filename}")

    except Exception as error:
        print(f"ERROR: {filename}: {error}")


def main():
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <file1> [file2 ...]")
        sys.exit(1)

    files = []
    for arg in sys.argv[1:]:
        matches = glob.glob(arg)
        files.extend(matches if matches else [arg])

    for filename in dict.fromkeys(files):
        convert_image(filename)


if __name__ == "__main__":
    main()
