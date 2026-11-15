import sys
import os
from pathlib import Path

# Add project root to sys.path
if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from src.main import main

if __name__ == "__main__":
    main()

