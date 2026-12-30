import sys, os, tempfile

d = tempfile.mkdtemp()
os.chdir(d)

src = 'DefineStrings(feature="HOUSE", lang=0, offset=0, strings=[b"M\\xf6kki"])\n'
open("test_input.py", "w", encoding="utf-8").write(src)

sys.path.insert(0, "D:/Projects/gpt_generated/grf2nml-starter/grf2nml_starter/scripts")
import grftolng

sys.argv = ["grftolng.py", "test_input.py"]
grftolng.main()

print("--- english.lng ---")
print(open("english.lng", encoding="utf-8").read())
