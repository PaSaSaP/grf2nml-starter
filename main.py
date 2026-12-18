import sys
from pathlib import Path

# Add the project root to Python's module search path.
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

# Run the actual application as a package.
from grf2nml.main import main

if __name__ == "__main__":
    main()
