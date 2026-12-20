"""IntelliJ script entry point: exact Sora/AZKi deck integration preview."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from examples.demo_start01_setup import main

if __name__ == '__main__':
    main()
